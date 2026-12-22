"""What `in_trips` does around any script, on a pretend turtle with a storage at its home."""

import pytest

from server.messages import Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import block
from tests.test_storage import Network, chest, run, stack

HOME = Position(0, 64, 0, "north")


@pytest.fixture(autouse=True)
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(size=4)})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


def write_script(control_server: ControlServer, body: str) -> None:
    control_server.write_script(
        "work",
        "from scripts.go_to import go_to\nfrom scripts.in_trips import in_trips\n\n"
        f"@in_trips\ndef work(turtle, x: int = 9):\n    {body}\n",
    )


async def failure_of(control_server: ControlServer, *arguments: object) -> str:
    failed = await control_server.turtles("run", 7, "work", *arguments, "--wait")
    assert failed.exit_code == 1, failed.text
    return failed.text.split("seconds: ")[-1]


async def test_a_script_that_breaks_brings_the_turtle_home_before_the_job_fails(
    control_server: ControlServer, turtle: FakeTurtle
):
    write_script(control_server, "go_to(turtle, x, 70, 0); {}['gone']")
    assert await failure_of(control_server, 12) == "KeyError in work.py, line 6: 'gone'"
    assert any(command["action"] == "up" for command in turtle.seen)
    assert turtle.position == HOME


async def test_a_place_that_no_tank_lasts_for_ends_the_job_instead_of_going_back_and_forth(
    control_server: ControlServer, turtle: FakeTurtle
):
    write_script(control_server, "go_to(turtle, x, 64, 0)")
    reason = await failure_of(control_server, 5000)
    too_far = "going to 5000 64 0 and then home takes 10000 fuel, and the turtle has"
    assert reason == f"the storage has no coal left, and {too_far} 1000"

    # More coal would not help a turtle that has as much as it takes out of the storage.
    turtle.fuel = 4000
    assert await failure_of(control_server, 5000) == f"{too_far} 4000"
    assert turtle.position == HOME
    assert turtle.fuel == 4000


async def test_a_tired_turtle_burns_what_it_carries_before_it_goes_home_for_more(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    await control_server.turtles("run", 7, "go_to", 20, 64, 0, "--wait")
    turtle.fuel = 30
    turtle.slots[3] = stack("coal", 5)
    await control_server.turtles("send", 7, "detect")
    write_script(control_server, "go_to(turtle, x, 64, 0)")
    done = await control_server.turtles("run", 7, "work", 60, "--wait")
    assert done.exit_code == 0, done.text
    # 40 moves there and 60 back home.
    assert turtle.fuel == 30 + 5 * 80 - 100
    assert turtle.position == HOME


async def test_lava_that_someone_put_into_the_turtle_is_burned_and_the_bucket_put_away(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    turtle.slots[0] = stack("lava_bucket", 1)
    write_script(control_server, "go_to(turtle, x, 64, 0)")
    done = await control_server.turtles("run", 7, "work", "--wait")
    assert done.exit_code == 0, done.text
    assert turtle.fuel == 1000 + 1000 - 18
    assert network.held() == {"minecraft:bucket": 1}


async def test_a_job_reports_what_its_script_returns_after_the_last_trip(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.containers["minecraft:chest_0"] = chest()
    turtle.slots = [None] * 5
    turtle.blocks = {(x, 64, 0): block(f"minecraft:rock_{x}") for x in range(1, 9)}
    write_script(control_server, "go_to(turtle, x, 64, 0, digs=lambda block: True); return f'dug as far as {x}'")
    assert await run(control_server, "work", 8) == "dug as far as 8"
    assert network.held().total() == 8
