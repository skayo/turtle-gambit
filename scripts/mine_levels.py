from contextlib import suppress

from scripts.dig_strip import Area, dig_strip
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.put_away import burn_coal, put_away
from scripts.strip_mine import preview as preview_of_level
from server.connection import CommandFailed
from server.fleet import InventoryFull, TooLittleFuel
from server.messages import Place
from server.script import Preview, ScriptFailed, Turtle

# With less than this, another trip down the mine is not worth it.
LEAST_FUEL = 1000

# `refuel_with_lava` needs it.
KEPT = ("minecraft:bucket",)


def mine_levels(
    turtle: Turtle, x1: int, z1: int, x2: int, z2: int, heights: list[int], shaft_x: int, shaft_z: int
) -> None:
    """Strip mines an area at one height after another, down a single shaft, and puts what it finds away at home.

    It lives on the coal that it digs and on what the storage has. Started again, it carries on where it stopped.
    """
    # Above this it digs nothing, since it would cut through what is built around its home.
    top = shaft_x, turtle.home.y - 1, shaft_z
    try:
        if not _is_underground(turtle):
            put_away(turtle, KEPT)
        for y in heights:
            area = Area.between(x1, z1, x2, z2, y)
            for strip in area.strips_left(turtle.map):
                while not _dig_until_full(turtle, area, strip, top):
                    left_off = turtle.position.place
                    _bring_home(turtle, top)
                    if turtle.fuel < LEAST_FUEL:
                        raise ScriptFailed(f"the storage has no coal left, and the turtle has {turtle.fuel} fuel")
                    _go_down(turtle, top)
                    go_to(turtle, *left_off, look=False, dig=True)
        _bring_home(turtle, top)
    except ScriptFailed, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            _come_home(turtle, top)
        raise


def preview(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, heights: list[int], **_: object) -> Preview:
    return Preview(digs=[box for y in heights for box in preview_of_level(turtle, x1, z1, x2, z2, y).digs])


def _dig_until_full(turtle: Turtle, area: Area, strip: int, top: Place) -> bool:
    """Returns whether the strip is done. If not, the turtle has to go home to empty itself, or for fuel."""
    while True:
        try:
            with turtle.keeping_a_way_out():
                _enter(turtle, area, top)
                dig_strip(turtle, *area, strip)
        except InventoryFull:
            return False
        except TooLittleFuel:
            if not burn_coal(turtle):
                return False
        else:
            return True


def _enter(turtle: Turtle, area: Area, top: Place) -> None:
    """Brings the turtle down the shaft, and digs from there to the corner of the area where `dig_strip` starts.

    As long as that corner is closed, `dig_strip` would go home and dig a shaft of its own above it.
    """
    x, _, z = top
    if not (_is_underground(turtle) and area.holds(turtle.position.place)):
        _go_down(turtle, top)
        go_to(turtle, x, area.y, z, dig=True)
    if not turtle.map.is_open(area.shaft):
        go_to(turtle, *area.shaft, dig=True)


def _go_down(turtle: Turtle, top: Place) -> None:
    """Goes to the top of the shaft, from above or from anywhere in the mine."""
    x, _, z = top
    if not _is_underground(turtle):
        go_to(turtle, x, None, z)
    go_to(turtle, *top, look=False, dig=True)


def _is_underground(turtle: Turtle) -> bool:
    return turtle.position.y < turtle.home.y


def _bring_home(turtle: Turtle, top: Place) -> None:
    _come_home(turtle, top)
    put_away(turtle, KEPT)


def _come_home(turtle: Turtle, top: Place) -> None:
    if _is_underground(turtle):
        # Gravel can have fallen into the mine behind the turtle. With too little fuel for a detour, or no slot left for
        # what it would dig, it goes home the way it came.
        with suppress(TooLittleFuel, InventoryFull):
            go_to(turtle, *top, look=False, dig=True)
    go_home(turtle, look=False)
