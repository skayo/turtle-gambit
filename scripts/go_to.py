import time
from contextlib import nullcontext

from server.fleet import TooLittleFuel
from server.messages import Place, Position
from server.script import Blocked, ScriptFailed, Turtle
from server.way import IsOpen, Step, distance, find_way, find_way_on_least_fuel


def go_to(turtle: Turtle, x: int, y: int, z: int, look: bool = True) -> None:
    """Goes to a place around whatever is in the way, without digging.

    Without looking it is faster, and it learns of a block only by bumping into it.
    """
    with nullcontext() if look else turtle.not_looking():
        _travel(turtle, (x, y, z))


def _travel(turtle: Turtle, goal: Place) -> None:
    started = time.time()
    obstructed: set[Place] = set()

    def is_open(place: Place) -> bool | None:
        return False if place in obstructed else turtle.map.is_open(place)

    def may_be_open(place: Place) -> bool | None:
        return False if place in obstructed else turtle.map.is_open(place, blocks_since=started)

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
            raise too_little_fuel or ScriptFailed(_why_there_is_no_way(turtle, goal))
        if steps_left <= 0:
            raise ScriptFailed(f"gave up on finding a way to {_written(goal)}")
        try:
            steps_left -= _follow(turtle, way, may_be_open, obstructed)
        except TooLittleFuel as refusal:
            if too_little_fuel is not None:
                raise
            too_little_fuel = refusal


def _follow(turtle: Turtle, way: list[Step], may_be_open: IsOpen, obstructed: set[Place]) -> int:
    """Takes the steps until one turns out to be blocked, and returns how many it tried."""
    for tried, step in enumerate(way):
        place = turtle.position.after(step).place
        if may_be_open(place) is False:
            return tried
        try:
            turtle.move(step)
        except Blocked:
            inspect = {"forward": turtle.inspect, "up": turtle.inspectUp, "down": turtle.inspectDown}[step]
            # What is in the way can be something other than a block, and that does not belong on the map.
            if inspect().is_open:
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
            f"going to {_written(goal)} and then home takes {needed} fuel, and the turtle has {turtle.fuel}"
        )


def _moves(way: list[Step]) -> int:
    return sum(step in ("forward", "up", "down") for step in way)


def _why_there_is_no_way(turtle: Turtle, goal: Place) -> str:
    block = turtle.map.at(goal)
    if block is not None and not block.is_open:
        return f"the turtle cannot go to {_written(goal)}, where there is {block.name}"
    return f"no way leads to {_written(goal)} without digging"


def _written(place: Place) -> str:
    return " ".join(map(str, place))
