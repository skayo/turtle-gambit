from collections.abc import Iterator
from contextlib import suppress
from itertools import islice, product

from scripts.go_home import go_home
from scripts.go_to import go_to
from server.connection import CommandFailed
from server.messages import Place
from server.script import SCAN_REACH, SURE_REACH, PlaceTaken, ScriptFailed, Turtle, carries_on
from server.way import distance

ASIDE = SCAN_REACH - SURE_REACH
MOST_TRIES = 3


@carries_on
def scan_around(turtle: Turtle, x: int, y: int, z: int) -> None:
    """Scans from a place with a Geo Scanner, or from a free one at most 2 blocks beside it, and comes home.

    The map then shows everything up to 6 blocks around the place as it is now. It digs nothing.
    """
    try:
        _go_close_to(turtle, (x, y, z))
        turtle.scan()
    except CommandFailed, ScriptFailed:
        with suppress(CommandFailed, ScriptFailed):
            go_home(turtle, look=False)
        raise
    go_home(turtle, look=False)


def _go_close_to(turtle: Turtle, middle: Place) -> None:
    *others, last = [*islice(_free_places(turtle, middle), MOST_TRIES)] or [middle]
    for place in others:
        # Another turtle or a player can be right there, which the map does not say.
        with suppress(PlaceTaken):
            return go_to(turtle, *place, look=False)
    go_to(turtle, *last, look=False)


def _free_places(turtle: Turtle, middle: Place) -> Iterator[Place]:
    """The nearest first, and of those the highest, since a way from above leads around most things."""
    x, y, z = middle
    xs, ys, zs = (range(at - ASIDE, at + ASIDE + 1) for at in (x, y, z))
    for place in sorted(product(xs, ys, zs), key=lambda place: (distance(place, middle), -place[1])):
        if turtle.map.is_open(place) is not False and turtle.may_enter(place):
            yield place
