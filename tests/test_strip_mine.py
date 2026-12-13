"""The strip mine, on a pretend turtle over a small piece of ground."""

import re
from typing import Any

import pytest

from scripts.dig_strip import Area
from server.messages import Place, Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import CHEST, IRON, STONE

GROUND = {(x, y, z): STONE for x in range(16) for y in range(45, 62) for z in range(-14, 2)}
AREA = (3, -12, 12, -2, 52)

# One vein leads up and away from a tunnel, one lies below where the second strip starts, and one in front of a tunnel's
# end, just outside the area.
VEINS: list[Place] = [
    *[(3, 53, -7), (3, 54, -7), (4, 54, -7), (4, 55, -7), (4, 55, -8)],
    *[(9, 51, -12), (9, 50, -12)],
    *[(6, 52, -1), (6, 53, -1)],
]


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    turtle.blocks = GROUND | dict.fromkeys(VEINS, IRON)
    await control_server.turtles("position", 7, 0, 64, 0, "north")


def dug(turtle: FakeTurtle) -> set[Place]:
    return set(GROUND) - set(turtle.blocks)


def mine() -> set[Place]:
    """The shaft, the tunnels, and the veins."""
    area = Area.between(*AREA)
    shaft: set[Place] = {(3, y, -12) for y in range(52, 62)}
    corridor: set[Place] = {(x, 52, -12) for x in range(3, 13)}
    return shaft | corridor | {place for strip in area.strips for place in area.tunnels(strip)} | set(VEINS)


def test_strips_lie_side_by_side_and_stay_inside_the_area():
    area = Area.between(20, 5, 0, 9, 12)
    assert [sorted({x for x, _, _ in area.tunnels(strip)}) for strip in area.strips] == [
        [0, 1, 2, 3],
        [6, 7, 8, 9],
        [12, 13, 14, 15],
        [18],
    ]
    assert {z for strip in area.strips for _, _, z in area.tunnels(strip)} == set(range(5, 10))
    assert Area.between(4, 4, 4, 4, 12).tunnels(0) == [(4, 12, 4)]


async def test_a_strip_mine_takes_the_ore_it_sees_and_comes_home(control_server: ControlServer, turtle: FakeTurtle):
    done = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == mine()
    assert turtle.position == Position(0, 64, 0, "north")


async def test_gravel_that_fell_into_a_tunnel_does_not_keep_the_turtle_from_home(
    control_server: ControlServer, turtle: FakeTurtle
):
    gravel = {"name": "minecraft:gravel", "state": {}, "tags": {"minecraft:mineable/shovel": True}}
    at_the_last_tunnels_end = Position(9, 52, -11, "north")

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        answer = turtle.obey(command)
        if turtle.position == at_the_last_tunnels_end:
            turtle.blocks |= {(7, 52, -12): gravel, (5, 52, -12): gravel}
        return answer

    turtle.answers = obey
    done = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert done.exit_code == 0, done.text
    assert gravel not in turtle.blocks.values()
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_strip_mine_goes_around_a_chest(control_server: ControlServer, turtle: FakeTurtle):
    chests: list[Place] = [(3, 52, -9), (6, 52, -12), (6, 52, -11)]
    turtle.blocks |= dict.fromkeys(chests, CHEST)
    done = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert done.exit_code == 0, done.text
    assert mine() - dug(turtle) == set(chests)
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_strip_mine_carries_on_where_it_stopped(control_server: ControlServer, turtle: FakeTurtle):
    ores_before = list(turtle.blocks.values()).count(IRON)
    taken: dict[str, Any] = {"name": "minecraft:dirt", "count": 64}
    turtle.slots = [taken] * 14 + [None, None]
    # Stone takes one of the two slots, and the first iron the other, so it stops in the middle of a vein.
    stopped = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert stopped.text.endswith("turtle 7 has no empty slot left for what it would dig")
    assert list(turtle.blocks.values()).count(IRON) == ores_before - 1
    fuel_used = 1000 - turtle.fuel

    turtle.slots = [None] * 16
    await control_server.turtles("send", 7, "detect")
    done = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert done.exit_code == 0, done.text
    assert dug(turtle) == mine()
    again = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert re.search(r"done after 0\.\d seconds", again.text)
    assert fuel_used < 1000 - turtle.fuel


async def test_a_strip_mine_stops_at_a_claim(control_server: ControlServer, turtle: FakeTurtle):
    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        claimed = turtle.position is not None and turtle.position.beside("front")[0] >= 6
        if command["action"] == "dig" and claimed:
            return {"returned": [False, "Cannot break protected block"]}
        return turtle.obey(command)

    turtle.answers = obey
    stopped = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert stopped.text.endswith("dig failed: Cannot break protected block")
    assert [command["action"] for command in turtle.seen].count("dig") < 30
