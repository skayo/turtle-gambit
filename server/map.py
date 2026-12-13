import sqlite3
import threading
import time
from collections.abc import Mapping
from pathlib import Path

import msgspec

from server.messages import Block, Place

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

    def __init__(self, path: Path):
        # Scripts read the map from their own threads, and the lock keeps two threads off one statement.
        self._db = sqlite3.connect(path, autocommit=True, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)
        self._tags: dict[str, dict[str, bool]] = {
            name: msgspec.json.decode(tags) for name, tags in self._db.execute("SELECT name, tags FROM blocks")
        }

    def at(self, place: Place) -> Block | None:
        """The block there, which is AIR for open space, or None where no turtle has looked."""
        found = self._find(place)
        return None if found is None else found[0]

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

    def see(self, place: Place, block: Block) -> None:
        with self._lock:
            # Every block with the same name has the same tags, so they are kept once.
            if self._tags.get(block.name) != block.tags:
                self._tags[block.name] = block.tags
                self._db.execute(
                    "INSERT OR REPLACE INTO blocks (name, tags) VALUES (?, ?)", (block.name, _encode(block.tags))
                )
            self._db.execute(
                "INSERT OR REPLACE INTO map (x, y, z, block, state, seen) VALUES (?, ?, ?, ?, ?, ?)",
                (*place, block.name, _encode(block.state), time.time()),
            )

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
