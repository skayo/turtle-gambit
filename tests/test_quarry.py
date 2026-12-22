"""The quarry, on a pretend turtle over a small piece of ground."""

import asyncio
import re
from itertools import pairwise
from typing import Any

import pytest

from scripts.quarry import rows
from server.fleet import MOVES
from server.messages import Place, Position
from server.way import distance
from tests.conftest import Command, ControlServer, FakeTurtle
from tests.test_digging import CHEST, STONE, block
from tests.test_goals import goal_says
from tests.test_previews import shown_digs
from tests.test_storage import Network, chest, run, stack

GROUND = {(x, y, z): STONE for x in range(-4, 9) for y in range(40, 63) for z in range(-12, 2)}
HOME = Position(0, 64, 0, "north")
BASE = """
[mines.hill]
corners = [[-2, -9], [5, -3]]
top = 51
shafts = [[0, -3]]
"""
AREA = (-2, -9, 5, -3)
SHAFT: set[Place] = {(0, y, -3) for y in range(45, 63)}
ROCK = {(x, y, z) for x in range(-2, 6) for y in (49, 50, 51, 45, 46, 47) for z in range(-9, -2)} | SHAFT


@pytest.fixture
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """The storage at the turtle's home."""
    control_server.write_base(BASE)
    turtle.blocks = dict(GROUND)
    turtle.slots = [None] * 5  # so that it has to make several trips
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64))})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


def dug(turtle: FakeTurtle) -> set[Place]:
    return set(GROUND) - set(turtle.blocks)


def assert_dug_out(turtle: FakeTurtle, *kept: Place) -> None:
    """Asserts that only the rock is gone, apart from a block or two where the turtle went straight to a lower height."""
    assert ROCK - {*kept, (0, 48, -3)} <= dug(turtle)
    assert len(dug(turtle) - ROCK) <= 2, dug(turtle) - ROCK


@pytest.mark.parametrize("shaft", [(0, -3), (5, -9), (-2, -9)])
def test_the_rows_cover_the_area_in_single_steps_from_the_corner_nearest_to_the_shaft(shaft: tuple[int, int]):
    places = list(rows(5, -3, -2, -9, 50, shaft))
    assert sorted(places) == [(x, 50, z) for x in range(-2, 6) for z in range(-9, -2)]
    assert all(distance(place, following) == 1 for place, following in pairwise(places))
    corners = [(x, 50, z) for x in (-2, 5) for z in (-9, -3)]
    assert places[0] == min(corners, key=lambda corner: distance(corner, (shaft[0], 50, shaft[1])))


async def test_the_quarry_goal_brings_every_block_home_whatever_cuts_it_off(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    turtle.seconds_per_command = 0.002
    await control_server.turtles("goal", "quarry", "hill", "[50,46]")
    for blocks in (100, 200):
        async with asyncio.timeout(60):
            while len(dug(turtle)) < blocks:
                await asyncio.sleep(0.01)
        await control_server.crash()
        await control_server.start()
        await turtle.leave()
        await turtle.connect()
        await control_server.wait_for("turtle 7, online")
    turtle.seconds_per_command = 0
    await goal_says(control_server, "2 jobs done, done at", seconds=60)
    assert_dug_out(turtle)
    assert turtle.position == HOME
    assert network.held()["minecraft:stone"] == len(dug(turtle))


async def test_the_map_shows_ahead_what_a_quarry_digs_besides_its_shaft(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    ahead = await shown_digs(control_server, "quarry", *AREA, 50)
    done = await control_server.turtles("run", 7, "quarry", *AREA, 50, "--wait")
    assert done.exit_code == 0, done.text
    assert ahead - dug(turtle) == set()
    assert dug(turtle) - ahead == {place for place in SHAFT if place[1] > 51}


async def test_a_quarry_tells_what_stays(control_server: ControlServer, turtle: FakeTurtle, network: Network):
    somewhere: Place = (3, 50, -6)
    turtle.blocks[-2, 49, -9] = CHEST

    def obey(command: Command) -> dict[str, Any] | None:
        """A player stands in one place as soon as it is dug."""
        if turtle.position and command["action"] in MOVES and somewhere not in turtle.blocks:
            after = turtle.position.after(command["action"])
            if after.place == somewhere:
                return {"returned": [False, "Movement obstructed"]}
        return network(command)

    turtle.answers = obey
    told = await run(control_server, "quarry", *AREA, 50)
    left = {(-2, 49, -9), (3, 49, -6)}
    assert left == {place for place in ROCK if place[1] >= 49} & set(turtle.blocks)
    assert told == "left there: 1 unseen (one at 3 49 -6), 1 minecraft:chest (one at -2 49 -9)"


async def test_without_heights_the_quarry_starts_right_at_the_top_of_the_mine(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    # What is below cannot be dug, which ends the goal.
    bedrock = block("minecraft:bedrock")
    turtle.blocks |= {(x, y, z): bedrock for x in range(-12, 16) for y in range(-64, 46) for z in range(-20, 8)}
    await control_server.turtles("goal", "quarry", "hill")
    async with asyncio.timeout(30):
        while "y=47" not in (jobs := (await control_server.turtles("jobs")).text):
            await asyncio.sleep(0.05)
    assert re.findall(r"y=(\d+)", jobs) == ["47", "50"]


async def test_a_quarry_with_a_full_storage_waits_at_home_until_there_is_room(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.containers["minecraft:chest_0"] = chest(stack("coal", 64), size=2)
    full = await control_server.turtles("run", 7, "quarry", *AREA, 50, "--wait")
    assert full.text.endswith("the storage has no room left for minecraft:stone")
    assert turtle.position == HOME

    network.containers["minecraft:chest_1"] = chest()
    for y in (50, 46):
        done = await control_server.turtles("run", 7, "quarry", *AREA, y, "--wait")
        assert done.exit_code == 0, done.text
    assert_dug_out(turtle)


async def test_a_quarry_low_on_fuel_goes_on_for_as_long_as_it_lasts_and_burns_what_it_is_given(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.containers["minecraft:chest_0"] = chest()
    turtle.fuel = 160
    tired = await control_server.turtles("run", 7, "quarry", *AREA, 50, "--wait")
    assert re.search(
        r"the storage has no coal left, and going to .* and then home takes \d+ fuel, and the turtle has \d+$",
        tired.text,
    ), tired.text
    assert turtle.position == HOME
    # That is too little for another trip, which takes 17 moves each way.
    assert turtle.fuel < 40
    assert 0 < len(dug(turtle)) == network.held()["minecraft:stone"]

    turtle.slots[4] = stack("lava_bucket", 1)
    done = await control_server.turtles("run", 7, "quarry", *AREA, 50, "--wait")
    assert done.exit_code == 0, done.text
    assert {place for place in ROCK if 49 <= place[1] <= 51} <= dug(turtle)
    assert turtle.position == HOME
    assert network.held()["minecraft:bucket"] == 1


async def test_a_quarry_goes_around_what_no_turtle_digs(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    # One in the way, one above it, and one below it.
    kept: set[Place] = {(2, 50, -5), (3, 51, -7), (-1, 45, -6)}
    turtle.blocks |= dict.fromkeys(kept, CHEST)
    for y in (50, 46):
        done = await control_server.turtles("run", 7, "quarry", *AREA, y, "--wait")
        assert done.exit_code == 0, done.text
    # It never stands where the first one is, and takes what is above and below there only if that is on its way around.
    assert kept <= ROCK - dug(turtle)
    assert_dug_out(turtle, *kept, (2, 51, -5), (2, 49, -5))
    assert turtle.position == HOME


async def test_a_quarry_comes_back_to_where_someone_stood_in_its_way(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    player: Place = (3, 50, -6)
    tries = 0

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal tries
        before = turtle.position
        if before and command["action"] in MOVES and before.after(command["action"]).place == player != before.place:
            tries += player not in turtle.blocks
            if tries == 1:
                return {"returned": [False, "Movement obstructed"]}
        return network(command)

    turtle.answers = obey
    done = await control_server.turtles("run", 7, "quarry", *AREA, 50, "--wait")
    assert done.exit_code == 0, done.text
    assert {place for place in ROCK if 49 <= place[1] <= 51} <= dug(turtle)
    assert turtle.position == HOME
