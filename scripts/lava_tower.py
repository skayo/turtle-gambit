import time
from collections import Counter

from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.place_block import place_block
from scripts.recipes import named
from scripts.storage import Storage
from server.messages import AHEAD, Block, Facing, Place, written
from server.plan import Plan
from server.script import Preview, ScriptFailed, Turtle

EXTRACTOR, DRIPSTONE = "xycraft_machines:extractor", "minecraft:dripstone_block"
LAVA, LAVA_BUCKET = "minecraft:lava", "minecraft:lava_bucket"
WATER_BUCKET, BUCKET = "minecraft:water_bucket", "minecraft:bucket"
CAULDRON, LAVA_CAULDRON = "minecraft:cauldron", "minecraft:lava_cauldron"
POINTED_DRIPSTONE = "minecraft:pointed_dripstone"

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
    flat until a person opens them. With `dripstones`, the tower first makes that many pointed dripstones out of water,
    and the next tower takes five.
    """
    walls = _walls((x, y, z), trapdoor)
    tower = _tower((x, y, z), foot, facing, trapdoor, slab)
    _take_parts(turtle, tower, with_water=dripstones > 0)
    for place, block in tower.items():
        if _is_there(turtle, place, block):
            continue
        if block.name == LAVA:
            gaps = [gap for gap in walls if not _is_there(turtle, gap, walls[gap])]
            if gaps:
                raise ScriptFailed(f"the lava would run out at {', '.join(map(written, gaps))}")
            if dripstones:
                _make_dripstones(turtle, (x, y, z), dripstones)
            _use_above_the_dripstone(turtle, (x, y, z), LAVA_BUCKET)
        elif block.name == EXTRACTOR:
            _place_extractor(turtle, (x, y, z))
        else:
            place_block(turtle, place, block)
        if not _is_there(turtle, place, block):
            raise ScriptFailed(f"{block.name} did not go in at {written(place)}")
    go_home(turtle)
    Storage(turtle).put_everything()
    return f"the tower at {written((x, y, z))} stands"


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
        (x, y + 3, z): Block(LAVA),
        (x, y + 4, z): Block(named(slab), {"type": "bottom"}),
        (x, y + 1, z): Block(EXTRACTOR),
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
    left = [block.name for place, block in tower.items() if not _is_there(turtle, place, block)]
    parts = Counter(LAVA_BUCKET if name == LAVA else name for name in left)
    if with_water and LAVA in left:
        parts[WATER_BUCKET] = 1
    go_home(turtle)
    storage = Storage(turtle)
    storage.put_everything()
    missing = parts - storage.counts(*parts)
    if missing:
        raise ScriptFailed(f"the storage lacks {', '.join(f'{count} {item}' for item, count in missing.items())}")
    for item, count in parts.items():
        storage.take(item, count)


def _make_dripstones(turtle: Turtle, foot: Place, count: int) -> None:
    """Has the Extractor drop them into the turtle right below it, with water where the lava goes later."""
    _use_above_the_dripstone(turtle, foot, WATER_BUCKET)
    _place_extractor(turtle, foot)
    made, changed = 0, time.monotonic()
    while made < count:
        time.sleep(BETWEEN_LOOKS)
        turtle.inspect()  # what the turtle holds is only as new as its last command
        if turtle.count(POINTED_DRIPSTONE) > made:
            made, changed = turtle.count(POINTED_DRIPSTONE), time.monotonic()
        elif time.monotonic() - changed > LONGEST_STANDSTILL:
            raise ScriptFailed(f"the Extractor made {made} of {count} pointed dripstones, and then no more")
    _use_above_the_dripstone(turtle, foot, BUCKET)


def _use_above_the_dripstone(turtle: Turtle, foot: Place, bucket: str) -> None:
    x, y, z = foot
    go_to(turtle, x, y + 4, z)
    _select(turtle, bucket)
    turtle.placeDown()


def _place_extractor(turtle: Turtle, foot: Place) -> None:
    # It only works if it is placed against the underside of the dripstone.
    go_to(turtle, *foot)
    _select(turtle, EXTRACTOR)
    turtle.placeUp()


def _select(turtle: Turtle, item: str) -> None:
    turtle.select(next(slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == item))


def _is_there(turtle: Turtle, place: Place, block: Block) -> bool:
    there = turtle.map.at(place)
    return there is not None and (there.name == block.name or (there.name, block.name) == (LAVA_CAULDRON, CAULDRON))
