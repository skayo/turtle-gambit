import time
from collections.abc import Callable
from contextlib import nullcontext
from functools import partial

from scripts.dig_step import INSPECT, Digs, dig_step
from server.fleet import CannotDig, TooLittleFuel
from server.messages import Block, Place, written
from server.script import Blocked, NoWay, Turtle
from server.way import Goal, IsOpen, Step, distance, find_way, find_way_on_least_fuel


def go_to(
    turtle: Turtle, x: int, y: int | None, z: int, look: bool = True, dig: bool = False, digs: Digs | None = None
) -> None:
    """Goes to a place around whatever is in the way. With None for y, any height there will do.

    Without looking it is faster, and it learns of a block only by bumping into it.
    With digging, it goes straight through the blocks it may dig, unless an open way is at most twice as long. With
    `digs`, a script picks those blocks, such as leaves.
    """
    if dig and digs is None:
        digs = _any_block
    with nullcontext() if look else turtle.not_looking():
        _travel(turtle, (x, y, z), digs)


def _any_block(block: Block) -> bool:
    return True


def _travel(turtle: Turtle, goal: Goal, digs: Digs | None) -> None:
    if _is_at(turtle.position.place, goal):
        return
    started = time.time()
    obstructed: set[Place] = set()

    def is_open(place: Place, blocks_since: float = 0) -> bool | None:
        if place in obstructed:
            return False
        seen_open = turtle.map.is_open(place, blocks_since)
        if seen_open is False and digs is not None:
            block = turtle.map.at(place)
            # A block that can be dug is no more in the way than a place no turtle has looked at.
            return None if block is not None and digs(block) else False
        return seen_open

    def may_be_open(place: Place) -> bool | None:
        return is_open(place, blocks_since=started)

    def find() -> list[Step] | None:
        # With no other way left, the turtle goes to see whether the blocks on the map are still there.
        return find_way(turtle.position, goal, is_open) or find_way(turtle.position, goal, may_be_open)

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
                raise NoWay(_why_there_is_no_way(turtle, goal, digs))
        else:
            # Only a way that the map knows will do now. The fuel rule always lets a turtle go home on the one that takes
            # the least fuel, since that is the way the rule counts.
            way = find_way_on_least_fuel(turtle.position, goal, is_open)
            if way is None:
                raise too_little_fuel or NoWay(f"gave up on finding a way to {_named(goal)}")
        try:
            steps_left -= _follow(turtle, way, take, may_be_open, obstructed)
        except TooLittleFuel as refusal:
            if too_little_fuel is not None:
                raise
            too_little_fuel = refusal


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
        except CannotDig:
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
    if goal == home:
        return
    there = turtle.position
    for step in way:
        there = there.after(step)
    way_home = find_way(there, home, is_open)
    needed = _moves(way) + (distance(there.place, home) if way_home is None else _moves(way_home))
    if needed > turtle.fuel:
        raise TooLittleFuel(
            f"going to {_named(goal)} and then home takes {needed} fuel, and the turtle has {turtle.fuel}"
        )


def _moves(way: list[Step]) -> int:
    return sum(step in ("forward", "up", "down") for step in way)


def _why_there_is_no_way(turtle: Turtle, goal: Goal, digs: Digs | None) -> str:
    x, y, z = goal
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
