from contextlib import suppress
from itertools import pairwise
from typing import NamedTuple

from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.vein import dig_vein
from server.map import Map
from server.messages import Place
from server.script import Blocked, Box, NoWay, Preview, ScriptFailed, Turtle
from server.way import around, distance

# A strip is two tunnels this far apart, and the next strip starts this far from its second tunnel. Closer tunnels take
# longer for each ore they find, and wider ones miss more of it.
APART = 3
# Veins lead this far away from the tunnels, or a little farther.
REACH = 8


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
        return (
            self.x1 - REACH <= x <= self.x2 + REACH
            and self.z1 - REACH <= z <= self.z2 + REACH
            and self.y - REACH <= y <= self.y + REACH
        )

    @property
    def strips(self) -> range:
        return range(len(range(self.x1, self.x2 + 1, 2 * APART)))

    def strips_left(self, map: Map) -> list[int]:
        """The strips where no turtle has looked at every place along the tunnels."""
        return [strip for strip in self.strips if any(map.at(place) is None for place in self.tunnels(strip))]

    def tunnels(self, strip: int) -> list[Place]:
        """Every place along a strip's two tunnels and what joins them at both ends, in the order they are dug."""
        return self._along(*self._corners(strip))

    def corridor(self, strip: int) -> list[Place]:
        """Every place from the shaft to where a strip starts."""
        return self._along((self.x1, self.z1), self._corners(strip)[0])

    def digs(self, strip: int) -> list[Box]:
        """The corridor and the tunnels of a strip, each straight piece as a box."""
        corners = [(self.x1, self.z1), *self._corners(strip)]
        return [((x1, self.y, z1), (x2, self.y, z2)) for (x1, z1), (x2, z2) in pairwise(corners)]

    def box(self, strip: int) -> tuple[Place, Place]:
        """The corners of the ground that a strip takes the ore from.

        That includes the strip before it, for ore along the corridor between them and ore that was left there.
        """
        x = self.x1 + 2 * APART * strip
        first_x = max(self.x1, x - 2 * APART)
        return (first_x - 1, self.y - REACH, self.z1 - 1), (x + APART + 1, self.y + REACH, self.z2 + 1)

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


def dig_strip(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int, strip: int) -> None:
    """Digs one strip of a strip mine, counted from 0, and takes the ore it sees. It carries on where it stopped."""
    area = Area.between(x1, z1, x2, z2, y)
    if strip not in area.strips:
        raise ScriptFailed(f"this area has strips 0 to {area.strips[-1]}, and no strip {strip}")
    _enter(turtle, area)
    tried: set[Place] = set()
    _take_ore(turtle, area, strip, tried)
    for before, place in pairwise(area.corridor(strip) + area.tunnels(strip)[1:]):
        if turtle.map.is_open(place):
            continue
        if turtle.map.is_open(before):
            # Someone can have put something there since, and then the turtle starts from where it is.
            with suppress(NoWay):
                go_to(turtle, *before, dig=True)
        try:
            go_to(turtle, *place, dig=True)
        except NoWay:
            # Something is there that cannot be dug, or that is not a block. The next place is reached around it.
            if turtle.map.at(place) is None:
                raise
        _take_ore(turtle, area, strip, tried)


def preview(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int, strip: int) -> Preview:
    return Preview(digs=Area.between(x1, z1, x2, z2, y).digs(strip))


def _enter(turtle: Turtle, area: Area) -> None:
    """Brings the turtle into the mine, down a shaft that it digs the first time."""
    has_shaft = turtle.map.is_open(area.shaft)
    if has_shaft and area.holds(turtle.position.place):
        return
    x, _, z = area.shaft
    height = turtle.position.y
    if height < turtle.home.y:
        if turtle.map.is_open((x, height, z)):
            # The same shaft leads past here, such as to a mine at another height.
            go_to(turtle, x, height, z, dig=True)
        else:
            # It can be inside another mine, and a search for a way to unseen ground would try every wall there.
            go_home(turtle)
    if has_shaft:
        go_to(turtle, *area.shaft)
    else:
        go_to(turtle, x, None, z)
        go_to(turtle, *area.shaft, dig=True)


def _take_ore(turtle: Turtle, area: Area, strip: int, tried: set[Place]) -> None:
    """Digs all ore on the map in this strip, also what an earlier run left there."""
    here = turtle.position.place
    while ores := set(turtle.map.ores(*area.box(strip))) - tried:
        ore = min(ores, key=lambda ore: distance(ore, here))
        tried.add(ore)
        open_places = [place for place in around(ore) if turtle.map.is_open(place)]
        if open_places:
            # Something other than a block can be in the way there, and then the rest of the vein stays.
            with suppress(NoWay, Blocked):
                go_to(turtle, *min(open_places, key=lambda place: distance(place, here)), dig=True)
                dig_vein(turtle, [ore])


def _toward(goal: int, here: int) -> int:
    return (goal > here) - (goal < here)
