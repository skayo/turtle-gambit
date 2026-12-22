import sqlite3
import threading
import time
from collections.abc import Collection, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import product
from math import prod
from pathlib import Path
from typing import Any

import msgspec
from msgspec import Struct

from server.feed import Feed
from server.messages import AIR, Block, Place, Position

SCHEMA = """
CREATE TABLE IF NOT EXISTS map (
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    z INTEGER NOT NULL,
    block TEXT NOT NULL,
    state TEXT NOT NULL,
    seen REAL NOT NULL,
    PRIMARY KEY (x, z, y)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS blocks (
    name TEXT PRIMARY KEY,
    tags TEXT NOT NULL
) WITHOUT ROWID;
"""

BETWEEN = "x BETWEEN ? AND ? AND z BETWEEN ? AND ? AND y BETWEEN ? AND ?"

# Every mod tags its ores this way, with the kind behind it.
ORES = "c:ores/"


class Kind(Struct, frozen=True):
    """A kind of block, with the corners of the smallest box that holds all there are."""

    name: str
    count: int
    low: Place
    high: Place


class Found(Struct, frozen=True):
    near: Place
    kinds: list[Kind]
    nearest: list[tuple[Place, Block]]


# What the state of a Botany Pot has only after a turtle with a Block Reader looked into it.
IN_A_POT = ("soil", "seed", "grown")

# In seconds, for another write to end. On a busy computer, the 5 that SQLite waits by itself can be too few.
LONGEST_WAIT = 30.0


type _Kind = tuple[str, dict[str, Any]]
"""The name of a block and its state, which all the places share that hold the same."""


class Map:
    """The block at every place a turtle has seen, as it was when last seen.

    The database keeps it, and all of it is in memory too. A search for a way asks about tens of thousands of places, and
    with a query for each, Python would let every other busy thread run in between.
    """

    def __init__(self, path: Path, feed: Feed):
        self._path = path
        self._feed = feed
        # Scripts read the map from their own threads, and the lock keeps two threads off one statement.
        self._db = sqlite3.connect(path, timeout=LONGEST_WAIT, autocommit=True, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)
        self._tags: dict[str, dict[str, bool]] = {
            name: msgspec.json.decode(tags) for name, tags in self._db.execute("SELECT name, tags FROM blocks")
        }
        # A job can be interrupted anywhere, even between a change to the database and the same one in memory. Nothing
        # interrupts this thread, so it does all the writing.
        self._writer = ThreadPoolExecutor(1, "map")
        self._kinds: dict[tuple[str, str], _Kind] = {}
        """By the name, and the state in JSON."""
        self._seen: dict[Place, tuple[_Kind, float]] = {
            (x, y, z): (self._kind(name, state), seen)
            for x, y, z, name, state, seen in self._db.execute("SELECT x, y, z, block, state, seen FROM map")
        }
        self._looked_into: dict[Place, float] = {}

    def at(self, place: Place, since: float = 0) -> Block | None:
        """The block there, which is AIR for open space, or None where no turtle has looked since then."""
        found = self.sight(place)
        return None if found is None or found[1] < since else found[0]

    def sight(self, place: Place) -> tuple[Block, float] | None:
        """The block there with the time when a turtle last saw it, or None where none has looked."""
        found = self._seen.get(place)
        if found is None:
            return None
        (name, state), seen = found
        return Block(name, state.copy(), self._tags[name].copy()), seen

    def is_open(self, place: Place, blocks_since: float = 0) -> bool | None:
        """Whether a turtle can move there, or None where no turtle has looked.

        A block last seen before `blocks_since` counts as not looked at, since it can be gone by now.
        """
        found = self.sight(place)
        if found is None:
            return None
        block, seen = found
        if block.is_open:
            return True
        return False if seen >= blocks_since else None

    def between(self, low: Place, high: Place) -> dict[Place, Block]:
        """The block at every place between two corners, themselves included, where a turtle has looked.

        It reads one place after the other. So a scan that comes in meanwhile can be in it only in part, and a place that
        is new then counts as one where nobody has looked.
        """
        (x1, y1, z1), (x2, y2, z2) = low, high
        places = product(range(x1, x2 + 1), range(y1, y2 + 1), range(z1, z2 + 1))
        # A job can keep all this for an hour, so places that hold the same share one block.
        blocks: dict[int, Block] = {}
        read: dict[Place, Block] = {}
        for place in places:
            if (found := self._seen.get(place)) is None:
                continue
            kind = found[0]
            if id(kind) not in blocks:
                name, state = kind
                blocks[id(kind)] = Block(name, state.copy(), self._tags[name].copy())
            read[place] = blocks[id(kind)]
        return read

    def ores(self, low: Place, high: Place, kinds: Collection[str] | None = None) -> list[Place]:
        """Every place between two corners, themselves included, where a turtle last saw ore.

        With `kinds`, such as "diamond", only those where it is one of these.
        """
        with self._lock:
            names = [name for name, tags in self._tags.items() if _is_ore(Block(name, tags=tags), kinds)]
            # In one row, since Python lets the other threads run before each.
            [(places,)] = self._db.execute(
                "SELECT json_group_array(json_array(x, y, z)) FROM map "
                f"WHERE {BETWEEN} AND block IN ({', '.join('?' * len(names))})",
                (*_bounds(low, high), *names),
            )
        return msgspec.json.decode(places, type=list[Place])

    def kinds_of_ore(self) -> set[str]:
        """Every kind that turtles have met, such as "diamond", which is the same in stone and in deepslate."""
        with self._lock:
            return {tag.removeprefix(ORES) for tags in self._tags.values() for tag in tags if tag.startswith(ORES)}

    def knows(self, low: Place, high: Place) -> bool:
        """Whether turtles have looked at every place between two corners, themselves included."""
        with self._lock:
            [(known,)] = self._db.execute(f"SELECT count(*) FROM map WHERE {BETWEEN}", _bounds(low, high))
        return known == prod(b - a + 1 for a, b in zip(low, high, strict=True))

    def last_look_around(self, place: Place, reach: int) -> float | None:
        """When turtles last looked at all eight corners of a cube, or None if they have not seen every one.

        A scan shows all of a cube at once, so its corners tell of it without reading the thousands of places inside.
        """
        x, y, z = place
        with self._lock:
            [(seen, oldest)] = self._db.execute(
                "SELECT count(*), min(seen) FROM map WHERE x IN (?, ?) AND z IN (?, ?) AND y IN (?, ?)",
                (x - reach, x + reach, z - reach, z + reach, y - reach, y + reach),
            )
        return oldest if seen == 8 else None

    def highest(self, x: int, z: int) -> int | None:
        """The height of the highest place with this x and z where a turtle has looked, or None if none has."""
        with self._lock:
            [(y,)] = self._db.execute("SELECT max(y) FROM map WHERE x = ? AND z = ?", (x, z))
        return y

    def highest_block(self, low: tuple[int, int], high: tuple[int, int]) -> int | None:
        """The height of the highest block that a turtle saw between two corners, given as x and z, or None."""
        with self._lock:
            [(y,)] = self._db.execute(
                "SELECT max(y) FROM map WHERE x BETWEEN ? AND ? AND z BETWEEN ? AND ? AND block != ?",
                (low[0], high[0], low[1], high[1], AIR.name),
            )
        return y

    def open_by_height(self, x1: int, z1: int, x2: int, z2: int) -> dict[int, int]:
        """How many places of an area are known to be open at each height, from the top down."""
        with self._lock:
            names = [name for name, tags in self._tags.items() if Block(name, tags=tags).is_open]
            return dict(
                self._db.execute(
                    "SELECT y, count(*) FROM map WHERE x BETWEEN ? AND ? AND z BETWEEN ? AND ? "
                    f"AND block IN ({', '.join('?' * len(names))}) GROUP BY y ORDER BY y DESC",
                    (x1, x2, z1, z2, *names),
                )
            )

    def turtle(self, id: int) -> Position | None:
        """Where the turtle with this ID stood and which way it faced when another one last saw it."""
        with self._lock:
            names = [name for name, tags in self._tags.items() if Block(name, tags=tags).is_turtle]
            row = self._db.execute(
                "SELECT x, y, z, json_extract(state, '$.facing') FROM map "
                f"WHERE block IN ({', '.join('?' * len(names))}) AND json_extract(state, '$.id') = ? "
                "ORDER BY seen DESC LIMIT 1",
                (*names, id),
            ).fetchone()
        return None if row is None else Position(*row)

    def last_look_into(self, pots: Iterable[Place]) -> float:
        """When a turtle last looked into any of these pots, or 0 if none has since the control server started."""
        return max((self._looked_into.get(pot, 0.0) for pot in pots), default=0.0)

    def tags_of(self, name: str) -> dict[str, bool] | None:
        """The tags of every block with this name, or None if no turtle has met one."""
        tags = self._tags.get(name)
        return None if tags is None else tags.copy()

    def learn_tags(self, tags: Mapping[str, dict[str, bool]]) -> None:
        """Keeps the tags that every block with each of these names has."""
        self._writer.submit(self._write, {}, tags).result()

    def see(self, place: Place, block: Block) -> None:
        self.see_all({place: block})

    def see_all(self, blocks: Mapping[Place, Block]) -> None:
        """Takes in many places at once, which is a lot faster than one after the other."""
        now = time.time()
        blocks = {
            place: self._with_what_was_in_it(place, block, now) if block.is_botany_pot else block
            for place, block in blocks.items()
        }
        self._writer.submit(self._write, blocks, {block.name: block.tags for block in blocks.values()}, now).result()
        for place, block in blocks.items():
            self._feed.block_seen(place, block)

    def everything(self, low: Place | None = None, high: Place | None = None) -> msgspec.Raw:
        """Every block on the map, or between two corners, in JSON, with all the places that hold the same one.

        A large map takes half a second.
        """
        return self._told("") if low is None or high is None else self._told(f"WHERE {BETWEEN}", *_bounds(low, high))

    def everything_beyond(self, low: Place, high: Place) -> msgspec.Raw:
        """The same for every block that is not between two corners."""
        return self._told(f"WHERE NOT ({BETWEEN})", *_bounds(low, high))

    def _told(self, which: str, *values: int) -> msgspec.Raw:
        # With a connection of its own, it holds up nobody who uses the map in the meantime. It is all in one row, since
        # Python lets the other threads run before each.
        with closing(sqlite3.connect(self._path)) as db:
            [(blocks,)] = db.execute(
                "SELECT json_group_array(json_object('name', block, 'state', json(state), 'places', json(places))) FROM "
                f"(SELECT block, state, json_group_array(json_array(x, y, z)) AS places FROM map {which} "
                "GROUP BY block, state)",
                values,
            )
        return msgspec.Raw(blocks)

    def find(self, word: str, near: Place, most: int) -> Found:
        """Every kind of block with a word in its name, and the places of those that are nearest to another place."""
        named = "FROM map WHERE instr(block, ?)"
        with closing(sqlite3.connect(self._path)) as db:
            kinds = db.execute(
                "SELECT block, count(*), min(x), min(y), min(z), max(x), max(y), max(z) "
                f"{named} GROUP BY block ORDER BY count(*) DESC",
                (word,),
            ).fetchall()
            nearest = db.execute(
                f"SELECT x, y, z, block, state {named} ORDER BY abs(x - ?) + abs(y - ?) + abs(z - ?) LIMIT ?",
                (word, *near, most),
            ).fetchall()
        return Found(
            near,
            [Kind(name, count, (x1, y1, z1), (x2, y2, z2)) for name, count, x1, y1, z1, x2, y2, z2 in kinds],
            [((x, y, z), Block(name, msgspec.json.decode(state))) for x, y, z, name, state in nearest],
        )

    def _with_what_was_in_it(self, place: Place, pot: Block, now: float) -> Block:
        """The pot with what the map knows to be in it, unless whoever saw it looked inside."""
        if "soil" in pot.state:
            self._looked_into[place] = now
            return pot
        before = self.at(place)
        if before is None or before.name != pot.name:
            return pot
        known = {key: before.state[key] for key in IN_A_POT if key in before.state}
        return msgspec.structs.replace(pot, state=pot.state | known)

    def _write(self, blocks: Mapping[Place, Block], tags: Mapping[str, dict[str, bool]], now: float = 0) -> None:
        """Changes the database and then the memory. What the database refuses changes neither."""
        rows = [(*place, block.name, _encode(block.state), now) for place, block in blocks.items()]
        seen = {(x, y, z): (self._kind(name, state), now) for x, y, z, name, state, _ in rows}
        with self._lock:
            for name, its_tags in tags.items():
                if self._tags.get(name) != its_tags:
                    self._db.execute(
                        "INSERT OR REPLACE INTO blocks (name, tags) VALUES (?, ?)", (name, _encode(its_tags))
                    )
                    self._tags[name] = its_tags.copy()
            if not rows:
                return
            # One statement for all rows. With one for each, Python lets the other threads run in between, and while
            # they are busy, a scan keeps everyone else from writing for more than a minute.
            self._db.execute(
                "INSERT OR REPLACE INTO map (x, y, z, block, state, seen) "
                "SELECT value->>0, value->>1, value->>2, value->>3, value->>4, value->>5 FROM json_each(?)",
                (_encode(rows),),
            )
            self._seen |= seen

    def _kind(self, name: str, state: str) -> _Kind:
        if (name, state) not in self._kinds:
            self._kinds[name, state] = name, msgspec.json.decode(state)
        return self._kinds[name, state]


def _bounds(low: Place, high: Place) -> tuple[int, ...]:
    """What goes into BETWEEN."""
    return tuple(bound for axis in (0, 2, 1) for bound in (low[axis], high[axis]))


def _is_ore(block: Block, kinds: Collection[str] | None) -> bool:
    return block.is_ore if kinds is None else any(ORES + kind in block.tags for kind in kinds)


def _encode(values: object) -> str:
    return msgspec.json.encode(values).decode()
