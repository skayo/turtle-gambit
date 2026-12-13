from contextlib import suppress

from scripts.dig_strip import Area, dig_strip
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.unload import burn_coal, unload
from server.connection import CommandFailed
from server.fleet import InventoryFull, TooLittleFuel
from server.messages import Place
from server.script import ScriptFailed, Turtle


def mine_levels(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, top: int, bottom: int, apart: int = 6) -> None:
    """Strip mines an area at one height after another, from the top down, and stores what it finds by the shaft.

    It lives on the coal that it digs. Started again, it carries on where it stopped.
    """
    shaft = Area.between(x1, z1, x2, z2, top).shaft
    try:
        for y in range(top, bottom - 1, -apart):
            area = Area.between(x1, z1, x2, z2, y)
            for strip in area.strips_left(turtle.map):
                while not _dig_until_full(turtle, area, strip):
                    left_off = turtle.position.place
                    _store(turtle, shaft)
                    go_to(turtle, *left_off, look=False, dig=True)
        _store(turtle, shaft)
    except ScriptFailed, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            _come_home(turtle, shaft)
        raise
    _come_home(turtle, shaft)


def _dig_until_full(turtle: Turtle, area: Area, strip: int) -> bool:
    """Returns whether the strip is done."""
    while True:
        try:
            with turtle.keeping_a_way_out():
                dig_strip(turtle, *area, strip)
        except InventoryFull:
            return False
        except TooLittleFuel:
            if not burn_coal(turtle):
                raise
        else:
            return True


def _store(turtle: Turtle, shaft: Place) -> None:
    x, y, z = shaft
    unload(turtle, x + 1, y, z)


def _come_home(turtle: Turtle, shaft: Place) -> None:
    # Gravel can have fallen into the mine behind the turtle. With too little fuel for a detour, it goes straight home.
    with suppress(TooLittleFuel):
        go_to(turtle, *shaft, look=False, dig=True)
    go_home(turtle)
