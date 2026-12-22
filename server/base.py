"""What stands where at the turtles' base, from `base.toml` beside the config file. `docs/jobs.md` says what goes in there."""

import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, NamedTuple

from msgspec import Meta, Struct, ValidationError, convert

from server import config
from server.messages import Facing, Place, Position, written
from server.script import ScriptFailed
from server.way import Goal

type Column = tuple[int, int]
"""An x and a z, at every height."""

# Veins lead this far out of a mine, or a little farther.
REACH = 8

# Below this height there is bedrock.
LOWEST = -59

# How wide the parts are that turtles share a mine by. Each is worth several loads, and 4 strips of a strip mine fit in.
PART = 24


class Door(NamedTuple):
    """Where a turtle stands to go into the rock, and which way it faces there."""

    x: int
    y: int
    z: int
    facing: Facing

    @property
    def place(self) -> Place:
        return self.x, self.y, self.z

    @property
    def behind(self) -> Place:
        """The rock right behind it, which is closed whenever no turtle is in there."""
        return Position(*self).beside("front")


class Mine(Struct, frozen=True, forbid_unknown_fields=True):
    corners: tuple[Column, Column]
    top: int
    """Nothing above this height is dug, apart from the shafts."""
    shafts: Annotated[tuple[Column, ...], Meta(min_length=1)]
    doors: tuple[Door, ...] = ()
    """With any, turtles dig only behind these, and leave the shafts and whatever is built there alone."""

    def __post_init__(self) -> None:
        for x, z in self.shafts:
            if not self.covers((x, self.top, z)):
                raise ValueError(f"the shaft at {x} {z} is outside the corners")
        for door in self.doors:
            if not self.covers(door.behind):
                raise ValueError(f"the door at {written(door.place)} leads out of the mine")

    @property
    def area(self) -> tuple[int, int, int, int]:
        """The lowest x and z, and the highest."""
        return _area_between(*self.corners)

    def parts(self) -> list[tuple[int, int, int, int]]:
        """The areas that it is divided into, side by side, so that several turtles can share it."""
        x1, z1, x2, z2 = self.area
        return [(x, z1, min(x + PART - 1, x2), z2) for x in range(x1, x2 + 1, PART)]

    def levels(self, heights: Sequence[int], apart: int, above: int = 0) -> Sequence[int]:
        """These heights, or if there are none, all from the top down that are so far apart.

        A turtle that works at one of them digs so many blocks `above` it, and as many below.
        """
        highest = self.top - above
        if heights and max(heights) > highest:
            raise ScriptFailed(f"this mine goes up to height {self.top}, so {max(heights)} is too high here")
        return heights or range(highest, LOWEST + above - 1, -apart)

    def covers(self, place: Place, margin: int = 0) -> bool:
        """Whether a place is between the corners, or so far outside of them, and not above the top."""
        x, y, z = place
        x1, z1, x2, z2 = self.area
        return y <= self.top and x1 - margin <= x <= x2 + margin and z1 - margin <= z <= z2 + margin

    def holds(self, place: Place, home: Place) -> bool:
        """Whether a turtle with this home is in the mine there, in one of its shafts, or in a vein that leads out."""
        x, y, z = place
        return self.covers(place, REACH) or ((x, z) in self.shafts and y < home[1])

    def door_of(self, place: Place) -> Door:
        """The door whose turtle digs at a place, which is the nearest one. So no two turtles meet in the rock."""
        x, y, z = place
        return min(self.doors, key=lambda door: (door.x - x) ** 2 + (door.y - y) ** 2 + (door.z - z) ** 2)

    def doors_of(self, home: Place) -> list[Door]:
        """The doors of the turtle with this home, which are nearer to its shaft than to any other, then the rest."""
        own = self.shaft_of(home)

        def is_anothers(door: Door) -> bool:
            return min(self.shafts, key=lambda shaft: _squared((*shaft, 0), (door.x, door.z, 0))) != own

        return sorted(self.doors, key=is_anothers)

    def shaft_of(self, home: Place) -> Column:
        """The shaft that a turtle with this home uses. Homes side by side can each have one, so that nobody meets."""
        x, _, z = home
        return min(self.shafts, key=lambda shaft: abs(shaft[0] - x) + abs(shaft[1] - z))


class Stop(NamedTuple):
    goal: Goal
    digs: bool
    """Whether a turtle may dig on the way there."""


class Base(Struct, frozen=True, forbid_unknown_fields=True):
    corners: tuple[Column, Column] | None = None
    """What the whole base is meant to stay between, if anything."""
    homes: tuple[Place, ...] = ()
    """Where a turtle can live."""
    mines: dict[str, Mine] = {}

    @property
    def area(self) -> tuple[int, int, int, int] | None:
        """The lowest x and z that it is meant to stay between, and the highest."""
        return self.corners and _area_between(*self.corners)

    def mine(self, name: str) -> Mine:
        if name not in self.mines:
            raise ScriptFailed(f"{path()} has no mine called {name}, only {', '.join(self.mines) or 'none at all'}")
        return self.mines[name]

    def mine_at(self, home: Place, *places: Place) -> Mine | None:
        """The mine that a turtle with this home is in at each of these places."""
        return next((mine for mine in self.mines.values() if all(mine.holds(place, home) for place in places)), None)

    def stops(self, here: Place, goal: Place, home: Place) -> list[Stop]:
        """Where a turtle with this home has to pass when it digs its way from here to a goal, and the goal itself.

        Into a mine and out of it, the only way is the turtle's shaft.
        """
        # Where two mines lie side by side, a place can be in either.
        around_both = self.mine_at(home, here, goal)
        left, entered = around_both or self.mine_at(home, here), around_both or self.mine_at(home, goal)
        if left is entered and (left is None or max(here[1], goal[1]) <= left.top):
            return [Stop(goal, digs=left is None or not left.doors)]
        stops: list[Stop] = []
        if left is not None:
            x, z = left.shaft_of(home)
            stops.append(Stop((x, here[1], z), digs=not left.doors))
            if left is not entered:
                stops.append(Stop((x, max(home[1] - 1, left.top), z), digs=not left.doors))
        if entered is not None:
            x, z = entered.shaft_of(home)
            if left is not entered:
                stops.append(Stop((x, None, z), digs=False))
            stops.append(Stop((x, goal[1], z), digs=not entered.doors))
        return [*stops, Stop(goal, digs=entered is not None and not entered.doors)]


def path() -> Path:
    return config.home() / "base.toml"


def load() -> Base:
    """Reads the file anew each time, so that a change to it takes no restart."""
    try:
        return convert(tomllib.loads(path().read_text()), Base)
    except FileNotFoundError:
        return Base()
    except (tomllib.TOMLDecodeError, ValidationError) as problem:
        raise ScriptFailed(f"{path()} is wrong: {problem}") from None


def mine_around(*places: Place) -> Mine:
    """The mine whose corners and top are around all of these places."""
    for mine in load().mines.values():
        if all(map(mine.covers, places)):
            return mine
    raise ScriptFailed(f"no mine in {path()} holds {' and '.join(map(written, places))}")


def _area_between(one: Column, other: Column) -> tuple[int, int, int, int]:
    (x1, z1), (x2, z2) = one, other
    return min(x1, x2), min(z1, z2), max(x1, x2), max(z1, z2)


def _squared(one: Place, other: Place) -> int:
    """How far apart two places are in a straight line, squared."""
    (x1, y1, z1), (x2, y2, z2) = one, other
    return (x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2
