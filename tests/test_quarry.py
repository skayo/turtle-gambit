"""The quarry, on a pretend turtle over a small piece of ground."""

import asyncio
from collections import Counter
from itertools import pairwise
from typing import Any

import pytest

from scripts.quarry import rows
from server.messages import Place, Position
from server.way import distance
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import CHEST, STONE
from tests.test_previews import shown_digs

GROUND = {(x, y, z): STONE for x in range(-4, 9) for y in range(40, 63) for z in range(-12, 2)}
HOME = Position(0, 64, 0, "north")
CHESTS: list[Place] = [(2, 63, 1), (4, 63, 1)]
QUARRY = (-2, -9, 5, -3, "[50,46]", 0, -3, "[[2,63,1],[4,63,1]]")
SHAFT: set[Place] = {(0, y, -3) for y in range(45, 63)}
ROCK = {(x, y, z) for x in range(-2, 6) for y in (49, 50, 51, 45, 46, 47) for z in range(-9, -2)} | SHAFT


class Chests:
    """Makes room for a number of stacks in each chest, and lets the pretend turtle drop into them and burn fuel."""

    def __init__(self, turtle: FakeTurtle):
        self.stacks: dict[Place, list[dict[str, Any]]] = {chest: [] for chest in CHESTS}
        self.room = 27
        self._turtle = turtle
        self._selected = 1
        turtle.answers = self._obey

    @property
    def counts(self) -> Counter[str]:
        counts: Counter[str] = Counter()
        for stacks in self.stacks.values():
            for stack in stacks:
                counts[stack["name"]] += stack["count"]
        return counts

    def _obey(self, command: dict[str, Any]) -> dict[str, Any] | None:
        slots, slot = self._turtle.slots, self._selected - 1
        stack = slots[slot]
        match command["action"]:
            case "getFuelLimit":
                return {"returned": [20000]}
            case "select":
                self._selected = command["arguments"][0]
            case "refuel":
                assert stack and stack["name"] in ("minecraft:coal", "minecraft:lava_bucket")
                is_lava = stack["name"] == "minecraft:lava_bucket"
                self._turtle.fuel += 1000 if is_lava else 80 * stack["count"]
                slots[slot] = {"name": "minecraft:bucket", "count": 1} if is_lava else None
            case "dropDown":
                assert stack and self._turtle.position
                stacks = self.stacks[self._turtle.position.beside("down")]
                if len(stacks) >= self.room:
                    return {"returned": [False, "No space for items"]}
                stacks.append(stack)
                slots[slot] = None
            case _:
                return self._turtle.obey(command)
        return {"returned": [True]}


@pytest.fixture
async def chests(control_server: ControlServer, turtle: FakeTurtle) -> Chests:
    turtle.blocks = GROUND | dict.fromkeys(CHESTS, CHEST)
    turtle.slots = [None] * 5  # so that it has to make several trips
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return Chests(turtle)


def dug(turtle: FakeTurtle) -> set[Place]:
    return set(GROUND) - set(turtle.blocks)


@pytest.mark.parametrize("shaft", [(0, -3), (5, -9), (-2, -9)])
def test_the_rows_cover_the_area_in_single_steps_from_the_corner_nearest_to_the_shaft(shaft: tuple[int, int]):
    places = list(rows(5, -3, -2, -9, 50, *shaft))
    assert sorted(places) == [(x, 50, z) for x in range(-2, 6) for z in range(-9, -2)]
    assert all(distance(place, following) == 1 for place, following in pairwise(places))
    corners = [(x, 50, z) for x in (-2, 5) for z in (-9, -3)]
    assert places[0] == min(corners, key=lambda corner: distance(corner, (shaft[0], 50, shaft[1])))


async def test_a_quarry_takes_every_block_to_the_chests_and_comes_home(
    control_server: ControlServer, turtle: FakeTurtle, chests: Chests
):
    done = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == ROCK
    assert chests.counts == {"minecraft:stone": len(ROCK)}
    assert turtle.position == HOME
    assert [command["action"] for command in turtle.seen].count("dropDown") > 5


async def test_the_map_shows_ahead_what_a_quarry_digs_besides_its_shaft(
    control_server: ControlServer, turtle: FakeTurtle, chests: Chests
):
    ahead = await shown_digs(control_server, "quarry", *QUARRY)
    await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert ahead - dug(turtle) == set()
    assert dug(turtle) - ahead < SHAFT


async def test_a_quarry_goes_on_where_it_was_cut_off(control_server: ControlServer, turtle: FakeTurtle, chests: Chests):
    for blocks in (100, 200):
        await control_server.turtles("run", 7, "quarry", *QUARRY)
        async with asyncio.timeout(60):
            while len(dug(turtle)) < blocks:
                await asyncio.sleep(0.01)
        await control_server.crash()
        await control_server.start()
        await turtle.leave()
        await turtle.connect()
        await control_server.wait_for("turtle 7, online")
    done = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == ROCK
    assert chests.counts == {"minecraft:stone": len(ROCK)}


async def test_a_quarry_with_full_chests_waits_at_home_until_there_is_room(
    control_server: ControlServer, turtle: FakeTurtle, chests: Chests
):
    chests.room = 1
    full = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert full.text.endswith("the chests have no room left")
    assert turtle.position == HOME
    assert all(len(stacks) == 1 for stacks in chests.stacks.values())

    chests.room = 27
    done = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == ROCK
    assert chests.counts == {"minecraft:stone": len(ROCK)}


async def test_a_quarry_low_on_fuel_delivers_its_load_and_burns_what_it_is_given(
    control_server: ControlServer, turtle: FakeTurtle, chests: Chests
):
    turtle.fuel = 160
    tired = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert "fuel, and the turtle has " in tired.text
    assert turtle.position == HOME
    assert 0 < len(dug(turtle)) < len(ROCK)
    assert chests.counts == {"minecraft:stone": len(dug(turtle))}

    turtle.slots[1:3] = [{"name": "minecraft:coal", "count": 2}, {"name": "minecraft:lava_bucket", "count": 1}]
    done = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == ROCK
    assert chests.counts == {"minecraft:stone": len(ROCK), "minecraft:bucket": 1}


async def test_a_quarry_goes_around_what_no_turtle_digs(
    control_server: ControlServer, turtle: FakeTurtle, chests: Chests
):
    # One in the way, one above it, and one below it.
    kept: list[Place] = [(2, 50, -5), (3, 51, -7), (-1, 45, -6)]
    turtle.blocks |= dict.fromkeys(kept, CHEST)
    done = await control_server.turtles("run", 7, "quarry", *QUARRY, "--wait")
    assert done.exit_code == 0, done.text
    # It never stands where the first one is, and takes what is above and below there only if that is on its way around.
    assert set(kept) <= ROCK - dug(turtle) <= {*kept, (2, 51, -5), (2, 49, -5)}
    assert turtle.position == HOME
