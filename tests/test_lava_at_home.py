"""Turtles that refuel at home out of tanks of lava on their network, on a pretend turtle and pretend tanks."""

import asyncio
from collections import Counter
from typing import Any

import pytest

from tests.conftest import Command, ControlServer, FakeTurtle
from tests.test_storage import HOME, Network, carries, chest, failure_of, run, stack

TANK, OTHER_TANK = "pneumaticcraft:small_tank_0", "basicFluidTank_1"

# The same scripts, which look for more lava far more often, and give up soon.
IMPATIENT = """
from scripts import refuel as refueling
from scripts.go_to import go_to
from scripts.in_trips import in_trips

def impatient(turtle, at_least: int = 3000):
    refueling.BETWEEN_TRIES, refueling.LONGEST_WAIT = 0.1, 0.5
    refueling.refuel(turtle, at_least)
"""
TRIP = """
from scripts import refuel as refueling
from scripts.go_to import go_to
from scripts.in_trips import in_trips

@in_trips
def trip(turtle, x: int):
    refueling.BETWEEN_TRIES, refueling.LONGEST_WAIT = 0.1, 0.5
    go_to(turtle, x, 64, 0)
"""


@pytest.fixture
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """At home, a Refined Storage system with some coal and three buckets, and a tank with five buckets of lava."""
    system = {"minecraft:coal": 100, "minecraft:bucket": 3}
    turtle.answers = network = Network(turtle, {}, system=system, lava={TANK: 5})
    control_server.write_script("impatient", IMPATIENT)
    control_server.write_script("trip", TRIP)
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


async def test_a_turtle_that_comes_home_burns_lava_and_leaves_the_coal_to_the_furnaces(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    carries(turtle, stack("coal", 9), stack("raw_iron", 10))
    await run(control_server, "put_away")
    assert turtle.fuel == 3000
    assert turtle.slots == [None] * 16
    assert network.lava == {TANK: 3}
    assert +network.in_the_tanks == {}
    everything = {"minecraft:coal": 109, "minecraft:raw_iron": 10, "minecraft:bucket": 3}
    assert +(network.system or Counter()) == everything

    # It has enough now, and the tank is not emptied any further.
    await run(control_server, "put_away")
    assert (turtle.fuel, network.lava) == (3000, {TANK: 3})


async def test_a_turtle_burns_the_lava_that_someone_gave_it(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    carries(turtle, stack("lava_bucket", 1), stack("charcoal", 4))
    await run(control_server, "put_away")
    assert (turtle.fuel, network.lava) == (3000, {TANK: 4})
    assert +(network.system or Counter()) == {
        "minecraft:coal": 100,
        "minecraft:charcoal": 4,
        "minecraft:bucket": 4,
    }


async def test_a_turtle_goes_on_with_what_it_has_when_the_tanks_are_empty(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava = {TANK: 0, OTHER_TANK: 0}
    carries(turtle, stack("raw_iron", 10))
    await run(control_server, "put_away")
    assert turtle.fuel == 1000
    assert +network.in_the_tanks == {}
    assert +(network.system or Counter()) == {"minecraft:coal": 100, "minecraft:raw_iron": 10, "minecraft:bucket": 3}


async def test_a_turtle_finds_the_tank_that_has_lava(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava = {TANK: 0, OTHER_TANK: 9}
    await run(control_server, "refuel", 8000)
    assert (turtle.fuel, network.lava) == (8000, {TANK: 0, OTHER_TANK: 2})


async def test_a_turtle_waits_for_lava_that_is_still_to_come(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava[TANK] = 1
    refueling = asyncio.create_task(run(control_server, "refuel", 3500))
    async with asyncio.timeout(10):
        while turtle.fuel < 2000:
            await asyncio.sleep(0.05)
    network.lava[TANK] = 2
    await refueling
    assert turtle.fuel == 4000


async def test_a_turtle_gives_up_on_lava_that_does_not_come(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava[TANK] = 1
    assert await failure_of(control_server, "impatient") == "no lava came into the tanks at home for 0.5 seconds"
    assert turtle.fuel == 2000


async def test_a_turtle_too_tired_for_its_trip_waits_at_home_for_lava(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava[TANK] = 0
    turtle.fuel = 50

    def answer(command: Command) -> dict[str, Any] | None:
        # The tank gets its lava only after the turtle has found it empty.
        if command["arguments"][1:] == ["importItem", TANK, {"name": "minecraft:bucket", "count": 1}]:
            network.lava[TANK] = 3
        return network(command)

    turtle.answers = answer
    await run(control_server, "trip", 40)
    assert turtle.position == HOME
    assert turtle.fuel == 3050 - 80
    assert (network.system or Counter())["minecraft:coal"] == 100


async def test_a_trip_fails_when_the_lava_for_it_does_not_come(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.lava[TANK] = 0
    turtle.fuel = 50
    assert await failure_of(control_server, "trip", 40) == (
        "no lava came into the tanks at home for 0.5 seconds, "
        "and going to 40 64 0 and then home takes 80 fuel, and the turtle has 50"
    )


async def test_without_a_tank_a_turtle_refuels_with_coal(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 40))})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    await run(control_server, "refuel", 2000)
    assert turtle.fuel == 1000 + 13 * 80
    assert network.held() == {"minecraft:coal": 27}
    assert await failure_of(control_server, "refuel", 9000) == "the storage has no coal left"
    assert turtle.fuel == 1000 + 40 * 80
