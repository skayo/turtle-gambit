from collections.abc import Iterator
from contextlib import suppress

from scripts.dig_step import DIG
from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.reports import what_stays
from server import base
from server.base import Column
from server.fleet import CannotDig, NothingToDig
from server.messages import Place
from server.script import PlaceTaken, Preview, Turtle
from server.way import distance


@in_trips
def quarry(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> str | None:
    """Digs out an area of a mine, three blocks high around a height, and brings everything home. It tells what stays."""
    shaft = base.mine_around((x1, y + 1, z1), (x2, y + 1, z2)).shaft_of(turtle.home.place)
    left: list[Place] = []
    # Gravel falls in behind the turtle, so it goes around again until that changes nothing.
    while (now := [place for place in rows(x1, z1, x2, z2, y, shaft) if _is_left(turtle, place)]) != left:
        left = now
        for place in left:
            # Whatever no turtle digs stays, and so does the block above it and the one below.
            with suppress(PlaceTaken):
                go_to(turtle, *place, look=distance(place, turtle.position.place) == 1, dig=True)
                _dig_above_and_below(turtle)
    return what_stays(turtle, [(x, y + up, z) for x, _, z in rows(x1, z1, x2, z2, y, shaft) for up in (-1, 0, 1)])


def preview(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> Preview:
    return Preview(digs=[((x1, y - 1, z1), (x2, y + 1, z2))])


def is_dug_out(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> bool:
    """Whether nothing is left there for this turtle to dig."""
    return not any(_is_left(turtle, place) for place in rows(x1, z1, x2, z2, y, (x1, z1)))


def rows(x1: int, z1: int, x2: int, z2: int, y: int, shaft: Column) -> Iterator[Place]:
    """Every place of an area at one height, back and forth in rows, from the corner that is nearest to the shaft."""
    x, z = shaft
    xs = sorted(range(min(x1, x2), max(x1, x2) + 1), reverse=abs(x - max(x1, x2)) < abs(x - min(x1, x2)))
    zs = sorted(range(min(z1, z2), max(z1, z2) + 1), reverse=abs(z - max(z1, z2)) < abs(z - min(z1, z2)))
    for number, row in enumerate(zs):
        for column in xs if number % 2 == 0 else reversed(xs):
            yield column, y, row


def _is_left(turtle: Turtle, place: Place) -> bool:
    x, y, z = place
    if turtle.map.is_open(place):
        return turtle.has_to_dig((x, y + 1, z)) or turtle.has_to_dig((x, y - 1, z))
    return turtle.has_to_dig(place)


def _dig_above_and_below(turtle: Turtle) -> None:
    for side in ("up", "down"):
        if turtle.has_to_dig(turtle.position.beside(side)):
            with turtle.not_looking(), suppress(CannotDig, NothingToDig):
                DIG[side](turtle)
