"""Pretend turtles with a Geo Scanner that keep the map up to date around some places."""

import asyncio
import contextlib
import json
import re
import sqlite3
from collections.abc import AsyncIterator
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from server.feed import Feed
from server.map import Map
from server.messages import AIR, Place, Position
from tests.conftest import SCANNER, Command, ControlServer, FakeTurtle
from tests.test_goals import goal_says
from tests.test_storage import Network, chest, stack

HOME = Position(0, 64, 0, "north")
BARGE: Place = (10, 66, 0)
GARDEN: Place = (-10, 66, 0)
STONE = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
WAITING = "waiting for the map to get old again"


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    turtle.other_tool = SCANNER
    turtle.fuel = 5000
    await turtle.leave()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online, no position yet, fuel 5000")
    await control_server.turtles("position", 7, 0, 64, 0, "north")


@pytest.fixture
async def other(control_server: ControlServer) -> AsyncIterator[FakeTurtle]:
    other = FakeTurtle(control_server, 8)
    other.other_tool = SCANNER
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 8, 0, 80, 0, "north")
    yield other
    await other.leave()


async def watch(control_server: ControlServer, *places: Place, minutes: int = 2) -> None:
    is_set = await control_server.turtles("goal", "watch", json.dumps(places), minutes, "--turtles", 7, "--spare")
    assert is_set.exit_code == 0, is_set.text


def make_the_map_older(control_server: ControlServer, minutes: int, around: Place | None = None) -> None:
    """Leaves the jobs as they are, so that the turtle has still just done the last one."""
    x, _, z = around or (0, 0, 0)
    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        db.execute(
            "UPDATE map SET seen = seen - ? WHERE ? OR (abs(x - ?) <= 8 AND abs(z - ?) <= 8)",
            (60 * minutes, around is None, x, z),
        )


async def places_scanned(control_server: ControlServer) -> list[Place]:
    """Around which places turtle 7 scanned for the goal, the first one first."""
    jobs = (await control_server.turtles("jobs", "--turtles", 7)).text
    found = re.findall(r"for goal 1, scan_around x=(\S+) y=(\S+) z=(\S+), done", jobs)
    return [(int(x), int(y), int(z)) for x, y, z in reversed(found)]


async def test_a_change_shows_once_the_map_is_old_enough(control_server: ControlServer, turtle: FakeTurtle):
    await watch(control_server, BARGE, GARDEN)
    await goal_says(control_server, f"2 jobs done, {WAITING}")
    assert turtle.position == HOME
    turtle.blocks[12, 61, 3] = turtle.blocks[-15, 70, -4] = STONE
    make_the_map_older(control_server, 1)
    await asyncio.sleep(2)
    await goal_says(control_server, f"2 jobs done, {WAITING}")
    make_the_map_older(control_server, 1)
    await goal_says(control_server, f"4 jobs done, {WAITING}")
    for place in [(12, 61, 3), (-15, 70, -4)]:
        assert (await control_server.turtles("block", *place)).text == "minecraft:stone"
    assert turtle.position == HOME


async def test_a_place_that_another_turtle_scanned_is_not_scanned_again(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    await control_server.turtles("run", 8, "scan_around", *BARGE, "--wait")
    await watch(control_server, BARGE)
    await asyncio.sleep(2)
    await goal_says(control_server, f"0 jobs done, {WAITING}")
    # A scan that shows only a part of what the goal watches leaves the rest old.
    make_the_map_older(control_server, 2)
    await control_server.turtles("stop", 7)
    await control_server.turtles("run", 8, "scan_around", BARGE[0] + 5, *BARGE[1:], "--wait")
    await control_server.turtles("resume", 7)
    await goal_says(control_server, f"1 job done, {WAITING}")


async def test_the_oldest_place_comes_first(control_server: ControlServer, turtle: FakeTurtle):
    await watch(control_server, BARGE, GARDEN)
    await goal_says(control_server, f"2 jobs done, {WAITING}")
    await control_server.turtles("stop", 7)
    make_the_map_older(control_server, 3)
    make_the_map_older(control_server, 1, around=GARDEN)
    await control_server.turtles("resume", 7)
    await goal_says(control_server, f"4 jobs done, {WAITING}")
    assert await places_scanned(control_server) == [BARGE, GARDEN, GARDEN, BARGE]


async def test_a_place_that_is_alone_due_is_scanned_again_by_the_turtle_that_just_did(
    control_server: ControlServer, turtle: FakeTurtle
):
    await watch(control_server, BARGE, GARDEN)
    await goal_says(control_server, f"2 jobs done, {WAITING}")
    for done in (3, 4):
        make_the_map_older(control_server, 2, around=GARDEN)
        await goal_says(control_server, f"{done} jobs done, {WAITING}")
    assert await places_scanned(control_server) == [BARGE, GARDEN, GARDEN, GARDEN]


async def test_it_goes_on_until_it_is_dropped(control_server: ControlServer, turtle: FakeTurtle):
    turtle.other_tool = None
    await turtle.leave()
    await turtle.connect()
    await watch(control_server, BARGE)
    await goal_says(control_server, "0 jobs done, waiting for an idle turtle, since turtle 7 carries no scanner")
    turtle.other_tool = SCANNER
    await turtle.leave()
    await turtle.connect()
    await goal_says(control_server, f"1 job done, {WAITING}")
    await asyncio.sleep(3)
    await goal_says(control_server, f"1 job done, {WAITING}")
    await control_server.turtles("drop", 1)
    await goal_says(control_server, "1 job done, dropped at")


async def test_a_turtle_that_is_low_on_fuel_refuels_first(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64))})
    turtle.fuel = 990
    await control_server.turtles("send", 7, "detect")  # tells the control server about the fuel
    await watch(control_server, BARGE)
    await goal_says(control_server, f"2 jobs done, {WAITING}")
    jobs = (await control_server.turtles("jobs")).text
    assert re.findall(r"for goal 1, (\w+)", jobs) == ["scan_around", "refuel"]
    assert turtle.fuel > 2900


async def test_a_scan_from_beside_a_place_that_is_taken_counts(control_server: ControlServer, turtle: FakeTurtle):
    # What stands there is something else than a block, such as a player, so the map does not say it.
    x, y, z = BARGE
    obey = turtle.answers

    def blocked(command: Command) -> dict[str, Any] | None:
        assert turtle.position
        action = command["action"]
        if action in ("forward", "up", "down") and turtle.position.after(action).place == BARGE:
            return {"returned": [False, "Movement obstructed"]}
        return obey(command)

    turtle.answers = blocked
    turtle.blocks[x - 1, y, z] = STONE
    before = dict(turtle.blocks)
    await watch(control_server, BARGE)
    await goal_says(control_server, f"1 job done, {WAITING}")
    assert turtle.position == HOME
    assert turtle.blocks == before
    corners = product((x - 6, x + 6), (y - 6, y + 6), (z - 6, z + 6))
    for corner in corners:
        assert (await control_server.turtles("block", *corner)).text == "minecraft:air"


async def test_a_turtle_that_finds_no_way_comes_home_and_says_so(control_server: ControlServer, turtle: FakeTurtle):
    x, y, z = BARGE
    box = {(a, b, c) for a in range(x - 3, x + 4) for b in range(y - 3, y + 4) for c in range(z - 3, z + 4)}
    room = {(a, b, c) for a in range(x - 2, x + 3) for b in range(y - 2, y + 3) for c in range(z - 2, z + 3)}
    turtle.blocks = dict.fromkeys(box - room, STONE)
    done = await control_server.turtles("run", 7, "scan_around", *BARGE, "--wait")
    assert done.exit_code == 1
    assert "gave up on finding a way to 10 66 0" in done.text
    assert turtle.position == HOME


def test_the_map_says_when_turtles_last_looked_at_all_corners(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    map = Map(tmp_path / "turtles.db", Feed())
    corners = list(product((-6, 6), (58, 70), (4, 16)))
    for time, corner in enumerate(corners, 100):
        assert map.last_look_around((0, 64, 10), 6) is None
        monkeypatch.setattr("time.time", lambda time=time: float(time))
        map.see(corner, AIR)
    assert map.last_look_around((0, 64, 10), 6) == 100
    monkeypatch.setattr("time.time", lambda: 200.0)
    map.see(corners[0], AIR)
    assert map.last_look_around((0, 64, 10), 6) == 101
    map.see_all(dict.fromkeys(corners, AIR))
    assert map.last_look_around((0, 64, 10), 6) == 200
    assert map.last_look_around((0, 65, 10), 6) is None
