import sqlite3
import time
from pathlib import Path
from typing import Any

import msgspec
from msgspec import Struct

from server.messages import Position, Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS turtles (
    id INTEGER PRIMARY KEY,
    position TEXT,
    home TEXT,
    fuel INTEGER,
    stopped INTEGER NOT NULL DEFAULT 0,
    last_seen REAL
);
CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turtle INTEGER NOT NULL,
    action TEXT NOT NULL,
    arguments TEXT NOT NULL,
    sent REAL NOT NULL,
    result TEXT,
    failure TEXT
);
CREATE INDEX IF NOT EXISTS commands_by_turtle ON commands (turtle, id);
"""


class State(Struct):
    id: int
    position: Position | None = None
    home: Position | None = None
    fuel: int | None = None
    stopped: bool = False
    last_seen: float | None = None


class LoggedCommand(Struct):
    id: int
    action: str
    arguments: list[Any]
    sent: float
    result: Result | None
    failure: str | None


class Store:
    """The state of every turtle, and the log of every command and its result."""

    def __init__(self, path: Path):
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)
        # A database from before turtles had homes lacks the column.
        if "home" not in [name for _, name, *_ in self._db.execute("PRAGMA table_info(turtles)")]:
            self._db.execute("ALTER TABLE turtles ADD COLUMN home TEXT")

    def states(self) -> list[State]:
        rows = self._db.execute("SELECT id, position, home, fuel, stopped, last_seen FROM turtles ORDER BY id")
        return [
            State(id, _decode(position, Position), _decode(home, Position), fuel, bool(stopped), last_seen)
            for id, position, home, fuel, stopped, last_seen in rows
        ]

    def save(self, state: State) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO turtles (id, position, home, fuel, stopped, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
            (state.id, _encode(state.position), _encode(state.home), state.fuel, state.stopped, state.last_seen),
        )

    def log_command(self, turtle: int, action: str, arguments: list[Any]) -> int:
        cursor = self._db.execute(
            "INSERT INTO commands (turtle, action, arguments, sent) VALUES (?, ?, ?, ?)",
            (turtle, action, _encode(arguments), time.time()),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def log_result(self, id: int, result: Result) -> None:
        self._db.execute("UPDATE commands SET result = ? WHERE id = ?", (_encode(result), id))

    def log_failure(self, id: int, reason: str) -> None:
        self._db.execute("UPDATE commands SET failure = ? WHERE id = ?", (reason, id))

    def last_commands(self, turtle: int, count: int) -> list[LoggedCommand]:
        rows = self._db.execute(
            "SELECT id, action, arguments, sent, result, failure FROM commands WHERE turtle = ? ORDER BY id DESC LIMIT ?",
            (turtle, count),
        )
        return [
            LoggedCommand(id, action, msgspec.json.decode(arguments), sent, _decode(result, Result), failure)
            for id, action, arguments, sent, result, failure in rows
        ]


def _encode(value: Any) -> str | None:
    return None if value is None else msgspec.json.encode(value).decode()


def _decode[T](text: str | None, type: type[T]) -> T | None:
    return None if text is None else msgspec.json.decode(text, type=type)
