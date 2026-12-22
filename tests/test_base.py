"""The places that `base.toml` names, and the way into a mine and out of it."""

from typing import Any

import msgspec
import pytest

from server.base import Base, Stop
from server.messages import Place, Position
from server.script import ScriptFailed
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import STONE, block

HOME: Place = (0, 64, 0)
MINE: dict[str, Any] = {"corners": [[10, 20], [-9, -20]], "top": 40, "shafts": [[-5, 0], [4, 2]]}
BASE = msgspec.convert({"homes": [[0, 64, 0], [0, 64, 1]], "mines": {"hill": MINE}}, Base)

BASE_FILE = """
[mines.hill]
corners = [[-9, -20], [10, 20]]
top = 40
shafts = [[4, 2]]
"""
GROUND = {(x, y, z): STONE for x in range(-10, 12) for y in range(30, 63) for z in range(-10, 12)}


def stops(here: Place, goal: Place) -> list[Stop]:
    return BASE.stops(here, goal, HOME)


def test_a_turtle_goes_into_a_mine_by_the_shaft_nearest_to_its_home():
    assert stops(HOME, (8, 30, 9)) == [((-5, None, 0), False), ((-5, 30, 0), True), ((8, 30, 9), True)]
    assert BASE.stops(HOME, (8, 30, 9), home=(9, 64, 0))[0] == ((4, None, 2), False)


def test_a_turtle_leaves_a_mine_the_same_way_and_digs_nothing_once_it_is_out():
    assert stops((8, 30, 9), HOME) == [((-5, 30, 0), True), ((-5, 63, 0), True), (HOME, False)]
    assert stops((-5, 50, 0), HOME)[0] == ((-5, 50, 0), True)


def test_inside_a_mine_it_goes_straight_unless_a_shaft_is_where_it_is():
    assert stops((8, 30, 9), (2, 36, 1)) == [((2, 36, 1), True)]
    assert stops((-5, 50, 0), (2, 36, 1)) == [((-5, 50, 0), True), ((-5, 36, 0), True), ((2, 36, 1), True)]


def test_what_stands_above_a_mine_is_not_in_it():
    # Such as a tree, whose lowest log can be lower than the turtle's home.
    assert BASE.mine_at(HOME, (8, 63, 9)) is None
    # A vein can lead out of a mine, but not up.
    assert BASE.mine_at(HOME, (18, 40, 9)) == BASE.mine("hill")
    assert BASE.mine_at(HOME, (8, 41, 9)) is None
    # A turtle that flies over a shaft is not in it.
    assert BASE.mine_at(HOME, (-5, 63, 0)) == BASE.mine("hill")
    assert BASE.mine_at(HOME, (-5, 64, 0)) is None
    assert stops((-5, 64, 0), HOME) == [(HOME, True)]


def test_of_two_mines_side_by_side_a_turtle_stays_in_the_one_it_works_in():
    mines = {"hill": MINE, "east": {"corners": [[11, -20], [30, 20]], "top": 40, "shafts": [[20, 0]]}}
    both = msgspec.convert({"mines": mines}, Base)
    # A vein leads from the one into the other, and the turtle follows it and comes back.
    for here, goal in [((18, 30, 0), (20, 30, 0)), ((9, 30, 0), (12, 30, 0)), ((12, 30, 0), (-3, 30, 0))]:
        assert both.stops(here, goal, HOME) == [(goal, True)], (here, goal)
    assert len(both.stops((-3, 30, 0), (25, 30, 0), HOME)) == 5


def test_a_mine_in_a_mountain_above_the_turtles_home_is_entered_and_left_from_above():
    high = msgspec.convert({"mines": {"peak": MINE | {"top": 90}}}, Base)
    home: Place = (40, 64, 0)
    assert high.stops(home, (8, 80, 9), home) == [((4, None, 2), False), ((4, 80, 2), True), ((8, 80, 9), True)]
    assert high.stops((8, 80, 9), home, home) == [((4, 80, 2), True), ((4, 90, 2), True), (home, False)]


def test_heights_are_given_or_go_down_from_the_top_and_never_above_it():
    mine = BASE.mine("hill")
    assert mine.levels((38, 30), apart=3, above=1) == (38, 30)
    assert list(mine.levels((), apart=3, above=1))[:2] == [39, 36]
    assert list(mine.levels((), apart=3, above=1))[-1] == -57
    with pytest.raises(ScriptFailed, match="this mine goes up to height 40, so 40 is too high here"):
        mine.levels((38, 40), apart=3, above=1)


def test_a_mine_is_shared_in_parts_side_by_side():
    wide = msgspec.convert(MINE | {"corners": [[40, 20], [-9, -20]]}, type(BASE.mine("hill")))
    assert wide.parts() == [(-9, -20, 14, 20), (15, -20, 38, 20), (39, -20, 40, 20)]


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_base(BASE_FILE)
    turtle.blocks = dict(GROUND)
    await control_server.turtles("position", 7, *HOME, "north")


async def run(control_server: ControlServer, *arguments: object) -> None:
    done = await control_server.turtles("run", 7, *arguments, "--wait")
    assert done.exit_code == 0, done.text


async def test_a_turtle_digs_only_the_shaft_and_its_way_below(control_server: ControlServer, turtle: FakeTurtle):
    await run(control_server, "go_to", 9, 35, 5, "dig=true")
    assert turtle.position is not None
    assert turtle.position.place == (9, 35, 5)
    dug = set(GROUND) - set(turtle.blocks)
    assert {place for place in dug if place[1] != 35} == {(4, y, 2) for y in range(36, 63)}
    assert len(dug) == 27 + 9

    # Gravel fell into the shaft, and other ground came down around the turtle's home.
    gravel = block("minecraft:gravel", "minecraft:mineable/shovel")
    turtle.blocks |= {(4, 41, 2): gravel, (4, 40, 2): gravel}
    await run(control_server, "go_home")
    assert turtle.position == Position(*HOME, "north")
    assert set(GROUND) - set(turtle.blocks) == dug


async def test_a_turtle_that_goes_home_from_above_the_mine_digs_nothing(
    control_server: ControlServer, turtle: FakeTurtle
):
    # It stands in a dip, lower than its home, and the only way out is up.
    for y in (61, 62):
        del turtle.blocks[-8, y, -8]
    await run(control_server, "go_to", -8, 61, -8)
    blocks = dict(turtle.blocks)
    await run(control_server, "go_home")
    assert turtle.position == Position(*HOME, "north")
    assert turtle.blocks == blocks


async def test_a_trip_down_a_shaft_that_takes_too_much_fuel_is_refused_at_the_top(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.fuel = 80
    await control_server.turtles("send", 7, "detect")
    refused = await control_server.turtles("run", 7, "go_to", 9, 35, 5, "dig=true", "--wait")
    assert refused.text.endswith("going to 9 35 5 and then home takes 86 fuel, and the turtle has 80")
    assert turtle.blocks == GROUND


async def test_one_command_shows_which_homes_are_free_and_what_is_dug(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base("corners = [[23, -16], [-40, 47]]\nhomes = [[0, 64, 0], [0, 64, 1]]\n" + BASE_FILE)
    # This opens a row of 14 of the 820 places that the mine has at each height.
    await run(control_server, "go_to", -9, 35, 2, "dig=true")
    assert (await control_server.turtles("base")).text.splitlines() == [
        "the whole base stays from -40 -16 to 23 47",
        "homes",
        "  0 64 0  turtle 7",
        "  0 64 1  free",
        "mine hill, from -9 -20 to 10 20, up to height 40",
        "  shafts at 4 2",
        "  in there now: turtle 7",
        "  open at each height: 35 2%",
    ]

    control_server.write_base("")
    shown = (await control_server.turtles("base")).text.splitlines()
    assert shown[1:] == ["  0 64 0  turtle 7", f"no mine is written down in {control_server.home}/base.toml yet"]
    control_server.write_base("homes = 3")
    wrong = await control_server.turtles("base")
    assert wrong.text == f"{control_server.home}/base.toml is wrong: Expected `array`, got `int` - at `$.homes`"


DOORS = [[-5, 30, -3, "north"], [4, 30, -3, "north"], [-5, 30, 5, "south"], [4, 13, 5, "south"]]
WITH_DOORS = msgspec.convert({"mines": {"hill": MINE | {"doors": DOORS}}}, Base)


def test_in_a_mine_with_doors_a_turtle_digs_nowhere_on_its_way():
    ways = [(HOME, (-5, 30, -3)), ((-5, 30, -3), HOME), ((-5, 30, -3), (-5, 30, 5))]
    assert not any(stop.digs for here, goal in ways for stop in WITH_DOORS.stops(here, goal, HOME))


def test_each_place_belongs_to_the_nearest_door_and_each_door_to_the_nearest_shaft():
    mine = WITH_DOORS.mine("hill")
    north_west, north_east, south_west, south_east = mine.doors
    assert mine.door_of((-9, 38, -12)) == north_west
    assert mine.door_of((1, 30, -12)) == north_east
    assert mine.door_of((4, 20, 9)) == south_east
    # A turtle's own doors come first, and then those of turtles that may not be there.
    assert mine.doors_of(HOME) == [north_west, south_west, north_east, south_east]
    assert mine.doors_of((9, 64, 0)) == [north_east, south_east, north_west, south_west]


def test_a_door_may_not_lead_out_of_the_mine():
    with pytest.raises(msgspec.ValidationError, match="the door at 10 30 0 leads out of the mine"):
        msgspec.convert({"mines": {"hill": MINE | {"doors": [[10, 30, 0, "east"]]}}}, Base)
