"""A pretend turtle that digs ore out of the rock behind a door, and leaves its tunnels open."""

from collections.abc import Mapping
from typing import Any

import pytest

from server.messages import Place
from server.way import around
from tests.conftest import SCANNER, WATER, Command, ControlServer, FakeTurtle
from tests.test_digging import PLANKS, STONE, block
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

IN_REACH: set[Place] = {(0, 41, -7), (1, 41, -7), (1, 42, -7), (5, 45, -8), (-7, 37, -5)}
IN_THE_WALL: set[Place] = {(-2, 41, -2), (2, 43, -1)}
BEHIND_THE_OTHER_DOOR: set[Place] = {(0, 41, 7)}


@pytest.fixture(autouse=True)
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """The storage at the turtle's home."""
    return await live_above_the_mine(control_server, turtle)


async def live_above_the_mine(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """Puts the mine below the turtle's home, and returns the storage there."""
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


async def mine(control_server: ControlServer, ores: str = '["diamond"]') -> str:
    done = await control_server.turtles("run", 7, "mine_from_door", *DOOR, ores, "--wait")
    assert done.exit_code == 0, done.text
    return done.text


def open_places(turtle: FakeTurtle, before: Mapping[Place, object]) -> set[Place]:
    return {place for place in before if place not in turtle.blocks}


async def test_a_turtle_takes_the_ore_behind_its_door_and_fills_nothing_in(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert left(turtle, COAL) == {(-3, 44, -6)}
    assert open_places(turtle, before) > IN_REACH | {BEHIND}
    shown = {place for room in GALLERY | SHAFT for place in around(room)} - {BEHIND}
    assert {place for place in shown if before.get(place) != turtle.blocks.get(place)} == set()
    assert turtle.position == HOME
    assert turtle.slots == [None] * 16
    assert network.held()["minecraft:diamond_ore"] == len(IN_REACH)

    # The map knows that nothing is left that a turtle could get to.
    fuel = turtle.fuel
    await mine(control_server)
    assert turtle.fuel == fuel


async def test_a_turtle_digs_nothing_that_shows_behind_what_stands_in_a_room(
    control_server: ControlServer, turtle: FakeTurtle
):
    dry = {"state": {"waterlogged": False}}
    rail, lantern, girder = (block(f"some_mod:{name}") | dry for name in ("rail", "lantern", "girder"))
    # A rail on the floor, a lantern below the ceiling, a torch on a wall, and a girder on another in a corner.
    stands = {(-3, 40, -1): rail, (3, 42, -1): lantern, (4, 41, 0): block("minecraft:wall_torch")}
    stands |= {(-4, 40, 0): girder, (-4, 39, 0): girder}
    shows = {(-3, 39, -1), (3, 43, -1), (5, 41, 0), (-4, 38, 0)}
    # Nobody sees what is behind bricks or a post.
    hidden = {(-1, 41, -3), (4, 39, -1)}
    turtle.blocks |= stands | {(4, 40, -1): PLANKS} | dict.fromkeys(shows | hidden, DIAMOND)
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | shows


async def test_a_turtle_goes_around_a_cave_that_turtles_leave_alone(control_server: ControlServer, turtle: FakeTurtle):
    cave = 0, 41, -4
    del turtle.blocks[cave]
    control_server.write_rules(f"leave_alone = [[{[*cave]}, {[*cave]}]]")
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert turtle.position == HOME


async def test_a_turtle_that_is_full_goes_home_and_carries_on(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    rock = [place for place, there in turtle.blocks.items() if there == STONE and place != BEHIND]
    turtle.blocks |= {place: block(f"minecraft:rock_{sum(place) % 7}") for place in rock}
    turtle.slots = [None] * 9
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert turtle.position == HOME


async def test_gravel_that_falls_into_the_tunnel_is_dug_away_on_the_way_out(
    control_server: ControlServer, turtle: FakeTurtle
):
    await see_the_rock(control_server, turtle)
    obey = turtle.answers

    def let_gravel_fall(command: Command) -> dict[str, Any] | None:
        if turtle.position and turtle.position.place == (0, 41, -5) and (0, 41, -3) not in turtle.blocks:
            turtle.blocks[0, 41, -3] = GRAVEL
        return obey(command)

    turtle.answers = let_gravel_fall
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


def let_gravel_fall(turtle: FakeTurtle, late: bool) -> None:
    """Has gravel fall as in the game, right after the turtle made room for it or only after its next command."""
    obey, loose = turtle.answers, set[Place]()
    gravel = {place for place, there in turtle.blocks.items() if there == GRAVEL}

    def has_room_below(place: Place) -> bool:
        x, y, z = place
        assert turtle.position
        return (x, y - 1, z) not in turtle.blocks and (x, y - 1, z) != turtle.position.place

    def obey_and_fall(command: Command) -> dict[str, Any] | None:
        nonlocal loose, gravel
        answer = obey(command)
        gravel = {place for place in gravel if place in turtle.blocks}
        falls_now = loose if late else gravel
        for place in sorted(gravel, key=lambda place: place[1]):
            under = place
            while (place in falls_now or under != place) and has_room_below(under):
                under = under[0], under[1] - 1, under[2]
            if under != place:
                turtle.blocks[under] = turtle.blocks.pop(place)
                gravel = gravel - {place} | {under}
                falls_now = falls_now | {(place[0], place[1] + 1, place[2])}
        loose = {place for place in gravel if has_room_below(place)}
        return answer

    turtle.answers = obey_and_fall


@pytest.mark.parametrize(
    ("late", "slots"), [(False, 16), (True, 16), (True, 9)], ids=["at once", "a command later", "on a full turtle"]
)
async def test_a_turtle_takes_ore_from_under_gravel_that_falls_in_and_comes_home(
    control_server: ControlServer, turtle: FakeTurtle, network: Network, late: bool, slots: int
):
    if slots < 16:
        rock = [place for place, there in turtle.blocks.items() if there == STONE and place != BEHIND]
        turtle.blocks |= {place: block(f"minecraft:rock_{sum(place) % 7}") for place in rock}
    turtle.slots = [None] * slots
    # On the way to the ore, on top of ore that is dug from beside it, and where the tunnel goes up or down.
    columns = {(0, -4): range(42, 47), (1, -7): range(43, 46), (-7, -5): range(38, 44), (0, -7): range(42, 45)}
    gravel = {(x, y, z) for (x, z), heights in columns.items() for y in heights}
    turtle.blocks |= dict.fromkeys(gravel, GRAVEL)
    before = dict(turtle.blocks)
    await see_the_rock(control_server, turtle)
    let_gravel_fall(turtle, late)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR
    assert turtle.position == HOME
    assert network.held()["minecraft:diamond_ore"] == len(IN_REACH)
    assert network.held()["minecraft:gravel"] + len(left(turtle, GRAVEL)) == len(gravel)
    shown = {place for room in GALLERY | SHAFT for place in around(room)} - {BEHIND}
    assert {place for place in shown if before.get(place) != turtle.blocks.get(place)} == set()


async def test_a_turtle_that_was_cut_off_digs_its_way_out_through_gravel_that_it_saw_fall_in(
    control_server: ControlServer, turtle: FakeTurtle
):
    for z in (-2, -3, -4):
        del turtle.blocks[0, 41, z]
    await see_the_rock(control_server, turtle)
    turtle.blocks[0, 41, -3] = GRAVEL
    await control_server.turtles("position", 7, 0, 41, -4, "south")
    assert "gravel" in (await control_server.turtles("send", 7, "inspect")).text
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


async def test_a_turtle_leaves_ore_where_water_or_lava_would_run_in(control_server: ControlServer, turtle: FakeTurtle):
    beside_lava, below_gravel_and_water = (-7, 37, -5), (1, 42, -7)
    # Lava below a hole stays where it is, so the diamond above this one is dug.
    turtle.blocks |= {(-7, 37, -6): LAVA, (1, 40, -7): LAVA}
    turtle.blocks |= {(1, 43, -7): GRAVEL, (1, 44, -7): GRAVEL, (1, 45, -7): WATER}
    await see_the_rock(control_server, turtle)
    told = await mine(control_server)
    stays = {beside_lava, below_gravel_and_water}
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | stays
    assert f"left there: 2 {DIAMOND['name']} (one at " in told
    assert "left there: 2 " in await mine(control_server)


async def test_a_turtle_leaves_ore_at_the_edge_of_what_was_scanned_until_a_scan_shows_what_is_behind_it(
    control_server: ControlServer, turtle: FakeTurtle
):
    beside_water, beside_stone = (5, 43, -9), (-5, 43, -9)
    turtle.blocks |= {beside_water: DIAMOND, beside_stone: DIAMOND, (5, 43, -10): WATER}
    await see_the_rock(control_server, turtle)
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | {beside_water, beside_stone}

    done = await control_server.turtles("run", 7, "scan_from", "[[0, 41, -4]]", "--wait")
    assert done.exit_code == 0, done.text
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | {beside_water}


async def test_after_it_was_cut_off_a_turtle_carries_on_from_inside_its_tunnel(
    control_server: ControlServer, turtle: FakeTurtle
):
    await see_the_rock(control_server, turtle)
    turtle.seconds_per_command = 0.005
    await control_server.turtles("run", 7, "mine_from_door", *DOOR, '["diamond"]')
    while turtle.position is None or turtle.position.z > -5:
        await control_server.wait_for("turtle 7, online")
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    turtle.seconds_per_command = 0
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    await mine(control_server)
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


async def test_a_goal_mines_from_every_door_and_takes_each_ore_once(control_server: ControlServer, turtle: FakeTurtle):
    await see_the_rock(control_server, turtle)
    await control_server.turtles("goal", "mine_from_doors", "hill")
    await goal_says(control_server, "2 jobs done, done at", seconds=30)
    assert left(turtle, DIAMOND) == IN_THE_WALL
    assert left(turtle, COAL) == left(turtle, GOLD) == set()


async def test_a_goal_with_minutes_waits_for_new_ore_instead_of_ending(
    control_server: ControlServer, turtle: FakeTurtle
):
    await see_the_rock(control_server, turtle)
    await control_server.turtles("goal", "mine_from_doors", "hill", "minutes=0.02", "--spare")
    await goal_says(control_server, "2 jobs done, waiting for new ore on the map", seconds=30)
    turtle.blocks[-3, 44, -6] = COAL
    await see_the_rock(control_server, turtle)
    await goal_says(control_server, "3 jobs done, waiting for new ore on the map", seconds=30)
    assert left(turtle, COAL) == set()


async def test_an_open_tunnel_behind_one_door_hides_no_ore_from_the_next(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base(BASE.replace('[0, 41, 1, "south"]', '[4, 41, -1, "north"]'))
    of_the_other_door, beside_its_tunnel = (3, 41, -8), (2, 41, -8)
    turtle.blocks |= {(4, 41, -2): STONE, of_the_other_door: GOLD, beside_its_tunnel: COAL}
    await see_the_rock(control_server, turtle)
    done = await control_server.turtles("run", 7, "mine_from_door", 4, 41, -1, '["gold"]', "--wait")
    assert done.exit_code == 0, done.text
    assert of_the_other_door not in turtle.blocks
    await mine(control_server, '["coal"]')
    assert beside_its_tunnel not in turtle.blocks


async def test_a_goal_refuses_a_mine_without_doors(control_server: ControlServer):
    control_server.write_base(BASE.split("doors")[0])
    is_set = await control_server.turtles("goal", "mine_from_doors", "hill")
    assert is_set.text.endswith("has no doors in " + str(control_server.home / "base.toml"))
