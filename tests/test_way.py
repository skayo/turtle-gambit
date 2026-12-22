import random
from collections import deque

import pytest

from server.messages import AIR, WATER, Block, Facing, Move, Place, Position
from server.way import Step, fewest_moves, find_way, find_way_to_face, what_could_run_in

START = Position(0, 64, 0, "north")


def walk(start: Position, way: list[Step] | None, world: dict[Place, bool]) -> Position:
    """Follows the way and checks that it never enters a block."""
    assert way is not None
    position = start
    for step in way:
        position = position.after(step)
        assert world.get(position.place) is not False
    return position


def wall(x: range, y: range, z: int) -> dict[Place, bool]:
    return {(a, b, z): False for a in x for b in y}


def room(middle: Place) -> dict[Place, bool]:
    x, y, z = middle
    sides = [(x + 1, y, z), (x - 1, y, z), (x, y + 1, z), (x, y - 1, z), (x, y, z + 1), (x, y, z - 1)]
    return dict.fromkeys(sides, False) | {middle: True}


def test_an_unseen_straight_line_is_followed():
    nothing_seen: dict[Place, bool] = {}
    way = find_way(START, (0, 66, -3), nothing_seen.get)
    assert walk(START, way, nothing_seen).place == (0, 66, -3)
    assert way is not None
    assert len(way) == 5


def test_a_wall_is_gone_around():
    world = wall(range(-5, 6), range(60, 70), -2)
    way = find_way(START, (0, 64, -4), world.get)
    assert walk(START, way, world).place == (0, 64, -4)


def test_at_any_height_the_lowest_way_over_a_wall_will_do():
    world = wall(range(-30, 31), range(40, 70), -2)
    way = find_way(START, (0, None, -4), world.get)
    assert walk(START, way, world).place == (0, 70, -4)


def test_there_is_no_way_into_or_out_of_a_closed_room():
    goal = (9, 64, 9)
    assert find_way(START, goal, room(goal).get) is None
    assert find_way(START, goal, room(START.place).get) is None


def test_there_is_no_way_into_a_block():
    assert find_way(START, (0, 64, -1), {(0, 64, -1): False}.get) is None


def known_detour(width: int) -> dict[Place, bool]:
    """An open tunnel that goes east, north, and back west, while the straight line north is unseen."""
    there = {(x, 64, 0): True for x in range(width + 1)}
    across = {(width, 64, -z): True for z in range(7)}
    back = {(x, 64, -6): True for x in range(width + 1)}
    return there | across | back


def test_a_known_way_is_taken_over_a_guess_unless_it_is_twice_as_long():
    goal = (0, 64, -6)
    short, long = known_detour(1), known_detour(9)
    way = find_way(START, goal, short.get)
    assert way is not None
    position = START
    for step in way:
        position = position.after(step)
        assert short.get(position.place) is True
    assert len(find_way(START, goal, long.get) or []) == 6


def test_a_turtle_backs_up_where_that_is_quicker_than_turning_around():
    def way_to(x: int, z: int, facing: Facing) -> list[Move] | None:
        return find_way_to_face(START, Position(x, 64, z, facing), lambda place: place != (0, 64, 2))

    assert way_to(0, 1, "north") == ["back"]
    assert way_to(0, -1, "north") == ["forward"]
    assert way_to(-1, 0, "east") == ["turnRight", "back"]
    # A block behind it is gone around.
    around = way_to(0, 3, "north")
    assert around is not None
    assert len(around) == 5
    assert way_to(0, 2, "north") is None


def test_a_way_to_face_is_given_up_soon_where_there_is_none():
    goal = (0, 64, -3)
    closed = room(goal)
    asked: list[Place] = []

    def may_enter(place: Place) -> bool:
        asked.append(place)
        return closed.get(place) is not False

    assert find_way_to_face(START, Position(*goal, "north"), may_enter) is None
    assert len(set(asked)) == len(asked) < 5_000


def test_fuel_is_counted_along_known_places_only():
    assert fewest_moves((0, 64, 0), (0, 64, -6), known_detour(9).get) == 24
    assert fewest_moves((0, 64, 0), (0, 64, -7), known_detour(9).get) is None


def test_no_way_is_shorter_than_the_one_found():
    chance = random.Random(1)
    reached = 0
    for _ in range(300):
        world = {(x, y, z): chance.random() > 0.35 for x in range(5) for y in range(4) for z in range(5)}
        outside = dict.fromkeys(
            ((x, y, z) for x in range(-1, 6) for y in range(-1, 5) for z in range(-1, 6) if (x, y, z) not in world),
            False,
        )
        world = outside | world | {(0, 0, 0): True}
        start = Position(0, 0, 0, chance.choice(["north", "east", "south", "west"]))
        goal = (4, 3, chance.randrange(5))
        way = find_way(start, goal, world.get)
        assert (None if way is None else len(way)) == steps_by_trying_everything(start, goal, world)
        if way is not None:
            reached += 1
            assert walk(start, way, world).place == goal
    assert 50 < reached < 300


def steps_by_trying_everything(start: Position, goal: Place, world: dict[Place, bool]) -> int | None:
    steps = {start: 0}
    waiting = deque([start])
    while waiting:
        position = waiting.popleft()
        if position.place == goal:
            return steps[position]
        for step in ("forward", "up", "down", "turnLeft", "turnRight"):
            following = position.after(step)
            if world[following.place] and following not in steps:
                steps[following] = steps[position] + 1
                waiting.append(following)
    return None


STONE = Block("minecraft:stone")
RAIL = Block("minecraft:rail", {}, {"minecraft:rails": True})


@pytest.mark.parametrize(
    ("cave", "runs_in"),
    [
        # Each is a cave seen from the side, with a hole in its floor or wall, and ~ for water and ? for the unseen.
        (["#~....#", "#####O#"], True),
        (["O....~#", "#######"], True),
        (["O......~#", "#########"], True),
        (["O.......~#", "##########"], False),
        (["~#######", ".......#", "######.#", "#O.....#"], True),
        (["#~.....#", "######.#", "#O.....#"], True),
        (["O...?#", "######"], True),
        (["O..#~#", "######"], False),
        (["O..#?#", "######"], False),
        (["O..==~#", "#######"], True),
        (["#O#", "#.#", "#~#"], False),
        (["#O#", "~..", "###"], False),
    ],
)
def test_what_could_run_into_a_hole(cave: list[str], runs_in: bool):
    kinds = {"#": STONE, ".": AIR, "~": WATER, "O": STONE, "=": RAIL}
    seen = {(x, -y, z): STONE for y in range(-1, 6) for x in range(-1, 12) for z in (-1, 0, 1)}
    seen |= {(x, -y, 0): kinds[kind] for y, row in enumerate(cave) for x, kind in enumerate(row) if kind != "?"}
    for y, row in enumerate(cave):
        if "?" in row:
            del seen[row.index("?"), -y, 0]
    [hole] = [(row.index("O"), -y, 0) for y, row in enumerate(cave) if "O" in row]
    found = list(what_could_run_in(hole, seen.get))
    assert bool(found) is runs_in
    assert all(place not in seen or seen[place] == WATER for place in found)


def test_a_fluid_is_looked_for_only_so_far_up():
    seen = {(x, y, z): STONE for x in (-1, 0, 1) for y in range(-1, 12) for z in (-1, 0, 1)}
    seen |= {(0, y, 0): AIR for y in range(1, 9)} | {(0, 9, 0): WATER}
    assert list(what_could_run_in((0, 0, 0), seen.get, up=8)) == [(0, 9, 0)]
    assert list(what_could_run_in((0, 0, 0), seen.get, up=7)) == []
