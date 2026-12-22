from contextlib import suppress
from typing import NamedTuple

from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.reports import what_stays
from scripts.survey import middle_of, squares
from server import base
from server.base import LOWEST, Column
from server.map import Map
from server.messages import Place, written
from server.script import SCAN_REACH, NoWay, Turtle
from server.way import around, distance


@in_trips
def mine_ore(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int, ores: tuple[str, ...]) -> str | None:
    """Digs only these kinds of ore out of an area of a mine, up to 8 blocks above and below a height, and brings
    everything home. It finds them with a Geo Scanner, and tells which it leaves.
    """
    cubes = _cubes(x1, z1, x2, z2, y)
    for cube in cubes:
        if not cube.is_scanned(turtle.map):
            _scan(turtle, cube)
        _take(turtle, cube, ores)
    if unseen := [cube.middle for cube in cubes if not cube.is_scanned(turtle.map)]:
        raise NoWay(f"no way leads to {written(unseen[0])} for a scan, so the map lacks some of what is around it")
    return what_stays(turtle, [ore for cube in cubes for ore in turtle.map.ores(*cube.corners(), ores)])


def is_done(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int, ores: tuple[str, ...]) -> bool:
    """Whether the map knows the area, and shows none of these ores there that the turtle may dig."""
    return all(cube.is_scanned(turtle.map) and not _left(turtle, cube, ores) for cube in _cubes(x1, z1, x2, z2, y))


class Cube(NamedTuple):
    """What one scan shows of a mine."""

    square: list[Column]
    y: int
    top: int

    @property
    def middle(self) -> Place:
        x, z = middle_of(self.square)
        return x, self.y, z

    def corners(self, reach: int = SCAN_REACH) -> tuple[Place, Place]:
        (west, north), (east, south) = self.square[0], self.square[-1]
        x, y, z = self.middle
        lowest = max(west, x - reach), max(LOWEST, y - reach), max(north, z - reach)
        highest = min(east, x + reach), min(self.top, y + reach), min(south, z + reach)
        return lowest, highest

    def is_scanned(self, map: Map) -> bool:
        # A scan from one block beside the middle still covers all but the outermost places.
        return map.knows(*self.corners(reach=SCAN_REACH - 1))


def _cubes(x1: int, z1: int, x2: int, z2: int, y: int) -> list[Cube]:
    top = base.mine_around((x1, y, z1), (x2, y, z2)).top
    return [Cube(square, y, top) for square in squares(x1, z1, x2, z2)]


def _scan(turtle: Turtle, cube: Cube) -> None:
    # Something that no turtle digs can be right in the middle.
    for place in (cube.middle, *around(cube.middle)):
        if place[1] <= cube.top:
            with suppress(NoWay):
                go_to(turtle, *place, look=False, dig=True)
                break
    turtle.scan()


def _take(turtle: Turtle, cube: Cube, ores: tuple[str, ...]) -> None:
    """Digs the ore that the map shows there, always the nearest one next."""
    tried: set[Place] = set()
    while left := [ore for ore in _left(turtle, cube, ores) if ore not in tried]:
        ore = min(left, key=lambda ore: (distance(ore, turtle.position.place), ore))
        tried.add(ore)
        # What no turtle digs can be all around it.
        with suppress(NoWay):
            go_to(turtle, *ore, look=False, dig=True)


def _left(turtle: Turtle, cube: Cube, ores: tuple[str, ...]) -> list[Place]:
    return [ore for ore in turtle.map.ores(*cube.corners(), ores) if turtle.has_to_dig(ore)]
