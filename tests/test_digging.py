"""The dig rules, on a pretend turtle."""

from typing import Any

import pytest

from tests.conftest import ControlServer, FakeTurtle


def block(name: str, *tags: str) -> dict[str, Any]:
    return {"name": name, "state": {}, "tags": dict.fromkeys(tags, True)}


STONE = block("minecraft:stone", "minecraft:mineable/pickaxe")
CHEST = block("minecraft:chest", "turtle-gambit:peripheral", "c:chests")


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
    await turtle.leave()
    await control_server.stop()
    with (control_server.home / "config.toml").open("a") as config:
        config.write('never_dig = ["minecraft:bookshelf", "#minecraft:logs"]\n')
    await control_server.start()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")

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
