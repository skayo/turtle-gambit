"""What an agent has to know about a place that a person points at, by what turtles saw and did there."""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping

from msgspec import Struct

from server import base
from server.fleet import DIGS, PLACINGS, Fleet
from server.jobs import Jobs
from server.messages import Block, Box, Place, Position, is_in
from server.plan import NOTHING
from server.previews import Previews, without_lists
from server.script import SURE_REACH, ScriptFailed
from server.store import Goal, Job, Store
from server.way import distance

# How far around a place belongs to the same thing, such as a tower or a door, sideways and then up and down.
CLOSE = 2, 3
# How far to look for others like it.
REACH = 16, 8

# More of one kind, such as the logs of a wall, say nothing about a single one.
MOST_ALIKE = 8
MOST_LIKE_ITSELF = 16  # of the kind that the person selected
MOST_KINDS = 6
MOST_WORK = 8
MOST_HOMES = 3


class Standing(Struct, frozen=True):
    """A place with a block, and who put it there. The log says nothing about blocks that people place."""

    place: Place
    turtle: int | None = None
    job: int | None = None
    """None also if somebody had the turtle place it with a single command."""


class Kind(Struct, frozen=True):
    """A kind of block close to the place that also stands farther away."""

    name: str
    count: int
    """How many there are within reach."""
    standing: list[Standing]
    """Where, or nothing if they are too many."""


class Work(Struct):
    """What one job placed and dug close to the place, or all the jobs of one goal."""

    goal: Goal | None
    jobs: list[int]
    """The last one first, or none for commands that somebody sent one by one."""
    turtles: list[int]
    last: float
    placed: int = 0
    dug: int = 0


class Ahead(Struct, frozen=True):
    """Work on the page's map whose bounds hold the place."""

    name: str
    arguments: dict[str, object]
    turtle: int | None
    stage: str
    block: Block | None
    """What it is going to place there."""


class Home(Struct, frozen=True):
    place: Place
    turtle: int | None


class Mine(Struct, frozen=True):
    name: str
    top: int


class Look(Struct, frozen=True):
    """How old the map is around the place, and how a turtle looks there again."""

    last: float | None
    """When turtles last looked at all of what `scan_around` shows, or None if they never have."""
    scan_around: Place
    turtle: int | None
    """The one with a Geo Scanner that can do it first."""


class Surroundings(Struct, frozen=True):
    reach: Box
    block: Block | None
    seen: float | None
    look: Look
    placed_by: Standing
    alike: list[Kind]
    """The kinds nearest to the place come first."""
    work: list[Work]
    """The last comes first."""
    more_work: int
    """How many are left out before those."""
    jobs: list[Job]
    """Every job that is named here."""
    ahead: list[Ahead]
    homes: list[Home]
    """The nearest few within reach."""
    mines: list[Mine]
    """Those whose corners are around the place, at any height."""
    base_problem: str | None
    """Why nothing is known about homes and mines, if the file is wrong."""


class _Deed(Struct, frozen=True):
    place: Place
    is_dug: bool
    turtle: int
    at: float


async def surroundings_of(place: Place, fleet: Fleet, jobs: Jobs, store: Store, previews: Previews) -> Surroundings:
    reach, close = box_around(place, *REACH), box_around(place, *CLOSE)
    # A turtle beside the border reaches over it.
    low, high = box_around(place, *(far + 1 for far in REACH))
    commands = await asyncio.to_thread(store.commands_within, low, high, [*DIGS, *PLACINGS])
    blocks = await asyncio.to_thread(fleet.map.between, *reach)
    deeds = list(_deeds(commands))
    last = {deed.place: deed for deed in deeds}
    named: dict[int, Job] = {}

    def job_of(deed: _Deed) -> Job | None:
        job = store.job_at(deed.turtle, deed.at)
        if job is not None:
            named[job.id] = job
        return job

    def standing(at: Place) -> Standing:
        deed = last.get(at)
        if deed is None or deed.is_dug:
            return Standing(at)
        job = job_of(deed)
        return Standing(at, deed.turtle, job.id if job else None)

    alike = [
        Kind(name, len(places), [standing(at) for at in places] if len(places) <= MOST_LIKE_ITSELF else [])
        for name, places in _alike(place, blocks, close)
    ]
    work = _work([(deed, job_of(deed)) for deed in deeds if is_in(deed.place, close)], store)
    known, base_problem = _base()
    sight = fleet.map.sight(place)
    lives_at = {turtle.state.home.place: turtle.state.id for turtle in fleet if turtle.state.home is not None}
    homes = sorted((home for home in {*known.homes, *lives_at} if is_in(home, reach)), key=_distance_from(place))
    return Surroundings(
        reach=reach,
        block=sight and sight[0],
        seen=sight and sight[1],
        look=_look(place, fleet, jobs),
        placed_by=standing(place),
        alike=alike,
        work=work[:MOST_WORK],
        more_work=len(work[MOST_WORK:]),
        jobs=list(named.values()),
        ahead=[
            Ahead(shown.name, without_lists(shown.arguments), shown.turtle, shown.stage, shown.plan.get(place))
            for shown in previews.all()
            if shown.bounds is not None and is_in(place, shown.bounds)
        ],
        homes=[Home(home, lives_at.get(home)) for home in homes[:MOST_HOMES]],
        mines=[
            Mine(name, mine.top) for name, mine in known.mines.items() if mine.covers((place[0], mine.top, place[2]))
        ],
        base_problem=base_problem,
    )


def _look(place: Place, fleet: Fleet, jobs: Jobs) -> Look:
    x, y, z = place
    top = fleet.map.highest_block((x, z), (x, z))
    middle = place
    if top is not None and y <= top < y + SURE_REACH:
        middle = x, top + 1, z  # a turtle gets there even if the place is in a closed room
    able = [
        (jobs.current(turtle) is not None, distance(turtle.state.position.place, place), turtle.state.id)
        for turtle in fleet
        if turtle.online and turtle.carries("scanner") and not turtle.state.stopped and not turtle.state.parked
        if turtle.state.position is not None
    ]
    return Look(fleet.map.last_look_around(middle, SURE_REACH), middle, min(able)[2] if able else None)


def _deeds(commands: Iterable[tuple[int, str, float, Position]]) -> Iterator[_Deed]:
    """Each block that a turtle placed or dug, in the order that it did."""
    standing: set[Place] = set()
    for turtle, action, at, position in commands:
        is_dug = action in DIGS
        place = position.beside(DIGS[action] if is_dug else PLACINGS[action])
        if is_dug:
            standing.discard(place)
        elif place in standing:
            continue  # the turtle used an item on the block there, such as a bucket on a tank
        else:
            standing.add(place)
        yield _Deed(place, is_dug, turtle, at)


def _alike(place: Place, blocks: Mapping[Place, Block], close: Box) -> list[tuple[str, list[Place]]]:
    """The kinds of blocks close to a place that say most about others like it, with where they are.

    The kind of the place itself is among them unless it is the only one. Another is if it is rare, and also stands
    farther away.
    """
    places: defaultdict[str, list[Place]] = defaultdict(list)
    for at in sorted(blocks, key=_distance_from(place)):
        if blocks[at].name not in NOTHING and not blocks[at].is_turtle:
            places[blocks[at].name].append(at)
    itself = blocks[place].name if place in blocks else None

    def tells_something(name: str) -> bool:
        nearest, farthest = places[name][0], places[name][-1]
        is_rare_and_elsewhere = len(places[name]) <= MOST_ALIKE and not is_in(farthest, close)
        if name == itself:
            return len(places[name]) > 1
        return is_in(nearest, close) and is_rare_and_elsewhere

    return [(name, places[name]) for name in places if tells_something(name)][:MOST_KINDS]


def _work(deeds: Iterable[tuple[_Deed, Job | None]], store: Store) -> list[Work]:
    done: dict[object, Work] = {}
    for deed, job in deeds:
        goal = job.goal if job else None
        whose = ("goal", goal) if goal else ("job", job.id) if job else ("turtle", deed.turtle)
        work = done.setdefault(whose, Work(store.goal(goal) if goal else None, [], [], deed.at))
        if job and job.id not in work.jobs:
            work.jobs.insert(0, job.id)
        if deed.turtle not in work.turtles:
            work.turtles.append(deed.turtle)
        work.last = deed.at
        work.placed += not deed.is_dug
        work.dug += deed.is_dug
    return sorted(done.values(), key=lambda work: -work.last)


def _base() -> tuple[base.Base, str | None]:
    try:
        return base.load(), None
    except ScriptFailed as problem:
        return base.Base(), str(problem)


def box_around(place: Place, sideways: int, up: int) -> Box:
    x, y, z = place
    return (x - sideways, y - up, z - sideways), (x + sideways, y + up, z + sideways)


def _distance_from(place: Place) -> Callable[[Place], int]:
    def squared(other: Place) -> int:
        return sum((a - b) ** 2 for a, b in zip(place, other, strict=True))

    return squared
