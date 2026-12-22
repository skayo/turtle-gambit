"""A pretend turtle that digs chosen ores out of solid rock."""

import re

import pytest

from server.messages import Place, Position
from server.way import around
from tests.conftest import SCANNER, ControlServer, FakeTurtle
from tests.test_digging import CHEST, STONE, block
from tests.test_goals import goal_says
from tests.test_storage import Network, chest, stack

HOME = Position(0, 64, 0, "north")
# So wide that turtles share it in two parts, the second one a single block wide.
BASE = """
[mines.hill]
corners = [[0, 0], [24, 16]]
top = 57
shafts = [[2, 3]]
"""
AREA = (0, 0, 24, 16, 50)
DIAMOND = block("minecraft:diamond_ore", "c:ores", "c:ores/diamond", "minecraft:mineable/pickaxe")
GOLD = block("minecraft:gold_ore", "c:ores", "c:ores/gold", "minecraft:mineable/pickaxe")
COAL = block("minecraft:coal_ore", "c:ores", "c:ores/coal", "minecraft:mineable/pickaxe")

DIAMONDS: set[Place] = {(3, 55, 4), (3, 56, 4), (4, 56, 4), (20, 42, 16), (24, 57, 0)}
DIAMONDS_OUTSIDE: set[Place] = {(25, 50, 5), (5, 58, 5), (5, 41, 5)}


@pytest.fixture(autouse=True)
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """The storage at the turtle's home."""
    control_server.write_base(BASE)
    await carry(control_server, turtle, SCANNER)
    turtle.blocks = {(x, y, z): STONE for x in range(-9, 34) for y in range(40, 62) for z in range(-9, 26)}
    turtle.blocks |= dict.fromkeys(DIAMONDS | DIAMONDS_OUTSIDE, DIAMOND)
    turtle.blocks |= {(8, 52, 9): GOLD, (9, 52, 9): GOLD, (6, 51, 6): COAL}
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64))})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


async def carry(control_server: ControlServer, turtle: FakeTurtle, upgrade: str | None) -> None:
    """Puts an upgrade on the turtle's other side, which it tells the control server of when it connects."""
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    turtle.other_tool = upgrade
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")


def left(turtle: FakeTurtle, ore: dict[str, object]) -> set[Place]:
    return {place for place, there in turtle.blocks.items() if there == ore}


async def run(control_server: ControlServer, *ores: str) -> None:
    wanted = f"[{', '.join(f'"{ore}"' for ore in ores)}]"
    done = await control_server.turtles("run", 7, "mine_ore", *AREA, wanted, "--wait")
    assert done.exit_code == 0, done.text


async def test_a_turtle_brings_home_the_chosen_ores_of_its_area_and_little_else(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    await run(control_server, "diamond", "gold")
    assert left(turtle, DIAMOND) == DIAMONDS_OUTSIDE
    assert left(turtle, GOLD) == set()
    assert left(turtle, COAL) == {(6, 51, 6)}
    assert turtle.position == HOME
    assert turtle.slots == [None] * 16
    held = network.held()
    assert held["minecraft:diamond_ore"] == len(DIAMONDS)
    assert held["minecraft:gold_ore"] == 2
    assert held["minecraft:stone"] < 150
    assert [command["action"] for command in turtle.seen].count("scan") == 2

    # The map knows that nothing is left.
    fuel = turtle.fuel
    await run(control_server, "diamond", "gold")
    assert turtle.fuel == fuel


async def test_a_turtle_that_is_full_goes_home_and_carries_on(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    turtle.slots = [None] * 8
    rock = [place for place, there in turtle.blocks.items() if there == STONE]
    turtle.blocks |= {place: block(f"minecraft:rock_{sum(place) % 9}") for place in rock}
    await run(control_server, "diamond")
    assert left(turtle, DIAMOND) & DIAMONDS == set()
    assert network.held()["minecraft:diamond_ore"] == len(DIAMONDS)
    assert turtle.position == HOME
    assert [command["action"] for command in turtle.seen].count("scan") == 2


async def test_a_job_tells_which_ore_it_could_not_get_to(control_server: ControlServer, turtle: FakeTurtle):
    in_a_vault: Place = (12, 45, 12)
    turtle.blocks |= dict.fromkeys(around(in_a_vault), CHEST) | {in_a_vault: DIAMOND}
    done = await control_server.turtles("run", 7, "mine_ore", *AREA, '["diamond"]', "--wait")
    assert done.exit_code == 0, done.text
    assert done.text.endswith("\nleft there: 1 minecraft:diamond_ore (one at 12 45 12)")
    assert left(turtle, DIAMOND) == DIAMONDS_OUTSIDE | {in_a_vault}


async def test_a_job_fails_when_no_way_leads_to_where_it_has_to_scan(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_rules("leave_alone = [[[6, 48, 6], [10, 52, 10]]]")
    failed = await control_server.turtles("run", 7, "mine_ore", 0, 0, 16, 16, 50, '["diamond"]', "--wait")
    assert failed.exit_code == 1, failed.text
    assert failed.text.endswith("no way leads to 8 50 8 for a scan, so the map lacks some of what is around it")
    assert turtle.position == HOME


async def test_a_goal_digs_the_ores_of_a_whole_mine_and_leaves_what_no_turtle_digs(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    tough = block("minecraft:deepslate_diamond_ore", "c:ores/diamond", "minecraft:incorrect_for_diamond_tool")
    in_a_vault: Place = (12, 45, 12)
    around_it = [(11, 45, 12), (13, 45, 12), (12, 44, 12), (12, 46, 12), (12, 45, 11), (12, 45, 13)]
    middle: Place = (8, 50, 8)
    turtle.blocks |= {middle: CHEST, (6, 47, 9): tough} | dict.fromkeys(around_it, CHEST)
    # The turtle already knows of the chest in the middle of what it scans first.
    await control_server.turtles("run", 7, "go_to", 8, 50, 7, "dig=true", "--wait")
    await control_server.turtles("send", 7, "turnRight")
    await control_server.turtles("send", 7, "turnRight")

    is_set = await control_server.turtles("goal", "mine_ore", "hill", '["diamond"]', "[50]")
    assert is_set.exit_code == 1
    await control_server.turtles("send", 7, "scan")
    await goal_says(control_server, "2 jobs done, done at", seconds=30)
    assert left(turtle, DIAMOND) == DIAMONDS_OUTSIDE
    assert left(turtle, tough) == {(6, 47, 9)}
    assert left(turtle, CHEST) == {middle, *around_it}
    assert in_a_vault in turtle.blocks
    assert network.held()["minecraft:diamond_ore"] == len(DIAMONDS)
    assert turtle.position == HOME


async def test_a_goal_names_the_ores_it_knows_when_it_is_asked_for_another_one(
    control_server: ControlServer, turtle: FakeTurtle
):
    asked = "goal", "mine_ore", "hill", '["diamonds", "gold"]'
    unseen = await control_server.turtles(*asked)
    assert unseen.text.endswith("no turtle has seen an ore called diamonds or gold yet, only none at all")
    await control_server.turtles("drop", 1)
    await run(control_server, "gold")
    unknown = await control_server.turtles(*asked)
    assert unknown.exit_code == 1
    assert unknown.text.endswith("no turtle has seen an ore called diamonds yet, only coal, diamond, gold")


async def test_without_heights_a_goal_goes_from_the_bottom_to_the_top_of_the_mine(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base(BASE.replace("top = 57", "top = -20").replace("[24, 16]", "[4, 4]"))
    turtle.blocks = {(0, 65, 0): DIAMOND}
    await control_server.turtles("send", 7, "inspectUp")
    await control_server.turtles("goal", "mine_ore", "hill", '["diamond"]')
    await goal_says(control_server, "3 jobs done, done at", seconds=30)
    jobs = (await control_server.turtles("jobs")).text
    assert re.findall(r" y=(-\d+)", jobs) == ["-20", "-34", "-51"]


async def test_a_turtle_without_a_scanner_gets_no_job(control_server: ControlServer, turtle: FakeTurtle):
    await carry(control_server, turtle, None)
    await control_server.turtles("goal", "mine_ore", "hill", '["diamond"]')
    await goal_says(control_server, "waiting for an idle turtle, since turtle 7 carries no scanner")
