import time
from collections import Counter
from contextlib import suppress
from itertools import product

from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.place_block import try_to_place
from scripts.recipes import named
from scripts.reports import example
from scripts.storage import Storage
from server.connection import CommandFailed
from server.messages import AHEAD, AIR, WATER, Block, Facing, Place, Position, Side, written
from server.plan import Plan, difference
from server.script import Blocked, CannotPlace, Preview, ScriptFailed, Turtle
from server.way import around, find_nearest

EXTRACTOR, DRIPSTONE = "xycraft_machines:extractor", "minecraft:dripstone_block"
LAVA, LAVA_BUCKET = "minecraft:lava", "minecraft:lava_bucket"
WATER_BUCKET, BUCKET = "minecraft:water_bucket", "minecraft:bucket"
CAULDRON, LAVA_CAULDRON = "minecraft:cauldron", "minecraft:lava_cauldron"
POINTED_DRIPSTONE = "minecraft:pointed_dripstone"

SIDES: tuple[Side, ...] = ("front", "up", "down")

# Both in seconds. An Extractor takes 60 for each pointed dripstone, and longer on a busy server.
BETWEEN_LOOKS = 5.0
LONGEST_STANDSTILL = 180.0


def lava_tower(
    turtle: Turtle,
    x: int,
    y: int,
    z: int,
    foot: str = "cauldron",
    facing: Facing = "west",
    trapdoor: str = "copper_trapdoor",
    slab: str = "cut_copper_slab",
    dripstones: int = 0,
) -> str:
    """Builds a tower whose lava never runs out, over a cauldron or a tank that it fills, and comes home.

    That foot goes to this place, and its side that `facing` names has to be open. Trapdoors close the lava in, and lie
    flat until a person opens them. The turtle pours only after it has looked at the walls from inside, and fails if
    there is lava beside the tower at the end. With `dripstones`, the tower first makes that many pointed dripstones out
    of water, and the next tower takes five.
    """
    tower = _tower((x, y, z), foot, facing, trapdoor, slab)
    try:
        _take_parts(turtle, tower, with_water=dripstones > 0)
        for place, block in tower.items():
            if block.name != LAVA:
                _put(turtle, (x, y, z), tower, place)
            elif _what_is_wrong(turtle, tower, place) is not None:
                if dripstones:
                    _make_dripstones(turtle, (x, y, z), tower, dripstones)
                _pour(turtle, (x, y, z), tower, LAVA_BUCKET, block)
        unseen = _look_beside(turtle, (x, y, z), tower)
    except Exception:
        with suppress(CommandFailed, ScriptFailed):
            _bring_everything_home(turtle)
        raise
    _bring_everything_home(turtle)
    not_seen = f", but no way led to where it could look at {example('places', unseen)}" if unseen else ""
    return f"the tower at {written((x, y, z))} stands, and the turtle saw no lava beside it{not_seen}"


def preview(
    turtle: Turtle,
    x: int,
    y: int,
    z: int,
    foot: str = "cauldron",
    facing: Facing = "west",
    trapdoor: str = "copper_trapdoor",
    slab: str = "cut_copper_slab",
    **_: object,
) -> Preview:
    return Preview(places=_tower((x, y, z), foot, facing, trapdoor, slab))


def _tower(foot: Place, kind: str, facing: Facing, trapdoor: str, slab: str) -> Plan:
    """Its blocks, in the order that a turtle can place them."""
    x, y, z = foot
    return _walls(foot, trapdoor) | {
        (x, y + 3, z): Block(LAVA, {"level": 0}),
        (x, y + 4, z): Block(named(slab), {"type": "bottom"}),
        (x, y + 1, z): Block(EXTRACTOR, {"direction": "up"}),
        foot: Block(named(kind), {"facing": facing}),
    }


def _walls(foot: Place, trapdoor: str) -> Plan:
    """What has to stand before the lava goes in."""
    x, y, z = foot
    return {(x, y + 2, z): Block(DRIPSTONE)} | {
        (x + ahead_x, height, z + ahead_z): Block(named(trapdoor), {"facing": side, "half": "bottom"})
        for height in (y + 2, y + 3)
        for side, (ahead_x, _, ahead_z) in AHEAD.items()
    }


def _take_parts(turtle: Turtle, tower: Plan, with_water: bool) -> None:
    left = [block.name for place, block in tower.items() if _what_is_wrong(turtle, tower, place) is not None]
    parts = Counter(LAVA_BUCKET if name == LAVA else name for name in left)
    if with_water and LAVA in left:
        parts[WATER_BUCKET] = 1
    _bring_everything_home(turtle)
    storage = Storage(turtle)
    missing = parts - storage.counts(*parts)
    if missing:
        raise ScriptFailed(f"the storage lacks {', '.join(f'{count} {item}' for item, count in missing.items())}")
    for item, count in parts.items():
        if (got := storage.take(item, count)) != count:
            raise ScriptFailed(f"the storage gave {got} of {count} {item}")


def _bring_everything_home(turtle: Turtle) -> None:
    go_home(turtle)
    Storage(turtle).put_everything()


def _put(turtle: Turtle, foot: Place, tower: Plan, place: Place) -> None:
    """Puts in a block of the tower that is not there yet, and fails unless it came out as planned."""
    if _what_is_wrong(turtle, tower, place) is None:
        return
    if tower[place].name == EXTRACTOR:
        with suppress(CannotPlace):  # what is there instead shows on the map
            _place_extractor(turtle, foot)
    else:
        try_to_place(turtle, place, tower[place])
    _check(turtle, tower, place)


def _pour(turtle: Turtle, foot: Place, tower: Plan, bucket: str, fluid: Block) -> None:
    """Empties a bucket over the dripstone, once the turtle has seen from inside that all the walls stand."""
    x, y, z = foot
    place = x, y + 3, z
    go_to(turtle, x, y + 4, z)
    # Lava that is there already would be gone once the turtle goes in.
    if (there := turtle.inspectDown()).name != AIR.name:
        raise ScriptFailed(f"nothing was poured at {written(place)}, since there is {_told(there)}")

    started = time.time()
    go_to(turtle, *place)
    turtle.inspectDown()
    for _ in range(4):
        turtle.turnRight()
    closing = [beside for beside in around(place) if beside != (x, y + 4, z)]
    problems = [problem for beside in closing if (problem := _what_is_wrong(turtle, tower, beside, started))]
    if problems:
        raise ScriptFailed(f"nothing was poured at {written(place)}, since {' and '.join(problems)}")

    _use_above_the_dripstone(turtle, foot, bucket)
    _check(turtle, {place: fluid}, place)


def _make_dripstones(turtle: Turtle, foot: Place, tower: Plan, count: int) -> None:
    """Has the Extractor drop them into the turtle right below it, with water where the lava goes later."""
    x, y, z = foot
    _pour(turtle, foot, tower, WATER_BUCKET, WATER)
    _put(turtle, foot, tower, (x, y + 1, z))
    go_to(turtle, *foot)
    made, changed = 0, time.monotonic()
    while made < count:
        time.sleep(BETWEEN_LOOKS)
        turtle.inspect()  # what the turtle holds is only as new as its last command
        if turtle.count(POINTED_DRIPSTONE) > made:
            made, changed = turtle.count(POINTED_DRIPSTONE), time.monotonic()
        elif time.monotonic() - changed > LONGEST_STANDSTILL:
            raise ScriptFailed(f"the Extractor made {made} of {count} pointed dripstones, and then no more")
    _use_above_the_dripstone(turtle, foot, BUCKET)
    _check(turtle, {(x, y + 3, z): AIR}, (x, y + 3, z))


def _use_above_the_dripstone(turtle: Turtle, foot: Place, bucket: str) -> None:
    """Uses a bucket from right above the place, since it reaches no further. What counts is what the turtle sees then."""
    x, y, z = foot
    go_to(turtle, x, y + 4, z)
    _select(turtle, bucket)
    with suppress(CannotPlace):
        turtle.placeDown()


def _place_extractor(turtle: Turtle, foot: Place) -> None:
    # It only works if it is placed against the underside of the dripstone.
    go_to(turtle, *foot)
    _select(turtle, EXTRACTOR)
    turtle.placeUp()


def _select(turtle: Turtle, item: str) -> None:
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name == item:
            return turtle.select(slot)
    raise ScriptFailed(f"the turtle has no {item} left")


def _look_beside(turtle: Turtle, foot: Place, tower: Plan) -> list[Place]:
    """Fails if there is lava beside the finished tower, or if a wall is gone. Returns the places it could not look at."""
    x, y, z = foot
    beside = [
        (x + east, y + up, z + south)
        for up in range(4)
        for east, south in product((-1, 0, 1), repeat=2)
        if (east, south) != (0, 0)
    ]
    unseen = _look_at_all(turtle, beside)
    lava = [place for place in beside if (there := turtle.map.at(place)) is not None and there.name == LAVA]
    if lava:
        raise ScriptFailed(f"lava is beside the tower at {written(foot)}: {example(LAVA, lava)}")
    for place in tower:
        if place in beside and place not in unseen:
            _check(turtle, tower, place)
    return unseen


def _look_at_all(turtle: Turtle, places: list[Place]) -> list[Place]:
    """Goes where it sees these places, but never into lava, which that would destroy. Returns those no way led to."""
    started = time.time()
    bumped: set[Place] = set()

    def is_left(place: Place) -> bool:
        return place in places and turtle.map.at(place, started) is None

    def sees_more(position: Position) -> bool:
        return any(is_left(position.beside(side)) for side in SIDES)

    def may_enter(place: Place) -> bool:
        there = turtle.map.at(place)
        is_open = there is not None and there.is_open and there.name != LAVA
        return is_open and place not in bumped and turtle.may_enter(place)

    for look in (turtle.inspect, turtle.inspectUp, turtle.inspectDown):
        look()
    # The way is found anew after every step, since each one can bring lava into view.
    while way := find_nearest(turtle.position, sees_more, may_enter):
        try:
            turtle.move(way[0])
        except Blocked:  # by something that is no block, such as a player
            bumped.add(turtle.position.after(way[0]).place)
    return [place for place in places if is_left(place)]


def _check(turtle: Turtle, plan: Plan, place: Place) -> None:
    if (problem := _what_is_wrong(turtle, plan, place)) is not None:
        raise ScriptFailed(problem)


def _what_is_wrong(turtle: Turtle, plan: Plan, place: Place, since: float = 0) -> str | None:
    """How a place differs from a plan by what turtles saw since then, or None if its block is there as planned."""
    there, block = turtle.map.at(place, since), plan[place]
    if there is None:
        return f"no turtle has seen {block.name} at {written(place)}"
    if (there.name, block.name) == (LAVA_CAULDRON, CAULDRON):
        return None
    if there.name != block.name:
        return f"there is {there.name} at {written(place)} instead of {block.name}"
    if how := difference(turtle.map, plan, place):
        return f"there is {block.name} at {written(place)} {how}"
    return None


def _told(block: Block) -> str:
    return f"{block.name} {block.state}" if block.state else block.name
