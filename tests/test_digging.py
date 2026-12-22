"""The dig rules, and the scripts that dig, on a pretend turtle."""

from typing import Any

import pytest

from server.messages import Place, Position
from tests.conftest import ControlServer, FakeTurtle


def block(name: str, *tags: str) -> dict[str, Any]:
    return {"name": name, "state": {}, "tags": dict.fromkeys(tags, True)}


STONE = block("minecraft:stone", "minecraft:mineable/pickaxe")
CHEST = block("minecraft:chest", "turtle-gambit:peripheral", "c:chests")
IRON = block("minecraft:iron_ore", "c:ores", "c:ores/iron")
MITHRIL = block("irons_spellbooks:mithril_ore", "c:ores", "minecraft:incorrect_for_diamond_tool")
PLANKS = block("minecraft:oak_planks", "minecraft:mineable/axe")


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    await control_server.turtles("position", 7, 0, 64, 0, "north")


@pytest.mark.parametrize(("dig", "x", "y", "z"), [("dig", 0, 64, -1), ("digUp", 0, 65, 0), ("digDown", 0, 63, 0)])
async def test_a_dug_block_ends_up_in_the_turtle_and_leaves_the_map(
    control_server: ControlServer, turtle: FakeTurtle, dig: str, x: int, y: int, z: int
):
    turtle.blocks[x, y, z] = STONE
    dug = await control_server.turtles("send", 7, dig)
    assert dug.exit_code == 0, dug.text
    assert turtle.blocks == {}
    assert (await control_server.turtles("block", x, y, z)).text == "minecraft:air"
    assert "holds 1 minecraft:stone, 15 slots empty" in (await control_server.turtles("show", 7)).text


@pytest.mark.parametrize(
    "kept",
    [
        CHEST,
        block("computercraft:turtle_normal", "turtle-gambit:peripheral"),
        block("minecraft:ender_chest", "c:chests", "c:chests/ender"),
        block("minecraft:lava_cauldron", "minecraft:cauldrons"),
        block("xycraft_machines:extractor", "minecraft:mineable/pickaxe"),
        block("allthemodium:allthemodium_ore", "c:ores/allthemodium", "minecraft:incorrect_for_diamond_tool"),
    ],
    ids=lambda kept: kept["name"],
)
async def test_some_blocks_are_never_dug(control_server: ControlServer, turtle: FakeTurtle, kept: dict[str, Any]):
    turtle.blocks[0, 64, -1] = kept
    reason = f"no turtle digs {kept['name']}, and there is one at 0 64 -1"
    refused = await control_server.turtles("send", 7, "dig")
    assert (refused.text, refused.exit_code) == (reason, 1)

    control_server.write_script("digs", "def digs(turtle):\n    turtle.dig()\n")
    assert (await control_server.turtles("run", 7, "digs", "--wait")).text.endswith(reason)
    assert f"needs help: {reason}" in (await control_server.turtles("list")).text
    assert turtle.blocks == {(0, 64, -1): kept}


async def test_a_dig_looks_again_before_it_trusts_the_map(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[0, 64, -1] = STONE
    await control_server.turtles("send", 7, "inspect")
    turtle.blocks[0, 64, -1] = CHEST
    assert (await control_server.turtles("send", 7, "dig")).exit_code == 1
    assert turtle.blocks == {(0, 64, -1): CHEST}
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:chest"


async def test_the_config_file_adds_to_what_is_never_dug(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_rules('never_dig = ["minecraft:bookshelf", "#minecraft:logs"]')
    turtle.blocks |= {
        (0, 64, -1): block("minecraft:bookshelf"),
        (0, 65, 0): block("minecraft:oak_log", "minecraft:logs"),
        (0, 63, 0): CHEST,
        (1, 64, 0): STONE,
    }
    for dig in ("dig", "digUp", "digDown"):
        assert "no turtle digs" in (await control_server.turtles("send", 7, dig)).text
    await control_server.turtles("send", 7, "turnRight")
    assert (await control_server.turtles("send", 7, "dig")).exit_code == 0


async def test_a_turtle_without_a_pickaxe_breaks_nothing_that_needs_one(
    control_server: ControlServer, turtle: FakeTurtle
):
    await turtle.leave()
    turtle.tool = "minecraft:diamond_axe"
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    ore = IRON | {"tags": IRON["tags"] | {"minecraft:mineable/pickaxe": True}}
    turtle.blocks = {(0, 64, -1): ore, (0, 65, 0): PLANKS}
    refused = await control_server.turtles("send", 7, "dig")
    assert refused.text == "turtle 7 has no pickaxe, and would break minecraft:iron_ore at 0 64 -1 for nothing"
    assert (await control_server.turtles("send", 7, "digUp")).exit_code == 0
    assert turtle.blocks == {(0, 64, -1): ore}
    assert turtle.position == Position(0, 64, 0, "north")


async def test_turtles_dig_only_in_the_chunks_that_the_config_names(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_rules("dig_in_chunks = [[[-1, 0], [0, 1]], [[5, 5], [5, 5]]]")

    async def digs_at(x: int, z: int) -> bool:
        turtle.blocks = {(x, 64, z - 1): STONE}
        await control_server.turtles("position", 7, x, 64, z, "north")
        return (await control_server.turtles("send", 7, "dig")).exit_code == 0

    assert await digs_at(-16, 1)
    assert await digs_at(15, 32)
    assert not await digs_at(-17, 1)
    assert not await digs_at(16, 32)
    assert not await digs_at(0, 0)
    assert not await digs_at(0, 33)
    assert await digs_at(80, 81)
    assert not await digs_at(64, 81)


async def test_a_turtle_without_an_empty_slot_does_not_dig(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots = [{"name": "minecraft:dirt", "count": 64}] * 16
    turtle.blocks[0, 64, -1] = STONE
    refused = await control_server.turtles("send", 7, "dig")
    assert (refused.text, refused.exit_code) == ("turtle 7 has no empty slot left for what it would dig", 1)
    assert turtle.blocks == {(0, 64, -1): STONE}


async def test_there_has_to_be_something_to_dig(control_server: ControlServer, turtle: FakeTurtle):
    refused = await control_server.turtles("send", 7, "dig")
    assert (refused.text, refused.exit_code) == ("there is nothing to dig at 0 64 -1", 1)
    assert "dig" not in [command["action"] for command in turtle.seen]


async def test_a_dig_right_after_a_look_does_not_look_twice(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks |= {(0, 64, -z): STONE for z in range(2, 6)}
    control_server.write_script(
        "digs_on", "def digs_on(turtle):\n    for _ in range(4):\n        turtle.forward()\n        turtle.dig()\n"
    )
    dug = await control_server.turtles("run", 7, "digs_on", "--wait")
    assert dug.exit_code == 0, dug.text
    assert [command["action"] for command in turtle.seen][-8:] == ["forward", "dig"] * 4


def rock(x: range, y: range, z: range) -> dict[Place, dict[str, Any]]:
    """Solid stone, apart from where the turtle stands."""
    return {(a, b, c): STONE for a in x for b in y for c in z if (a, b, c) != (0, 64, 0)}


async def test_a_tunnel_is_dug_straight_ahead_and_the_turtle_comes_home(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks = rock(range(-2, 3), range(62, 67), range(-8, 1))
    before = set(turtle.blocks)
    dug = await control_server.turtles("run", 7, "tunnel", 6, "--wait")
    assert dug.exit_code == 0, dug.text
    assert before - set(turtle.blocks) == {(0, 64, -z) for z in range(1, 7)}
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_tunnel_goes_on_when_gravel_falls_into_it(control_server: ControlServer, turtle: FakeTurtle):
    gravel = block("minecraft:gravel", "minecraft:mineable/shovel")
    turtle.blocks = {(0, 64, -2): gravel}
    waiting_above = [gravel, gravel]

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        answer = turtle.obey(command)
        if command["action"] == "dig" and waiting_above:
            turtle.blocks[0, 64, -2] = waiting_above.pop()
        # Some falls in behind the turtle too, once it is past.
        if turtle.position == Position(0, 64, -4, "north"):
            turtle.blocks[0, 64, -3] = gravel
        return answer

    turtle.answers = obey
    dug = await control_server.turtles("run", 7, "tunnel", 4, "--wait")
    assert dug.exit_code == 0, dug.text
    assert turtle.slots[0] == {"name": "minecraft:gravel", "count": 4}
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_tunnel_that_meets_a_chest_stops_there_and_says_so(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = rock(range(-2, 3), range(62, 67), range(-8, 1)) | {(0, 64, -4): CHEST}
    failed = await control_server.turtles("run", 7, "tunnel", 6, "--wait")
    reason = "no turtle digs minecraft:chest, and there is one at 0 64 -4"
    assert failed.text.endswith(reason)
    assert f"0 64 -3 north, fuel 997, needs help: {reason}" in (await control_server.turtles("list")).text
    assert turtle.blocks[0, 64, -4] == CHEST


async def test_a_turtle_that_may_dig_goes_around_only_what_it_cannot_dig(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks = rock(range(-3, 4), range(61, 68), range(-9, 1)) | {(0, 64, -4): CHEST}
    there = await control_server.turtles("run", 7, "go_to", 0, 64, -8, "dig=true", "--wait")
    assert there.exit_code == 0, there.text
    assert turtle.position is not None
    assert turtle.position.place == (0, 64, -8)
    assert turtle.blocks[0, 64, -4] == CHEST
    # Straight ahead is 8 moves, and going around one block takes 2 more.
    assert turtle.fuel == 1000 - 10

    home = await control_server.turtles("run", 7, "go_home", "--wait")
    assert home.exit_code == 0, home.text


async def test_a_turtle_that_another_one_just_looked_at_can_turn(control_server: ControlServer, turtle: FakeTurtle):
    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 8, 0, 64, 1, "north")
    other.blocks[0, 64, 0] = block("computercraft:turtle_normal", "turtle-gambit:peripheral")
    await control_server.turtles("send", 8, "inspect")

    there = await control_server.turtles("run", 7, "go_to", -2, 64, 0, "dig=true", "--wait")
    assert there.exit_code == 0, there.text
    await other.leave()


async def test_a_place_that_cannot_be_dug_is_out_of_reach(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = rock(range(-3, 4), range(61, 68), range(-9, 1)) | {(0, 64, -4): CHEST}
    failed = await control_server.turtles("run", 7, "go_to", 0, 64, -4, "dig=true", "--wait")
    assert failed.text.endswith("the turtle cannot go to 0 64 -4, where there is minecraft:chest")


async def test_a_vein_is_dug_to_its_end_and_nothing_else_is(control_server: ControlServer, turtle: FakeTurtle):
    ground = rock(range(-5, 6), range(58, 72), range(-6, 6))
    # It starts above the turtle, turns every way, and touches itself again at the end.
    vein = [(0, 65, 0), (0, 66, 0), (1, 66, 0), (2, 66, 0), (2, 66, 1), (2, 65, 1), (2, 64, 1), (1, 64, 1), (0, 64, 1)]
    vein += [(0, 66, -1), (0, 67, -1), (-1, 67, -1)]
    turtle.blocks = ground | dict.fromkeys(vein, IRON)
    dug = await control_server.turtles("run", 7, "vein", "--wait")
    assert dug.exit_code == 0, dug.text
    assert turtle.blocks == {place: kept for place, kept in ground.items() if place not in vein}
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_vein_is_followed_past_ore_that_cannot_be_dug(control_server: ControlServer, turtle: FakeTurtle):
    ground = rock(range(-5, 6), range(58, 72), range(-6, 6)) | {(0, 64, -2): MITHRIL}
    vein = [(0, 64, -1), (0, 65, -1), (0, 65, -2), (0, 65, -3), (0, 64, -3)]
    turtle.blocks = ground | dict.fromkeys(vein, IRON)
    dug = await control_server.turtles("run", 7, "vein", "--wait")
    assert dug.exit_code == 0, dug.text
    assert dug.text.endswith("\nleft there: 1 irons_spellbooks:mithril_ore (one at 0 64 -2)")
    assert IRON not in turtle.blocks.values()
    assert turtle.blocks[0, 64, -2] == MITHRIL


async def test_a_vein_that_no_turtle_digs_is_not_called_missing(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(0, 64, -1): MITHRIL}
    failed = await control_server.turtles("run", 7, "vein", "--wait")
    assert failed.text.endswith(
        "no turtle digs the ore that touches this one, left there: 1 irons_spellbooks:mithril_ore (one at 0 64 -1)"
    )
    assert turtle.blocks == {(0, 64, -1): MITHRIL}


async def test_without_ore_beside_the_turtle_there_is_no_vein(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = rock(range(-2, 3), range(62, 67), range(-3, 3))
    failed = await control_server.turtles("run", 7, "vein", "--wait")
    assert failed.text.endswith("no ore touches the turtle")


async def test_a_turtle_with_its_last_slot_taken_parks_in_the_vein(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots = [{"name": "minecraft:dirt", "count": 64}] * 15 + [None]
    turtle.blocks = rock(range(-2, 3), range(62, 67), range(-8, 3)) | {(0, 64, -z): IRON for z in range(1, 5)}
    await control_server.turtles("run", 7, "vein", "--wait")
    assert "needs help: turtle 7 has no empty slot left" in (await control_server.turtles("list")).text
    assert list(turtle.blocks.values()).count(IRON) == 3


LAVA = block("minecraft:lava", "minecraft:replaceable") | {"state": {"level": 0}}
WATER = LAVA | {"name": "minecraft:water"}
OIL = {"name": "oritech:still_oil_block", "state": {"level": 0}, "tags": {}}
TRAPDOOR = block("minecraft:copper_trapdoor", "minecraft:trapdoors", "minecraft:mineable/pickaxe")
GRAVEL = block("minecraft:gravel", "c:gravels")
TORCH = block("minecraft:torch", "minecraft:wall_post_override")


# It works from two blocks above the lava, which a bucket does not reach, and goes on as if it had.
TAKES_LAVA_AWAY = """
from contextlib import suppress

from scripts.go_to import go_to
from server.script import CannotPlace


def takes_lava_away(turtle):
    go_to(turtle, 0, 63, -2)
    go_to(turtle, 0, 64, -2)
    with suppress(CannotPlace):
        turtle.placeDown()
    go_to(turtle, 0, 63, -1)
    turtle.digDown()
"""


async def test_no_turtle_digs_what_holds_lava_in_after_a_bucket_missed_it(
    control_server: ControlServer, turtle: FakeTurtle
):
    walls = {(1, 62, -2): TRAPDOOR, (-1, 62, -2): TRAPDOOR, (0, 62, -1): TRAPDOOR, (0, 62, -3): TRAPDOOR}
    tower = walls | {(0, 62, -2): LAVA, (0, 61, -2): STONE}
    turtle.blocks |= tower
    turtle.slots[0] = {"name": "minecraft:bucket", "count": 1}

    def misses(command: Any) -> dict[str, Any] | None:
        missed = command["action"] == "placeDown"
        return {"returned": [False, "Cannot place item here"]} if missed else turtle.obey(command)

    turtle.answers = misses
    control_server.write_script("takes_lava_away", TAKES_LAVA_AWAY)
    taken_down = await control_server.turtles("run", 7, "takes_lava_away", "--wait")
    assert "no turtle digs at 0 62 -1, since minecraft:lava at 0 62 -2 would run out" in taken_down.text
    assert turtle.blocks == tower


# The turtle stands in it, and digs a hole into it.
CAVE_FLOOR = {(x, 64, z): STONE for x in range(-5, 6) for z in range(-6, 6) if (x, z) not in ((0, 0), (0, -1))}


@pytest.mark.parametrize(
    ("around", "is_dug"),
    [
        ({(0, 65, -1): LAVA}, False),
        ({(1, 64, -1): LAVA}, False),
        ({(0, 64, -2): LAVA | {"state": {"level": 3}}}, False),
        ({(1, 64, -1): OIL}, False),
        ({(0, 65, -1): GRAVEL, (0, 66, -1): GRAVEL, (0, 67, -1): LAVA}, False),
        ({(0, 65, -1): GRAVEL, (-1, 65, -1): LAVA}, False),
        (CAVE_FLOOR | {(3, 65, -1): LAVA}, False),
        (CAVE_FLOOR | {(4, 65, -1): LAVA}, True),
        (CAVE_FLOOR | {(3, 65, -1): LAVA, (1, 65, -1): STONE, (1, 65, 0): STONE, (0, 65, -2): STONE}, True),
        ({(4, 65, -1): LAVA}, False),  # it falls on the way, and runs on from there
        ({(0, 63, -1): LAVA}, True),
        ({(0, 65, -1): STONE, (0, 66, -1): LAVA}, True),
        ({(1, 64, -1): WATER}, True),
        ({(1, 64, -1): block("minecraft:composter") | {"state": {"level": 4}}}, True),
    ],
    ids=[
        "lava on top",
        "lava beside it",
        "lava that runs",
        "oil",
        "lava on gravel",
        "lava beside gravel",
        "lava 3 blocks away in a cave",
        "lava 4 blocks away in a cave",
        "lava 3 blocks away behind a wall",
        "lava 4 blocks away in the air",
        "lava below",
        "lava on the block above",
        "water",
        "composter",
    ],
)
async def test_a_turtle_digs_only_where_no_lava_runs_out(
    control_server: ControlServer, turtle: FakeTurtle, around: dict[Place, dict[str, Any]], is_dug: bool
):
    await turtle.leave()
    turtle.other_tool = "advancedperipherals:geo_scanner"
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    turtle.blocks = {(0, 64, -1): STONE} | around
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    dug = await control_server.turtles("send", 7, "dig")
    assert ((0, 64, -1) not in turtle.blocks, dug.exit_code == 0) == (is_dug, is_dug), dug.text
    assert is_dug or "would run out" in dug.text


CLOSED = {(1, 63, 0): TRAPDOOR, (-1, 63, 0): TRAPDOOR, (0, 63, 1): STONE, (0, 63, -1): STONE, (0, 62, 0): STONE}


@pytest.mark.parametrize(
    ("hole", "bucket", "refusal"),
    [
        (CLOSED, "minecraft:lava_bucket", None),
        (CLOSED | {(1, 63, 0): TORCH}, "minecraft:lava_bucket", "it would run out at 1 63 0"),
        (CLOSED | {(0, 62, 0): WATER}, "minecraft:lava_bucket", "it would run out at 0 62 0"),
        (CLOSED | {(0, 62, 0): WATER}, "oritech:still_oil_bucket", "it would run out at 0 62 0"),
        (CLOSED | {(0, 62, 0): WATER}, "minecraft:water_bucket", None),
        (CLOSED | {(0, 63, 0): TORCH}, "minecraft:lava_bucket", "there is minecraft:torch"),
        (CLOSED | {(0, 63, 0): WATER}, "minecraft:lava_bucket", "there is minecraft:water"),
    ],
    ids=["closed", "torch", "no floor", "oil", "water", "not empty", "full of water"],
)
async def test_a_turtle_pours_lava_only_into_a_closed_hole(
    control_server: ControlServer,
    turtle: FakeTurtle,
    hole: dict[Place, dict[str, Any]],
    bucket: str,
    refusal: str | None,
):
    await turtle.leave()
    turtle.other_tool = "advancedperipherals:geo_scanner"
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    turtle.blocks = {**hole}
    turtle.slots[0] = {"name": bucket, "count": 1}
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    poured = await control_server.turtles("send", 7, "placeDown")
    if refusal is None:
        assert poured.exit_code == 0, poured.text
    else:
        assert poured.text == f"no turtle empties {bucket} at 0 63 0, since {refusal}"
        assert turtle.blocks == hole


LOOK_FROM_INSIDE = ("down", "turnRight", "turnRight", "turnRight", "turnRight", "up")


async def test_no_script_pours_lava_where_a_wall_is_gone_since_the_last_look(
    control_server: ControlServer, turtle: FakeTurtle
):
    async def pour() -> str:
        return (await control_server.turtles("run", 7, "pour", "--wait")).text.split("seconds: ")[-1]

    async def look_from_inside() -> None:
        for step in LOOK_FROM_INSIDE:
            assert (await control_server.turtles("send", 7, step)).exit_code == 0

    control_server.write_script("pour", "def pour(turtle):\n    turtle.select(1)\n    turtle.placeDown()\n")
    turtle.slots[0] = {"name": "minecraft:lava_bucket", "count": 1}
    turtle.blocks = {**CLOSED}
    await look_from_inside()
    await turtle.leave()
    await control_server.restart_minutes_later(1)
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    del turtle.blocks[1, 63, 0]
    refused = await pour()
    assert (0, 63, 0) not in turtle.blocks
    before, _, after = refused.partition(" has looked at ")
    assert before == "no turtle empties minecraft:lava_bucket at 0 63 0, since none"
    places, _, advice = after.partition(" in the last 60 seconds, so ")
    assert sorted(places.split(", ")) == ["-1 63 0", "0 62 0", "0 63 -1", "0 63 1", "1 63 0"]
    assert advice == "go into the place, turn around once, look down, and then pour from right above"

    await look_from_inside()
    assert await pour() == "no turtle empties minecraft:lava_bucket at 0 63 0, since it would run out at 1 63 0"
    assert (0, 63, 0) not in turtle.blocks

    turtle.blocks[1, 63, 0] = TRAPDOOR
    await look_from_inside()
    await pour()
    assert (0, 63, 0) in turtle.blocks


async def test_a_turtle_pours_no_lava_beside_itself(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots[0] = {"name": "minecraft:lava_bucket", "count": 1}
    for place in ("place", "placeUp"):
        refused = await control_server.turtles("send", 7, place)
        assert "0 64 0" in refused.text and "would run out at" in refused.text
    assert turtle.blocks == {}
