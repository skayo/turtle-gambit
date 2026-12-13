"""The script fell_tree, on a pretend turtle."""

import asyncio
from typing import Any

import pytest

from server.messages import Place
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import PLANKS, STONE, block

LOG = block("minecraft:birch_log", "minecraft:logs", "minecraft:mineable/axe")
LEAF = block("minecraft:birch_leaves", "minecraft:leaves") | {"state": {"persistent": False}}
HEDGE = block("minecraft:oak_leaves", "minecraft:leaves") | {"state": {"persistent": True}}


def birch(x: int, y: int, z: int) -> dict[Place, dict[str, Any]]:
    leaves = {
        (x + a, y + height, z + b): LEAF
        for height, reach in ((3, 2), (4, 2), (5, 1), (6, 1))
        for a in range(-reach, reach + 1)
        for b in range(-reach, reach + 1)
        if abs(a) + abs(b) < 2 * reach
    }
    return leaves | {(x, y + height, z): LOG for height in range(6)}


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    await control_server.turtles("position", 7, 0, 64, 0, "north")


async def test_a_tree_is_cut_with_its_leaves_and_nothing_else_is(control_server: ControlServer, turtle: FakeTurtle):
    around_it = birch(5, 64, -5) | {(-1, 67, -5): HEDGE, (1, 64, -5): PLANKS, (1, 65, -5): PLANKS}
    turtle.blocks = birch(0, 64, -5) | around_it
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert felled.exit_code == 0, felled.text
    assert turtle.blocks == around_it
    assert turtle.position is not None
    assert turtle.position.place == (0, 64, -4)


async def test_the_trees_close_by_keep_their_trunks_until_it_is_their_turn(
    control_server: ControlServer, turtle: FakeTurtle
):
    others = [(3, 64, -8), (-3, 64, -8), (0, 64, -11), (0, 64, -5)]
    turtle.blocks = birch(0, 64, -8)
    for other in others:
        turtle.blocks |= birch(*other)
    trunks = {(x, y + height, z) for x, y, z in others for height in range(6)}
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -8, "--wait")
    assert felled.exit_code == 0, felled.text
    assert {place for place, kept in turtle.blocks.items() if kept == LOG} == trunks
    for other in others:
        felled = await control_server.turtles("run", 7, "fell_tree", *other, "--wait")
        assert felled.exit_code == 0, felled.text
    assert turtle.blocks == {}


async def test_a_tree_that_grew_back_is_cut_again(control_server: ControlServer, turtle: FakeTurtle):
    for _ in range(2):
        turtle.blocks = birch(0, 64, -5)
        felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
        assert felled.exit_code == 0, felled.text
        assert turtle.blocks == {}


@pytest.mark.parametrize("commands", [10, 60, 120, 160])
async def test_no_log_is_left_after_a_job_that_was_cut_off_is_started_again(
    control_server: ControlServer, turtle: FakeTurtle, commands: int
):
    turtle.blocks = birch(0, 64, -5)
    turtle.seconds_per_command = 0.002
    await control_server.turtles("run", 7, "fell_tree", 0, 64, -5)
    async with asyncio.timeout(20):
        while len(turtle.seen) < commands:
            await asyncio.sleep(0.001)
    await turtle.leave()
    assert LOG in turtle.blocks.values()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")

    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert felled.exit_code == 0, felled.text
    assert LOG not in turtle.blocks.values()


async def test_where_no_tree_stands_the_job_says_so(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(0, 64, -5): STONE}
    failed = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert failed.text.endswith("no tree stands at 0 64 -5, where there is minecraft:stone")
    assert turtle.blocks == {(0, 64, -5): STONE}
