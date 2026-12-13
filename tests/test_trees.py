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


async def test_of_wide_trees_side_by_side_only_one_is_cut_and_replanted(
    control_server: ControlServer, turtle: FakeTurtle
):
    def trunk(x: int, z: int) -> dict[Place, dict[str, Any]]:
        return {(x + a, 64 + height, z + b): LOG for a in (0, 1) for b in (0, 1) for height in range(9)}

    next_one = trunk(0, -6)
    crown = {(x, y, z): LEAF for x in range(-3, 5) for y in range(69, 75) for z in range(-11, -2)}
    turtle.blocks = crown | trunk(0, -8) | next_one
    turtle.slots[0] = {"name": "minecraft:birch_sapling", "count": 4}
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -8, 2, "--wait")
    assert felled.exit_code == 0, felled.text
    assert {place for place, kept in turtle.blocks.items() if kept == LOG} == set(next_one)
    # The leaves that its trunk does not touch stay.
    assert not [
        place for place in turtle.blocks if place not in next_one and -1 <= place[0] <= 2 and -9 <= place[2] <= -6
    ]
    assert LEAF in turtle.blocks.values()
    assert [command["action"] for command in turtle.seen].count("placeDown") == 4


async def test_without_leaves_only_those_in_the_way_are_dug(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = birch(0, 64, -5)
    leaves = {place for place, kept in turtle.blocks.items() if kept == LEAF}
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "leaves=false", "--wait")
    assert felled.exit_code == 0, felled.text
    # The turtle climbs up beside the trunk, and comes down where it was.
    beside = {(0, 67, -4), (0, 68, -4), (0, 69, -4), (0, 70, -4), (0, 70, -5)}
    assert set(turtle.blocks) == leaves - beside


async def test_leaves_around_a_trunk_are_gone_through_and_a_fence_is_not(
    control_server: ControlServer, turtle: FakeTurtle
):
    around_it = {(x, y, z) for x in range(-2, 3) for y in range(64, 68) for z in range(-7, -2)}
    fence = {(x, 64, -1): PLANKS for x in range(-4, 5)}
    turtle.blocks = birch(0, 64, -5) | {place: LEAF for place in around_it if place[0] or place[2] != -5} | fence
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert felled.exit_code == 0, felled.text
    assert turtle.blocks == fence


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


async def test_a_wide_tree_is_planted_only_with_enough_saplings(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots[4] = {"name": "minecraft:spruce_sapling", "count": 3}
    failed = await control_server.turtles("run", 7, "plant_tree", 2, 64, -5, 2, "--wait")
    assert failed.text.endswith("a tree at 2 64 -5 takes 4 minecraft:spruce_sapling, and the turtle has fewer"), (
        failed.text
    )

    planted_below: list[Place] = []

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        if command["action"] == "placeDown" and turtle.position is not None:
            planted_below.append(turtle.position.beside("down"))
        return turtle.obey(command)

    turtle.answers = obey
    turtle.slots[9] = {"name": "minecraft:spruce_sapling", "count": 1}
    await control_server.turtles("send", 7, "detect")  # tells the control server what the turtle holds now
    planted = await control_server.turtles("run", 7, "plant_tree", 2, 64, -5, 2, "--wait")
    assert planted.exit_code == 0, planted.text
    assert sorted(planted_below) == [(2, 64, -5), (2, 64, -4), (3, 64, -5), (3, 64, -4)]


async def test_where_no_tree_stands_the_job_says_so(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(0, 64, -5): STONE}
    failed = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert failed.text.endswith("no tree stands at 0 64 -5, where there is minecraft:stone")
    assert turtle.blocks == {(0, 64, -5): STONE}
