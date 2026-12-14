"""What the map shows where turtles meet, on pretend turtles."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from tests.conftest import ControlServer, FakeTurtle
from tests.test_new_turtles import turtle_block


@pytest.fixture
async def other(control_server: ControlServer, turtle: FakeTurtle) -> AsyncIterator[FakeTurtle]:
    """Turtle 8, which turtle 7 has ahead."""
    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    await control_server.turtles("position", 8, 0, 64, -1, "north")
    turtle.blocks[0, 64, -1] = turtle_block(8, "north")
    yield other
    await other.leave()


@pytest.mark.parametrize(("waterlogged", "stays"), [(False, "minecraft:air"), (True, 'minecraft:water {"level": 0}')])
async def test_a_turtle_is_off_the_map_where_it_was_seen_once_it_moves_on(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle, waterlogged: bool, stays: str
):
    turtle.blocks[0, 64, -1]["state"]["waterlogged"] = waterlogged
    await control_server.turtles("send", 7, "inspect")
    assert (await control_server.turtles("block", 0, 64, -1)).text.startswith("computercraft:turtle_normal")

    await control_server.turtles("send", 8, "forward")
    assert (await control_server.turtles("block", 0, 64, -1)).text == stays


async def test_a_look_at_a_turtle_that_arrives_after_it_moved_on_leaves_no_trace(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    turtle.seconds_per_command = 1
    looking = asyncio.create_task(control_server.turtles("send", 7, "inspect"))
    while turtle.seen[-1]["action"] != "inspect":
        await asyncio.sleep(0.01)
    await control_server.turtles("send", 8, "forward")
    assert (await looking).exit_code == 0
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:air"

    # It is there after all, since a later look still finds it.
    await control_server.turtles("send", 7, "inspect")
    assert (await control_server.turtles("block", 0, 64, -1)).text.startswith("computercraft:turtle_normal")
