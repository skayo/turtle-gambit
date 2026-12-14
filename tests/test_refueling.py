"""The script refuel_with_lava, on a pretend turtle beside a pretend cauldron or tank."""

from typing import Any

import pytest

from server.messages import Place, Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import STONE, block

CAULDRON: Place = (4, 64, -3)
FULL = block("minecraft:lava_cauldron", "minecraft:cauldrons")
EMPTY = block("minecraft:cauldron", "minecraft:cauldrons")
BUCKET = {"name": "minecraft:bucket", "count": 1}
LAVA_BUCKET = {"name": "minecraft:lava_bucket", "count": 1}

# Nobody fills the cauldron while a test waits, so this one gives up soon.
IMPATIENT = """
from scripts import refuel_with_lava as script

def impatient(turtle, x: int, y: int, z: int, at_least: int = 0):
    script.BETWEEN_LOOKS, script.LONGEST_WAIT = 0.1, 0.5
    script.refuel_with_lava(turtle, x, y, z, at_least)
"""


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    turtle.slots[4] = BUCKET
    await control_server.turtles("position", 7, 0, 64, 0, "north")


def fill_cauldron(turtle: FakeTurtle, buckets: int, snatched: int = 0) -> None:
    """Puts down a cauldron with lava in it, and gives it more as soon as the turtle has emptied it.

    Another turtle empties it first as often as `snatched` says, right before this one gets to it.
    """
    selected = 1
    turtle.blocks[CAULDRON] = FULL

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal selected, buckets, snatched
        match command["action"]:
            case "getFuelLimit":
                return {"returned": [20000]}
            case "select":
                selected = command["arguments"][0]
            case "place":
                assert turtle.position is not None
                assert turtle.position.beside("front") == CAULDRON
                assert turtle.slots[selected - 1] == BUCKET
                if snatched:
                    snatched -= 1
                    return {"returned": [False, "Cannot place item here"]}
                buckets -= 1
                turtle.blocks[CAULDRON] = FULL if buckets else EMPTY
                turtle.slots[selected - 1] = LAVA_BUCKET
            case "refuel":
                assert turtle.slots[selected - 1] == LAVA_BUCKET
                turtle.slots[selected - 1] = BUCKET
                turtle.fuel = min(turtle.fuel + 1000, 20000)
            case _:
                return turtle.obey(command)
        return {"returned": [True]}

    turtle.answers = obey


async def test_a_turtle_burns_all_the_lava_there_is_and_comes_home(control_server: ControlServer, turtle: FakeTurtle):
    fill_cauldron(turtle, buckets=2)
    # The only way leads to its north side, which is the farthest from home.
    turtle.blocks |= dict.fromkeys([(3, 64, -3), (5, 64, -3), (4, 64, -2)], STONE)
    refueled = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert turtle.position == Position(0, 64, 0, "north")
    assert 2960 < turtle.fuel < 2990
    assert turtle.slots[4] == BUCKET


async def test_a_turtle_remembers_which_side_is_open(control_server: ControlServer, turtle: FakeTurtle):
    ground = {(x, 63, z): STONE for x in range(-12, 16) for z in range(-12, 12)}
    around = {(x, y, z): STONE for x in (3, 4, 5) for y in (64, 65, 66) for z in (-4, -3, -2)}
    del around[4, 64, -4]
    turtle.blocks |= ground | around

    async def moves() -> int:
        fill_cauldron(turtle, buckets=1)
        before = turtle.fuel
        refueled = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
        assert refueled.exit_code == 0, refueled.text
        return before + 1000 - turtle.fuel

    assert await moves() > 2 * await moves()


async def test_a_turtle_with_an_empty_tank_refuels_beside_its_home(control_server: ControlServer, turtle: FakeTurtle):
    turtle.fuel = 0
    fill_cauldron(turtle, buckets=1)
    # The cauldron is behind it.
    await control_server.turtles("position", 7, 3, 64, -3, "west")
    await control_server.turtles("home", 7)
    refueled = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert turtle.fuel == 1000
    assert turtle.position == Position(3, 64, -3, "west")


async def test_a_turtle_fills_its_tank_and_no_more(control_server: ControlServer, turtle: FakeTurtle):
    turtle.fuel = 17500
    fill_cauldron(turtle, buckets=50)
    refueled = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "at_least=99999", "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert [command["action"] for command in turtle.seen].count("place") == 3
    assert 19990 < turtle.fuel < 20000
    assert turtle.slots[4] == BUCKET


async def test_a_turtle_tries_again_when_another_one_took_the_lava(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("impatient", IMPATIENT)
    fill_cauldron(turtle, buckets=1, snatched=2)
    refueled = await control_server.turtles("run", 7, "impatient", *CAULDRON, "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert turtle.fuel > 1900


async def test_a_turtle_gives_up_on_lava_that_does_not_come(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("impatient", IMPATIENT)
    fill_cauldron(turtle, buckets=1)
    failed = await control_server.turtles("run", 7, "impatient", *CAULDRON, "at_least=5000", "--wait")
    assert failed.text.endswith("the turtle got no lava out of minecraft:cauldron at 4 64 -3 in 0.5 seconds")
    assert turtle.fuel > 1900


async def test_a_turtle_first_burns_the_lava_it_still_carries(control_server: ControlServer, turtle: FakeTurtle):
    turtle.slots[4], turtle.fuel = LAVA_BUCKET, 3
    fill_cauldron(turtle, buckets=1)
    refueled = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert 1980 < turtle.fuel < 2000


@pytest.mark.parametrize(
    "slots",
    [
        [None] * 16,
        # The full bucket would fall on the ground.
        [{"name": "minecraft:bucket", "count": 3}] + [{"name": "minecraft:dirt", "count": 64}] * 15,
    ],
    ids=["no bucket", "no slot for the full bucket"],
)
async def test_a_turtle_stays_where_it_is_without_a_bucket_it_can_fill(
    control_server: ControlServer, turtle: FakeTurtle, slots: list[dict[str, Any] | None]
):
    fill_cauldron(turtle, buckets=1)
    turtle.slots = slots
    failed = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
    assert failed.text.endswith("the turtle has to carry an empty bucket, and have an empty slot if it carries several")
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_turtle_says_what_stands_in_place_of_the_cauldron(control_server: ControlServer, turtle: FakeTurtle):
    fill_cauldron(turtle, buckets=1)
    turtle.blocks[CAULDRON] = block("minecraft:water_cauldron", "minecraft:cauldrons")
    failed = await control_server.turtles("run", 7, "refuel_with_lava", *CAULDRON, "--wait")
    assert failed.text.endswith("there is no cauldron or tank at 4 64 -3, where there is minecraft:water_cauldron")
    assert "place" not in [command["action"] for command in turtle.seen]


async def test_a_turtle_fills_its_bucket_at_a_tank_that_is_never_empty_for_long(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script("impatient", IMPATIENT)
    buckets = 2

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal buckets
        match command["action"]:
            case "getFuelLimit":
                return {"returned": [20000]}
            case "place":
                # An empty tank takes the click as well, and fills nothing.
                if buckets:
                    buckets -= 1
                    turtle.slots[4] = LAVA_BUCKET
            case "refuel":
                turtle.slots[4] = BUCKET
                turtle.fuel += 1000
            case _:
                return turtle.obey(command)
        return {"returned": [True]}

    turtle.answers = obey
    turtle.blocks[CAULDRON] = block("pneumaticcraft:small_tank")
    refueled = await control_server.turtles("run", 7, "impatient", *CAULDRON, "--wait")
    assert refueled.exit_code == 0, refueled.text
    assert 2960 < turtle.fuel < 3000
    assert turtle.position == Position(0, 64, 0, "north")

    failed = await control_server.turtles("run", 7, "impatient", *CAULDRON, "--wait")
    assert failed.text.endswith("the turtle got no lava out of pneumaticcraft:small_tank at 4 64 -3 in 0.5 seconds")
