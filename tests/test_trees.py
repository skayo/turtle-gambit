"""The script fell_tree, on a pretend turtle."""

import asyncio
import json
from typing import Any

import pytest

from server.messages import Place, Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import PLANKS, STONE, block
from tests.test_goals import goal_says
from tests.test_storage import Network, chest

LOG = block("minecraft:birch_log", "minecraft:logs", "minecraft:mineable/axe")
LEAF = block("minecraft:birch_leaves", "minecraft:leaves") | {"state": {"persistent": False}}
HEDGE = block("minecraft:oak_leaves", "minecraft:leaves") | {"state": {"persistent": True}}
SAPLING = {"name": "minecraft:birch_sapling"}


def birch(x: int, y: int, z: int) -> dict[Place, dict[str, Any]]:
    leaves = {
        (x + a, y + height, z + b): LEAF
        for height, reach in ((3, 2), (4, 2), (5, 1), (6, 1))
        for a in range(-reach, reach + 1)
        for b in range(-reach, reach + 1)
        if abs(a) + abs(b) < 2 * reach
    }
    return leaves | {(x, y + height, z): LOG for height in range(6)}


def wide_trunk(x: int, y: int, z: int) -> dict[Place, dict[str, Any]]:
    return {(x + a, y + height, z + b): LOG for a in (0, 1) for b in (0, 1) for height in range(9)}


async def cut_off_once(
    control_server: ControlServer, turtle: FakeTurtle, kept: dict[str, Any], count: int, *run: object
) -> None:
    """Starts a job, and cuts it off once this many blocks of a kind are there."""
    turtle.seconds_per_command = 0.01
    await control_server.turtles(*run)
    async with asyncio.timeout(20):
        while list(turtle.blocks.values()).count(kept) != count:
            await asyncio.sleep(0.001)
    await turtle.leave()
    await control_server.wait_for("was cut off|carries on with")
    turtle.seconds_per_command = 0
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")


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


async def test_a_job_tells_when_it_planted_no_new_tree(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = birch(0, 64, -5)
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert felled.exit_code == 0, felled.text
    assert felled.text.endswith("\nno new tree is planted, since the turtle has fewer than 1 minecraft:birch_sapling")
    assert turtle.blocks == {}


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
    next_one = wide_trunk(0, 64, -6)
    crown = {(x, y, z): LEAF for x in range(-3, 5) for y in range(69, 75) for z in range(-11, -2)}
    turtle.blocks = crown | wide_trunk(0, 64, -8) | next_one
    turtle.slots[0] = {"name": "minecraft:birch_sapling", "count": 4}
    felled = await control_server.turtles("run", 7, "fell_tree", 0, 64, -8, 2, "--wait")
    assert felled.exit_code == 0, felled.text
    assert {place for place, kept in turtle.blocks.items() if kept == LOG} == set(next_one)
    planted = {place for place, kept in turtle.blocks.items() if kept == SAPLING}
    assert planted == {(0, 64, -8), (0, 64, -7), (1, 64, -8), (1, 64, -7)}
    # The leaves that its trunk does not touch stay.
    around_it = {place for place in turtle.blocks if -1 <= place[0] <= 2 and -9 <= place[2] <= -6}
    assert around_it <= planted | set(next_one)
    assert LEAF in turtle.blocks.values()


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


@pytest.mark.parametrize("logs", [19, 18, 17, 2])
async def test_a_wide_tree_is_finished_wherever_its_felling_was_cut_off(
    control_server: ControlServer, turtle: FakeTurtle, logs: int
):
    turtle.blocks = wide_trunk(0, 64, -5)
    turtle.slots[0] = {"name": "minecraft:birch_sapling", "count": 4}
    fell = ("run", 7, "fell_tree", 0, 64, -5, 2, "leaves=false")
    await cut_off_once(control_server, turtle, LOG, logs, *fell)
    felled = await control_server.turtles(*fell, "--wait")
    assert felled.exit_code == 0, felled.text
    assert turtle.blocks == dict.fromkeys([(0, 64, -5), (0, 64, -4), (1, 64, -5), (1, 64, -4)], SAPLING)


async def test_a_wide_tree_is_planted_only_with_enough_saplings(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots[4] = {"name": "minecraft:spruce_sapling", "count": 3}
    failed = await control_server.turtles("run", 7, "plant_tree", 2, 64, -5, 2, "--wait")
    assert failed.text.endswith("a tree at 2 64 -5 takes 4 minecraft:spruce_sapling, and the turtle has fewer"), (
        failed.text
    )

    turtle.slots[9] = {"name": "minecraft:spruce_sapling", "count": 1}
    await control_server.turtles("send", 7, "detect")  # tells the control server what the turtle holds now
    planted = await control_server.turtles("run", 7, "plant_tree", 2, 64, -5, 2, "--wait")
    assert planted.exit_code == 0, planted.text
    assert sorted(turtle.blocks) == [(2, 64, -5), (2, 64, -4), (3, 64, -5), (3, 64, -4)]


async def test_planting_a_wide_tree_goes_on_where_it_was_cut_off(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots[0] = {"name": "minecraft:birch_sapling", "count": 8}
    await control_server.turtles("send", 7, "detect")  # tells the control server what the turtle holds now
    plant = ("run", 7, "plant_tree", 0, 64, -5, 2, "minecraft:birch_sapling")
    await cut_off_once(control_server, turtle, SAPLING, 2, *plant)
    planted = await control_server.turtles(*plant, "--wait")
    assert planted.exit_code == 0, planted.text
    assert turtle.blocks == dict.fromkeys([(0, 64, -5), (0, 64, -4), (1, 64, -5), (1, 64, -4)], SAPLING)
    assert turtle.slots[0] == {"name": "minecraft:birch_sapling", "count": 4}


async def test_where_no_tree_stands_the_job_says_so(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(0, 64, -5): STONE}
    failed = await control_server.turtles("run", 7, "fell_tree", 0, 64, -5, "--wait")
    assert failed.text.endswith("no tree stands at 0 64 -5, where there is minecraft:stone")
    assert turtle.blocks == {(0, 64, -5): STONE}


@pytest.fixture
async def feller(control_server: ControlServer, turtle: FakeTurtle) -> FakeTurtle:
    """A turtle with an axe and saplings."""
    await turtle.leave()
    turtle.tool = "minecraft:diamond_axe"
    turtle.slots[0] = {"name": "minecraft:birch_sapling", "count": 8}
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    return turtle


async def test_a_round_cuts_what_has_grown_plants_where_nothing_stands_and_ends_at_home(
    control_server: ControlServer, feller: FakeTurtle
):
    grown, growing, gone, blocked = [(0, 64, -5), (0, 64, -10), (0, 64, -15), (0, 64, -20)]
    feller.blocks = birch(*grown) | {growing: SAPLING, gone: LEAF, blocked: STONE}
    done = await control_server.turtles("run", 7, "tend_trees", *given(grown, growing, gone, blocked), "--wait")
    assert done.exit_code == 0, done.text
    assert done.text.endswith("\nno tree stands where there is 1 minecraft:stone (one at 0 64 -20)")
    assert feller.blocks == {grown: SAPLING, growing: SAPLING, gone: SAPLING, blocked: STONE}
    assert feller.position == Position(0, 64, 0, "north")


async def test_a_round_plants_the_rest_of_a_tree_whose_planting_was_cut_off(
    control_server: ControlServer, feller: FakeTurtle
):
    tend = ("run", 7, "tend_trees", *given((0, 64, -5)), 2)
    await cut_off_once(control_server, feller, SAPLING, 2, *tend)
    done = await control_server.turtles(*tend, "--wait")
    assert done.exit_code == 0, done.text
    assert feller.blocks == dict.fromkeys([(0, 64, -5), (0, 64, -4), (1, 64, -5), (1, 64, -4)], SAPLING)
    assert feller.slots[0] == {"name": "minecraft:birch_sapling", "count": 4}


async def test_a_turtle_comes_home_before_it_says_what_it_is_short_of(
    control_server: ControlServer, feller: FakeTurtle
):
    feller.slots[0] = {"name": "minecraft:birch_sapling", "count": 1}
    first, second = (0, 64, -5), (0, 64, -10)
    feller.blocks = birch(*first) | birch(*second)
    failed = await control_server.turtles("run", 7, "tend_trees", *given(first, second), "--wait")
    assert failed.text.endswith(
        "a tree takes 1 minecraft:birch_sapling and 3 empty slots, and the turtle has 0 and 14"
    ), failed.text
    assert feller.position == Position(0, 64, 0, "north")
    assert feller.blocks == {first: SAPLING} | birch(*second)


async def test_a_round_puts_the_wood_into_the_storage_and_keeps_the_saplings(
    control_server: ControlServer, feller: FakeTurtle
):
    wood = chest()
    feller.answers = Network(feller, {"minecraft:chest_0": wood})
    # Only the slots that the first tree needs are empty, and the second one needs them again.
    feller.slots[1:13] = [{"name": "minecraft:dirt", "count": 64}] * 12
    first, second = (0, 64, -5), (0, 64, -10)
    feller.blocks = birch(*first) | birch(*second)
    done = await control_server.turtles("run", 7, "tend_trees", *given(first, second), "--wait")
    assert done.exit_code == 0, done.text
    assert feller.blocks == {first: SAPLING, second: SAPLING}
    assert feller.slots == [{"name": "minecraft:birch_sapling", "count": 6}, *[None] * 15]
    assert {"name": "minecraft:birch_log", "count": 12} in wood


async def test_a_round_goes_on_with_a_tree_after_a_trip_home_with_full_slots(
    control_server: ControlServer, feller: FakeTurtle
):
    network = Network(feller, {"minecraft:chest_0": chest()})
    tree = (0, 64, -5)
    feller.blocks = birch(*tree)
    berries = {"name": "rootsclassic:whitecurrant", "count": 64}
    has_filled_up = False

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal has_filled_up
        if not has_filled_up and feller.blocks.get((0, 68, -5)) != LOG:
            has_filled_up = True
            feller.slots = [stack or berries for stack in feller.slots]
        return network(command)

    feller.answers = obey
    done = await control_server.turtles("run", 7, "tend_trees", *given(tree), "--wait")
    assert done.exit_code == 0, done.text
    assert has_filled_up
    assert feller.blocks == {tree: SAPLING}
    assert network.held()["rootsclassic:whitecurrant"] > 0
    assert network.held()["minecraft:birch_log"] == 6


async def test_a_turtle_first_burns_the_fuel_that_a_person_gave_it(control_server: ControlServer, feller: FakeTurtle):
    feller.fuel = 3
    feller.slots[4] = {"name": "minecraft:lava_bucket", "count": 1}

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        if command["action"] == "refuel":
            feller.fuel += 1000
            feller.slots[4] = {"name": "minecraft:bucket", "count": 1}
        return feller.obey(command)

    feller.answers = obey
    tree = (0, 64, -5)
    feller.blocks = birch(*tree)
    done = await control_server.turtles("run", 7, "tend_trees", *given(tree), "--wait")
    assert done.exit_code == 0, done.text
    assert feller.blocks == {tree: SAPLING}


async def test_a_farm_goes_around_again_once_the_trees_had_time_to_grow(
    control_server: ControlServer, feller: FakeTurtle
):
    first, second = (0, 64, -5), (0, 64, -10)
    feller.blocks = birch(*first) | {second: SAPLING}
    await control_server.turtles("goal", "tree_farm", *given(first, second))
    await goal_says(control_server, "1 job done, waiting for the trees to grow")
    assert feller.blocks == {first: SAPLING, second: SAPLING}

    feller.blocks = {first: SAPLING} | birch(*second)
    await feller.leave()
    await control_server.restart_minutes_later(9)
    await feller.connect()
    await asyncio.sleep(2)
    await goal_says(control_server, "1 job done, waiting for the trees to grow")
    await feller.leave()
    await control_server.restart_minutes_later(1)
    await feller.connect()
    await goal_says(control_server, "2 jobs done, waiting for the trees to grow")
    assert feller.blocks == {first: SAPLING, second: SAPLING}


async def test_a_farm_finishes_a_tree_right_after_the_turtle_was_emptied(
    control_server: ControlServer, feller: FakeTurtle
):
    tree = (0, 64, -5)
    feller.blocks = birch(*tree)
    dirt = {"name": "minecraft:dirt", "count": 64}

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        if LOG not in [feller.blocks.get((0, 69, -5)), None]:
            feller.slots[1:] = [dirt] * 15
        return feller.obey(command)

    feller.answers = obey
    await control_server.turtles("goal", "tree_farm", *given(tree))
    await control_server.wait_for("needs help: a tree takes 1 minecraft:birch_sapling and 3 empty slots, .* 8 and 0")
    assert feller.position == Position(0, 64, 0, "north")
    assert feller.blocks[tree] == LOG

    feller.answers = feller.obey
    feller.slots[1:] = [None] * 15
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "1 job done, 2 failed, waiting for the trees to grow")
    assert feller.blocks == {tree: SAPLING}


def given(*trees: Place) -> tuple[str, str]:
    return json.dumps(trees), "sapling=minecraft:birch_sapling"
