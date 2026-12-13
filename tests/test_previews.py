"""What the page hears of the work ahead, before a pretend turtle does it."""

import asyncio
from collections.abc import Iterable
from itertools import product
from typing import Any

import pytest

from server.messages import Place
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import STONE

# Only turns around, until it is cancelled.
RENOVATE = """
from server.messages import Block
from server.script import Preview

def renovate(turtle, x: int):
    while True:
        turtle.turnLeft()

def preview(turtle, x: int):
    lantern = Block("minecraft:lantern", {"hanging": True})
    return Preview(
        digs=[((x, 5, 3), (1, 9, -2))],
        places={(1, 2, 3): lantern, (4, 5, 6): lantern, (7, 1, 9): Block("minecraft:stone")},
    )
"""
RENOVATED: dict[str, Any] = {
    "areas": [[[1, 5, -2], [4, 9, 3]]],
    "sites": [[[1, 1, 3], [7, 5, 9]]],
    "digs": [[[1, 5, -2], [4, 9, 3]]],
    "blocks": [
        {"name": "minecraft:lantern", "state": {"hanging": True}, "places": [[1, 2, 3], [4, 5, 6]]},
        {"name": "minecraft:stone", "state": {}, "places": [[7, 1, 9]]},
    ],
}

# Gives the turtle a short tunnel at each height that no turtle has seen.
LEVELS = """
from scripts.level import level
from server.goals import job

def levels(turtle, heights: list[int]):
    for y in heights:
        if turtle.map.at((0, y, -1)) is None:
            yield job(level, y)
"""
LEVEL = """
from scripts.go_to import go_to
from scripts.tunnel import tunnel
from server.script import Preview

def level(turtle, y: int):
    go_to(turtle, 0, y, 0)
    turtle.inspect()

def preview(turtle, y: int):
    return Preview(digs=[((0, y, -1), (0, y, -2)), ((3, y, -1), (3, y, -2))])
"""


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_script("renovate", RENOVATE)
    control_server.write_script("level", LEVEL)
    control_server.write_goal("levels", LEVELS)
    turtle.seconds_per_command = 0.01
    await control_server.turtles("position", 7, 0, 64, 0, "north")


def places_in(boxes: Iterable[tuple[Place, Place]]) -> set[Place]:
    return {
        (x, y, z)
        for low, high in boxes
        for x, y, z in product(*(range(a, b + 1) for a, b in zip(low, high, strict=True)))
    }


async def test_a_page_hears_what_a_job_is_going_to_dig_and_place(control_server: ControlServer, turtle: FakeTurtle):
    async with control_server.open_page() as page:
        assert page.previews == []
        await control_server.turtles("run", 7, "renovate", 4)
        under_way = {"id": "job 1", "name": "renovate", "turtle": 7, "stage": "under way"} | RENOVATED
        assert await page.wait_for_previews("under way") == [under_way]
        async with control_server.open_page() as later:
            assert later.previews == [under_way]

        await control_server.turtles("cancel", 7)
        await page.wait_for_previews()


async def test_what_a_failed_job_left_shows_until_the_turtle_is_resumed(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script("renovate", RENOVATE.replace("turtle.turnLeft()", "raise ValueError"))
    async with control_server.open_page() as page:
        await control_server.turtles("run", 7, "renovate", 4, "--wait")
        await page.wait_for_previews("under way")
        assert (await control_server.turtles("list")).text.count("needs help") == 1
        await control_server.turtles("resume", 7)
        await page.wait_for_previews()


@pytest.mark.parametrize(
    "flaw",
    [
        "raise ValueError",
        "turtle.forward()",
        "return [(0, 64, 0)]",
        "return Preview(digs=[((0.5, 64, 0), (1, 64, 0))])",
        "return Preview(places={(0, 64, 0): 'minecraft:stone'})",
        "return Preview(places={(0, 64, 0): Block('minecraft:stone', {'axis': object()})})",
    ],
)
async def test_a_job_runs_even_if_its_preview_fails(control_server: ControlServer, turtle: FakeTurtle, flaw: str):
    script = (
        "from server.messages import Block\nfrom server.script import Preview\n\n"
        f"def rise(turtle):\n    turtle.up()\n\ndef preview(turtle):\n    {flaw}\n"
    )
    control_server.write_script("rise", script)
    assert (await control_server.turtles("run", 7, "rise", "--wait")).exit_code == 0
    assert turtle.position is not None
    assert turtle.position.place == (0, 65, 0)
    async with control_server.open_page() as page:
        assert page.previews == []


async def test_a_script_that_is_wrapped_tells_by_its_own_file(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script(
        "twice",
        "from functools import wraps\n\ndef twice(script):\n    @wraps(script)\n    def again(turtle, *values, **options):\n"
        "        script(turtle, *values, **options)\n        script(turtle, *values, **options)\n    return again\n",
    )
    wrapped = RENOVATE.replace("\ndef renovate", "\nfrom scripts.twice import twice\n\n@twice\ndef renovate")
    control_server.write_script("renovate", wrapped)
    async with control_server.open_page() as page:
        await control_server.turtles("run", 7, "renovate", 4)
        await page.wait_for_previews("under way")


async def test_a_tunnel_shows_ahead_of_where_the_turtle_stood_when_it_began(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks = {(0, 64, z): STONE for z in range(-5, 0)}
    turtle.seconds_per_command = 0.05
    async with control_server.open_page() as page:
        await control_server.turtles("run", 7, "tunnel", 5)
        [shown] = await page.wait_for_previews("under way")
        assert places_in(shown["digs"]) == set(turtle.blocks) | {(0, 64, z) for z in range(-5, 0)}
        await page.wait_for_previews()
    assert turtle.blocks == {}


async def test_a_page_hears_the_bounds_of_what_a_goal_has_left(control_server: ControlServer, turtle: FakeTurtle):
    left: list[list[Any]] = []
    async with control_server.open_page() as page, asyncio.timeout(20):
        await control_server.turtles("goal", "levels", "[70,60,75]")
        while not left or page.previews:
            await page.read()
            for later in page.previews:
                if later["stage"] == "later" and later["areas"] not in left:
                    left.append(later["areas"])
                    assert (later["name"], later["turtle"]) == ("levels", None)
                    assert later["sites"] == later["digs"] == later["blocks"] == []
    both_tunnels = {y: [[0, y, -2], [3, y, -1]] for y in (70, 60, 75)}
    assert left == [[both_tunnels[60], both_tunnels[75]], [both_tunnels[75]]]


async def test_what_a_dropped_goal_had_left_goes_off_the_map(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    async with control_server.open_page() as page:
        await control_server.turtles("goal", "levels", "[70,60]")
        await page.wait_for_previews("under way", "later")
        # A stopped turtle gives no other news.
        await control_server.turtles("stop", 7)
        await control_server.turtles("drop", 1)
        await page.wait_for_previews("under way")


async def test_a_job_that_tells_nothing_shows_nothing_of_the_one_before(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script("wait", "def wait(turtle):\n    while True:\n        turtle.turnLeft()\n")
    async with control_server.open_page() as page:
        await control_server.turtles("run", 7, "renovate", 4)
        await page.wait_for_previews("under way")
        await control_server.turtles("cancel", 7)
        await control_server.turtles("run", 7, "wait")
        await control_server.wait_for("running wait")
        await page.wait_for_previews()
        async with control_server.open_page() as later:
            assert later.previews == []
