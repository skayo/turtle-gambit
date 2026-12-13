import sqlite3
import threading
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
        with self._lock:
            row = self._db.execute("SELECT block, state FROM map WHERE x = ? AND y = ? AND z = ?", place).fetchone()
        if row is None:
            return None
        name, state = row
        return Block(name, msgspec.json.decode(state), self._tags[name])

    def is_open(self, place: Place) -> bool | None:
        """Whether a turtle can move there, or None where no turtle has looked."""
        block = self.at(place)
        return None if block is None else block.is_open

    def see(self, place: Place, block: Block) -> None:
        with self._lock:
            # Every block with the same name has the same tags, so they are kept once.
            if self._tags.get(block.name) != block.tags:
                self._tags[block.name] = block.tags
                self._db.execute(
                    "INSERT OR REPLACE INTO blocks (name, tags) VALUES (?, ?)", (block.name, _encode(block.tags))
                )
            self._db.execute(
                "INSERT OR REPLACE INTO map (x, y, z, block, state) VALUES (?, ?, ?, ?, ?)",
                (*place, block.name, _encode(block.state)),
            )


def _encode(values: Mapping[str, object]) -> str:
    return msgspec.json.encode(values).decode()
