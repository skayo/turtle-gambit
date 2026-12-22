from collections.abc import Callable, Iterable
from contextlib import suppress

from scripts.dig_step import DIG, INSPECT, dig_step
from scripts.reports import what_stays
from server.fleet import CannotDig, NothingToDig
from server.messages import Place, Position, Side
from server.script import ScriptFailed, Turtle
from server.way import Step, around, find_nearest

# The sides a turtle sees and digs without turning, with the step toward each.
IN_REACH: dict[Side, Step] = {"front": "forward", "up": "up", "down": "down"}


def vein(turtle: Turtle) -> str | None:
    """Digs the ore that touches the turtle and all ore that touches that, then comes back to where it stands. It tells
    what stays.
    """
    dug, kept = dig_vein(turtle, around(turtle.position.place))
    left = what_stays(turtle, kept)
    if not dug:
        raise ScriptFailed(
            f"no turtle digs the ore that touches this one, {left}" if left else "no ore touches the turtle"
        )
    return left


def dig_vein(turtle: Turtle, places: Iterable[Place], top: int | None = None) -> tuple[set[Place], set[Place]]:
    """Digs the ore at these places beside the turtle and all ore that touches it, face to face, then comes back.

    It leaves what lies above `top`. Returns the places that it dug, and those of the ore that no turtle digs.
    """
    start = turtle.position
    dug: set[Place] = set()
    cannot_dig: set[Place] = set()
    # Every place beside the ore dug so far, since the vein can go on there.
    vein = set(places)

    def is_wanted(place: Place) -> bool:
        if place not in vein or place in cannot_dig or (top is not None and place[1] > top):
            return False
        block = turtle.map.at(place)
        return block is None or block.is_ore

    def wanted_side(position: Position) -> Side | None:
        return next((side for side in IN_REACH if is_wanted(position.beside(side))), None)

    def way_to(is_there: Callable[[Position], bool]) -> list[Step] | None:
        return find_nearest(turtle.position, is_there, lambda place: place in dug or place == start.place)

    while (way := way_to(lambda position: wanted_side(position) is not None)) is not None:
        for step in way:
            dig_step(turtle, step)
        side = wanted_side(turtle.position)
        if side is None:
            continue  # the last step showed that the vein does not go on there
        place = turtle.position.beside(side)
        if turtle.map.at(place) is None:
            INSPECT[IN_REACH[side]](turtle)
            continue
        try:
            # Someone else can have dug it since.
            with suppress(NothingToDig):
                DIG[IN_REACH[side]](turtle)
        except CannotDig:
            cannot_dig.add(place)
        else:
            dug.add(place)
            vein.update(around(place))

    for step in way_to(lambda position: position == start) or []:
        dig_step(turtle, step)
    return dug, cannot_dig
