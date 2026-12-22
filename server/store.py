import math
import sqlite3
import time
from collections.abc import Collection, Generator
from contextlib import closing, contextmanager
from copy import copy
from itertools import chain
from pathlib import Path
from typing import Any, Literal

import msgspec
from msgspec import Struct

from server.feed import Feed
from server.messages import Block, Equipment, Place, Position, Result, Stack

SCHEMA = """
CREATE TABLE IF NOT EXISTS turtles (
    id INTEGER PRIMARY KEY,
    position TEXT,
    home TEXT,
    fuel INTEGER,
    slots TEXT,
    selected TEXT,
    equipment TEXT,
    totals TEXT,
    stopped INTEGER NOT NULL DEFAULT 0,
    parked INTEGER NOT NULL DEFAULT 0,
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
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turtle INTEGER NOT NULL,
    script TEXT NOT NULL,
    arguments TEXT NOT NULL,
    state TEXT NOT NULL,
    problem TEXT,
    started REAL,
    ended REAL,
    goal INTEGER,
    second_try_of INTEGER,
    report TEXT,
    may_take_down TEXT
);
CREATE INDEX IF NOT EXISTS jobs_by_turtle ON jobs (turtle, started);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    arguments TEXT NOT NULL,
    state TEXT NOT NULL,
    started REAL NOT NULL,
    ended REAL,
    chosen TEXT,
    spare INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS stocks (
    span INTEGER PRIMARY KEY,
    counts TEXT NOT NULL,
    room INTEGER,
    turtle INTEGER NOT NULL,
    counted REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    preview TEXT NOT NULL,
    name TEXT NOT NULL,
    arguments TEXT NOT NULL,
    turtle INTEGER,
    verdict TEXT,
    note TEXT NOT NULL,
    given REAL NOT NULL,
    heard INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place TEXT NOT NULL,
    block TEXT,
    is_planned INTEGER NOT NULL,
    text TEXT NOT NULL,
    given REAL NOT NULL,
    heard REAL
);
"""

# In seconds. Of all the counts of the storage in such a span, the last one is kept.
STOCK_SPAN = 600

# An older database lacks these.
NEWER_COLUMNS = {
    "turtles": [
        "home TEXT",
        "slots TEXT",
        "selected TEXT",
        "equipment TEXT",
        "totals TEXT",
        "parked INTEGER NOT NULL DEFAULT 0",
    ],
    "jobs": ["goal INTEGER", "second_try_of INTEGER", "report TEXT", "may_take_down TEXT"],
    "goals": ["chosen TEXT", "spare INTEGER NOT NULL DEFAULT 0"],
}


class Totals(Struct):
    """What a turtle has done so far."""

    moves: int = 0
    dug: int = 0
    placed: int = 0

    def add(self, action: str) -> None:
        match action:
            case "forward" | "back" | "up" | "down":
                self.moves += 1
            case "dig" | "digUp" | "digDown":
                self.dug += 1
            case "place" | "placeUp" | "placeDown":
                self.placed += 1
            case _:
                pass


class State(Struct):
    id: int
    position: Position | None = None
    home: Position | None = None
    fuel: int | None = None
    slots: list[Stack | None] = []
    """What it holds in each of its 16 slots, or nothing until it has first answered."""
    selected: int = 1
    equipment: Equipment = Equipment()
    totals: Totals = msgspec.field(default_factory=Totals)
    stopped: bool = False
    parked: bool = False
    """Whether it waits for a person, since its job failed or was cancelled. Until then, no goal gives it a job."""
    last_seen: float | None = None


class LoggedCommand(Struct):
    id: int
    action: str
    arguments: list[Any]
    sent: float
    result: Result | None
    failure: str | None


type JobState = Literal["waiting", "running", "done", "failed", "cut off", "cancelled"]
"""A job is cut off when its turtle loses its connection or the control server stops, with nothing wrong in the game.

One that can carry on waits for the turtle instead, and has a time when it started, unlike one that waits in line.
A job is cancelled by a person, or because it waited too long for the player, and only the first parks its turtle.
"""


class Named(Struct):
    """A protected block that a person lets a job dig, for one time."""

    place: Place
    name: str
    state: Literal["standing", "dug", "gone"] = "standing"
    """The permission holds only while the block stands. It counts as dug once a turtle was told to dig it."""


class Job(Struct):
    id: int
    turtle: int
    script: str
    arguments: dict[str, Any]
    state: JobState = "waiting"
    problem: str | None = None
    """Why the job failed, was cut off, gave up waiting for the player, or waits right now."""
    started: float | None = None
    ended: float | None = None
    goal: int | None = None
    """The goal that gave the job, or None for one that a person started."""
    second_try_of: int | None = None
    """The job that failed before, when this one does the same again."""
    report: str | None = None
    """The text that its script returned, for whoever started it."""
    may_take_down: list[Named] = []

    @property
    def gets_second_try(self) -> bool:
        """Whether it failed, and its goal gives it to the same turtle once more."""
        return self.state == "failed" and self.goal is not None and self.second_try_of is None


class Choice(Struct, frozen=True):
    """Which jobs someone wants to see. Whatever is left out rules none out."""

    ids: list[int] = []
    turtles: list[int] = []
    scripts: list[str] = []
    states: list[JobState] = []
    since: float = 0
    """Only those that ended after this, or are not over yet."""
    last: int = -1
    """Only so many of the newest, or all of them if this is below 0."""


class Goal(Struct):
    id: int
    name: str
    arguments: dict[str, Any]
    state: Literal["active", "done", "dropped"]
    started: float
    ended: float | None = None
    chosen: list[int] | None = None
    """The IDs of the only turtles that get its jobs, or None for all of them."""
    spare: bool = False
    """Whether a turtle gets its jobs only when no other goal has one for it."""

    def is_for(self, turtle: int) -> bool:
        return self.chosen is None or turtle in self.chosen


class Stock(Struct):
    """What the storage held when a turtle counted it."""

    counts: dict[str, int]
    room: int | None
    """How many more items fit, if the storage tells that."""
    turtle: int
    counted: float


type Verdict = Literal["accept", "decline", "retry"]


class Answer(Struct):
    """What a person said on the page about a job or a goal that is only shown."""

    id: int
    preview: str
    """The ID of what the map showed."""
    name: str
    """The script or the goal."""
    arguments: dict[str, Any]
    turtle: int | None
    """The one that would do the job, or None for a goal."""
    verdict: Verdict | None
    """None for a note alone, which leaves the verdict open."""
    note: str
    given: float
    heard: bool = False
    """Whether `turtles answers` has printed it."""


class Request(Struct):
    """What a person asked for on the page, about a place that they selected there."""

    id: int
    place: Place
    block: Block | None
    """What the page showed there when they asked, or None where no turtle had looked."""
    is_planned: bool
    """Whether that block was only going to be placed."""
    text: str
    given: float
    heard: float | None = None
    """When `turtles requests` printed it, or None if it has not yet."""


class Store:
    """The state of every turtle, its jobs, the goals, the storage, what people said on the page, and all commands."""

    def __init__(self, path: Path, feed: Feed):
        self._path = path
        self._feed = feed
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)
        for table, columns in NEWER_COLUMNS.items():
            present = [name for _, name, *_ in self._db.execute(f"PRAGMA table_info({table})")]
            for column in columns:
                if column.split()[0] not in present:
                    self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")

    def states(self) -> list[State]:
        rows = self._db.execute(
            "SELECT id, position, home, fuel, slots, selected, equipment, totals, stopped, parked, last_seen "
            "FROM turtles ORDER BY id"
        )
        return [
            State(
                id,
                _decode(position, Position),
                _decode(home, Position),
                fuel,
                _decode(slots, list[Stack | None]) or [],
                _decode(selected, int) or 1,
                _decode(equipment, Equipment) or Equipment(),
                _decode(totals, Totals) or Totals(),
                bool(stopped),
                bool(parked),
                last_seen,
            )
            for id, position, home, fuel, slots, selected, equipment, totals, stopped, parked, last_seen in rows
        ]

    def save(self, state: State) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO turtles "
            "(id, position, home, fuel, slots, selected, equipment, totals, stopped, parked, last_seen) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                state.id,
                _encode(state.position),
                _encode(state.home),
                state.fuel,
                _encode(state.slots),
                _encode(state.selected),
                _encode(state.equipment),
                _encode(state.totals),
                state.stopped,
                state.parked,
                state.last_seen,
            ),
        )
        self._feed.turtle_changed(state.id)

    def log_command(self, turtle: int, action: str, arguments: list[Any]) -> int:
        cursor = self._db.execute(
            "INSERT INTO commands (turtle, action, arguments, sent) VALUES (?, ?, ?, ?)",
            (turtle, action, _encode(arguments), time.time()),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def log_result(self, id: int, result: Result) -> None:
        self._end_command(id, "result", _encode(result))

    def log_failure(self, id: int, reason: str) -> None:
        self._end_command(id, "failure", reason)

    @contextmanager
    def for_a_thread(self) -> Generator[Store]:
        """The same store with a connection of its own, for a thread that reads so much that nobody should wait for it."""
        with closing(sqlite3.connect(self._path)) as db:
            its_own = copy(self)
            its_own._db = db
            yield its_own

    def command(self, id: int) -> LoggedCommand:
        [command] = self._commands("WHERE id = ?", id)
        return command

    def last_commands(self, turtle: int, count: int) -> list[LoggedCommand]:
        return self._commands("WHERE turtle = ? ORDER BY id DESC LIMIT ?", turtle, count)

    def commands_within(
        self, low: Place, high: Place, actions: Collection[str]
    ) -> list[tuple[int, str, float, Position]]:
        """The turtle, the action, the time, and the turtle's position of each of these that went well between two corners.

        The first comes first. It reads the whole log, which takes a while, so it runs in a thread.
        """
        x, y, z = (f"json_extract(result, '$.position.{axis}') BETWEEN ? AND ?" for axis in "xyz")
        with closing(sqlite3.connect(self._path)) as db:
            rows = db.execute(
                "SELECT turtle, action, sent, json_extract(result, '$.position') FROM commands "
                f"WHERE action IN ({', '.join('?' * len(actions))}) AND json_extract(result, '$.returned[0]') = 1 "
                f"AND {x} AND {y} AND {z} ORDER BY id",
                (*actions, *chain(*zip(low, high, strict=True))),
            )
            return [
                (turtle, action, sent, msgspec.json.decode(position, type=Position))
                for turtle, action, sent, position in rows
            ]

    def add_job(
        self,
        turtle: int,
        script: str,
        arguments: dict[str, Any],
        goal: int | None,
        second_try_of: int | None,
        may_take_down: list[Named],
    ) -> Job:
        cursor = self._db.execute(
            "INSERT INTO jobs (turtle, script, arguments, state, goal, second_try_of, may_take_down) "
            "VALUES (?, ?, ?, 'waiting', ?, ?, ?)",
            (turtle, script, _encode(arguments), goal, second_try_of, _encode(may_take_down)),
        )
        assert cursor.lastrowid is not None
        id = cursor.lastrowid
        return Job(id, turtle, script, arguments, goal=goal, second_try_of=second_try_of, may_take_down=may_take_down)

    def save_job(self, job: Job) -> None:
        self._db.execute(
            "UPDATE jobs SET state = ?, problem = ?, started = ?, ended = ?, report = ?, may_take_down = ? WHERE id = ?",
            (job.state, job.problem, job.started, job.ended, job.report, _encode(job.may_take_down), job.id),
        )
        self._feed.turtle_changed(job.turtle)
        if job.ended is not None:
            self._feed.job_ended(job.id)

    def job(self, id: int) -> Job | None:
        return next(iter(self._jobs("WHERE id = ?", id)), None)

    def jobs(self, choice: Choice) -> list[Job]:
        """The newest comes first."""
        one_of = {"id": choice.ids, "turtle": choice.turtles, "script": choice.scripts, "state": choice.states}
        chosen = [f"{column} IN ({', '.join('?' * len(values))})" for column, values in one_of.items() if values]
        which = " AND ".join([*chosen, "(ended IS NULL OR ended >= ?)"])
        values = chain(*one_of.values(), (choice.since, choice.last))
        return self._jobs(f"WHERE {which} ORDER BY id DESC LIMIT ?", *values)

    def last_started_job(self, turtle: int) -> Job | None:
        which = "WHERE turtle = ? AND started IS NOT NULL ORDER BY started DESC LIMIT 1"
        return next(iter(self._jobs(which, turtle)), None)

    def job_at(self, turtle: int, time: float) -> Job | None:
        """The job that a turtle was on at some time."""
        which = "WHERE turtle = ? AND started <= ? AND (ended IS NULL OR ended >= ?) ORDER BY started DESC LIMIT 1"
        return next(iter(self._jobs(which, turtle, time, time)), None)

    def last_started_for(self, goal: int, turtle: int) -> Job | None:
        """The last job that a goal gave a turtle."""
        which = "WHERE goal = ? AND turtle = ? AND started IS NOT NULL ORDER BY started DESC LIMIT 1"
        return next(iter(self._jobs(which, goal, turtle)), None)

    def unfinished_jobs(self) -> list[Job]:
        """Those of each turtle in the order that they were started in."""
        return self._jobs("WHERE state IN ('waiting', 'running') ORDER BY id")

    def failures(self, goal: int) -> list[Job]:
        """The jobs of a goal that failed, also those whose second try went well."""
        return self._jobs("WHERE goal = ? AND state = 'failed' ORDER BY id", goal)

    def count_done(self, goal: int) -> int:
        """How many jobs of a goal are done."""
        [(count,)] = self._db.execute("SELECT count(*) FROM jobs WHERE goal = ? AND state = 'done'", (goal,))
        return count

    def add_goal(self, name: str, arguments: dict[str, Any], chosen: list[int] | None, spare: bool) -> Goal:
        goal = Goal(0, name, arguments, "active", time.time(), chosen=chosen, spare=spare)
        cursor = self._db.execute(
            "INSERT INTO goals (name, arguments, state, started, chosen, spare) VALUES (?, ?, ?, ?, ?, ?)",
            (goal.name, _encode(goal.arguments), goal.state, goal.started, _encode(goal.chosen), goal.spare),
        )
        assert cursor.lastrowid is not None
        goal.id = cursor.lastrowid
        return goal

    def save_goal(self, goal: Goal) -> None:
        self._db.execute("UPDATE goals SET state = ?, ended = ? WHERE id = ?", (goal.state, goal.ended, goal.id))
        self._feed.goal_ended(goal.id)

    def is_active(self, goal: int | None) -> bool:
        return any(active.id == goal for active in self.active_goals())

    def active_goals(self) -> list[Goal]:
        return self._goals("WHERE state = 'active' ORDER BY id")

    def last_goals(self, count: int) -> list[Goal]:
        return self._goals("ORDER BY id DESC LIMIT ?", count)

    def goals_ended_since(self, time: float) -> list[Goal]:
        return self._goals("WHERE ended >= ?", time)

    def goal(self, id: int) -> Goal:
        [goal] = self._goals("WHERE id = ?", id)
        return goal

    def save_stock(self, stock: Stock) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO stocks (span, counts, room, turtle, counted) VALUES (?, ?, ?, ?, ?)",
            (stock.counted // STOCK_SPAN, _encode(stock.counts), stock.room, stock.turtle, stock.counted),
        )

    def stock(self) -> Stock | None:
        """The last count of the storage, or None if no turtle has counted it yet."""
        return self._stock("ORDER BY counted DESC")

    def stock_at(self, time: float) -> Stock | None:
        """The last count before that time, or the first one ever if there was none yet."""
        return self._stock("WHERE counted <= ? ORDER BY counted DESC", time) or self._stock("ORDER BY counted")

    def add_answer(self, answer: Answer) -> None:
        """Keeps an answer, and gives it its ID."""
        cursor = self._db.execute(
            "INSERT INTO answers (preview, name, arguments, turtle, verdict, note, given) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                answer.preview,
                answer.name,
                _encode(answer.arguments),
                answer.turtle,
                answer.verdict,
                answer.note,
                answer.given,
            ),
        )
        assert cursor.lastrowid is not None
        answer.id = cursor.lastrowid
        self._feed.previews_changed()

    def mark_heard(self, answer: int) -> None:
        self._db.execute("UPDATE answers SET heard = 1 WHERE id = ?", (answer,))
        self._feed.previews_changed()

    def unheard_answers(self) -> list[Answer]:
        return self._answers("WHERE NOT heard ORDER BY id")

    def answers_to(self, previews: list[str]) -> list[Answer]:
        return self._answers(f"WHERE preview IN ({', '.join('?' * len(previews))}) ORDER BY id", *previews)

    def add_request(self, request: Request) -> None:
        """Keeps a request, and gives it its ID."""
        cursor = self._db.execute(
            "INSERT INTO requests (place, block, is_planned, text, given) VALUES (?, ?, ?, ?, ?)",
            (_encode(request.place), _encode(request.block), request.is_planned, request.text, request.given),
        )
        assert cursor.lastrowid is not None
        request.id = cursor.lastrowid
        self._feed.requests_changed()

    def mark_request_heard(self, request: int) -> None:
        self._db.execute("UPDATE requests SET heard = ? WHERE id = ? AND heard IS NULL", (time.time(), request))
        self._feed.requests_changed()

    def request(self, id: int) -> Request | None:
        return next(iter(self._requests("WHERE id = ?", id)), None)

    def open_requests(self, heard_since: float = math.inf) -> list[Request]:
        """Those that no agent has read, and those that one read after this. The first comes first."""
        return self._requests("WHERE heard IS NULL OR heard >= ? ORDER BY id", heard_since)

    def _requests(self, which: str, *values: float) -> list[Request]:
        rows = self._db.execute(
            f"SELECT id, place, block, is_planned, text, given, heard FROM requests {which}", values
        )
        return [
            Request(id, msgspec.json.decode(place, type=Place), _decode(block, Block), bool(is_planned), *rest)
            for id, place, block, is_planned, *rest in rows
        ]

    def _answers(self, which: str, *values: str) -> list[Answer]:
        rows = self._db.execute(
            f"SELECT id, preview, name, arguments, turtle, verdict, note, given, heard FROM answers {which}", values
        )
        return [
            Answer(id, preview, name, msgspec.json.decode(arguments), *rest, heard=bool(heard))
            for id, preview, name, arguments, *rest, heard in rows
        ]

    def _stock(self, which: str, *values: float) -> Stock | None:
        rows = self._db.execute(f"SELECT counts, room, turtle, counted FROM stocks {which} LIMIT 1", values)
        return next((Stock(msgspec.json.decode(counts), *rest) for counts, *rest in rows), None)

    def _end_command(self, id: int, column: str, value: str | None) -> None:
        [(turtle,)] = self._db.execute(f"UPDATE commands SET {column} = ? WHERE id = ? RETURNING turtle", (value, id))
        self._feed.command_ended(turtle, id)

    def _commands(self, which: str, *values: int) -> list[LoggedCommand]:
        fields = (
            "'id', id, 'action', action, 'arguments', json(arguments), 'sent', sent, 'result', json(result), "
            "'failure', failure"
        )
        return msgspec.json.decode(self._in_one_row(fields, f"commands {which}", values), type=list[LoggedCommand])

    def _jobs(self, which: str, *values: float | str) -> list[Job]:
        fields = (
            "'id', id, 'turtle', turtle, 'script', script, 'arguments', json(arguments), 'state', state, "
            "'problem', problem, 'started', started, 'ended', ended, 'goal', goal, 'second_try_of', second_try_of, "
            "'report', report, 'may_take_down', json(coalesce(may_take_down, '[]'))"
        )
        return msgspec.json.decode(self._in_one_row(fields, f"jobs {which}", values), type=list[Job])

    def _in_one_row(self, fields: str, chosen: str, values: Collection[float | str]) -> str:
        """What can be thousands of rows, in JSON. Python lets the other threads run before each row that it reads.

        Beside a busy thread, the 80,000 commands that a page hears when it opens took 10 seconds one by one.
        """
        [(rows,)] = self._db.execute(
            f"SELECT json_group_array(json_object({fields})) FROM (SELECT * FROM {chosen})", tuple(values)
        )
        return rows

    def _goals(self, which: str, *values: float) -> list[Goal]:
        rows = self._db.execute(
            f"SELECT id, name, arguments, state, started, ended, chosen, spare FROM goals {which}", values
        )
        return [
            Goal(id, name, msgspec.json.decode(arguments), *rest, chosen=_decode(chosen, list[int]), spare=bool(spare))
            for id, name, arguments, *rest, chosen, spare in rows
        ]


def _encode(value: Any) -> str | None:
    return None if value is None else msgspec.json.encode(value).decode()


def _decode[T](text: str | None, type: type[T]) -> T | None:
    return None if text is None else msgspec.json.decode(text, type=type)
