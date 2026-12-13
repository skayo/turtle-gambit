import time
from collections.abc import Callable
from contextlib import nullcontext

from scripts.dig_step import INSPECT, dig_step
from server.fleet import CannotDig, TooLittleFuel
from server.messages import Place, Position, written
from server.script import Blocked, ScriptFailed, Turtle
from server.way import IsOpen, Step, distance, find_way, find_way_on_least_fuel


def go_to(turtle: Turtle, x: int, y: int, z: int, look: bool = True, dig: bool = False) -> None:
    """Goes to a place around whatever is in the way.

    Without looking it is faster, and it learns of a block only by bumping into it.
    With digging, it goes straight through the blocks it may dig, unless an open way is at most twice as long.
    """
    with nullcontext() if look else turtle.not_looking():
        _travel(turtle, (x, y, z), dig)


def _travel(turtle: Turtle, goal: Place, dig: bool) -> None:
    started = time.time()
    obstructed: set[Place] = set()

    def is_open(place: Place, blocks_since: float = 0) -> bool | None:
        if place in obstructed:
            return False
        seen_open = turtle.map.is_open(place, blocks_since)
        # A block that can be dug is no more in the way than a place no turtle has looked at.
        return None if dig and seen_open is False else seen_open

    def may_be_open(place: Place) -> bool | None:
        return is_open(place, blocks_since=started)

    def find() -> list[Step] | None:
        # With no other way left, the turtle goes to see whether the blocks on the map are still there.
        return find_way(turtle.position, goal, is_open) or find_way(turtle.position, goal, may_be_open)

    first_way = find() or []
    _refuse_if_too_far(turtle, goal, first_way, is_open)
    # Without a limit, a place that no way leads to would keep the turtle searching until its fuel ran low.
    steps_left = 4 * len(first_way) + 100

    too_little_fuel: TooLittleFuel | None = None
    while turtle.position.place != goal:
        # The fuel rule always lets a turtle go home on the least fuel, since that is the way the rule counts.
        way = find() if too_little_fuel is None else find_way_on_least_fuel(turtle.position, goal, is_open)
        if way is None:
            raise too_little_fuel or ScriptFailed(_why_there_is_no_way(turtle, goal, dig))
        if steps_left <= 0:
            raise ScriptFailed(f"gave up on finding a way to {written(goal)}")
        try:
            steps_left -= _follow(turtle, way, dig_step if dig else Turtle.move, may_be_open, obstructed)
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
        if may_be_open(place) is False:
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


def _refuse_if_too_far(turtle: Turtle, goal: Place, way: list[Step], is_open: IsOpen) -> None:
    home = turtle.home.place
    if goal == home:
        return
    way_home = find_way(Position(*goal, turtle.position.facing), home, is_open)
    needed = _moves(way) + (distance(goal, home) if way_home is None else _moves(way_home))
    if needed > turtle.fuel:
        raise ScriptFailed(
            f"going to {written(goal)} and then home takes {needed} fuel, and the turtle has {turtle.fuel}"
        )


def _moves(way: list[Step]) -> int:
    return sum(step in ("forward", "up", "down") for step in way)


def _why_there_is_no_way(turtle: Turtle, goal: Place, dig: bool) -> str:
    block = turtle.map.at(goal)
    if block is not None and not block.is_open:
        return f"the turtle cannot go to {written(goal)}, where there is {block.name}"
    return f"no way leads to {written(goal)}" + ("" if dig else " without digging")
