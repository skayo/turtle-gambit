"""A pretend turtle that digs ore out of the rock behind a door, and closes the rock again."""

from collections.abc import Mapping
from typing import Any

import pytest

from server.messages import Place
from server.way import around
from tests.conftest import SCANNER, Command, ControlServer, FakeTurtle
from tests.test_digging import STONE, block
from tests.test_goals import goal_says
from tests.test_mine_ore import COAL, DIAMOND, GOLD, carry, left
from tests.test_storage import HOME, Network, chest, stack

# A gallery at height 41, with a door in its north wall and one in its south wall.
BASE = """
[mines.hill]
corners = [[-12, -15], [12, 15]]
top = 50
shafts = [[0, 0]]
doors = [[0, 41, -1, "north"], [0, 41, 1, "south"]]
"""
DOOR, BEHIND = (0, 41, -1), (0, 41, -2)
GALLERY: set[Place] = {(x, y, z) for x in range(-4, 5) for y in range(40, 43) for z in range(-1, 2)}
SHAFT: set[Place] = {(0, y, 0) for y in range(43, 64)}
LAVA = block("minecraft:lava", "minecraft:replaceable") | {"state": {"level": 0}}
GRAVEL = block("minecraft:gravel", "c:gravels")
BRICKS = block("minecraft:stone_bricks", "minecraft:mineable/pickaxe")

IN_REACH: set[Place] = {(0, 41, -7), (1, 41, -7), (1, 42, -7), (5, 45, -9), (-7, 37, -5)}
IN_THE_WALL: set[Place] = {(-2, 41, -2), (2, 43, -1)}
BEHIND_THE_OTHER_DOOR: set[Place] = {(0, 41, 7)}


@pytest.fixture(autouse=True)
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """The storage at the turtle's home."""
    control_server.write_base(BASE)
    rooms = GALLERY | SHAFT
    solid = {(x, y, z) for x in range(-14, 15) for y in range(28, 61) for z in range(-18, 19)} - rooms
    turtle.blocks = dict.fromkeys(solid, STONE)
    turtle.blocks |= {place: BRICKS for room in GALLERY for place in around(room) if place not in rooms}
    turtle.blocks |= dict.fromkeys(IN_REACH | IN_THE_WALL | BEHIND_THE_OTHER_DOOR, DIAMOND)
    turtle.blocks |= {(-3, 44, -6): COAL, (-2, 44, -6): GOLD, BEHIND: STONE}
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64), stack("stone", 64))})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


async def see_the_rock(control_server: ControlServer, turtle: FakeTurtle) -> None:
    """Puts it on the map with scans from the gallery, for which the turtle digs nothing."""
    before = dict(turtle.blocks)
    await carry(control_server, turtle, SCANNER)
    ends = "[[-4, 41, -1], [4, 41, -1], [-4, 41, 1], [4, 41, 1]]"
    done = await control_server.turtles("run", 7, "scan_from", ends, "--wait")
    assert done.exit_code == 0, done.text
    assert turtle.blocks == before
    assert turtle.position == HOME


async def mine(control_server: ControlServer, ores: str = '["diamond"]') -> None:
    done = await control_server.turtles("run", 7, "mine_from_door", *DOOR, ores, "--wait")
    assert done.exit_code == 0, done.text


def open_places(turtle: FakeTurtle, before: Mapping[Place, object]) -> set[Place]:
    return {place for place in before if place not in turtle.blocks}


async def test_a_turtle_takes_the_ore_behind_its_door_and_leaves_no_hole(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert left(turtle, COAL) == {(-3, 44, -6)}
    assert open_places(turtle, before) == set()
    shown = {place for room in GALLERY | SHAFT for place in around(room)} - {BEHIND}
    assert {place for place in shown if before.get(place) != turtle.blocks.get(place)} == set()
    assert turtle.position == HOME
    assert turtle.slots == [None] * 16
    assert network.held()["minecraft:diamond_ore"] == len(IN_REACH)

    # The map knows that nothing is left that a turtle could get to.
    fuel = turtle.fuel
    await mine(control_server)
    assert turtle.fuel == fuel


async def test_a_turtle_that_is_full_closes_the_rock_before_it_goes_home_and_carries_on(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    before = dict(turtle.blocks)
    rock = [place for place, there in turtle.blocks.items() if there == STONE and place != BEHIND]
    turtle.blocks |= {place: block(f"minecraft:rock_{sum(place) % 7}") for place in rock}
    turtle.slots = [None] * 9
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert open_places(turtle, before) == set()
    assert turtle.position == HOME


async def test_gravel_that_falls_into_the_tunnel_is_dug_away_on_the_way_out(
    control_server: ControlServer, turtle: FakeTurtle
):
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    obey = turtle.answers

    def let_gravel_fall(command: Command) -> dict[str, Any] | None:
        if turtle.position and turtle.position.place == (0, 41, -5) and (0, 41, -3) not in turtle.blocks:
            turtle.blocks[0, 41, -3] = GRAVEL
        return obey(command)

    turtle.answers = let_gravel_fall
    await mine(control_server)
    assert open_places(turtle, before) == set()
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


async def test_a_turtle_leaves_ore_where_lava_would_run_in_or_gravel_would_fall(
    control_server: ControlServer, turtle: FakeTurtle
):
    beside_lava, below_gravel = (-7, 37, -5), (5, 45, -9)
    # Lava below a hole stays where it is, so the diamonds above this one are dug.
    turtle.blocks |= {(-7, 37, -6): LAVA, (1, 40, -7): LAVA, (5, 46, -9): GRAVEL}
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | {beside_lava, below_gravel}
    assert open_places(turtle, before) == set()


async def test_without_stone_in_the_storage_a_turtle_opens_nothing(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.containers["minecraft:chest_0"] = chest(stack("coal", 64))
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    refused = await control_server.turtles("run", 7, "mine_from_door", *DOOR, "--wait")
    assert refused.text.endswith("the storage has no stone, which closes the rock behind the turtle")
    assert turtle.blocks == before


async def test_after_it_was_cut_off_a_turtle_closes_the_tunnel_that_it_is_in(
    control_server: ControlServer, turtle: FakeTurtle
):
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    turtle.seconds_per_command = 0.005
    await control_server.turtles("run", 7, "mine_from_door", *DOOR, '["diamond"]')
    while turtle.position is None or turtle.position.z > -5:
        await control_server.wait_for("turtle 7, online")
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    assert open_places(turtle, before)
    turtle.seconds_per_command = 0
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    await mine(control_server)
    assert open_places(turtle, before) == set()
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


async def test_a_goal_mines_from_every_door_and_takes_each_ore_once(control_server: ControlServer, turtle: FakeTurtle):
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    await control_server.turtles("goal", "mine_from_doors", "hill")
    await goal_says(control_server, "2 jobs done, done at", seconds=30)
    assert left(turtle, DIAMOND) == IN_THE_WALL
    assert left(turtle, COAL) == left(turtle, GOLD) == set()
    assert open_places(turtle, before) == set()


async def test_a_goal_refuses_a_mine_without_doors(control_server: ControlServer):
    control_server.write_base(BASE.split("doors")[0])
    is_set = await control_server.turtles("goal", "mine_from_doors", "hill")
    assert is_set.text.endswith("has no doors in " + str(control_server.home / "base.toml"))
