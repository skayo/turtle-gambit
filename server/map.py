import sqlite3
import threading
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

import msgspec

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


class Map:
    """The block at every place a turtle has seen, as it was when last seen."""

    def __init__(self, path: Path, feed: Feed):
        self._path = path
        self._feed = feed
        # Scripts read the map from their own threads, and the lock keeps two threads off one statement.
        self._db = sqlite3.connect(path, autocommit=True, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)
        self._tags: dict[str, dict[str, bool]] = {
            name: msgspec.json.decode(tags) for name, tags in self._db.execute("SELECT name, tags FROM blocks")
        }

    def at(self, place: Place, since: float = 0) -> Block | None:
        """The block there, which is AIR for open space, or None where no turtle has looked since then."""
        found = self._find(place)
        return None if found is None or found[1] < since else found[0]

    def is_open(self, place: Place, blocks_since: float = 0) -> bool | None:
        """Whether a turtle can move there, or None where no turtle has looked.

        A block last seen before `blocks_since` counts as not looked at, since it can be gone by now.
        """
        found = self._find(place)
        if found is None:
            return None
        block, seen = found
        if block.is_open:
            return True
        return False if seen >= blocks_since else None

    def ores(self, low: Place, high: Place) -> list[Place]:
        """Every place between two corners, themselves included, where a turtle last saw ore."""
        (x1, y1, z1), (x2, y2, z2) = low, high
        with self._lock:
            names = [name for name, tags in self._tags.items() if Block(name, tags=tags).is_ore]
            return self._db.execute(
                "SELECT x, y, z FROM map WHERE x BETWEEN ? AND ? AND z BETWEEN ? AND ? AND y BETWEEN ? AND ? "
                f"AND block IN ({', '.join('?' * len(names))})",
                (x1, x2, z1, z2, y1, y2, *names),
            ).fetchall()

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

    def tags_of(self, name: str) -> dict[str, bool] | None:
        """The tags of every block with this name, or None if no turtle has met one."""
        return self._tags.get(name)

    def learn_tags(self, tags: Mapping[str, dict[str, bool]]) -> None:
        """Keeps the tags that every block with each of these names has."""
        with self._lock:
            for name, its_tags in tags.items():
                self._learn_tags(name, its_tags)

    def see(self, place: Place, block: Block) -> None:
        self.see_all({place: block})

    def see_all(self, blocks: Mapping[Place, Block]) -> None:
        """Takes in many places at once, which is a lot faster than one after the other."""
        now = time.time()
        with self._lock:
            self._db.execute("BEGIN")
            for block in blocks.values():
                self._learn_tags(block.name, block.tags)
            self._db.executemany(
                "INSERT OR REPLACE INTO map (x, y, z, block, state, seen) VALUES (?, ?, ?, ?, ?, ?)",
                ((*place, block.name, _encode(block.state), now) for place, block in blocks.items()),
            )
            self._db.execute("COMMIT")
        for place, block in blocks.items():
            self._feed.block_seen(place, block)

    def everything(self) -> list[dict[str, Any]]:
        """Every block on the map in JSON, with all the places that hold the same one. A large map takes seconds."""
        # With a connection of its own, it holds up nobody who uses the map in the meantime.
        with closing(sqlite3.connect(self._path)) as db:
            rows = db.execute(
                "SELECT block, state, json_group_array(json_array(x, y, z)) FROM map GROUP BY block, state"
            )
            return [
                {"name": name, "state": msgspec.Raw(state), "places": msgspec.Raw(places)}
                for name, state, places in rows
            ]

    def _learn_tags(self, name: str, tags: dict[str, bool]) -> None:
        known = self._tags.get(name)
        if known is not tags and known != tags:
            self._tags[name] = tags
            self._db.execute("INSERT OR REPLACE INTO blocks (name, tags) VALUES (?, ?)", (name, _encode(tags)))

    def _find(self, place: Place) -> tuple[Block, float] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT block, state, seen FROM map WHERE x = ? AND y = ? AND z = ?", place
            ).fetchone()
        if row is None:
            return None
        name, state, seen = row
        return Block(name, msgspec.json.decode(state), self._tags[name]), seen


def _encode(values: Mapping[str, object]) -> str:
    return msgspec.json.encode(values).decode()
