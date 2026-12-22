"""Which doors of a mine the goal `mine_from_doors` names, and how little of the map it reads to find out."""

import random
import sys
from collections.abc import Callable, Collection, Iterator, Mapping
from itertools import count, takewhile
from pathlib import Path
from typing import Any

import pytest

import goals
import scripts
from scripts.mine_from_door import SIDEWAYS, doors_with_ore, share_behind
from server import base, config
from server.base import Door, Mine
from server.feed import Feed
from server.fleet import Fleet
from server.goals import NextJob, Waiting
from server.map import Map
from server.messages import AIR, WATER, Block, Equipment, Place, Position
from server.script import Turtle, load
from server.store import Store
from server.way import around

ONE_DOOR = """
[mines.hill]
corners = [[-14, -16], [14, 16]]
top = 50
shafts = [[0, 0]]
doors = [[0, 41, -1, "north"]]
"""
TWO_DOORS = ONE_DOOR.replace('"north"]', '"north"], [0, 41, 1, "south"]')
ROCK: set[Place] = {(x, y, z) for x in range(-14, 15) for y in range(30, 53) for z in range(-16, 17)}
GALLERY: set[Place] = {(x, y, z) for x in range(-4, 5) for y in range(40, 43) for z in range(-1, 2)}

STONE = Block("minecraft:stone", {}, {"minecraft:mineable/pickaxe": True})
DIAMOND = Block("minecraft:diamond_ore", {}, STONE.tags | {"c:ores/diamond": True})
LAVA = Block("minecraft:lava", {"level": 0}, {"minecraft:replaceable": True})
OIL = Block("oritech:still_oil_block", {"level": 0})
GRAVEL = Block("minecraft:gravel", {}, {"c:gravels": True})
SAND = Block("minecraft:sand", {}, {"c:sands": True})
BEDROCK = Block("minecraft:bedrock")
FENCE = Block("minecraft:oak_fence", {"waterlogged": False})


class CountingMap(Map):
    """Counts the places that it was asked for."""

    read = 0

    def at(self, place: Place, since: float = 0) -> Block | None:
        self.read += 1
        return super().at(place, since)

    def between(self, low: Place, high: Place) -> dict[Place, Block]:
        found = super().between(low, high)
        self.read += len(found)
        return found

    def ores(self, low: Place, high: Place, kinds: Collection[str] | None = None) -> list[Place]:
        found = super().ores(low, high, kinds)
        self.read += len(found)
        return found

    def forget(self, *places: Place) -> None:
        for place in places:
            del self._seen[place]


@pytest.fixture(autouse=True)
def modules_stay(monkeypatch: pytest.MonkeyPatch):
    """Puts the scripts and goals back that loading a goal forgets, since other tests hold on to those they imported."""
    for package in (scripts, goals):
        monkeypatch.setattr(package, "__path__", package.__path__)
        for name, module in [*sys.modules.items()]:
            if name.startswith(f"{package.__name__}."):
                monkeypatch.setitem(sys.modules, name, module)
                monkeypatch.setattr(package, name.rpartition(".")[2], module)


@pytest.fixture
def map(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CountingMap:
    monkeypatch.setenv("TURTLE_GAMBIT_HOME", str(tmp_path))
    config.path().write_text(config.EXAMPLE)
    base.path().write_text(TWO_DOORS)
    map = CountingMap(tmp_path / "turtles.db", Feed())
    map.see_all(dict.fromkeys(ROCK, STONE) | dict.fromkeys(GALLERY, AIR))
    return map


@pytest.fixture
def turtle(tmp_path: Path, map: CountingMap) -> Turtle:
    return turtle_with(tmp_path, map, Equipment(left="minecraft:diamond_pickaxe"))


def turtle_with(
    tmp_path: Path, map: CountingMap, equipment: Equipment, rules: config.CurrentRules | None = None
) -> Turtle:
    feed = Feed()
    rules = rules or config.CurrentRules(config.load())
    turtle = Fleet(Store(tmp_path / "turtles.db", feed), map, feed, rules).admit(7)
    turtle.state.position = turtle.state.home = Position(0, 64, 0, "south")
    turtle.state.equipment = equipment

    def refuse(action: str, arguments: list[Any], look: bool) -> list[Any]:
        raise AssertionError(f"a goal had the turtle {action}")

    return Turtle(turtle, map, refuse)


def named(turtle: Turtle, *ores: str) -> list[Place]:
    """What the control server hears from the goal, which it loads anew each time."""
    return named_by(load("goals", "mine_from_doors"), turtle, *ores)


def named_by(goal: Callable[..., Iterator[NextJob]], turtle: Turtle, *ores: str) -> list[Place]:
    return [(job.arguments["x"], job.arguments["y"], job.arguments["z"]) for job in goal(turtle, "hill", ores)]


def reached_from(start: Place, is_open: Callable[[Place], bool]) -> set[Place]:
    found, edge = {start}, [start]
    while edge:
        for place in around(edge.pop()):
            if place not in found and is_open(place):
                found.add(place)
                edge.append(place)
    return found


def flooded(blocks: Mapping[Place, Block], holes: set[Place]) -> set[Place]:
    """Where fluids get to once these holes are open: down as far as they can, and 7 blocks sideways wherever they land."""

    def lets_in(place: Place) -> bool:
        return place in holes or (place in blocks and blocks[place].is_open)

    starts, wet = {place for place, block in blocks.items() if block.spills}, set[Place]()
    while starts:
        edge = starts
        for _ in range(7):
            level = {beside for place in edge for beside in around(place) if beside[1] == place[1] and lets_in(beside)}
            edge = level - starts
            starts |= edge
        wet |= starts
        starts = {(x, y - 1, z) for x, y, z in starts if lets_in((x, y - 1, z))} - wet
    return wet


def rooms_and_rock(blocks: Mapping[Place, Block], mine: Mine, door: Door) -> tuple[set[Place], set[Place]]:
    """The rooms that a door opens into, and what is its own of the rock that is in none of them and beside none."""
    x, y, z = door.place
    reach = {
        (px, py, pz) for px, py, pz in ROCK if abs(px - x) <= SIDEWAYS and abs(py - y) <= 8 and abs(pz - z) <= SIDEWAYS
    }
    looked_at = {
        (px, py, pz)
        for px, py, pz in ROCK
        if abs(px - x) <= SIDEWAYS + 2 and abs(py - y) <= 10 and abs(pz - z) <= SIDEWAYS + 2
    }
    open_there = {place for place in looked_at if blocks[place].is_open} - {door.behind for door in mine.doors}
    rooms = reached_from(door.place, open_there.__contains__)
    own = {place for place in reach if mine.covers(place) and mine.door_of(place) == door}
    return rooms, {place for place in own - rooms if rooms.isdisjoint(around(place))} | {door.behind} & own


def gravel_above(blocks: Mapping[Place, Block], place: Place) -> set[Place]:
    x, y, z = place
    return set(takewhile(lambda above: blocks.get(above) == GRAVEL, ((x, up, z) for up in count(y + 1))))


def test_a_goal_reads_little_of_the_map_where_no_turtle_can_get_to_the_ore(turtle: Turtle, map: CountingMap):
    # One touches lava, one shows in the gallery, and one lies in bedrock, behind each door.
    for z in (-1, 1):
        closed_in = (-6, 44, 9 * z)
        map.see_all(dict.fromkeys(around(closed_in), BEDROCK))
        map.see_all({(6, 38, 6 * z): LAVA, (6, 38, 7 * z): DIAMOND, (3, 41, 2 * z): DIAMOND, closed_in: DIAMOND})
    map.read = 0
    assert named(turtle) == named(turtle, "diamond") == []
    assert map.read < len(ROCK) / 15


def test_a_goal_names_no_door_whose_only_way_to_ore_is_a_tunnel_that_turtles_leave_alone(
    tmp_path: Path, map: CountingMap
):
    ore, tunnel = (0, 44, -9), (0, 44, -8)
    map.see_all(dict.fromkeys(around(ore), BEDROCK) | {ore: DIAMOND, tunnel: AIR})
    pickaxe = Equipment(left="minecraft:diamond_pickaxe")
    assert named(turtle_with(tmp_path, map, pickaxe)) == [(0, 41, -1)]
    config.path().write_text(config.EXAMPLE + f"leave_alone = [[{[*tunnel]}, {[*tunnel]}]]")
    assert named(turtle_with(tmp_path, map, pickaxe)) == []


def test_a_goal_reads_nothing_but_the_ores_where_there_are_none(turtle: Turtle, map: CountingMap):
    map.read = 0
    assert named(turtle) == []
    assert map.read == 0


def test_a_goal_names_the_one_door_of_a_mine(turtle: Turtle, map: CountingMap):
    base.path().write_text(ONE_DOOR)
    assert named(turtle) == []
    map.see((3, 44, -9), DIAMOND)
    assert named(turtle) == named(turtle, "diamond") == [(0, 41, -1)]
    assert named(turtle, "gold") == []


def test_a_goal_names_a_door_for_ore_as_far_sideways_as_a_turtle_digs(turtle: Turtle, map: CountingMap):
    base.path().write_text(ONE_DOOR.replace("[[-14, -16], [14, 16]]", "[[-60, -20], [60, 20]]"))
    map.see_all({(x, y, z): STONE for x in range(13, SIDEWAYS + 4) for y in range(38, 45) for z in range(-6, 0)})
    map.see((SIDEWAYS + 1, 41, -3), DIAMOND)
    assert named(turtle) == []
    map.see((SIDEWAYS, 41, -3), DIAMOND)
    assert named(turtle) == [(0, 41, -1)]
    # It is out of reach itself, and would still run in.
    map.see((SIDEWAYS + 1, 41, -3), WATER)
    assert named(turtle) == []


@pytest.mark.parametrize("side", list(around((0, 0, 0))))
def test_a_turtle_digs_nothing_beside_a_place_that_nobody_saw(
    turtle: Turtle, map: CountingMap, tmp_path: Path, side: Place
):
    base.path().write_text(ONE_DOOR)
    ore = 6, 38, -8
    map.see(ore, DIAMOND)
    assert named(turtle) == [(0, 41, -1)]
    x, y, z = (a + b for a, b in zip(ore, side, strict=True))
    map.forget((x, y, z))
    assert named(turtle) == []
    # A turtle that goes past can see it, and so can a scan.
    map.see((x, y, z), STONE)
    assert named(turtle) == [(0, 41, -1)]


@pytest.mark.parametrize("fluid", [WATER, LAVA, OIL, None], ids=["water", "lava", "oil", "nobody saw what"])
@pytest.mark.parametrize("ore", [(5, 36, -8), (4, 37, -8)], ids=["in the floor", "in the wall"])
def test_a_turtle_opens_no_cave_with_a_pool_several_blocks_away(
    turtle: Turtle, map: CountingMap, tmp_path: Path, ore: Place, fluid: Block | None
):
    base.path().write_text(ONE_DOOR)
    map.see_all({(x, y, -8): AIR for x in range(5, 11) for y in (37, 38)} | {ore: DIAMOND})
    assert named(turtle) == [(0, 41, -1)]
    pool = 10, 37, -8
    map.see(pool, fluid or STONE)
    if fluid is None:
        map.forget(pool)
    assert named(turtle) == []


@pytest.mark.parametrize("falling", [GRAVEL, SAND], ids=["gravel", "sand"])
@pytest.mark.parametrize(
    ("ore", "height", "beside", "is_named"),
    [
        ((6, 38, -8), 1, {}, True),
        ((6, 38, -8), 4, {}, True),
        ((6, 38, -8), 4, {(6, 43, -8): AIR, (7, 38, -9): AIR}, True),
        ((6, 38, -8), 4, {(6, 43, -8): WATER}, False),
        ((6, 38, -8), 4, {(6, 43, -8): LAVA}, False),
        ((6, 38, -8), 4, {(7, 42, -8): WATER}, False),
        ((6, 38, -8), 4, {(6, 40, -9): LAVA}, False),
        ((6, 38, -8), 4, {(6, 43, -8): None}, False),
        ((6, 38, -8), 4, {(5, 41, -8): None}, False),
        ((3, 36, -1), 2, {}, True),
        ((3, 36, -1), 3, {}, False),
        ((5, 37, -1), 2, {}, True),
        ((5, 37, -1), 3, {}, False),
        ((6, 38, -8), 4, {(6, 40, -8): BEDROCK, (6, 43, -8): WATER}, True),
    ],
    ids=[
        "of one block",
        "of four",
        "below a cave",
        "below water",
        "below lava",
        "beside water",
        "beside lava",
        "whose top nobody saw",
        "beside a place that nobody saw",
        "that ends below the floor of a gallery",
        "that is the floor of a gallery",
        "that ends below the wall of a gallery",
        "that is the wall of a gallery",
        "that bedrock holds up below water",
    ],
)
def test_a_turtle_digs_ore_from_under_a_column(
    turtle: Turtle,
    map: CountingMap,
    tmp_path: Path,
    falling: Block,
    ore: Place,
    height: int,
    beside: dict[Place, Block | None],
    is_named: bool,
):
    base.path().write_text(ONE_DOOR)
    x, y, z = ore
    map.see_all({(x, y + up, z): falling for up in range(1, height + 1)} | {ore: DIAMOND})
    map.see_all({place: block for place, block in beside.items() if block})
    map.forget(*(place for place, block in beside.items() if not block))
    assert named(turtle) == ([(0, 41, -1)] if is_named else [])
    share = share_behind(turtle, (0, 41, -1))
    assert share.may_enter(ore) is is_named


@pytest.mark.parametrize("seed", range(8))
def test_a_turtle_knows_each_room_whatever_it_asks_about_first(turtle: Turtle, map: CountingMap, seed: int):
    chance = random.Random(seed)
    # Long tunnels with many turns, some from the gallery and some that touch no room.
    tunnels = set[Place]()
    for start in [*chance.sample(sorted(GALLERY), 6), *chance.sample(sorted(ROCK), 6)]:
        place = start
        for _ in range(60):
            step = chance.choice(around(place))
            place = step if step in ROCK else place
            tunnels.add(place)
    blocks = dict.fromkeys(ROCK, STONE) | dict.fromkeys(GALLERY | tunnels, AIR)
    map.see_all(blocks)
    mine = base.load().mine("hill")
    for door in mine.doors:
        _, rock = rooms_and_rock(blocks, mine, door)
        for _ in range(5):
            share = share_behind(turtle, door.place, reads_all=chance.random() < 0.5)
            asked = chance.sample(sorted(ROCK), len(ROCK))
            assert {place for place in asked if share.is_in_it(place)} == rock


def test_a_closed_door_is_settled_without_a_search_through_all_the_rock(turtle: Turtle, map: CountingMap):
    base.path().write_text(ONE_DOOR)
    map.see_all(dict.fromkeys(set(around((0, 41, -2))) - {(0, 41, -1)}, BEDROCK) | {(3, 44, -9): DIAMOND})
    map.read = 0
    assert named(turtle) == []
    assert map.read < len(ROCK) / 10


def test_the_next_turtle_of_a_goal_hears_what_the_first_one_did_and_a_job_looks_again(turtle: Turtle, map: CountingMap):
    base.path().write_text(ONE_DOOR)
    ore = 3, 44, -9
    map.see(ore, DIAMOND)
    goal = load("goals", "mine_from_doors")
    assert named_by(goal, turtle) == [(0, 41, -1)]
    map.read = 0
    assert named_by(goal, turtle) == [(0, 41, -1)]
    assert map.read == 1  # the ore

    # The rock changes before the job begins. It digs by what the map holds then, whatever the goal still says.
    assert share_behind(turtle, (0, 41, -1)).may_enter(ore)
    map.see((3, 45, -9), LAVA)
    assert named_by(goal, turtle) == [(0, 41, -1)]
    for reads_all in (True, False):
        assert not share_behind(turtle, (0, 41, -1), reads_all).may_enter(ore)
    assert named(turtle) == []


def test_a_turtle_without_a_pickaxe_does_not_hear_what_one_with_a_pickaxe_did(
    turtle: Turtle, map: CountingMap, tmp_path: Path
):
    map.see((3, 44, -9), DIAMOND)
    mine = base.load().mine("hill")
    assert [door.place for door in doors_with_ore(turtle, mine)] == [(0, 41, -1)]
    assert list(doors_with_ore(turtle_with(tmp_path, map, Equipment()), mine)) == []


@pytest.mark.parametrize("seed", range(8))
def test_a_goal_names_just_the_doors_that_a_way_leads_from_to_an_ore(turtle: Turtle, map: CountingMap, seed: int):
    chance = random.Random(seed)
    blocks = dict.fromkeys(ROCK, STONE) | dict.fromkeys(GALLERY, AIR)
    # Few enough ores that some doors have none in reach, and enough of the rest to close some in.
    for block, blobs, size in (
        (AIR, 12, 4),
        (GRAVEL, 40, 3),
        (LAVA, 12, 2),
        (BEDROCK, 60, 4),
        (FENCE, 30, 3),
        (DIAMOND, 2, 1),
    ):
        for x, y, z in chance.sample(sorted(ROCK - GALLERY), blobs):
            ends = [chance.randint(1, size) for _ in range(3)]
            blob = {(x + a, y + b, z + c) for a in range(ends[0]) for b in range(ends[1]) for c in range(ends[2])}
            blocks |= dict.fromkeys(blob & ROCK - GALLERY, block)
    map.see_all(blocks)

    mine = base.load().mine("hill")
    behind_doors = {door.behind for door in mine.doors}
    with_ore: list[Place] = []
    for door in mine.doors:
        share, share_for_the_goal = share_behind(turtle, door.place), share_behind(turtle, door.place, reads_all=False)
        rooms, beside_no_room = rooms_and_rock(blocks, mine, door)
        assert {place for place in ROCK if share.is_in_it(place)} == beside_no_room
        assert {place for place in ROCK if share_for_the_goal.is_in_it(place)} == beside_no_room
        assert all(share.may_enter(place) == share_for_the_goal.may_enter(place) for place in ROCK)
        fences = {place for place in ROCK - behind_doors if blocks[place] == FENCE}
        in_rooms = {place for place in fences if not rooms.isdisjoint(around(place))}
        in_rooms = {place for start in in_rooms for place in reached_from(start, fences.__contains__)}
        if share.may_enter(door.behind):
            dug = reached_from(door.behind, share.may_enter)
            holes = {place for place in dug - {door.behind} if not blocks[place].is_open}
            assert in_rooms.isdisjoint(beside for place in holes for beside in around(place))
            for place in dug:
                if not blocks[place].is_open:
                    falls = gravel_above(blocks, place)
                    assert falls <= beside_no_room
                    beside_holes = {beside for one in {place} | falls for beside in around(one)}
                    assert beside_holes <= ROCK
                    below = place[0], place[1] - 1, place[2]
                    assert not any(blocks[beside].spills for beside in beside_holes - {below})
            assert not flooded(blocks, holes := {place for place in dug if not blocks[place].is_open}) & holes
            with_ore += [door.place] if any(blocks[place] == DIAMOND for place in dug) else []
    assert named(turtle) == with_ore


@pytest.fixture
def rules(map: CountingMap) -> config.CurrentRules:
    """Turtles stay in the player's own chunk, so with the player in the chunk 0 0, no farther than x 0 to 15."""
    config.path().write_text(config.EXAMPLE + 'stay_near = { player = "some_player", chunks = 0 }')
    return config.CurrentRules(config.load())


def heard(turtle: Turtle) -> tuple[list[Place], str | None]:
    """The doors that the goal names, and what it waits for after them."""
    doors: list[Place] = []
    try:
        for job in load("goals", "mine_from_doors")(turtle, "hill"):
            doors.append((job.arguments["x"], job.arguments["y"], job.arguments["z"]))
    except Waiting as reason:
        return doors, str(reason)
    return doors, None


def test_a_goal_waits_for_the_player_while_only_ore_past_the_edge_is_left(
    map: CountingMap, tmp_path: Path, rules: config.CurrentRules
):
    base.path().write_text(ONE_DOOR.replace('-1, "north"', '1, "south"'))
    turtle = turtle_with(tmp_path, map, Equipment(left="minecraft:diamond_pickaxe"), rules)
    door, too_far = (0, 41, 1), "for the player to come closer to more ore"
    map.see((-3, 44, 9), DIAMOND)
    assert heard(turtle) == ([door], None)  # nobody knows where the player is
    rules.player_is_in((0, 0))
    assert heard(turtle) == ([], too_far)
    map.see((3, 44, 9), DIAMOND)
    assert heard(turtle) == ([door], None)
    map.see((3, 44, 9), STONE)
    rules.player_is_in((-1, 0))  # the ore is in reach, but not the door
    assert heard(turtle) == ([], too_far)
    rules.player_is_in(None)
    assert heard(turtle) == ([door], None)
    map.see((-3, 44, 9), STONE)
    rules.player_is_in((0, 0))
    assert heard(turtle) == ([], None)
