"""The scripts go_to and go_home, on a pretend turtle in a small world of blocks."""

from typing import Any

import pytest

from server.messages import Place, Position
from tests.conftest import ControlServer, FakeTurtle

STONE: dict[str, Any] = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    await control_server.turtles("position", 7, 0, 64, 0, "north")


def wall(x: range, y: range, z: int) -> dict[Place, dict[str, Any]]:
    return {(a, b, z): STONE for a in x for b in y}


async def test_a_turtle_goes_around_a_wall_and_comes_home(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks |= wall(range(-3, 4), range(60, 68), -2)
    there = await control_server.turtles("run", 7, "go_to", 0, 64, -5, "--wait")
    assert there.exit_code == 0, there.text
    assert turtle.position is not None
    assert turtle.position.place == (0, 64, -5)

    home = await control_server.turtles("run", 7, "go_home", "--wait")
    assert home.exit_code == 0, home.text
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_wall_is_found_without_looking_too(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks |= wall(range(-3, 4), range(60, 68), -2)
    there = await control_server.turtles("run", 7, "go_to", 0, 64, -5, "look=false", "--wait")
    assert there.exit_code == 0, there.text
    assert turtle.position is not None
    assert turtle.position.place == (0, 64, -5)
    assert not any("look" in command for command in turtle.seen)


async def test_a_turtle_goes_around_what_is_not_a_block(control_server: ControlServer, turtle: FakeTurtle):
    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        at_the_mob = turtle.position == Position(0, 64, 0, "north") and command["action"] == "forward"
        return {"returned": [False, "Movement obstructed"]} if at_the_mob else turtle.obey(command)

    turtle.answers = obey
    there = await control_server.turtles("run", 7, "go_to", 0, 64, -3, "--wait")
    assert there.exit_code == 0, there.text
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:air"


@pytest.mark.parametrize(
    ("goal", "problem"),
    [
        ((0, 63, 0), "the turtle cannot go to 0 63 0, where there is minecraft:stone"),
        ((0, 60, 0), "no way leads to 0 60 0 without digging"),
    ],
)
async def test_a_job_that_fails_parks_the_turtle_and_says_why(
    control_server: ControlServer, turtle: FakeTurtle, goal: Place, problem: str
):
    # The turtle stands on a floor, and the second goal is a closed room under it.
    turtle.blocks |= {(x, 63, z): STONE for x in range(-40, 41) for z in range(-40, 41)}
    await control_server.turtles("send", 7, "inspectDown")
    if goal == (0, 60, 0):
        for place in [(1, 60, 0), (-1, 60, 0), (0, 61, 0), (0, 59, 0), (0, 60, 1), (0, 60, -1)]:
            turtle.blocks[place] = STONE
            await see(control_server, turtle, place)

    failed = await control_server.turtles("run", 7, "go_to", *goal, "--wait")
    assert failed.exit_code == 1
    assert failed.text.endswith(problem)
    assert f"needs help: {problem}" in (await control_server.turtles("list")).text
    assert problem in (await control_server.turtles("show", 7)).text

    again = await control_server.turtles("run", 7, "go_home", "--wait")
    assert again.exit_code == 0
    assert "needs help" not in (await control_server.turtles("list")).text


async def test_a_turtle_gives_up_on_a_place_inside_rock(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks |= {(x, y, z): STONE for x in range(-9, 10) for y in range(50, 70) for z in range(-30, -10)}
    failed = await control_server.turtles("run", 7, "go_to", 0, 60, -20, "--wait")
    assert failed.text.endswith("gave up on finding a way to 0 60 -20")
    assert turtle.fuel > 750


async def see(control_server: ControlServer, turtle: FakeTurtle, place: Place) -> None:
    """Has the turtle stand above a place and look down, as if it had been carried there."""
    x, y, z = place
    await control_server.turtles("position", 7, x, y + 1, z, "north")
    await control_server.turtles("send", 7, "inspectDown")
    await control_server.turtles("position", 7, 0, 64, 0, "north")


async def test_a_trip_that_leaves_too_little_fuel_to_get_home_is_refused(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.fuel = 19
    await control_server.turtles("send", 7, "detect")
    refused = await control_server.turtles("run", 7, "go_to", 0, 64, -10, "--wait")
    assert refused.exit_code == 1
    assert refused.text.endswith("going to 0 64 -10 and then home takes 20 fuel, and the turtle has 19")
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_turtle_with_just_enough_fuel_gets_home(control_server: ControlServer, turtle: FakeTurtle):
    # The way there goes over a wall, and home lies right behind that wall.
    turtle.blocks |= wall(range(-30, 31), range(60, 80), -1)
    there = await control_server.turtles("run", 7, "go_to", 0, 64, -2, "--wait")
    assert there.exit_code == 0, there.text

    # Unseen places make a shorter way look possible, and there is no fuel to find out.
    turtle.fuel = 34
    await control_server.turtles("send", 7, "detect")
    home = await control_server.turtles("run", 7, "go_home", "--wait")
    assert home.exit_code == 0, home.text
    assert turtle.position == Position(0, 64, 0, "north")
