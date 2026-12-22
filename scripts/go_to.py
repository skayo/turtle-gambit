import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext, suppress
from functools import cache, partial

from scripts.dig_step import INSPECT, Digs, dig_step
from server import base
from server.base import Stop
from server.fleet import CannotDig, LeftAlone, TooLittleFuel, why_left_alone
from server.messages import Chunk, Place, Position, chunk_of, written
from server.script import Blocked, NoWay, PlaceTaken, Turtle, carries_on
from server.way import Goal, IsOpen, Step, distance, find_way, find_way_on_least_fuel


@carries_on
def go_to(
    turtle: Turtle, x: int, y: int | None, z: int, look: bool = True, dig: bool = False, digs: Digs | None = None
) -> None:
    """Goes to a place around whatever is in the way. With None for y, any height there will do.

    Without looking it is faster, and it learns of a block only by bumping into it.
    With `dig`, it goes straight through the blocks it may dig, unless an open way is at most twice as long. Into a mine
    that `base.toml` names and out of it, it takes the shaft nearest to its home, and digs nowhere else on the way.
    With `digs`, a script picks the blocks to go through, such as leaves.
    """
    with nullcontext() if look else turtle.not_looking():
        if not dig or digs is not None or y is None:
            return _travel(turtle, (x, y, z), digs)
        *stops, last = _stops_on_the_way(turtle, (x, y, z))
        for stop in stops:
            # Another turtle can be right there, and then this one goes on from where it got.
            with suppress(PlaceTaken):
                _travel(turtle, stop.goal, turtle.may_dig if stop.digs else None)
        _travel(turtle, last.goal, turtle.may_dig if last.digs else None)


def _stops_on_the_way(turtle: Turtle, goal: Place) -> list[Stop]:
    """Refuses a trip through a shaft that takes too much fuel before the turtle goes down there for nothing."""
    here, home = turtle.position.place, turtle.home.place
    known = base.load()
    stops = known.stops(here, goal, home)
    if len(stops) > 1 and goal != home:
        needed = _least_moves(here, stops) + _least_moves(goal, known.stops(goal, home, home))
        if needed > turtle.fuel:
            raise TooLittleFuel(_too_far(turtle, goal, needed))
    return stops


def _least_moves(here: Place, stops: list[Stop]) -> int:
    moves = 0
    for (x, y, z), _ in stops:
        there = x, here[1] if y is None else y, z
        moves += distance(here, there)
        here = there
    return moves


def _travel(turtle: Turtle, goal: Goal, digs: Digs | None) -> None:
    if _is_at(turtle.position.place, goal):
        return
    x, y, z = goal
    started = time.time()
    obstructed: set[Place] = set()

    def is_open(place: Place, blocks_since: float = 0) -> bool | None:
        if place in obstructed or not turtle.may_enter(place):
            return False
        seen_open = turtle.map.is_open(place, blocks_since)
        if seen_open is False and digs is not None:
            block = turtle.map.at(place)
            # A block that can be dug is no more in the way than a place no turtle has looked at.
            return None if block is not None and digs(block) else False
        return seen_open

    def may_be_open(place: Place) -> bool | None:
        seen_open = is_open(place, blocks_since=started)
        return seen_open if turtle.is_in_reach(place) else False

    def find() -> list[Step] | None:
        if y is None:
            # Any height would do, so a search would go through all the open space in reach before it gives up.
            turtle.wait_to_reach((x, turtle.position.y, z))
        # With no other way left, the turtle goes to see whether the blocks on the map are still there.
        return _find_in_reach(turtle, goal, is_open) or find_way(turtle.position, goal, may_be_open)

    take = Turtle.move if digs is None else partial(dig_step, digs=digs)
    first_way = find() or []
    _refuse_if_too_far(turtle, goal, first_way, is_open)
    # Without a limit, a place that no way leads to would keep the turtle searching until its fuel ran low.
    steps_left = 4 * len(first_way) + 100

    too_little_fuel: TooLittleFuel | None = None
    while not _is_at(turtle.position.place, goal):
        if steps_left > 0 and too_little_fuel is None:
            way = find()
            if way is None:
                is_taken = y is not None and is_open((x, y, z)) is False
                raise (PlaceTaken if is_taken else NoWay)(_why_there_is_no_way(turtle, goal, digs))
        else:
            # Only a way that the map knows will do now. The fuel rule always lets a turtle go home on the one that takes
            # the least fuel, since that is the way the rule counts.
            way = _find_in_reach(turtle, goal, is_open, find_way_on_least_fuel)
            if way is None:
                raise too_little_fuel or NoWay(f"gave up on finding a way to {_named(goal)}")
        try:
            steps_left -= _follow(turtle, way, take, may_be_open, obstructed)
        except TooLittleFuel as refusal:
            if too_little_fuel is not None:
                raise
            too_little_fuel = refusal


def _find_in_reach(
    turtle: Turtle,
    goal: Goal,
    is_open: IsOpen,
    find: Callable[[Position, Goal, IsOpen], list[Step] | None] = find_way,
) -> list[Step] | None:
    """Finds a way that stays close enough to the player. If the map knows only one that doesn't, it waits until it does.

    With no way at all, it returns None at once.
    """
    x, _, z = goal
    while True:
        way = find(turtle.position, goal, is_open)
        beyond = [place for place in _places_on(turtle.position, way or []) if not turtle.is_in_reach(place)]
        if not beyond:
            return way
        # A search within reach for a goal that isn't would go through all the open space there before it gives up.
        if turtle.is_in_reach((x, turtle.position.y, z)):
            way = find(turtle.position, goal, _in_reach(turtle, is_open))
            if way is not None:
                return way
        turtle.wait_to_reach(beyond[0])


def _in_reach(turtle: Turtle, is_open: IsOpen) -> IsOpen:
    """The same for one search, but closed wherever the turtle may not go now."""

    @cache
    def is_near(chunk: Chunk) -> bool:
        # What holds for one place holds for its whole chunk, and a search asks about thousands in each.
        x, z = chunk
        return turtle.is_in_reach((16 * x, 0, 16 * z))

    return lambda place: is_open(place) if is_near(chunk_of(place)) else False


def _places_on(start: Position, way: list[Step]) -> Iterator[Place]:
    for step in way:
        start = start.after(step)
        yield start.place


def _follow(
    turtle: Turtle,
    way: list[Step],
    take: Callable[[Turtle, Step], None],
    may_be_open: IsOpen,
    obstructed: set[Place],
) -> int:
    """Takes the steps until one turns out to be blocked, and returns how many it tried."""
    for tried, step in enumerate(way):
        place = turtle.position.after(step).place
        if step in INSPECT and may_be_open(place) is False:
            return tried
        try:
            take(turtle, step)
        except CannotDig, LeftAlone:
            obstructed.add(place)
            return tried + 1
        except Blocked:
            # What is in the way can be something other than a block, and that does not belong on the map.
            if INSPECT[step](turtle).is_open:
                obstructed.add(place)
            return tried + 1
    return len(way)


def _refuse_if_too_far(turtle: Turtle, goal: Goal, way: list[Step], is_open: IsOpen) -> None:
    home = turtle.home.place
    # The fuel rule checks each step by itself, and a script that digs takes thousands of single ones.
    if goal == home or _moves(way) <= 1:
        return
    there = turtle.position
    for step in way:
        there = there.after(step)
    way_home = find_way(there, home, is_open)
    needed = _moves(way) + (distance(there.place, home) if way_home is None else _moves(way_home))
    if needed > turtle.fuel:
        raise TooLittleFuel(_too_far(turtle, goal, needed))


def _too_far(turtle: Turtle, goal: Goal, needed: int) -> str:
    return f"going to {_named(goal)} and then home takes {needed} fuel, and the turtle has {turtle.fuel}"


def _moves(way: list[Step]) -> int:
    return sum(step in ("forward", "up", "down") for step in way)


def _why_there_is_no_way(turtle: Turtle, goal: Goal, digs: Digs | None) -> str:
    x, y, z = goal
    if y is not None and not turtle.may_enter((x, y, z)):
        return why_left_alone((x, y, z))
    block = None if y is None else turtle.map.at((x, y, z))
    if block is not None and not block.is_open:
        return f"the turtle cannot go to {_named(goal)}, where there is {block.name}"
    return f"no way leads to {_named(goal)}" + (" without digging" if digs is None else "")


def _is_at(place: Place, goal: Goal) -> bool:
    x, y, z = goal
    return place == (x, place[1] if y is None else y, z)


def _named(goal: Goal) -> str:
    x, y, z = goal
    return f"{x} {z} at any height" if y is None else written((x, y, z))
