"""Protected blocks that a person names for a turtle to dig once, on a pretend turtle with a Block Reader."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from server import config
from server.contents import lost_with
from server.feed import Feed
from server.fleet import BLOCK_READER, Fleet, Turtle
from server.map import Map
from server.messages import AIR, Block, Equipment, Place, Position
from server.permissions import Permissions
from server.store import Job, Named, Store
from tests.conftest import Command, ControlServer, FakeTurtle
from tests.test_digging import CHEST, LAVA, MITHRIL, STONE, block
from tests.test_storage import Network, chest

MACHINE = block("powah:magmator_starter", "turtle-gambit:peripheral", "minecraft:mineable/pickaxe", "powah:magmators")
EXTRACTOR = block("xycraft_machines:extractor", "minecraft:mineable/pickaxe")
DRIPSTONE = block("minecraft:dripstone_block", "minecraft:mineable/pickaxe")
TURTLE = block("computercraft:turtle_normal", "turtle-gambit:peripheral", "computercraft:turtle")
COMPUTER = block("computercraft:computer_normal", "turtle-gambit:peripheral", "computercraft:computer")

FLOOR = {(x, 63, z): STONE for x in range(-2, 8) for z in range(-6, 4)}
FIRST, SECOND, THIRD = (2, 64, -3), (4, 64, -3), (6, 64, -3)

SOME_LAVA = {"id": "minecraft:lava", "amount": 250}
FULL_EXTRACTOR: dict[str, Any] = {
    "id": "xycraft_machines:extractor",
    "neoforge:attachments": {
        "xycraft_core:process_data_data": {"ticks": 0, "buffered": 0},
        "xycraft_machines:redstone_data": -15637249,
        "xycraft_core:process_time_data": 0,
        "xycraft_machines:extractor_data": {
            "catalyst": [5, -62, 1],
            "adjacent": [[5, -61, 0], [5, -61, 2]],
            "fluid": SOME_LAVA,
            "inventory": [{}],
            "target": [5, -61, 1],
        },
    },
}


class Reader:
    """Stands in for the Block Reader on a turtle's right side, and for a storage at its home if there is one."""

    def __init__(self, turtle: FakeTurtle):
        self.turtle = turtle
        self.saved: dict[Place, Any] = {}
        """What the game saves about each block that holds something."""
        self.others: Callable[[Command], dict[str, Any] | None] = turtle.obey
        self.dug: list[Place] = []
        self.reads = 0

    def obey(self, command: Command) -> dict[str, Any] | None:
        ahead = self.turtle.position.beside("front") if self.turtle.position else (0, 0, 0)
        match command["action"], command["arguments"]:
            case "callPeripheral", ["right", "getBlockData"]:
                self.reads += 1
                return {"returned": [self.saved.get(ahead)]}
            case "getFuelLimit", []:
                return {"returned": [20000]}
            case "dig", []:
                self.dug.append(ahead)
            case _:
                pass
        return self.others(command)


@pytest.fixture
async def reader(control_server: ControlServer, turtle: FakeTurtle) -> Reader:
    control_server.write_rules('never_dig = ["minecraft:dripstone_block"]')
    reader = Reader(turtle)
    turtle.other_tool, turtle.answers = BLOCK_READER, reader.obey
    turtle.blocks = dict(FLOOR)
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    await control_server.turtles("send", 7, "status")
    return reader


def blocks_at(named: dict[Place, dict[str, Any]]) -> str:
    return json.dumps([[*place, block["name"]] for place, block in named.items()])


async def failure_of(control_server: ControlServer, named: dict[Place, dict[str, Any]]) -> str:
    failed = await control_server.turtles("take-down", 7, blocks_at(named), "--wait")
    assert failed.exit_code == 1, failed.text
    return failed.text.split("seconds: ")[-1]


async def test_a_turtle_brings_home_what_a_person_named_and_nothing_beside_it(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader
):
    named = {FIRST: MACHINE, SECOND: EXTRACTOR, THIRD: DRIPSTONE}
    beside = {(2, 64, -4): MACHINE, (4, 64, -4): EXTRACTOR}
    turtle.blocks |= named | beside
    done = await control_server.turtles("take-down", 7, blocks_at(named), "--wait")
    assert done.exit_code == 0, done.text
    assert "all 3 blocks are down, and the turtle brought home 1 " in done.text
    assert turtle.blocks == FLOOR | beside
    assert turtle.position == Position(0, 64, 0, "north")
    held = {stack["name"]: stack["count"] for stack in turtle.slots if stack}
    assert held == {block["name"]: 1 for block in named.values()}

    # The permission was for one time, and so it covers nothing that somebody puts there later.
    turtle.blocks |= named
    for script in ("take_down", "go_beside"):
        await control_server.turtles(
            "run", 7, script, *([blocks_at(named)] if script == "take_down" else FIRST), "--wait"
        )
        await control_server.turtles("resume", 7)
    refused = await control_server.turtles("send", 7, "dig")
    assert refused.text == "no turtle digs powah:magmator_starter, and there is one at 2 64 -3"
    assert turtle.blocks == FLOOR | beside | named


async def test_what_came_down_goes_into_the_storage(control_server: ControlServer, turtle: FakeTurtle, reader: Reader):
    network = Network(turtle, {"minecraft:chest_0": chest()})
    reader.others = network
    turtle.slots[3] = {"name": "minecraft:stick", "count": 5}
    turtle.blocks[FIRST] = MACHINE
    done = await control_server.turtles("take-down", 7, blocks_at({FIRST: MACHINE}), "--wait")
    assert done.text.endswith("brought home 1 powah:magmator_starter, into the storage"), done.text
    assert +network.held() == {"powah:magmator_starter": 1}
    assert turtle.slots[3] == {"name": "minecraft:stick", "count": 5}


NAMES_ITSELF = """
from goals.names_it import BLOCKS
from scripts.take_down import take_down

def names_itself(turtle):
    take_down(turtle, BLOCKS)
"""

NAMES_IT = f"""
from scripts.take_down import take_down
from server.goals import job

BLOCKS = [({", ".join(map(str, FIRST))}, "powah:magmator_starter")]

def names_it(turtle):
    yield job(take_down, BLOCKS)
"""


async def test_no_script_and_no_goal_gives_itself_the_permission(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader
):
    turtle.blocks[FIRST] = MACHINE
    control_server.write_script("names_itself", NAMES_ITSELF)
    control_server.write_goal("names_it", NAMES_IT)
    reason = "it digs nothing, since no turtle digs powah:magmator_starter, and there is one at 2 64 -3"
    for script in (("take_down", blocks_at({FIRST: MACHINE})), ("names_itself",)):
        ran = await control_server.turtles("run", 7, *script, "--wait")
        assert ran.text.endswith(reason), ran.text
        await control_server.turtles("resume", 7)
    await control_server.turtles("goal", "names_it")
    await control_server.wait_for(f"needs help: {reason}")
    assert turtle.blocks[FIRST] == MACHINE
    assert reader.dug == []


async def test_none_is_dug_if_one_of_them_is_refused(control_server: ControlServer, turtle: FakeTurtle, reader: Reader):
    turtle.blocks |= {FIRST: MACHINE, SECOND: CHEST}
    named = {FIRST: MACHINE, SECOND: MACHINE, THIRD: DRIPSTONE}
    assert await failure_of(control_server, named) == (
        "it digs nothing, since there is minecraft:chest at 4 64 -3 instead of powah:magmator_starter, "
        "and there is minecraft:air at 6 64 -3 instead of minecraft:dripstone_block"
    )
    assert reader.dug == []
    assert turtle.position == Position(0, 64, 0, "north")


@pytest.mark.parametrize(
    ("named", "saved", "reason"),
    [
        (EXTRACTOR, FULL_EXTRACTOR, "still holds 250 mB of minecraft:lava, which would be lost"),
        (CHEST, {"id": "a", "Items": [{"id": "minecraft:coal", "count": 3}]}, "still holds 3 minecraft:coal"),
        (block("minecraft:lava_cauldron", "minecraft:cauldrons"), None, "still holds minecraft:lava"),
        (TURTLE, None, "no turtle digs computercraft:turtle_normal"),
        (COMPUTER, None, "no turtle digs computercraft:computer_normal"),
        (MITHRIL, None, "no turtle digs irons_spellbooks:mithril_ore"),
    ],
    ids=["fluid", "items", "cauldron", "turtle", "computer", "nothing to gain"],
)
async def test_what_a_person_may_not_name_either_stays(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader, named: dict[str, Any], saved: Any, reason: str
):
    turtle.blocks[FIRST] = named
    if saved is not None:
        reader.saved[FIRST] = saved
    assert reason in await failure_of(control_server, {FIRST: named})
    assert reader.dug == []


async def test_what_keeps_lava_in_stays(control_server: ControlServer, turtle: FakeTurtle, reader: Reader):
    turtle.blocks |= {FIRST: DRIPSTONE, (2, 65, -3): LAVA}
    await control_server.turtles("run", 7, "go_to", 2, 65, -2, "--wait")
    await control_server.turtles("run", 7, "turn_to", "north", "--wait")
    refused = await failure_of(control_server, {FIRST: DRIPSTONE})
    assert refused == "it digs nothing, since no turtle digs at 2 64 -3, since minecraft:lava at 2 65 -3 would run out"
    assert reader.dug == []


async def test_a_turtle_that_cannot_read_what_a_block_holds_says_what_is_missing(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader
):
    turtle.blocks[FIRST] = MACHINE
    turtle.answers = lambda command: (
        turtle.obey(command) if command["action"] == "callPeripheral" else reader.obey(command)
    )
    assert "the Block Reader failed: No peripheral to call" in await failure_of(control_server, {FIRST: MACHINE})
    turtle.other_tool = None
    await control_server.turtles("resume", 7)
    await control_server.turtles("send", 7, "status")
    assert await failure_of(control_server, {FIRST: MACHINE}) == (
        "the turtle has to carry a advancedperipherals:block_reader"
    )
    assert reader.dug == []


async def test_a_machine_that_fills_up_after_the_first_look_stays(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader
):
    turtle.blocks |= {FIRST: EXTRACTOR, SECOND: MACHINE}

    def fills_up(command: Command) -> dict[str, Any] | None:
        if reader.dug:
            reader.saved[FIRST] = FULL_EXTRACTOR
        return reader.obey(command)

    turtle.answers = fills_up
    assert await failure_of(control_server, {FIRST: EXTRACTOR, SECOND: MACHINE}) == (
        "xycraft_machines:extractor at 2 64 -3 still holds 250 mB of minecraft:lava, which would be lost, "
        "and before that it took down 1 powah:magmator_starter"
    )
    assert turtle.blocks == FLOOR | {FIRST: EXTRACTOR}
    assert turtle.position == Position(0, 64, 0, "north")


@pytest.mark.parametrize("end", [ControlServer.stop, ControlServer.crash])
async def test_the_job_goes_on_after_the_control_server_restarts(
    control_server: ControlServer,
    turtle: FakeTurtle,
    reader: Reader,
    end: Callable[[ControlServer], Awaitable[None]],
):
    named = {FIRST: MACHINE, SECOND: EXTRACTOR, THIRD: DRIPSTONE}
    turtle.blocks |= named
    is_over = asyncio.Event()

    def loses_the_answer(command: Command) -> dict[str, Any] | None:
        answer = reader.obey(command)
        if command["action"] == "dig" and not is_over.is_set():
            is_over.set()
            return None
        return answer

    turtle.answers = loses_the_answer
    waiting = asyncio.create_task(control_server.turtles("take-down", 7, blocks_at(named), "--wait"))
    await asyncio.wait_for(is_over.wait(), 10)
    await end(control_server)
    await turtle.leave()
    # Nobody has heard that the first one is gone, and somebody puts up another one in its place.
    [first] = reader.dug
    turtle.blocks[first] = named[first] | {"name": "minecraft:furnace"}
    await control_server.start()
    await turtle.connect()
    told = await asyncio.wait_for(waiting, 20)
    assert told.exit_code == 0, told.text
    assert sorted(reader.dug) == sorted(named)
    assert turtle.blocks == FLOOR | {first: named[first] | {"name": "minecraft:furnace"}}
    assert all(f"1 {there['name']}" in told.text for there in named.values())


async def test_a_dig_whose_answer_was_lost_ends_the_permission(
    control_server: ControlServer, turtle: FakeTurtle, reader: Reader
):
    turtle.blocks[FIRST] = MACHINE
    lost = asyncio.Event()

    def loses_the_answer(command: Command) -> dict[str, Any] | None:
        answer = reader.obey(command)
        if command["action"] == "dig":
            lost.set()
            return None
        return answer

    turtle.answers = loses_the_answer
    waiting = asyncio.create_task(control_server.turtles("take-down", 7, blocks_at({FIRST: MACHINE}), "--wait"))
    await asyncio.wait_for(lost.wait(), 10)
    await turtle.leave()
    turtle.blocks[FIRST] = MACHINE
    await turtle.connect()
    told = await asyncio.wait_for(waiting, 20)
    assert told.text.endswith("no turtle digs powah:magmator_starter, and there is one at 2 64 -3")
    assert reader.dug == [FIRST]


@pytest.mark.parametrize("blocks", ["[]", f'[[{",".join(map(str, FIRST))},"a:b"],[{",".join(map(str, FIRST))},"a:c"]]'])
async def test_each_place_is_named_once(control_server: ControlServer, reader: Reader, blocks: str):
    refused = await control_server.turtles("take-down", 7, blocks)
    assert (refused.text, refused.exit_code) == ("it takes at least one block, and each place only once", 1)
    wrong = await control_server.turtles("take-down", 7, "minecraft:chest")
    assert (wrong.text, wrong.exit_code) == ("Expected `array`, got `str` - at `$.blocks`", 1)


AT = 1, 64, -1
NAME = MACHINE["name"]


@pytest.fixture
def fleet_turtle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Turtle:
    monkeypatch.setenv("TURTLE_GAMBIT_HOME", str(tmp_path))
    config.path().write_text(config.EXAMPLE)
    feed = Feed()
    store = Store(tmp_path / "turtles.db", feed)
    turtle = Fleet(store, Map(tmp_path / "turtles.db", feed), feed, config.CurrentRules(config.load())).admit(7)
    turtle.state.equipment = Equipment(left="minecraft:diamond_pickaxe")
    return turtle


def job_for(turtle: Turtle) -> Job:
    job = Job(1, turtle.state.id, "take_down", {}, "running", may_take_down=[Named(AT, NAME)])
    turtle.permissions.add(job)
    return job


def may_dig(turtle: Turtle, place: Place = AT, name: str = NAME) -> bool:
    return turtle.why_not_dig(Block(name, tags=MACHINE["tags"]), place) is None


def test_a_permission_covers_one_block_at_one_place(fleet_turtle: Turtle):
    assert not may_dig(fleet_turtle)
    job_for(fleet_turtle)
    assert may_dig(fleet_turtle)
    assert not may_dig(fleet_turtle, place=(1, 64, -2))
    assert not may_dig(fleet_turtle, name="powah:magmator_basic")
    assert fleet_turtle.why_not_dig(Block(NAME, tags=MACHINE["tags"]), None) is not None


def test_a_permission_ends_with_the_dig(fleet_turtle: Turtle):
    job_for(fleet_turtle)
    fleet_turtle.permissions.use(7, (1, 64, -2))
    fleet_turtle.permissions.use(8, AT)
    assert may_dig(fleet_turtle)
    fleet_turtle.permissions.use(7, AT)
    assert not may_dig(fleet_turtle)
    assert fleet_turtle.permissions.has_used(7, AT)


def test_a_permission_ends_once_any_turtle_sees_that_the_block_is_gone(fleet_turtle: Turtle):
    job_for(fleet_turtle)
    fleet_turtle.permissions.see({AT: Block(NAME), (1, 64, -2): AIR})
    assert may_dig(fleet_turtle)
    fleet_turtle.permissions.see({AT: AIR})
    fleet_turtle.permissions.see({AT: Block(NAME)})
    assert not may_dig(fleet_turtle)
    assert not fleet_turtle.permissions.has_used(7, AT)


@pytest.mark.parametrize("state", ["waiting", "done", "failed", "cancelled", "cut off"])
def test_a_permission_holds_only_while_its_job_runs(fleet_turtle: Turtle, state: Any):
    job_for(fleet_turtle).state = state
    assert not may_dig(fleet_turtle)


def test_a_permission_is_for_the_turtle_of_its_job(fleet_turtle: Turtle):
    job_for(fleet_turtle).turtle = 8
    assert not may_dig(fleet_turtle)


def test_a_permission_is_kept_with_its_job(tmp_path: Path):
    store = Store(tmp_path / "turtles.db", Feed())
    job = store.add_job(7, "take_down", {}, None, None, [Named(AT, NAME), Named((1, 64, -2), NAME)])
    job.state = "running"
    permissions = Permissions(store)
    permissions.add(job)
    permissions.use(7, AT)
    [kept] = Store(tmp_path / "turtles.db", Feed()).unfinished_jobs()
    assert kept.may_take_down == [Named(AT, NAME, "dug"), Named((1, 64, -2), NAME)]


COAL = {"Slot": 0, "id": "minecraft:coal", "count": 3}


@pytest.mark.parametrize(
    ("saved", "lost"),
    [
        ({}, []),
        ({"id": "minecraft:furnace", "Items": [], "BurnTime": 0, "CookTime": 5}, []),
        ({"Items": [COAL, COAL | {"Slot": 1}]}, ["6 minecraft:coal"]),
        ({"storageWrapper": {"contents": {"inventory": {"Items": [COAL]}}}}, ["3 minecraft:coal"]),
        ({"RecordItem": {"id": "minecraft:music_disc_13"}}, ["1 minecraft:music_disc_13"]),
        ({"Fluid": SOME_LAVA}, ["250 mB of minecraft:lava"]),
        ({"Fluid": {"id": "minecraft:empty", "amount": 0}, "item": {"id": "minecraft:air", "count": 1}}, []),
        ({"energy": 400, "maxEnergy": 1000, "energy_capacity": 1000, "energyUsage": 20}, ["400 energy"]),
        ({"energy": {"stored": 400, "capacity": 1000}}, ["400 energy"]),
        ({"energy_containers": [{"container": 1, "stored": 400}]}, ["400 energy"]),
        ({"LootTable": "minecraft:chests/simple_dungeon"}, ["1 load of loot that nobody has seen yet"]),
        ({"powered": True, "energy_mode": 2, "progress": 7, "owner": "somebody"}, []),
    ],
)
def test_whatever_a_block_holds_is_named(saved: dict[str, Any], lost: list[str]):
    assert lost_with(Block("some_mod:machine"), saved) == lost


def test_a_magmator_keeps_its_energy_but_not_all_of_its_lava():
    energy = {"energy_stored_main_energy": 5000, "energy_stored_energy_buffer": 5000}
    magmator = Block(NAME, tags=MACHINE["tags"])
    assert lost_with(magmator, energy) == []
    assert lost_with(magmator, energy | {"tank": SOME_LAVA}) == ["250 mB of minecraft:lava"]
    assert lost_with(Block("some_mod:machine"), {"energy_stored_main_energy": 5000}) == ["5000 energy"]
