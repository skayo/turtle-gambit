"""Plans, the order to build them in, and the scripts that build, on a pretend turtle that places blocks."""

from itertools import product
from typing import Any

from server.fleet import PLACINGS
from server.messages import Block, Place
from server.placing import building_order, ways_to_place
from server.plan import Plan, items_for, write_plan
from tests.conftest import SCANNER, Command, ControlServer, FakeTurtle
from tests.test_digging import block as seen
from tests.test_previews import shown_blocks
from tests.test_storage import HOME, Network, at_home, carries, chest, failure_of, run, stack

__all__ = ["at_home"]


def block(name: str, **state: object) -> Block:
    return Block(f"minecraft:{name}", state)


class Site(Network):
    """The storage at home, for a turtle that can place what it holds."""

    def __call__(self, command: Command) -> dict[str, Any] | None:
        if command["action"] not in PLACINGS or self._turtle.position is None:
            return super().__call__(command)
        place = self._turtle.position.beside(PLACINGS[command["action"]])
        held = self._turtle.slots[self._turtle.selected]
        assert held
        there = self._turtle.blocks.get(place)
        if there and held["name"].endswith("_axe") and there["name"].endswith("_log"):
            if there["name"].startswith("minecraft:stripped_"):
                return {"returned": [False, "Cannot place item here"]}
            there["name"] = there["name"].replace("minecraft:", "minecraft:stripped_")
            return {"returned": [True]}
        is_slab = held["name"].endswith("_slab")
        if there and (there["name"] != held["name"] or there["state"] != {"type": "bottom"}):
            return {"returned": [False, "Cannot place block here"]}
        state = {"type": "double" if there else "bottom"} if is_slab else {}
        self._turtle.blocks[place] = seen(held["name"]) | {"state": state}
        count = held["count"] - 1
        self._turtle.slots[self._turtle.selected] = held | {"count": count} if count else None
        return {"returned": [True]}


def built(turtle: FakeTurtle) -> dict[Place, str]:
    return {place: block["name"].removeprefix("minecraft:") for place, block in turtle.blocks.items()}


async def test_a_turtle_builds_a_wall_and_comes_home(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = site = Site(turtle, {"minecraft:chest_0": chest(stack("stone", 20), stack("coal", 64))})
    told = await run(control_server, "fill", "stone", 5, 64, -3, 5, 66, 0)
    assert told == "12 blocks are in place"
    assert built(turtle) == {(5, y, z): "stone" for y in (64, 65, 66) for z in range(-3, 1)}
    assert turtle.position == HOME
    assert site.held()["minecraft:stone"] == 8

    # Started again for a longer wall, it places only what is missing.
    await run(control_server, "fill", "stone", 5, 64, -5, 5, 66, 0)
    assert len(built(turtle)) == 18
    assert site.held()["minecraft:stone"] == 2


class SiteWithAmendments(Site):
    """Where a lantern that is placed against a wall hangs on it, as with the mod Amendments."""

    def __call__(self, command: Command) -> dict[str, Any] | None:
        answer = super().__call__(command)
        if command["action"] == "place" and self._turtle.position:
            placed = self._turtle.blocks[self._turtle.position.beside("front")]
            if placed["name"] == "minecraft:lantern":
                placed["name"] = "amendments:wall_lantern"
        return answer


async def test_a_lantern_that_comes_out_on_a_wall_counts_as_placed(control_server: ControlServer, turtle: FakeTurtle):
    # A turtle gets only to its side, since there is a block above it and one below.
    nook = {place: block("stone") for place in [(0, 0, 0), (1, 1, 0), (0, 2, 0)]}
    write_plan(control_server.home / "plans/nook.nbt", nook | {(0, 1, 0): block("lantern", hanging=True)})
    stored = chest(stack("stone", 3), stack("lantern", 1), stack("coal", 64))
    turtle.answers = SiteWithAmendments(turtle, {"minecraft:chest_0": stored})
    told = await run(control_server, "build", "nook", 5, 64, -3)
    assert told.splitlines() == [
        "4 blocks are in place, and 1 came out different:",
        "1 minecraft:lantern that is on a wall (one at 5 65 -3)",
    ]


def test_what_is_on_a_wall_takes_the_same_item():
    for on_a_wall, item in {
        "amendments:wall_lantern": "minecraft:lantern",
        "amendments:everythingcopper/wall_copper_lantern": "everythingcopper:copper_lantern",
        "minecraft:wall_torch": "minecraft:torch",
        "minecraft:oak_wall_hanging_sign": "minecraft:oak_hanging_sign",
        "mcwlights:wall_lantern": "mcwlights:wall_lantern",
    }.items():
        assert items_for(Block(on_a_wall)) == [item]


async def test_a_plan_is_checked_against_the_map_and_the_storage(control_server: ControlServer, turtle: FakeTurtle):
    floor = {(x, 0, z): block("stone") for x in range(10) for z in range(20)}
    posts = {(x, 1, 0): block("oak_log", axis="y") for x in range(3)}
    write_plan(control_server.home / "plans/floor.nbt", {**floor, **posts, (5, 1, 5): block("chest")})

    async def checked(*without: str) -> list[str]:
        told = await control_server.turtles("check", "floor", 1, 66, -8, *(("--without", *without) if without else ()))
        assert told.exit_code == 1, told.text
        return told.text.splitlines()

    assert await checked() == [
        "0 of 204 blocks are in place",
        "still missing: 200 minecraft:stone (one at 1 66 -8)",
        "still missing: 3 minecraft:oak_log (one at 1 67 -8)",
        "still missing: 1 minecraft:chest (one at 6 67 -3)",
        "no turtle has counted the storage yet, so this takes:",
        "  200 minecraft:stone (3 stacks and 8)",
        "  3 minecraft:oak_log",
        "  1 minecraft:chest",
    ]

    # Out of that, a turtle smelts 8 more stones and makes the chest.
    stored = chest(*[stack("stone", 64)] * 2, stack("cobblestone", 8), stack("coal", 1), stack("oak_planks", 8))
    turtle.answers = Site(turtle, {"minecraft:chest_0": stored})
    await run(control_server, "storage")
    turtle.blocks = {
        (1, 66, -8): seen("minecraft:stone"),
        (1, 67, -8): seen("minecraft:oak_log", "minecraft:logs") | {"state": {"axis": "x"}},
        (2, 67, -8): seen("minecraft:dirt"),
    }
    turtle.other_tool = SCANNER
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    told = await checked()
    assert told[0] == "2 of 204 blocks are in place"
    assert "in the way: 1 minecraft:dirt (one at 2 67 -8)" in told
    assert "came out different: 1 minecraft:oak_log with axis=x instead of y (one at 1 67 -8)" in told
    assert told[-4].startswith("left to gather, after what the storage held when turtle 7 counted it at ")
    assert told[-3:] == [
        "  63 minecraft:cobblestone",
        "  8 minecraft:coal",
        "  2 minecraft:oak_log",
    ]
    only_logs = await checked("minecraft:stone", "minecraft:chest")
    assert only_logs[0] == "1 of 3 blocks are in place"
    assert only_logs[-1] == "  2 minecraft:oak_log"


async def test_the_map_shows_ahead_what_a_turtle_builds(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Site(turtle, {})
    carries(turtle, stack("stone", 4), stack("lantern", 1))
    write_plan(
        control_server.home / "plans/lamp.nbt",
        {(0, 0, 0): block("stone"), (0, 1, 0): block("lantern", hanging=False), (1, 0, 0): block("water")},
    )
    lamp = "build", "lamp", 3, 64, -4, 'without=["minecraft:water"]'
    ahead = await shown_blocks(control_server, *lamp)
    assert ahead == {(3, 64, -4): block("stone"), (3, 65, -4): block("lantern", hanging=False)}

    wall = "fill", "stone", 5, 66, -4, 5, 64, -4, "dig=true"
    ahead |= await shown_blocks(control_server, *wall)
    for job in (lamp, wall):
        await run(control_server, *job)
    assert built(turtle) == {place: there.name.removeprefix("minecraft:") for place, there in ahead.items()}


async def test_a_turtle_comes_back_for_what_it_could_not_carry(control_server: ControlServer, turtle: FakeTurtle):
    kinds = [f"rock_{number}" for number in range(20)]
    turtle.answers = Site(turtle, {"minecraft:chest_0": chest(*(stack(kind, 1) for kind in kinds))})
    turtle.fuel = 5000
    plan = {(x, 0, 0): block(kind) for x, kind in enumerate(kinds)}
    write_plan(control_server.home / "plans/row.nbt", plan)
    assert await run(control_server, "build", "row", -10, 64, -4) == "20 blocks are in place"
    assert built(turtle) == {(x - 10, 64, -4): kind for x, kind in enumerate(kinds)}


async def test_a_turtle_that_lacks_blocks_says_which_before_it_begins(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.answers = Site(turtle, {"minecraft:chest_0": chest(stack("stone", 20))})
    turtle.fuel = 5000
    write_plan(
        control_server.home / "plans/hut.nbt",
        {(0, 0, 0): block("stone"), (1, 0, 0): block("oak_slab", type="double"), (2, 0, 0): block("lantern")},
    )
    lacking = "the storage at home lacks 2 minecraft:oak_slab, 1 minecraft:lantern"
    assert await failure_of(control_server, "build", "hut", 3, 64, -4) == lacking
    assert f"needs help: {lacking}" in (await control_server.turtles("list")).text
    assert turtle.blocks == {}

    left_out = '["minecraft:oak_slab", "minecraft:lantern"]'
    assert await run(control_server, "build", "hut", 3, 64, -4, f"without={left_out}") == "1 blocks are in place"


async def test_a_turtle_that_holds_all_it_needs_takes_no_storage(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = site = Site(turtle, {})
    site.modem_is_on = False
    carries(turtle, stack("stone", 3))
    assert await run(control_server, "fill", "stone", 3, 64, -4, 5, 64, -4) == "3 blocks are in place"
    assert await failure_of(control_server, "fill", "stone", 3, 64, -4, 8, 64, -4) == (
        "the turtle still needs 3 minecraft:stone, and "
        "the wired modem beside the turtle is off, and a right click turns it on"
    )


async def test_a_turtle_digs_what_is_in_the_way_only_when_told_to(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Site(turtle, {})
    carries(turtle, stack("stone", 9))
    # Nobody has looked there yet, so the turtle finds the dirt only once it is at work.
    turtle.blocks |= {(4, y, -4): seen("minecraft:dirt") for y in (64, 65, 66)}
    wall = "fill", "stone", 3, 64, -4, 5, 66, -4
    refused = await failure_of(control_server, *wall)
    assert (
        refused == "in the way of the plan: 3 minecraft:dirt (one at 4 66 -4). With dig=true, the turtle digs it away"
    )
    assert turtle.position == HOME
    assert {built(turtle)[4, y, -4] for y in (64, 65, 66)} == {"dirt"}

    assert (await run(control_server, *wall, "dig=true")).startswith("9 blocks are in place")
    assert list(built(turtle).values()) == ["stone"] * 9


async def test_a_turtle_looks_whether_a_block_is_still_in_the_way(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Site(turtle, {})
    carries(turtle, stack("stone", 2))
    turtle.blocks[3, 64, -4] = seen("minecraft:dirt")
    assert "in the way" in await failure_of(control_server, "fill", "stone", 3, 64, -4, 4, 64, -4)
    del turtle.blocks[3, 64, -4]
    assert (await run(control_server, "fill", "stone", 3, 64, -4, 4, 64, -4)).startswith("2 blocks are in place")


async def test_a_turtle_finishes_a_double_slab_that_is_half_there(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = site = Site(turtle, {"minecraft:chest_0": chest(stack("oak_slab", 5))})
    turtle.fuel = 5000
    slabs: Plan = {(x, 0, 0): block("oak_slab", type="double") for x in (0, 1)}
    write_plan(control_server.home / "plans/slabs.nbt", slabs)
    assert await run(control_server, "build", "slabs", 3, 64, -4) == "2 blocks are in place"
    assert site.held()["minecraft:oak_slab"] == 1

    turtle.blocks[3, 64, -4]["state"] = {"type": "bottom"}
    await run(control_server, "go_to", 3, 65, -4)  # from where the turtle sees it
    site.containers["minecraft:chest_0"] = chest(stack("oak_slab", 2))
    await run(control_server, "build", "slabs", 3, 64, -4)
    assert {block["state"]["type"] for block in turtle.blocks.values()} == {"double"}


async def test_a_script_fails_when_a_block_does_not_go_in(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script(
        "light_up",
        "from scripts.place_block import place_block\nfrom server.messages import Block\n\n"
        "def light_up(turtle):\n    place_block(turtle, (0, 64, -2), Block('minecraft:lantern'))\n    return 'it is lit'\n",
    )
    site = Site(turtle, {})

    def refuse(command: Command) -> dict[str, Any] | None:
        if command["action"] in PLACINGS:
            return {"returned": [False, "Cannot place item here"]}
        return site(command)

    turtle.answers = refuse
    carries(turtle, stack("lantern", 1))
    await control_server.turtles("send", 7, "detect")  # tells the control server what the turtle holds now
    assert await failure_of(control_server, "light_up") == "minecraft:lantern could not be placed at 0 64 -2"
    assert turtle.blocks == {}

    turtle.answers = site
    assert await run(control_server, "light_up") == "it is lit"
    assert built(turtle) == {(0, 64, -2): "lantern"}


async def test_a_turtle_strips_logs_with_an_axe_from_the_storage(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = site = Site(turtle, {"minecraft:chest_0": chest(stack("spruce_log", 5))})
    turtle.fuel = 5000
    write_plan(
        control_server.home / "plans/logs.nbt",
        {(0, 0, 0): block("stripped_spruce_log", axis="x"), (1, 0, 0): block("spruce_log", axis="x")},
    )
    lacks_axe = await failure_of(control_server, "build", "logs", 3, 64, -4)
    assert lacks_axe == "the storage at home lacks an axe, which strips the logs"

    # One log is there already, from a job that was cut off before it was stripped.
    turtle.blocks[3, 64, -4] = seen("minecraft:spruce_log")
    await run(control_server, "go_to", 3, 65, -4)
    site.containers["minecraft:chest_0"] = chest(stack("spruce_log", 2), stack("iron_axe", 1))
    assert (await run(control_server, "build", "logs", 3, 64, -4)).startswith("2 blocks are in place")
    assert built(turtle) == {(3, 64, -4): "stripped_spruce_log", (4, 64, -4): "spruce_log"}


async def test_a_log_that_was_stripped_since_the_turtle_saw_it_is_done(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.answers = Site(turtle, {"minecraft:chest_0": chest(stack("spruce_log", 2), stack("stone_axe", 1))})
    write_plan(
        control_server.home / "plans/beam.nbt",
        {(0, 0, 0): block("stripped_spruce_log", axis="x"), (1, 0, 0): block("spruce_log", axis="x")},
    )
    turtle.blocks[3, 64, -4] = seen("minecraft:spruce_log") | {"state": {"axis": "x"}}
    await run(control_server, "go_to", 3, 64, -3)
    await run(control_server, "turn_to", "north")
    # The job before this one can have been cut off right after it used the axe.
    turtle.blocks[3, 64, -4] = seen("minecraft:stripped_spruce_log") | {"state": {"axis": "x"}}
    assert (await run(control_server, "build", "beam", 3, 64, -4)).startswith("2 blocks are in place")


async def test_a_plan_that_cannot_be_read_says_why(control_server: ControlServer):
    plans = control_server.home / "plans"
    write_plan(plans / "hut.nbt", {(0, 0, 0): block("stone")})
    (plans / "torn.nbt").write_bytes((plans / "hut.nbt").read_bytes()[:40])
    unknown = await failure_of(control_server, "build", "hat", 3, 64, -4)
    assert unknown == f"there is no plan called hat in {plans}, which has hut, torn"
    assert f"{plans / 'torn.nbt'} is not a structure file" in await failure_of(
        control_server, "build", "torn", 3, 64, -4
    )


def blocks_without_a_way(plan: Plan) -> list[Place]:
    """Those that a turtle could not place in their right state when it is their turn."""
    standing: set[Place] = set()
    without: list[Place] = []
    for place in building_order(plan, lambda _: False):
        if not any(ways_to_place(place, plan[place], standing.__contains__)):
            without.append(place)
        standing.add(place)
    assert standing == plan.keys()
    return without


def test_every_log_of_a_woven_floor_can_be_laid_in_its_turn():
    floor: Plan = {(x, 0, z): block("spruce_log", axis="xz"[(x + z) % 2]) for x, z in product(range(16), range(16))}
    assert blocks_without_a_way(floor) == []


def test_only_the_first_log_of_each_row_on_a_floor_has_nothing_behind_it():
    floor: Plan = {(x, 0, z): block("stone") for x, z in product(range(8), range(5))}
    logs: Plan = {(x, 1, z): block("spruce_log", axis="x") for x, z in product(range(8), range(5))}
    assert len(blocks_without_a_way(floor | logs)) == 5


def test_a_room_is_furnished_before_its_roof_and_its_door_comes_last():
    room: Plan = {(x, y, z): block("stone") for x, y, z in product(range(5), range(4), range(5))}
    for x, y, z in product((1, 2, 3), (1, 2), (1, 2, 3)):
        del room[x, y, z]
    room[2, 1, 4] = block("oak_door", half="lower", facing="north")
    room[2, 2, 4] = block("oak_door", half="upper", facing="north")
    room[1, 1, 1] = block("furnace", facing="south")
    room[2, 2, 2] = block("lantern", hanging=True)
    assert blocks_without_a_way({place: there for place, there in room.items() if place != (2, 2, 4)}) == []
    order = building_order(room, lambda _: False)
    assert order[-3:] == [(2, 2, 2), (2, 1, 4), (2, 2, 4)]


def ways(block: Block, *there: Place) -> set[tuple[str, str]]:
    """What a turtle can do to place a block at 0 0 0, and which way it faces for that."""
    return {(way.action, way.facing) for way in ways_to_place((0, 0, 0), block, there.__contains__)}


def test_a_block_that_turns_is_placed_from_where_it_comes_out_right():
    floor, east_wall = (0, -1, 0), (1, 0, 0)
    log = block("spruce_log", axis="x")
    assert ways(log) == {("place", "east"), ("place", "west")}
    assert ways(log, floor) == set()
    assert ways(log, floor, east_wall) == {("place", "east")}

    # In the open, the turtle looks back over its shoulder, so stairs face the other way than beside a wall.
    stairs = block("spruce_stairs", facing="east", half="bottom")
    assert ways(stairs) == {("place", "west"), ("placeUp", "east")}
    assert ways(stairs, floor) == {("place", "east"), ("placeUp", "east"), ("placeDown", "east")}


def test_a_torch_beside_a_wall_is_placed_so_that_it_stands_or_hangs_as_planned():
    floor, east_wall = (0, -1, 0), (1, 0, 0)
    assert ("place", "east") not in ways(block("torch"), floor, east_wall)
    assert ("placeDown", "north") in ways(block("torch"), floor, east_wall)
    assert ways(block("wall_torch", facing="west"), floor, east_wall) == {("place", "east")}
    assert ways(block("torch")) == set()


def test_a_lantern_beside_a_wall_is_placed_so_that_it_stands():
    floor, east_wall = (0, -1, 0), (1, 0, 0)
    lantern = block("lantern", hanging=False)
    assert ("place", "east") not in ways(lantern, floor, east_wall)
    assert ("placeDown", "north") in ways(lantern, floor, east_wall)


def test_a_sign_stands_turned_the_way_the_turtle_looks():
    assert {facing for _, facing in ways(block("oak_sign", rotation=4), (0, -1, 0))} == {"east"}
    assert {facing for _, facing in ways(block("skeleton_skull", rotation=4), (0, -1, 0))} == {"west"}
    assert ways(block("oak_sign", rotation=5), (0, -1, 0)) == set()
