from collections.abc import Iterator
from contextlib import suppress
from typing import Literal

from scripts.dig_step import DIG, dig_step
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.connection import CommandFailed
from server.fleet import CannotDig, InventoryFull, NothingToDig, TooLittleFuel
from server.map import Map
from server.messages import AHEAD, Facing, Place
from server.script import Blocked, ContainerFull, NoWay, ScriptFailed, Turtle
from server.way import distance

FUEL = {"minecraft:coal", "minecraft:charcoal", "minecraft:lava_bucket"}
CONTAINERS = {"#c:chests", "#c:barrels"}

# A turtle without an empty slot digs nothing, not even gravel that fell into its way home.
FEWEST_EMPTY_SLOTS = 2
FUEL_FOR_DETOURS = 20


def quarry(
    turtle: Turtle,
    x1: int,
    z1: int,
    x2: int,
    z2: int,
    heights: list[int],
    shaft_x: int,
    shaft_z: int,
    chests: list[Place],
) -> None:
    """Digs out an area at one height after another, three blocks high, and brings all of it to the chests.

    Its only shaft can be anywhere in the area. The turtle drops what it dug into the chests from above, the first one
    first, and burns the coal among it. Started again, it carries on where it stopped.
    """
    # Above this it digs nothing, since it would cut through what is built around its home.
    top = shaft_x, turtle.home.y - 1, shaft_z
    turtle.getFuelLimit()  # its answer tells what the turtle holds by now, such as coal that it was just given
    _burn_fuel(turtle)
    try:
        if not _is_underground(turtle):
            _unload(turtle, chests)
        for y in heights:
            left = [place for place in rows(x1, z1, x2, z2, y, shaft_x, shaft_z) if not is_dug_out(turtle.map, place)]
            if left:
                _go_down(turtle, top, y)
            for place in left:
                while not _dig_out(turtle, place, top, chests):
                    _come_up(turtle, top)
                    _unload(turtle, chests)
                    _go_down(turtle, top, y)
        _come_up(turtle, top)
        _unload(turtle, chests)
    except ScriptFailed, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            _come_up(turtle, top)
            go_home(turtle, look=False)
        raise
    go_home(turtle, look=False)


def rows(x1: int, z1: int, x2: int, z2: int, y: int, shaft_x: int, shaft_z: int) -> Iterator[Place]:
    """Every place of an area at one height, back and forth in rows, from the corner that is nearest to the shaft."""
    xs = sorted(range(min(x1, x2), max(x1, x2) + 1), reverse=abs(shaft_x - max(x1, x2)) < abs(shaft_x - min(x1, x2)))
    zs = sorted(range(min(z1, z2), max(z1, z2) + 1), reverse=abs(shaft_z - max(z1, z2)) < abs(shaft_z - min(z1, z2)))
    for number, z in enumerate(zs):
        for x in xs if number % 2 == 0 else reversed(xs):
            yield x, y, z


def is_dug_out(map: Map, place: Place) -> bool:
    """Whether a place, the one above, and the one below are open."""
    x, y, z = place
    return all(map.is_open((x, height, z)) for height in (y, y + 1, y - 1))


def _dig_out(turtle: Turtle, place: Place, top: Place, chests: list[Place]) -> bool:
    """Digs the block at a place, the one above, and the one below.

    Returns whether it is done with that place. If not, the turtle has to go to the chests first.
    """
    while True:
        try:
            if _has_to_go_up(turtle, top, chests) and not _burn_fuel(turtle):
                return False
            if _enter(turtle, place):
                _dig(turtle, "up")
                _dig(turtle, "down")
            return True
        except InventoryFull, TooLittleFuel:
            if not _burn_fuel(turtle):
                return False


def _has_to_go_up(turtle: Turtle, top: Place, chests: list[Place]) -> bool:
    """Whether the turtle is nearly full, or its fuel only just lasts for a visit to every chest."""
    way = [turtle.position.place, top, *chests, turtle.home.place]
    needed = sum(map(distance, way, way[1:])) + FUEL_FOR_DETOURS
    return turtle.slots.count(None) < FEWEST_EMPTY_SLOTS or turtle.fuel < needed


def _enter(turtle: Turtle, place: Place) -> bool:
    """Goes to a place through what it may dig, and returns whether it got there."""
    here = turtle.position.place
    step = place[0] - here[0], place[1] - here[1], place[2] - here[2]
    facing: Facing | None = next((facing for facing, ahead in AHEAD.items() if ahead == step), None)
    try:
        if facing is None:
            go_to(turtle, *place, look=False, dig=True)
        else:
            # For every single step, `go_to` would also search for the way home.
            turn_to(turtle, facing)
            dig_step(turtle)
    except CannotDig, Blocked, NoWay:
        if turtle.map.at(place) is None:
            raise
        return False
    return True


def _dig(turtle: Turtle, side: Literal["up", "down"]) -> None:
    """Digs the block above or below, if there is one that the turtle may dig."""
    if not turtle.map.is_open(turtle.position.beside(side)):
        with turtle.not_looking(), suppress(CannotDig, NothingToDig):
            DIG[side](turtle)


def _is_underground(turtle: Turtle) -> bool:
    return turtle.position.y < turtle.home.y


def _go_down(turtle: Turtle, top: Place, y: int) -> None:
    """Goes down the shaft to a height, from above or from another height."""
    x, _, z = top
    if turtle.position.y == y:
        return  # its last job was cut off here
    if _is_underground(turtle):
        go_to(turtle, x, turtle.position.y, z, look=False, dig=True)
    else:
        go_to(turtle, x, None, z, look=False)
    go_to(turtle, x, y, z, look=False, dig=True)


def _come_up(turtle: Turtle, top: Place) -> None:
    if not _is_underground(turtle):
        return
    x, _, z = top
    # Gravel can have fallen into the way. Without the fuel or the slots to dig through it, another way has to do.
    with suppress(TooLittleFuel, InventoryFull):
        go_to(turtle, x, turtle.position.y, z, look=False, dig=True)
        go_to(turtle, *top, look=False, dig=True)


def _unload(turtle: Turtle, chests: list[Place]) -> None:
    for x, y, z in chests:
        if not _slots_to_empty(turtle):
            return
        go_to(turtle, x, y + 1, z, look=False)
        if turtle.inspectDown().is_listed(CONTAINERS):
            for slot in _slots_to_empty(turtle):
                turtle.select(slot)
                with suppress(ContainerFull):
                    turtle.dropDown()
    if _slots_to_empty(turtle):
        raise ScriptFailed("the chests have no room left")


def _slots_to_empty(turtle: Turtle) -> list[int]:
    return [slot for slot, stack in enumerate(turtle.slots, 1) if stack]


def _burn_fuel(turtle: Turtle) -> bool:
    """Burns the fuel that the turtle holds, as far as its tank has room, and returns whether there was any."""
    fuel = turtle.fuel
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name in FUEL:
            turtle.select(slot)
            turtle.refuel()
    return turtle.fuel > fuel
