"""A pretend turtle with a Geo Scanner that flies over an area."""

import sqlite3
from typing import Any

import pytest

from server.messages import Place, Position
from tests.conftest import SCANNER, ControlServer, FakeTurtle

STONE = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
SHAFT = 20, 8
LEAVES = {"name": "minecraft:oak_leaves", "state": {}, "tags": {"minecraft:leaves": True}}


def height_of_ground(x: int, z: int) -> int:
    """Flat ground beside a cliff, with a pit that is deeper than a scan, and the shaft of a mine."""
    if 4 <= x <= 6 and 4 <= z <= 6:
        return 40
    if (x, z) == SHAFT:
        return 25
    return 85 if x > 24 else 60


@pytest.fixture
def land(turtle: FakeTurtle) -> dict[Place, dict[str, Any]]:
    land = {
        (x, y, z): STONE for x in range(-12, 52) for z in range(-12, 32) for y in range(25, height_of_ground(x, z) + 1)
    }
    # A tree that is taller than a scan.
    land |= {(12, y, 12): LEAVES for y in range(61, 84)}
    land |= {(x, 84, z): LEAVES for x in range(9, 16) for z in range(9, 16)}
    turtle.blocks = land
    turtle.other_tool = SCANNER
    return land


async def test_a_survey_shows_the_top_of_the_ground_everywhere(
    control_server: ControlServer, turtle: FakeTurtle, land: dict[Place, dict[str, Any]]
):
    before = dict(land)
    await control_server.turtles("position", 7, -2, 61, -2, "north")
    done = await control_server.turtles("run", 7, "survey", 0, 0, 33, 16, "--wait")
    assert done.exit_code == 0, done.text
    assert turtle.position == Position(-2, 61, -2, "north")
    assert turtle.blocks == before

    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT x, y, z, block FROM map").fetchall()
    tops: dict[tuple[int, int], int] = {}
    for x, y, z, block in seen:
        if block != "minecraft:air":
            tops[x, z] = max(y, tops.get((x, z), y))
    assert SHAFT not in tops
    for x in range(34):
        for z in range(17):
            if (x, z) == SHAFT:
                continue
            under_the_tree = 9 <= x <= 15 and 9 <= z <= 15
            assert tops[x, z] == (84 if under_the_tree else height_of_ground(x, z)), (x, z)

    scans = [command["action"] for command in turtle.seen].count("scan")
    assert scans <= 12

    # The map knows it all now.
    turtle.seen.clear()
    await control_server.turtles("run", 7, "survey", 0, 0, 33, 16, "--wait")
    assert "scan" not in [command["action"] for command in turtle.seen]


async def test_a_survey_tells_where_no_way_leads(
    control_server: ControlServer, turtle: FakeTurtle, land: dict[Place, dict[str, Any]]
):
    control_server.write_rules("leave_alone = [[[4, 41, 4], [6, 60, 6]]]")
    await control_server.turtles("position", 7, -2, 61, -2, "north")
    done = await control_server.turtles("run", 7, "survey", 0, 0, 33, 16, "--wait")
    assert done.exit_code == 0, done.text
    assert done.text.endswith("\nthe map still lacks land in 1 of 2 squares, such as the one around 8 8")
