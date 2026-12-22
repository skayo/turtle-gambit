"""Finds how to place a block so that it comes out as planned. `docs/turtle.md` says what the game does, under Placing."""

from collections.abc import Callable, Iterable, Iterator
from typing import Literal

from msgspec import Struct

from server.messages import AHEAD, LEFT_OF, RIGHT_OF, Block, Facing, Place
from server.plan import ON_A_WALL, Plan
from server.way import distance

type Action = Literal["place", "placeUp", "placeDown"]
type Direction = Facing | Literal["up", "down"]
type IsThere = Callable[[Place], bool]
"""Whether a place has a block that a turtle can't move into."""

OPPOSITE: dict[Direction, Direction] = {
    "up": "down",
    "down": "up",
    "north": "south",
    "south": "north",
    "east": "west",
    "west": "east",
}
AXIS: dict[Direction, str] = {"up": "y", "down": "y", "north": "z", "south": "z", "east": "x", "west": "x"}
# How far round a sign or a banner is, in sixteenths of a turn, when the turtle looks this way. A skull looks back at it.
ROTATION: dict[Facing, int] = {"north": 0, "east": 4, "south": 8, "west": 12}

# How a block turns when it is placed. Any other one that has a front turns it toward the turtle.
FACES_AWAY = ("_stairs", "_fence_gate", "_door", "_bed", "campfire", "grindstone", "bell", "_button", "lever")
FACES_OFF_WHAT_IT_IS_PLACED_ON = (
    *("barrel", "piston", "dispenser", "dropper", "shulker_box", "_rod", "_cluster", "_bud"),
    *("torch", "ladder", "_sign", "_banner", "_skull", "_head"),
)
FACES_WHAT_IT_IS_PLACED_ON = ("observer", "hopper")

# These fall off without the block that they are attached to.
ATTACHED = (
    *("torch", "ladder", "_button", "lever", "_sign", "_banner", "bell", "_carpet", "_pressure_plate"),
    *("rail", "redstone_wire", "repeater", "comparator", "_sapling", "_door", "_cluster", "_bud", "vine"),
)


class Way(Struct, frozen=True):
    """Where a turtle stands, which way it faces there, and what it does."""

    stand: Place
    facing: Facing
    action: Action


def ways_to_place(place: Place, block: Block, is_there: IsThere) -> Iterator[Way]:
    """Every way to place a block that gives it the state it should have, also from where the turtle can't stand now.

    A turtle clicks the block behind the new one, or else the one below it, or else the turtle itself. The new block
    then depends on the side that was clicked, and on where the turtle looks.
    """
    x, y, z = place
    above, below = (x, y + 1, z), (x, y - 1, z)
    for facing, (ahead_x, _, ahead_z) in AHEAD.items():
        beyond = x + ahead_x, y, z + ahead_z
        back = RIGHT_OF[RIGHT_OF[facing]]
        clicks: list[tuple[Way, Direction, Facing, bool]] = [
            (Way(above, facing, "placeDown"), "up" if is_there(below) else "down", facing, is_there(below)),
            (Way(below, facing, "placeUp"), "down" if is_there(above) else "up", facing, is_there(above)),
        ]
        ahead = Way((x - ahead_x, y, z - ahead_z), facing, "place")
        if is_there(beyond):
            clicks.append((ahead, back, facing, True))
        elif is_there(below):
            clicks.append((ahead, "up", facing, True))
        else:
            clicks.append((ahead, facing, back, False))
        for way, clicked, looking, is_on_a_block in clicks:
            if (
                (is_on_a_block or not _is_attached(block))
                and _has_room(block, way)
                and _comes_out_right(block, clicked, looking)
            ):
                yield way


def building_order(plan: Plan, is_there: IsThere) -> list[Place]:
    """The order to place the blocks in: upward by layers, so that a turtle above them never builds itself in.

    It goes backward from the finished build and takes away what a turtle could have placed last. So a block that has to
    be placed from its side comes before the one that closes that side.
    """
    standing = dict(plan)

    def is_standing(place: Place) -> bool:
        return place in standing if place in plan else is_there(place)

    def ways(place: Place) -> list[Way]:
        return [way for way in ways_to_place(place, plan[place], is_standing) if not is_standing(way.stand)]

    backward: list[Place] = []
    at = max(plan, key=lambda place: place[1], default=(0, 0, 0))
    for layer in reversed(_layers(plan)):
        from_the_side = {place for place in layer if all(way.action == "place" for way in ways(place))}
        others = layer - from_the_side
        while from_the_side or others:
            at = (
                next((place for place in _nearest_first(from_the_side, at, backward) if ways(place)), None)
                or next(_nearest_first(others, at, backward), None)
                # Nothing gives this one the right state.
                or next(_nearest_first(from_the_side, at, backward))
            )
            from_the_side.discard(at)
            others.discard(at)
            del standing[at]
            backward.append(at)
    return backward[::-1]


def _layers(plan: Plan) -> list[set[Place]]:
    """The blocks of each height, with those attached to them after them. What hangs from a block above comes later.

    Doors come last of all, since a turtle can't open one.
    """
    layers: dict[tuple[bool, bool, int, bool], set[Place]] = {}
    for place, block in plan.items():
        layers.setdefault((is_door(block), _hangs(block), place[1], _is_attached(block)), set()).add(place)
    return [layers[key] for key in sorted(layers)]


def _nearest_first(places: set[Place], at: Place, before: list[Place]) -> Iterator[Place]:
    """Of those equally near, the one straight on comes first, since a turn takes as long as a move."""
    x, y, z = at
    last = before[-2] if len(before) > 1 else at
    straight_on = 2 * x - last[0], y, 2 * z - last[2]

    def nearness(place: Place) -> tuple[int, bool, Place]:
        return distance(place, at), place != straight_on, place

    # Most of the time one of these will do, and sorting the rest for each block takes seconds once a layer is large.
    near = [(x + a, y, z + b) for a in range(-2, 3) for b in range(-2, 3) if (x + a, y, z + b) in places]
    yield from sorted(near, key=nearness)
    yield from sorted(places.difference(near), key=nearness)


def _has_room(block: Block, way: Way) -> bool:
    """A turtle above a door stands where its upper half goes."""
    return not (way.action == "placeDown" and block.state.get("half") == "lower")


def _comes_out_right(block: Block, clicked: Direction, looking: Facing) -> bool:
    state = block.state
    on_top, underneath = clicked == "up", clicked == "down"
    on_the_side = not (on_top or underneath)
    half = state.get("half") or state.get("type")
    holds_on_to = state.get("face") or state.get("attachment")
    can_hang = holds_on_to or "hanging" in state or block.name.endswith("_hanging_sign")
    return not (
        ("axis" in state and state["axis"] != AXIS[clicked])
        or (half == "top" and not underneath)
        or (half == "bottom" and underneath)
        or (can_hang and _hangs(block) != underneath)
        or (holds_on_to == "floor" and not on_top)
        or (holds_on_to in ("wall", "single_wall", "double_wall") and not on_the_side)
        # Beside a wall, a torch becomes a wall torch, which is a block of its own.
        or (block.name.endswith(ON_A_WALL) and on_the_side != ("wall_" in block.name))
        # The mod Amendments hangs a lantern on a wall that it is placed against.
        or (block.name.endswith("lantern") and "hanging" in state and on_the_side)
        or ("rotation" in state and state["rotation"] != _rotation(block, looking))
        or ("facing" in state and state["facing"] != _front(block, clicked, looking))
    )


def _front(block: Block, clicked: Direction, looking: Facing) -> Direction:
    if "_wall_hanging_sign" in block.name:
        return LEFT_OF[looking]
    if block.name.endswith("anvil"):
        return RIGHT_OF[looking]
    if _is_any(block, FACES_WHAT_IT_IS_PLACED_ON):
        return OPPOSITE[clicked]
    if _is_any(block, FACES_OFF_WHAT_IT_IS_PLACED_ON) or block.state.get("face") == "wall":
        return clicked
    if _is_any(block, FACES_AWAY):
        return looking
    # Only a block that can face up or down turns that way, and it goes by the side that was clicked.
    return clicked if block.state["facing"] in ("up", "down") else OPPOSITE[looking]


def _rotation(block: Block, looking: Facing) -> int:
    return (ROTATION[looking] + (8 if _is_any(block, ("_skull", "_head")) else 0)) % 16


def _hangs(block: Block) -> bool:
    """Whether it holds on to the block above it."""
    state = block.state
    return (
        state.get("hanging") is True
        or "ceiling" in (state.get("face"), state.get("attachment"))
        or (block.name.endswith("_hanging_sign") and "wall_" not in block.name)
    )


def is_door(block: Block) -> bool:
    return block.name.endswith("_door")


def _is_attached(block: Block) -> bool:
    return "hanging" in block.state or _is_any(block, ATTACHED)


def _is_any(block: Block, endings: Iterable[str]) -> bool:
    return block.name.endswith(tuple(endings))
