from contextlib import suppress
from itertools import pairwise
from typing import NamedTuple

from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.reports import what_stays
from scripts.vein import dig_vein
from server import base
from server.base import REACH
from server.fleet import CannotDig
from server.messages import Place
from server.script import Blocked, Box, NoWay, PlaceTaken, Preview, Turtle
from server.way import around, distance

# A strip is two tunnels this far apart, and the next strip starts this far from its second tunnel. Closer tunnels take
# longer for each ore they find, and wider ones miss more of it.
APART = 3


@in_trips
def strip_mine(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> str | None:
    """Digs tunnels all over an area of a mine at one height, takes the ore it sees, and brings everything home. It tells
    what stays.
    """
    area = Area.between(x1, z1, x2, z2, y)
    top = base.mine_around((x1, y, z1), (x2, y, z2)).top
    for strip in area.strips_left(turtle):
        _dig_strip(turtle, area, strip, top)
    tunnels = [place for strip in area.strips for place in area.tunnels(strip)]
    ores = [ore for strip in area.strips for ore in _ores_in_reach(turtle, area, strip, top)]
    return what_stays(turtle, tunnels + ores)


def preview(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> Preview:
    area = Area.between(x1, z1, x2, z2, y)
    return Preview(digs=[box for strip in area.strips for box in area.digs(strip)])


class Area(NamedTuple):
    """What a strip mine covers, at height y. A corridor runs along its z1 side, and the tunnels lead off from there."""

    x1: int
    z1: int
    x2: int
    z2: int
    y: int

    @staticmethod
    def between(x1: int, z1: int, x2: int, z2: int, y: int) -> Area:
        return Area(min(x1, x2), min(z1, z2), max(x1, x2), max(z1, z2), y)

    @property
    def strips(self) -> range:
        return range(len(range(self.x1, self.x2 + 1, 2 * APART)))

    def strips_left(self, turtle: Turtle) -> list[int]:
        """The strips whose tunnels are not dug to their ends."""
        return [strip for strip in self.strips if any(map(turtle.has_to_dig, self.tunnels(strip)))]

    def tunnels(self, strip: int) -> list[Place]:
        """Every place along a strip's two tunnels and what joins them at both ends, in the order they are dug."""
        return self._along(*self._corners(strip))

    def corridor(self, strip: int) -> list[Place]:
        """Every place from the corner of the area to where a strip starts."""
        return self._along((self.x1, self.z1), self._corners(strip)[0])

    def digs(self, strip: int) -> list[Box]:
        """The corridor and the tunnels of a strip, each straight piece as a box."""
        corners = [(self.x1, self.z1), *self._corners(strip)]
        return [((x1, self.y, z1), (x2, self.y, z2)) for (x1, z1), (x2, z2) in pairwise(corners)]

    def box(self, strip: int, top: int) -> tuple[Place, Place]:
        """The corners of the ground that a strip takes the ore from, which ends at the top of the mine.

        That includes the strip before it, for ore along the corridor between them and ore that was left there.
        """
        x = self.x1 + 2 * APART * strip
        first_x = max(self.x1, x - 2 * APART)
        return (first_x - 1, self.y - REACH, self.z1 - 1), (x + APART + 1, min(self.y + REACH, top), self.z2 + 1)

    def _corners(self, strip: int) -> list[tuple[int, int]]:
        """Where the tunnels of a strip turn, from its start all the way around."""
        x = self.x1 + 2 * APART * strip
        other_x = x + APART if x + APART <= self.x2 else x
        return [(x, self.z1), (other_x, self.z1), (other_x, self.z2), (x, self.z2), (x, self.z1)]

    def _along(self, *corners: tuple[int, int]) -> list[Place]:
        places = [(corners[0][0], self.y, corners[0][1])]
        for x, z in corners[1:]:
            while (here := places[-1]) != (x, self.y, z):
                places.append((here[0] + _toward(x, here[0]), self.y, here[2] + _toward(z, here[2])))
        return places


def _dig_strip(turtle: Turtle, area: Area, strip: int, top: int) -> None:
    tried: set[Place] = set()
    _take_ore(turtle, area, strip, top, tried)
    for before, place in pairwise(area.corridor(strip) + area.tunnels(strip)[1:]):
        if turtle.map.is_open(place):
            continue
        # Someone can have put something into the tunnel, and then the turtle gets to the next place around it.
        if turtle.map.is_open(before):
            with suppress(PlaceTaken):
                go_to(turtle, *before, dig=True)
        with suppress(PlaceTaken):
            go_to(turtle, *place, dig=True)
        _take_ore(turtle, area, strip, top, tried)


def _take_ore(turtle: Turtle, area: Area, strip: int, top: int, tried: set[Place]) -> None:
    """Digs all ore on the map in this strip that lies beside an open place, also what an earlier run left there."""
    here = turtle.position.place
    while ores := [ore for ore in _ores_in_reach(turtle, area, strip, top) if ore not in tried]:
        ore = min(ores, key=lambda ore: distance(ore, here))
        tried.add(ore)
        # Another turtle or a player can be in the way there, and then the rest of the vein stays.
        with suppress(NoWay, Blocked, CannotDig):
            go_to(turtle, *min(_open_beside(turtle, ore), key=lambda place: distance(place, here)), dig=True)
            dig_vein(turtle, [ore], top)


def _ores_in_reach(turtle: Turtle, area: Area, strip: int, top: int) -> list[Place]:
    # A scan also shows ore that no tunnel has reached yet, and that waits until one does.
    return [ore for ore in turtle.map.ores(*area.box(strip, top)) if _open_beside(turtle, ore)]


def _open_beside(turtle: Turtle, ore: Place) -> list[Place]:
    return [place for place in around(ore) if turtle.map.is_open(place)]


def _toward(goal: int, here: int) -> int:
    return (goal > here) - (goal < here)
