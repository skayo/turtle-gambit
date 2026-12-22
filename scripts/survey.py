from collections.abc import Iterator
from contextlib import suppress
from itertools import batched

from scripts.go_home import go_home
from scripts.go_to import go_to
from server.base import Column
from server.fleet import TooLittleFuel
from server.map import Map
from server.messages import AIR
from server.script import SCAN_REACH, NoWay, Turtle, carries_on
from server.way import Goal

SPAN = 2 * SCAN_REACH + 1  # how wide and how high a scan is


@carries_on
def survey(turtle: Turtle, x1: int, z1: int, x2: int, z2: int) -> str | None:
    """Flies over an area with a Geo Scanner and puts the land on the map, trees and buildings included.

    It scans as far up and down as it takes to see the top of the ground everywhere. It digs nothing. Started again, it
    skips what the map knows by now. It tells where some is missing.
    """
    left = [square for square in squares(x1, z1, x2, z2) if any(_places_to_scan(turtle.map, square))]
    if not left:
        return None
    turtle.scan()  # so that it knows what it has to rise above
    try:
        for square in left:
            _survey(turtle, square)
    except TooLittleFuel:
        go_home(turtle, look=False)
        raise
    go_home(turtle, look=False)
    unseen = [middle_of(square) for square in left if any(_places_to_scan(turtle.map, square))]
    if not unseen:
        return None
    x, z = unseen[0]
    return f"the map still lacks land in {len(unseen)} of {len(left)} squares, such as the one around {x} {z}"


def squares(x1: int, z1: int, x2: int, z2: int) -> Iterator[list[Column]]:
    """Divides an area into squares that one scan covers, back and forth in rows."""
    rows = [*batched(range(min(x1, x2), max(x1, x2) + 1), SPAN)]
    columns = [*batched(range(min(z1, z2), max(z1, z2) + 1), SPAN)]
    for number, xs in enumerate(rows):
        for zs in columns if number % 2 == 0 else reversed(columns):
            yield [(x, z) for x in xs for z in zs]


def middle_of(square: list[Column]) -> Column:
    (west, north), (east, south) = square[0], square[-1]
    return (west + east) // 2, (north + south) // 2


def _survey(turtle: Turtle, square: list[Column]) -> None:
    tried: set[Goal] = set()
    while (
        place := next((place for place in _places_to_scan(turtle.map, square) if place not in tried), None)
    ) is not None:
        tried.add(place)
        with suppress(NoWay):
            if place[1] is None:
                _rise_above_what_is_around(turtle)
            go_to(turtle, *place, look=False)
            turtle.scan()


def _rise_above_what_is_around(turtle: Turtle) -> None:
    """Where no turtle has looked yet, trees and walls are found only by bumping into them."""
    x, y, z = turtle.position.place
    top = turtle.map.highest_block((x - SCAN_REACH, z - SCAN_REACH), (x + SCAN_REACH, z + SCAN_REACH))
    if top is not None and top >= y:
        with suppress(NoWay):
            go_to(turtle, x, top + 1, z, look=False)


def _places_to_scan(map: Map, square: list[Column]) -> Iterator[Goal]:
    """Where a scan would show more of the land in a square, the best place first."""
    x, z = middle = middle_of(square)
    tops = {column: map.highest(*column) for column in square}
    for unseen_x, unseen_z in sorted(
        (column for column, top in tops.items() if top is None), key=lambda column: _apart(column, middle)
    ):
        yield unseen_x, None, unseen_z
    # Something that reaches up to the top of what is known can go on above it.
    covered = [top for column, top in tops.items() if top is not None and not _is_air(map, column, top)]
    if covered:
        yield x, max(covered) + SCAN_REACH, z
    open_ends = {
        column: bottom
        for column, top in tops.items()
        if top is not None and (bottom := _bottom_of_air(map, column, top)) is not None
    }
    for column in sorted(open_ends, key=lambda column: (open_ends[column], _apart(column, middle))):
        # The shaft of a mine is one block wide, and leads down to where there is no land to see.
        if any(_apart(column, other) == 1 for other in open_ends):
            yield column[0], open_ends[column], column[1]


def _bottom_of_air(map: Map, column: Column, top: int) -> int | None:
    """The lowest place known to be air below the open sky, or None if what it ends on is known."""
    x, z = column
    y = top
    while (block := map.at((x, y, z))) is not None:
        if block.name != AIR.name:
            return None
        y -= 1
    return y + 1


def _apart(a: Column, b: Column) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _is_air(map: Map, column: Column, y: int) -> bool:
    x, z = column
    block = map.at((x, y, z))
    return block is not None and block.name == AIR.name
