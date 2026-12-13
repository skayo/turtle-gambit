from contextlib import suppress

from scripts.dig_strip import Area, dig_strip
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.unload import burn_coal, is_set_up, unload
from server.connection import CommandFailed
from server.fleet import InventoryFull, TooLittleFuel
from server.messages import Place
from server.script import ScriptFailed, Turtle


def mine_levels(
    turtle: Turtle,
    x1: int,
    z1: int,
    x2: int,
    z2: int,
    heights: list[int],
    shaft_x: int,
    depot_y: int,
    shaft_z: int,
) -> None:
    """Strip mines an area at one height after another, and stores what it finds at the depot, beside the only shaft.

    It lives on the coal that it digs. Started again, it carries on where it stopped.
    """
    depot = shaft_x, depot_y, shaft_z
    try:
        if not is_set_up(turtle, shaft_x + 1, depot_y, shaft_z):
            _go_to_depot(turtle, depot)
            _store(turtle, depot)
        for y in heights:
            area = Area.between(x1, z1, x2, z2, y)
            for strip in area.strips_left(turtle.map):
                while not _dig_until_full(turtle, area, strip, depot):
                    left_off = turtle.position.place
                    _store(turtle, depot)
                    go_to(turtle, *left_off, look=False, dig=True)
        _store(turtle, depot)
    except ScriptFailed, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            _come_home(turtle, depot)
        raise
    _come_home(turtle, depot)


def _dig_until_full(turtle: Turtle, area: Area, strip: int, depot: Place) -> bool:
    """Returns whether the strip is done."""
    while True:
        try:
            with turtle.keeping_a_way_out():
                _enter(turtle, area, depot)
                dig_strip(turtle, *area, strip)
        except InventoryFull:
            return False
        except TooLittleFuel:
            if not burn_coal(turtle):
                raise
        else:
            return True


def _enter(turtle: Turtle, area: Area, depot: Place) -> None:
    """Brings the turtle down the shaft, and digs from there to the corner of the area where `dig_strip` starts.

    As long as that corner is closed, `dig_strip` would go home and dig a shaft of its own above it.
    """
    x, _, z = depot
    if not (_is_underground(turtle) and area.holds(turtle.position.place)):
        _go_to_depot(turtle, depot)
        go_to(turtle, x, area.y, z, dig=True)
    if not turtle.map.is_open(area.shaft):
        go_to(turtle, *area.shaft, dig=True)


def _go_to_depot(turtle: Turtle, depot: Place) -> None:
    x, _, z = depot
    if not _is_underground(turtle):
        go_to(turtle, x, None, z)
    go_to(turtle, *depot, look=False, dig=True)


def _is_underground(turtle: Turtle) -> bool:
    return turtle.position.y < turtle.home.y


def _store(turtle: Turtle, depot: Place) -> None:
    x, y, z = depot
    unload(turtle, x + 1, y, z)


def _come_home(turtle: Turtle, depot: Place) -> None:
    # Gravel can have fallen into the mine behind the turtle. With too little fuel for a detour, it goes straight home.
    with suppress(TooLittleFuel):
        go_to(turtle, *depot, look=False, dig=True)
    go_home(turtle)
