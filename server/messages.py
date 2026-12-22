from collections.abc import Collection, Iterator
from itertools import product
from typing import Any, Literal

from msgspec import Struct

type Facing = Literal["north", "east", "south", "west"]
type Side = Literal["front", "up", "down"]
type Move = Literal["forward", "back", "up", "down", "turnLeft", "turnRight"]
type Place = tuple[int, int, int]
type Chunk = tuple[int, int]
"""The x and z of a chunk, as F3 shows them, which count in steps of 16 blocks."""

type Area = tuple[Chunk, Chunk]
"""A rectangle of chunks, by its northwest and its southeast corner."""

type Box = tuple[Place, Place]
"""Two opposite corners, which both belong to it."""

# The state of these does not say that they are in water.
ALWAYS_IN_WATER = {
    "minecraft:bubble_column",
    "minecraft:kelp",
    "minecraft:kelp_plant",
    "minecraft:seagrass",
    "minecraft:tall_seagrass",
}

# The state of these has a level too, and they are no fluid.
HAS_A_LEVEL = {"minecraft:composter", "#minecraft:cauldrons"}

# These fall as soon as nothing is below them.
FALLING = {"#c:gravels", "#c:sands", "#c:concrete_powders"}

# In the game, x grows to the east, y up, and z to the south.
AHEAD: dict[Facing, Place] = {"north": (0, 0, -1), "east": (1, 0, 0), "south": (0, 0, 1), "west": (-1, 0, 0)}

RIGHT_OF: dict[Facing, Facing] = {"north": "east", "east": "south", "south": "west", "west": "north"}
LEFT_OF: dict[Facing, Facing] = {right: left for left, right in RIGHT_OF.items()}


class Position(Struct, frozen=True):
    x: int
    y: int
    z: int
    facing: Facing

    @property
    def place(self) -> Place:
        return self.x, self.y, self.z

    def beside(self, side: Side) -> Place:
        x, y, z = {"front": AHEAD[self.facing], "up": (0, 1, 0), "down": (0, -1, 0)}[side]
        return self.x + x, self.y + y, self.z + z

    def after(self, move: Move) -> Position:
        match move:
            case "turnLeft":
                return Position(*self.place, LEFT_OF[self.facing])
            case "turnRight":
                return Position(*self.place, RIGHT_OF[self.facing])
            case "up" | "down":
                return Position(*self.beside(move), self.facing)
            case "forward":
                return Position(*self.beside("front"), self.facing)
            case "back":
                x, y, z = self.beside("front")
                return Position(2 * self.x - x, y, 2 * self.z - z, self.facing)


class Command(Struct, omit_defaults=True):
    """What the control server sends to a turtle."""

    id: int
    action: str
    arguments: list[Any]
    look: tuple[Side, ...] = ()
    """The sides to look at once the action is done."""


class Block(Struct, frozen=True):
    name: str
    state: dict[str, Any] = {}
    """What else the game keeps about it, such as which way it faces, and for a turtle also its ID."""
    tags: dict[str, bool] = {}

    @property
    def is_open(self) -> bool:
        """Whether a turtle can move into it, as it can into water, lava, and grass."""
        return "minecraft:replaceable" in self.tags

    @property
    def is_in_water(self) -> bool:
        """Whether water stays in its place once it is gone, as it does after kelp or after a turtle that swims."""
        return self.name in ALWAYS_IN_WATER or self.state.get("waterlogged") is True

    @property
    def spills(self) -> bool:
        """Whether water, lava, or another fluid runs out of it into a hole beside it."""
        return self.is_in_water or self.is_fluid

    @property
    def is_fluid(self) -> bool:
        """Whether it is a fluid. Those of mods have no tag that says so, but all keep their level and nothing else."""
        return len(self.state) == 1 and "level" in self.state and not self.is_listed(HAS_A_LEVEL)

    @property
    def is_harmful_fluid(self) -> bool:
        """Whether it is lava or a fluid of a mod. Nothing tells which of those burn, so each counts as if it did."""
        return self.is_fluid and self.name != "minecraft:water"

    @property
    def falls(self) -> bool:
        return self.is_listed(FALLING)

    @property
    def is_turtle(self) -> bool:
        return "computercraft:turtle" in self.tags

    @property
    def is_log(self) -> bool:
        return "minecraft:logs" in self.tags

    @property
    def is_botany_pot(self) -> bool:
        return self.name.startswith("botanypots:") and self.name.endswith("_pot")

    @property
    def is_ore(self) -> bool:
        return any(tag == "c:ores" or tag.startswith("c:ores/") for tag in self.tags)

    def is_listed(self, names: Collection[str]) -> bool:
        """Whether the list has its name or one of its tags, which starts with # there."""
        # A list is short, and many a block has 30 tags.
        return self.name in names or any(name[1:] in self.tags for name in names if name[0] == "#")


AIR = Block("minecraft:air", tags={"minecraft:replaceable": True})
WATER = Block("minecraft:water", {"level": 0}, {"minecraft:replaceable": True})


def chunk_of(place: Place) -> Chunk:
    x, _, z = place
    return x // 16, z // 16


def is_in(place: Place, box: Box) -> bool:
    # Written out, since a search asks this for every place.
    (x, y, z), ((x1, y1, z1), (x2, y2, z2)) = place, box
    return (x1 <= x <= x2 or x2 <= x <= x1) and (y1 <= y <= y2 or y2 <= y <= y1) and (z1 <= z <= z2 or z2 <= z <= z1)


def written(place: Place) -> str:
    return " ".join(map(str, place))


class Stack(Struct, frozen=True):
    """What a slot holds."""

    name: str
    count: int


class Equipment(Struct, frozen=True):
    """What a turtle carries on each side, by the ID of the item, and whether it is an advanced turtle."""

    left: str | None = None
    right: str | None = None
    advanced: bool = False


class Scan(Struct, frozen=True):
    """Every block in a cube around a turtle, which reaches `radius` blocks in each direction."""

    radius: int
    kinds: list[Block]
    """Each kind of block in it, without its tags."""
    runs: list[tuple[int, int]]
    """How many of which kind follow each other: along x, then z, then y, from the corner where all three are lowest.

    Kinds are counted from 1, and 0 is air.
    """

    def blocks(self, center: Place) -> Iterator[tuple[Place, Block]]:
        """Every place in the cube around `center`, with what is there."""
        x, y, z = center
        offsets = range(-self.radius, self.radius + 1)
        places = ((x + east, y + up, z + south) for up, south, east in product(offsets, repeat=3))
        for kind, count in self.runs:
            block = self.kinds[kind - 1] if kind else AIR
            for _ in range(count):
                yield next(places), block


def failure_in(returned: list[Any]) -> str | None:
    """A turtle function fails with false and a reason. A false alone answers a question, such as detect."""
    match returned:
        case [False, str(reason)]:
            return reason
        case _:
            return None


class Result(Struct, omit_defaults=True):
    """What a turtle answers: the values the action returned, or the error it raised."""

    id: int
    fuel: int
    position: Position | None = None
    returned: list[Any] | None = None
    error: str | None = None
    seen: dict[Side, Block | None] = {}
    """The block on each side the command asked to look at, or None for air."""
    slots: list[Stack | None] = []
    """What the turtle holds in each of its 16 slots."""
    selected: int = 1
    """The slot it uses, counted from 1."""
    equipment: Equipment | None = None
    """Left out unless the command can have changed it."""
    scan: Scan | None = None
    """What a Geo Scanner found around the turtle, if the command was to scan."""
