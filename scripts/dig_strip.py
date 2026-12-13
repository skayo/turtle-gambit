from contextlib import suppress
from itertools import pairwise
from typing import NamedTuple

from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.vein import dig_vein
from server.map import Map
from server.messages import Place
from server.script import NoWay, Turtle
from server.way import around, distance

# A strip is two tunnels this far apart, and the next strip starts this far from its second tunnel. Closer tunnels take
# longer for each ore they find, and wider ones miss more of it.
APART = 3
# Veins lead this far above and below the tunnels, or a little farther.
HEIGHT = 8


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
    def shaft(self) -> Place:
        """The bottom of the shaft that leads down to the corridor."""
        return self.x1, self.y, self.z1

    def holds(self, place: Place) -> bool:
        """Whether a turtle there is in the mine, or in a vein that leads off from it."""
        x, y, z = place
        return self.x1 <= x <= self.x2 and self.z1 <= z <= self.z2 and abs(y - self.y) <= HEIGHT

    @property
    def strips(self) -> range:
        return range(len(range(self.x1, self.x2 + 1, 2 * APART)))

    def strips_left(self, map: Map) -> list[int]:
        """The strips where no turtle has looked at every place along the tunnels."""
        return [strip for strip in self.strips if any(map.at(place) is None for place in self.tunnels(strip))]

    def tunnels(self, strip: int) -> list[Place]:
        """Every place along a strip's two tunnels and what joins them at both ends, in the order they are dug."""
        x = self.x1 + 2 * APART * strip
        other_x = x + APART if x + APART <= self.x2 else x
        return self._along((x, self.z1), (other_x, self.z1), (other_x, self.z2), (x, self.z2), (x, self.z1))

    def corridor(self, strip: int) -> list[Place]:
        """Every place from the shaft to where a strip starts."""
        return self._along((self.x1, self.z1), (self.x1 + 2 * APART * strip, self.z1))

    def box(self, strip: int) -> tuple[Place, Place]:
        """The corners of the ground that a strip takes the ore from, with what it sees in front of its tunnels' ends."""
        x = self.x1 + 2 * APART * strip
        return (x - 1, self.y - HEIGHT, self.z1 - 1), (x + 2 * APART - 2, self.y + HEIGHT, self.z2 + 1)

    def _along(self, *corners: tuple[int, int]) -> list[Place]:
        places = [(corners[0][0], self.y, corners[0][1])]
        for x, z in corners[1:]:
            while (here := places[-1]) != (x, self.y, z):
                places.append((here[0] + _toward(x, here[0]), self.y, here[2] + _toward(z, here[2])))
        return places


def dig_strip(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int, strip: int) -> None:
    """Digs one strip of a strip mine, counted from 0, and takes the ore it sees. It carries on where it stopped."""
    area = Area.between(x1, z1, x2, z2, y)
    _enter(turtle, area)
    tried: set[Place] = set()
    _take_ore(turtle, area, strip, tried)
    for before, place in pairwise(area.corridor(strip) + area.tunnels(strip)[1:]):
        if turtle.map.is_open(place):
            continue
        if turtle.map.is_open(before):
            go_to(turtle, *before, dig=True)
        try:
            go_to(turtle, *place, dig=True)
        except NoWay:
            # A block that cannot be dug stays, and the next place is reached around it.
            if turtle.map.is_open(place) is not False:
                raise
        _take_ore(turtle, area, strip, tried)


def _enter(turtle: Turtle, area: Area) -> None:
    """Brings the turtle into the mine, down a shaft that it digs the first time."""
    x, y, z = turtle.position.place
    if area.holds((x, y, z)):
        return
    shaft_x, _, shaft_z = area.shaft
    if y < turtle.home.y and (x, z) != (shaft_x, shaft_z):
        # It can be inside another mine, and a search for a way to unseen ground would try every wall there.
        go_home(turtle)
    if turtle.map.is_open(area.shaft):
        go_to(turtle, *area.shaft)
    else:
        go_to(turtle, shaft_x, None, shaft_z)
        go_to(turtle, *area.shaft, dig=True)


def _take_ore(turtle: Turtle, area: Area, strip: int, tried: set[Place]) -> None:
    """Digs all ore on the map in this strip, also what an earlier run left there."""
    here = turtle.position.place
    while ores := set(turtle.map.ores(*area.box(strip))) - tried:
        ore = min(ores, key=lambda ore: distance(ore, here))
        tried.add(ore)
        open_places = [place for place in around(ore) if turtle.map.is_open(place)]
        if open_places:
            with suppress(NoWay):
                go_to(turtle, *min(open_places, key=lambda place: distance(place, here)), dig=True)
                dig_vein(turtle, [ore])


def _toward(goal: int, here: int) -> int:
    return (goal > here) - (goal < here)
