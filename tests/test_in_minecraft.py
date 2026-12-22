"""Real turtles in a real Minecraft server. `docs/testing.md` says how to install one."""

import asyncio
import json
import random
import re
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from server.messages import Block, Place, written
from server.plan import Plan, write_plan
from server.script import SCAN_REACH
from server.way import around
from tests.conftest import ControlServer
from tests.minecraft import FIELD, INSTALL, Minecraft
from tests.test_goals import goal_says
from tests.test_recipes import grid, write_recipes


def turtle_item(name: str) -> str:
    pickaxe = '"computercraft:right_turtle_upgrade":{id:"minecraft:diamond_pickaxe"}'
    return f'computercraft:turtle_normal 1 {{{pickaxe},"minecraft:custom_name":\'"{name}"\'}}'


FOR_A_NEW_TURTLE = {
    "slot0": turtle_item("Bob"),
    "slot1": "computercraft:disk_drive 1",
    "slot2": "computercraft:disk 1",
    "slot3": "minecraft:coal 16",
}

pytestmark = [
    pytest.mark.minecraft,
    pytest.mark.skipif(not INSTALL.exists(), reason=f"no Minecraft server in {INSTALL}"),
]


@pytest.fixture
async def minecraft() -> AsyncIterator[Minecraft]:
    folder = Path(tempfile.mkdtemp(prefix="minecraft-"))
    minecraft = Minecraft(folder)
    await minecraft.start()
    minecraft.run("gamerule spawnChunkRadius 0")
    minecraft.run(f"forceload add {FIELD}")
    yield minecraft
    await minecraft.stop()
    shutil.rmtree(folder)


has_scanners = pytest.mark.skipif(
    not any(INSTALL.glob("mods/AdvancedPeripherals*.jar")), reason=f"no Advanced Peripherals in {INSTALL}/mods"
)

has_extractors = pytest.mark.skipif(
    not any(INSTALL.glob("mods/xycraft_machines*.jar")), reason=f"no XyCraft in {INSTALL}/mods"
)

has_pots = pytest.mark.skipif(
    not any(INSTALL.glob("mods/botanypots-*.jar")) or not any(INSTALL.glob("mods/AdvancedPeripherals*.jar")),
    reason=f"no Botany Pots or no Advanced Peripherals in {INSTALL}/mods",
)

has_machines = pytest.mark.skipif(
    not all(any(INSTALL.glob(f"mods/{mod}*.jar")) for mod in ("AdvancedPeripherals", "Powah", "xycraft_machines")),
    reason=f"no Advanced Peripherals, no Powah, or no XyCraft in {INSTALL}/mods",
)


async def install(
    control_server: ControlServer,
    minecraft: Minecraft,
    id: int,
    x: int,
    y: int,
    z: int,
    tool: str = "diamond_pickaxe",
    scans: bool = False,
    fuel: int = 1000,
) -> None:
    line = (await control_server.turtles("install")).text
    minecraft.place_turtle(id, x, y, z, types=line, tool=tool, scans=scans, fuel=fuel)
    await control_server.wait_for(f"turtle {id}, online", seconds=30)
    await control_server.turtles("position", id, x, y, z, "north")


async def assert_right(control_server: ControlServer, minecraft: Minecraft, id: int) -> None:
    """The turtle stands where the control server says it does."""
    known = await control_server.wait_for(f"turtle {id}, online", seconds=60)
    found = re.search(r"(-?\d+) (-?\d+) (-?\d+) (\w+), fuel", known)
    assert found, known
    x, y, z, facing = found.groups()
    assert minecraft.turtle_is_at(id, int(x), int(y), int(z), facing), known


def assert_map_matches(control_server: ControlServer, minecraft: Minecraft) -> None:
    """Every place on the map holds in the game what the map says, or a turtle that came to stand there.

    Of a map that a scanner filled, it looks at some thousand places.
    """
    # A scan close to the bottom of the world also covers the void below it.
    in_the_world = "SELECT block, x, y, z FROM map WHERE y >= -64"
    seen = sqlite3.connect(control_server.home / "turtles.db").execute(in_the_world).fetchall()
    wrong = [
        (block, x, y, z)
        for block, x, y, z in random.sample(seen, min(len(seen), 5000))
        if not minecraft.is_block(block, x, y, z) and not minecraft.is_block("computercraft:turtle_normal", x, y, z)
    ]
    assert seen
    assert not wrong


async def test_a_turtle_installs_itself_and_does_what_it_is_told(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)

    sent = await control_server.turtles("send", 7, "forward")
    assert (sent.text, sent.exit_code) == ("true\nturtle 7, online, 8 -60 7 north, fuel 999", 0)
    assert minecraft.turtle_is_at(7, 8, -60, 7, "north")

    await control_server.turtles("send", 7, "turnRight")
    assert minecraft.turtle_is_at(7, 8, -60, 7, "east")

    blocked = await control_server.turtles("send", 7, "down")
    assert (blocked.text, blocked.exit_code) == (
        'false "Movement obstructed"\nturtle 7, online, 8 -60 7 east, fuel 999',
        1,
    )
    assert (await control_server.turtles("send", 7, "fly")).text == "a turtle has no action called fly"
    assert (await control_server.turtles("send", 7, "detect")).text.startswith("false\n")
    assert '"name": "minecraft:grass_block"' in (await control_server.turtles("send", 7, "inspectDown")).text


async def test_the_map_matches_what_stands_around_a_turtle(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.run("setblock 8 -60 6 minecraft:furnace[facing=east]")
    minecraft.run("setblock 8 -59 7 minecraft:oak_log[axis=x]")
    await control_server.turtles("send", 7, "forward")

    async def block(x: int, y: int, z: int) -> str:
        return (await control_server.turtles("block", x, y, z)).text

    assert await block(8, -60, 6) == 'minecraft:furnace {"facing": "east", "lit": false}'
    assert await block(8, -59, 7) == 'minecraft:oak_log {"axis": "x"}'
    assert (await block(8, -61, 7)).startswith("minecraft:grass_block")
    assert await block(8, -60, 8) == "minecraft:air"

    await control_server.turtles("send", 7, "turnRight")
    assert await block(9, -60, 7) == "minecraft:air"
    assert await block(7, -60, 7) == "no turtle has looked there"


async def test_the_map_keeps_the_water_that_a_turtle_swims_through(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -56, 12)
    minecraft.run("fill 5 -61 1 11 -57 13 minecraft:sand")
    minecraft.run("fill 6 -60 2 10 -57 12 minecraft:water")
    minecraft.run("setblock 8 -60 10 minecraft:seagrass")
    minecraft.run("setblock 8 -60 8 minecraft:tall_seagrass[half=lower]")
    minecraft.run("setblock 8 -59 8 minecraft:tall_seagrass[half=upper]")
    minecraft.run("setblock 8 -60 6 minecraft:kelp_plant")
    minecraft.run("setblock 8 -59 6 minecraft:kelp")
    minecraft.run("setblock 8 -60 4 minecraft:oak_slab[waterlogged=true]")

    control_server.write_script(
        "swims",
        "from scripts.dig_step import dig_step\n\n\n"
        "def swims(turtle):\n"
        "    for _ in range(4):\n        turtle.down()\n"
        "    for _ in range(10):\n        dig_step(turtle)\n"
        "    with turtle.not_looking():\n        for _ in range(10):\n            turtle.back()\n",
    )
    await run(control_server, "swims")
    assert minecraft.turtle_is_at(7, 8, -60, 12, "north")
    assert all(minecraft.is_block("minecraft:water", 8, -60, z) for z in range(2, 12))
    assert_map_matches(control_server, minecraft)


@has_scanners
async def test_a_scan_shows_everything_around_a_turtle(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 20, -55, 20, scans=True)
    minecraft.run("fill 8 -63 8 32 -58 32 minecraft:deepslate")
    minecraft.run("fill 14 -62 14 18 -59 18 minecraft:air")
    minecraft.run("setblock 12 -55 20 minecraft:deepslate_diamond_ore")
    minecraft.run("setblock 28 -47 28 minecraft:spruce_stairs[facing=east,half=top]")
    minecraft.run("setblock 20 -54 20 minecraft:chest[facing=south]")
    minecraft.run("setblock 24 -58 24 minecraft:water")
    minecraft.run("setblock 21 -55 20 computercraft:turtle_normal")
    minecraft.run("setblock 24 -58 26 computercraft:turtle_normal[waterlogged=true]")

    scanned = await control_server.turtles("send", 7, "scan")
    assert scanned.exit_code == 0, scanned.text
    assert_map_matches(control_server, minecraft)
    log = sqlite3.connect(control_server.home / "turtles.db")
    assert log.execute("SELECT count(*), min(x), max(y), max(z) FROM map").fetchone() == (17**3, 12, -47, 28)

    async def block(x: int, y: int, z: int) -> str:
        return (await control_server.turtles("block", x, y, z)).text

    stairs = '{"facing": "east", "half": "top", "shape": "straight", "waterlogged": false}'
    assert await block(28, -47, 28) == f"minecraft:spruce_stairs {stairs}"
    assert await block(16, -60, 16) == await block(21, -55, 20) == "minecraft:air"
    assert await block(24, -58, 24) == await block(24, -58, 26) == 'minecraft:water {"level": 0}'
    # It knows by the tags what it can go through, and the ore.
    tags = dict(log.execute("SELECT name, tags FROM blocks").fetchall())
    assert '"minecraft:replaceable":true' in tags["minecraft:water"]
    assert '"c:ores":true' in tags["minecraft:deepslate_diamond_ore"]

    # It can take the scanner off for something else, and put it back on.
    minecraft.fill_turtle(20, -55, 20, slot3="minecraft:crafting_table 1")
    await run(control_server, "put_on", "minecraft:crafting_table")
    refused = await control_server.turtles("send", 7, "scan")
    assert refused.text.startswith('false "No Geo Scanner to scan with"')
    assert (await control_server.turtles("send", 7, "getEquippedRight")).text.startswith('{"tags"')
    await run(control_server, "put_on", "advancedperipherals:geo_scanner")

    # The scanner rests for 2 seconds after each scan.
    again = await control_server.turtles("send", 7, "scan")
    assert again.exit_code == 0, again.text
    assert (await control_server.turtles("send", 7, "forward")).exit_code == 0


@has_scanners
async def test_a_survey_puts_hills_pits_and_houses_on_the_map(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -60, 4, scans=True)
    minecraft.run("fill 8 -60 8 20 -50 14 minecraft:stone")
    minecraft.run("fill 24 -60 24 30 -34 30 minecraft:bricks hollow")
    minecraft.run("fill 34 -60 10 34 -38 10 minecraft:oak_log")
    minecraft.run("fill 31 -37 7 37 -37 13 minecraft:oak_leaves[persistent=true]")
    minecraft.run("tick rate 200")
    await run(control_server, "survey", 2, 2, 40, 40)
    assert minecraft.turtle_is_at(7, 4, -60, 4, "north")
    assert_map_matches(control_server, minecraft)

    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT x, y, z, block FROM map").fetchall()
    tops: dict[tuple[int, int], int] = {}
    for x, y, z, block in seen:
        if block != "minecraft:air":
            tops[x, z] = max(y, tops.get((x, z), y))
    assert all((x, z) in tops for x in range(2, 41) for z in range(2, 41))
    assert (tops[10, 10], tops[27, 27], tops[34, 10], tops[40, 40]) == (-50, -34, -37, -61)


# Sends a turtle back and forth high above what a scan at the ground shows, for longer than a minute.
PATROL = """
from scripts.go_to import go_to
from server.goals import job

def patrol(turtle, trips: int):
    for trip in range(trips):
        place = 4 + 40 * (trip % 2), -40 + 4 * trip, 24
        if turtle.map.at(place) is None:
            yield job(go_to, *place, look=False)
"""


@has_scanners
async def test_a_turtle_with_nothing_else_to_do_keeps_the_map_up_to_date(
    control_server: ControlServer, minecraft: Minecraft
):
    control_server.write_goal("patrol", PATROL)
    await install(control_server, minecraft, 7, 24, -60, 24, scans=True, fuel=5000)
    log = sqlite3.connect(control_server.home / "turtles.db")

    async def seconds_until_the_map_shows(block: str, places: list[Place]) -> list[float]:
        """Has the console put a block at each place, and tells how long each took to show on the map."""
        for place in places:
            minecraft.run(f"setblock {written(place)} minecraft:{block}")
        began, took = time.time(), dict[Place, float]()
        async with asyncio.timeout(240):
            while len(took) < len(places):
                for place in places:
                    if (
                        place not in took
                        and f"minecraft:{block}" in (await control_server.turtles("block", *place)).text
                    ):
                        took[place] = time.time() - began
                await asyncio.sleep(0.2)
        return list(took.values())

    is_set = await control_server.turtles("goal", "watch", "[[12,-56,24],[36,-56,24]]", 1, "--spare")
    assert is_set.exit_code == 0, is_set.text
    await goal_says(control_server, "2 jobs done, waiting for the map to get old again", seconds=90)
    changed = [(12, -60, 21), (39, -61, 29)]
    took = await seconds_until_the_map_shows("gold_block", changed)
    [(longest_trip,)] = log.execute("SELECT max(ended - started) FROM jobs WHERE script = 'scan_around'")
    print(f"shown after {took} seconds, and the longest trip took {longest_trip}")
    assert max(took) < 60 + longest_trip + 2  # the control server asks a goal once a second

    # Both places get old while another goal has jobs, and are scanned only after those.
    await goal_says(control_server, "4 jobs done, waiting for the map to get old again", seconds=60)
    await control_server.turtles("goal", "patrol", 5)
    took = await seconds_until_the_map_shows("diamond_block", changed)
    [(began, ended)] = log.execute("SELECT min(started), max(ended) FROM jobs WHERE goal = 2")
    scans = [sent for (sent,) in log.execute("SELECT sent FROM commands WHERE action = 'scan'")]
    assert ended - max(sent for sent in scans if sent < began) > 60
    assert not [sent for sent in scans if began < sent < ended]
    assert log.execute("SELECT count(*) FROM jobs WHERE goal = 2 AND state = 'done'").fetchone() == (5,)
    await goal_says(control_server, "spare goal 1, .* 6 jobs done, waiting for the map to get old again", seconds=60)
    assert minecraft.turtle_is_at(7, 24, -60, 24, "north")


@has_pots
async def test_the_map_knows_what_is_planted_in_each_pot(control_server: ControlServer, minecraft: Minecraft):
    def plant(x: int, y: int, z: int, *items: str) -> None:
        slots = ",".join(f'{{Slot:{slot}b,id:"{item}",count:1}}' for slot, item in enumerate(items))
        minecraft.run(f"data merge block {x} {y} {z} {{Items:[{slots}]}}")

    async def pot(*place: int) -> dict[str, Any]:
        name, state = (await control_server.turtles("block", *place)).text.split(maxsplit=1)
        assert name == "botanypots:stone_bricks_hopper_botany_pot"
        return {key: value for key, value in json.loads(state).items() if key in ("soil", "seed", "grown")}

    planted, only_soil, empty, walled_in = pots = [(8, -60, 4), (9, -60, 4), (12, -60, 8), (4, -60, 4)]
    for place in pots:
        minecraft.run(f"setblock {written(place)} botanypots:stone_bricks_hopper_botany_pot")
    for x, z in ((3, 4), (5, 4), (4, 3), (4, 5)):
        minecraft.run(f"setblock {x} -60 {z} minecraft:stone")
    plant(*planted, "minecraft:dirt", "minecraft:wheat_seeds")
    plant(*only_soil, "minecraft:dirt")
    await install(control_server, minecraft, 7, 8, -60, 8, scans=True)
    minecraft.fill_turtle(8, -60, 8, slot4="advancedperipherals:block_reader 1")

    await control_server.turtles("send", 7, "scan")
    assert [await pot(*place) for place in pots] == [{}] * 4
    looked = await control_server.turtles("run", 7, "look_into_pots", json.dumps(pots), "--wait")
    assert looked.text.endswith("looked into 3 of 4 pots, no way leads beside 4 -60 4")
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")

    async def pots_are(seed: str) -> bool:
        first = await pot(*planted)
        assert 0 < first.pop("grown") < 1
        assert first == {"soil": "minecraft:dirt", "seed": seed}
        assert await pot(*only_soil) == {"soil": "minecraft:dirt", "seed": None, "grown": 0}
        assert await pot(*empty) == {"soil": None, "seed": None, "grown": 0}
        return await pot(*walled_in) == {}

    assert await pots_are("minecraft:wheat_seeds")
    # The scan also shows that the turtle wears its scanner again.
    plant(*planted, "minecraft:dirt", "minecraft:carrot")
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    assert await pots_are("minecraft:wheat_seeds")
    # A round that was cut off leaves the reader on, and the scanner in a slot.
    await run(control_server, "put_on", "advancedperipherals:block_reader")
    await run(control_server, "look_into_pots", json.dumps(pots))
    assert await pots_are("minecraft:carrot")

    minecraft.run(f"setblock {written(planted)} minecraft:stone")
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    minecraft.run(f"setblock {written(planted)} botanypots:stone_bricks_hopper_botany_pot")
    await control_server.turtles("send", 7, "scan")
    assert await pot(*planted) == {}


async def test_a_felling_turtle_cuts_a_tree_again_and_again_and_breaks_no_ore(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 12, tool="diamond_axe")
    minecraft.fill_turtle(8, -60, 12, slot0="minecraft:birch_sapling 1")
    minecraft.run("gamerule randomTickSpeed 0")
    minecraft.run("setblock 8 -61 8 minecraft:dirt")
    minecraft.run("tick rate 1000")
    for _ in range(2):
        # A tree grows only where no sapling stands, and not at every try.
        minecraft.run("setblock 8 -60 8 minecraft:air")
        while "Placed" not in minecraft.run("place feature minecraft:birch 8 -60 8"):
            pass
        await run(control_server, "fell_tree", 8, -60, 8)
        around_it = [(x, y, z) for x in range(5, 12) for y in range(-60, -46) for z in range(5, 12)]
        assert not [place for place in around_it if minecraft.is_block("#minecraft:logs", *place)]
        assert not [place for place in around_it if minecraft.is_block("#minecraft:leaves", *place)]
        assert minecraft.is_block("minecraft:birch_sapling", 8, -60, 8)
        # The chance that no leaf of a tree drops a sapling is 1 in 15.
        minecraft.fill_turtle(8, -60, 9, slot0="minecraft:birch_sapling 1")
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    assert_map_matches(control_server, minecraft)

    await run(control_server, "turn_to", "north")
    minecraft.run("setblock 8 -60 8 minecraft:diamond_ore")
    await asyncio.sleep(1)  # until then, a dig goes by what it saw a moment ago
    refused = await control_server.turtles("send", 7, "dig")
    assert refused.text == "turtle 7 has no pickaxe, and would break minecraft:diamond_ore at 8 -60 8 for nothing"
    assert minecraft.is_block("minecraft:diamond_ore", 8, -60, 8)


async def test_a_felling_turtle_cuts_a_wide_spruce_and_plants_four_saplings(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 20, -60, 30, tool="diamond_axe")
    minecraft.fill_turtle(20, -60, 30, slot0="minecraft:spruce_sapling 4")
    minecraft.run("gamerule randomTickSpeed 0")
    minecraft.run("fill 20 -61 20 21 -61 21 minecraft:dirt")
    while "Placed" not in minecraft.run("place feature minecraft:mega_spruce 20 -60 20"):
        pass
    minecraft.run("tick rate 1000")
    await run(control_server, "fell_tree", 20, -60, 20, 2)
    column = [(x, y, z) for x in (20, 21) for y in range(-60, -25) for z in (20, 21)]
    assert not [place for place in column if minecraft.is_block("#minecraft:logs", *place)]
    assert all(minecraft.is_block("minecraft:spruce_sapling", x, -60, z) for x in (20, 21) for z in (20, 21))
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_a_tree_farm_goes_on_whatever_cuts_it_off_and_stores_every_log(
    control_server: ControlServer, minecraft: Minecraft
):
    def logs() -> int:
        row = [(x, y, z) for x in (20, 21) for y in range(-60, -25) for z in range(20, 24)]
        return sum(minecraft.is_block("#minecraft:logs", *place) for place in row)

    def grow(z: int) -> None:
        for x in (20, 21):
            minecraft.run(f"fill {x} -60 {z} {x} -60 {z + 1} minecraft:air")
        while "Placed" not in minecraft.run(f"place feature minecraft:mega_spruce 20 -60 {z}"):
            pass

    def are_planted() -> bool:
        return all(minecraft.is_block("minecraft:spruce_sapling", x, -60, z) for x in (20, 21) for z in range(20, 24))

    await install(control_server, minecraft, 7, 8, -60, 20, tool="diamond_axe")
    build_storage(minecraft, 8, -60, 21)
    minecraft.fill_turtle(8, -60, 20, slot0="minecraft:spruce_sapling 24")
    minecraft.run("gamerule randomTickSpeed 0")
    minecraft.run("fill 20 -61 20 21 -61 23 minecraft:dirt")
    grow(20)
    grow(22)
    grown = logs()
    minecraft.run("tick rate 200")
    await control_server.turtles("goal", "tree_farm", "[[20,-60,20],[20,-60,22]]", 2, "leaves=false")
    async with asyncio.timeout(60):
        while minecraft.is_block("#minecraft:logs", 20, -50, 20):
            await asyncio.sleep(0.05)
    await control_server.crash()
    assert minecraft.is_block("#minecraft:logs", 20, -60, 20)
    await control_server.start()
    await goal_says(control_server, "1 job done, waiting for the trees to grow", seconds=120)
    assert "cut off" in (await control_server.turtles("jobs")).text
    assert logs() == 0
    assert are_planted()
    assert minecraft.turtle_is_at(7, 8, -60, 20, "north")
    assert (await stored(control_server))["minecraft:spruce_log"] == grown

    grow(20)  # the other one cannot grow as long as there are saplings to its north
    grown += logs()
    await control_server.restart_minutes_later(10)
    await goal_says(control_server, "2 jobs done, waiting for the trees to grow", seconds=120)
    assert logs() == 0
    assert are_planted()
    assert (await stored(control_server))["minecraft:spruce_log"] == grown
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_a_turtle_digs_stone_and_ore_and_keeps_what_they_drop(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.run("setblock 8 -60 7 minecraft:stone")
    minecraft.run("setblock 8 -59 8 minecraft:deepslate_diamond_ore")
    assert '"c:ores": true' in (await control_server.turtles("send", 7, "inspectUp")).text

    for dig in ("dig", "digUp"):
        dug = await control_server.turtles("send", 7, dig)
        assert dug.exit_code == 0, dug.text
    assert minecraft.is_block("minecraft:air", 8, -60, 7)
    assert minecraft.is_block("minecraft:air", 8, -59, 8)
    held = (await control_server.turtles("show", 7)).text.splitlines()[1]
    assert held == "holds 1 minecraft:cobblestone, 1 minecraft:diamond, 14 slots empty"


async def test_a_turtle_leaves_containers_and_computers_alone(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)
    for kept in (
        "minecraft:chest",
        "minecraft:ender_chest",
        "minecraft:barrel",
        "minecraft:furnace",
        "minecraft:red_shulker_box",
        "minecraft:hopper",
        "minecraft:cauldron",
        "minecraft:lava_cauldron",
        "computercraft:turtle_advanced",
        "computercraft:computer_normal",
    ):
        minecraft.run(f"setblock 8 -60 7 {kept}")
        await asyncio.sleep(1)  # until then, a dig goes by what it saw a moment ago
        refused = await control_server.turtles("send", 7, "dig")
        assert refused.text == f"no turtle digs {kept}, and there is one at 8 -60 7"
        assert minecraft.is_block(kept, 8, -60, 7)


@has_scanners
async def test_a_turtle_takes_down_the_empty_containers_a_person_names(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_storage(minecraft, 8, -60, 9)
    minecraft.fill_turtle(8, -60, 8, slot4="advancedperipherals:block_reader 1")
    empty = {(5, -60, 4): "minecraft:barrel", (8, -60, 4): "minecraft:chest", (11, -60, 4): "minecraft:hopper"}
    beside, full = (4, -60, 4), (12, -60, 4)
    for place, block in (empty | {beside: "minecraft:barrel", full: "minecraft:barrel"}).items():
        minecraft.run(f"setblock {written(place)} {block}")
    minecraft.run(f"item replace block {written(full)} container.3 with minecraft:coal 5")
    # Mods add data of their own to a block. The Block Reader returns the same table for each list that is empty.
    minecraft.run("data merge block 5 -60 4 {NeoForgeData:{one:[],another:[]}}")

    def named(blocks: dict[Place, str]) -> str:
        return json.dumps([[*place, block] for place, block in blocks.items()])

    refused = await control_server.turtles("take-down", 7, named(empty | {full: "minecraft:barrel"}), "--wait")
    assert f"minecraft:barrel at {written(full)} still holds 5 minecraft:coal, which would be lost" in refused.text
    assert all(minecraft.is_block(block, *place) for place, block in empty.items())

    taken_down = await control_server.turtles("take-down", 7, named(empty), "--wait")
    assert taken_down.exit_code == 0, taken_down.text
    assert all(minecraft.is_block("minecraft:air", *place) for place in empty)
    assert minecraft.is_block("minecraft:barrel", *beside)
    assert minecraft.is_block("minecraft:barrel", *full)


@has_machines
async def test_a_turtle_takes_down_the_machines_a_person_names_unless_they_hold_lava(
    control_server: ControlServer, minecraft: Minecraft
):
    control_server.write_rules('never_dig = ["minecraft:dripstone_block"]')
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_storage(minecraft, 8, -60, 9)
    minecraft.fill_turtle(8, -60, 8, slot4="advancedperipherals:block_reader 1")
    lava = '{id:"minecraft:lava",amount:1000}'
    extractor, magmator = "xycraft_machines:extractor", "powah:magmator_starter"
    empty = {(5, -60, 4): extractor, (8, -60, 4): magmator, (11, -60, 4): "minecraft:dripstone_block"}
    full = {(5, -60, 1): extractor, (11, -60, 1): magmator}
    for place, block in (empty | full).items():
        minecraft.run(f"setblock {written(place)} {block}")
    minecraft.run(f'data merge block 5 -60 1 {{"neoforge:attachments":{{"{extractor}_data":{{fluid:{lava}}}}}}}')
    minecraft.run(f"data merge block 11 -60 1 {{tank:{lava}}}")
    minecraft.run("data merge block 8 -60 4 {energy_stored_main_energy:5000L,energy_stored_energy_buffer:5000L}")
    assert "energy_stored_main_energy: 5000L" in minecraft.run("data get block 8 -60 4")
    assert all("minecraft:lava" in minecraft.run(f"data get block {written(place)}") for place in full)

    def named(blocks: dict[Place, str]) -> str:
        return json.dumps([[*place, block] for place, block in blocks.items()])

    refused = await control_server.turtles("take-down", 7, named(empty | full), "--wait")
    assert f"{extractor} at 5 -60 1 still holds 1000 mB of minecraft:lava, which would be lost" in refused.text
    assert re.search(f"{magmator} at 11 -60 1 still holds \\d+ mB of minecraft:lava, which would be lost", refused.text)
    for place, block in (empty | full).items():
        assert minecraft.is_block(block, *place)

    taken_down = await control_server.turtles("take-down", 7, named(empty), "--wait")
    assert taken_down.exit_code == 0, taken_down.text
    for place in empty:
        assert minecraft.is_block("minecraft:air", *place)
    for place, block in full.items():
        assert minecraft.is_block(block, *place)
    chest_and_barrel = [minecraft.run(f"data get block {place} Items") for place in ("7 -60 9", "8 -61 9")]
    assert [str(chest_and_barrel).count(f'id: "{item}"') for item in empty.values()] == [1, 1, 1], chest_and_barrel
    assert "energy_stored_main_energy: 5000L" in str(chest_and_barrel)
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")


async def test_a_page_hears_what_a_turtle_holds_and_carries(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(8, -60, 8, slot1="minecraft:chest 1", slot5="minecraft:coal 37")
    await control_server.turtles("send", 7, "select", 2)

    async with control_server.open_page() as page:
        [known] = page.everything["turtles"]
        assert known["equipment"] == {"left": None, "right": "minecraft:diamond_pickaxe", "advanced": False}
        assert known["slots"][1] == {"name": "minecraft:chest", "count": 1}
        assert known["slots"][5] == {"name": "minecraft:coal", "count": 37}
        assert known["selected"] == 2

        # The turtle may look before it places the chest, and the page hears of that first.
        emptied = [None if slot == 1 else stack for slot, stack in enumerate(known["slots"])]
        await control_server.turtles("send", 7, "place")
        news = await page.wait_for(id=7, slots=emptied)
        [chest] = [block for block in news["blocks"] if block["name"] == "minecraft:chest"]
        assert (chest["state"]["facing"], chest["places"]) == ("south", [[8, -60, 7]])

        minecraft.fill_turtle(8, -60, 8, slot1="minecraft:crafting_table 1")
        await control_server.turtles("send", 7, "equipLeft")
        [known] = (await page.wait_for(id=7))["turtles"]
        assert known["equipment"]["left"] == "minecraft:crafting_table"
        assert known["slots"][1] is None


async def test_a_turtle_sets_up_another_one_that_then_works_by_itself(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(8, -60, 8, **FOR_A_NEW_TURTLE | {"slot0": turtle_item("5 70 5 S")})
    refused = await control_server.turtles("run", 7, "add_turtle", 12, -60, 5, "--wait")
    assert "was in the fleet before and believes it is at 5 70 5 S" in refused.text
    assert minecraft.is_block("minecraft:air", 12, -60, 5)
    await run(control_server, "go_home")

    minecraft.fill_turtle(8, -60, 8, **FOR_A_NEW_TURTLE)
    await run(control_server, "add_turtle", 12, -60, 5)

    new = await control_server.wait_for("turtle 0, online, 12 -60 5 north, fuel 1280")
    assert minecraft.turtle_is_at(0, 12, -60, 5, "north"), new
    assert "home 12 -60 5 north" in (await control_server.turtles("show", 0)).text
    # The first turtle is home again, and has what it needs for the next one.
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")
    held = (await control_server.turtles("show", 7)).text.splitlines()[1]
    assert held == "holds 1 computercraft:disk, 1 computercraft:disk_drive, 14 slots empty"
    assert minecraft.is_block("minecraft:air", 12, -59, 5)

    minecraft.run("setblock 12 -60 3 minecraft:stone")
    there = await control_server.turtles("run", 0, "go_to", 12, -60, 2, "dig=true", "--wait")
    assert there.exit_code == 0, there.text
    home = await control_server.turtles("run", 0, "go_home", "--wait")
    assert home.exit_code == 0, home.text
    assert minecraft.turtle_is_at(0, 12, -60, 5, "north")

    # It boots from its own files from now on.
    await stop(minecraft)
    await assert_right(control_server, minecraft, 0)
    assert_map_matches(control_server, minecraft)


async def test_a_new_turtle_joins_although_the_control_server_was_down_when_it_booted(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(
        *(8, -60, 8),
        **FOR_A_NEW_TURTLE,
        slot4="minecraft:lava_bucket 1",
        slot5="minecraft:spruce_sapling 12",
        slot6="minecraft:lava_bucket 1",
    )
    gives = 'gives={"minecraft:spruce_sapling": 10, "minecraft:lava_bucket": 2}'
    await control_server.turtles("run", 7, "add_turtle", 12, -60, 5, gives)
    log = sqlite3.connect(control_server.home / "turtles.db")
    async with asyncio.timeout(30):
        while not log.execute("SELECT * FROM commands WHERE arguments LIKE '%turnOn%'").fetchone():
            await asyncio.sleep(0.005)
    await control_server.crash()
    await asyncio.sleep(5)
    await control_server.start()
    await control_server.wait_for("turtle 7, online", seconds=60)

    await run(control_server, "add_turtle", 12, -60, 5, gives)
    await control_server.wait_for("turtle 0, online, 12 -60 5 north, fuel 2000")
    held = (await control_server.turtles("show", 0)).text.splitlines()[1]
    assert held.startswith("holds 10 minecraft:spruce_sapling, 2 minecraft:bucket")
    assert len((await control_server.turtles("list")).text.splitlines()) == 2
    assert minecraft.is_block("minecraft:air", 12, -59, 5)


async def run(control_server: ControlServer, *arguments: object) -> float:
    """Runs a script on turtle 7 until it is done, and returns how many seconds it took."""
    ran = await control_server.turtles("run", 7, *arguments, "--wait")
    assert ran.exit_code == 0, ran.text
    [seconds] = re.findall(r"done after (.*) seconds", ran.text)
    return float(seconds)


async def test_a_turtle_goes_around_a_wall_and_home_and_is_faster_without_looking(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.run("fill 2 -60 4 14 -56 4 minecraft:stone")
    await run(control_server, "go_to", 8, -60, 0)
    assert minecraft.turtle_is_at(7, 8, -60, 0, "north")
    await run(control_server, "go_home")
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")

    # The map knows the whole way by now, so both of these trips take the same one.
    looking = await run(control_server, "go_to", 8, -60, 0)
    await run(control_server, "go_home")
    not_looking = await run(control_server, "go_to", 8, -60, 0, "look=false")
    assert not_looking < 0.8 * looking

    # The map still has the wall, so the turtle has to go and see that it is gone.
    minecraft.run("fill 2 -60 4 14 -56 4 minecraft:air")
    await run(control_server, "go_to", 8, -60, 4)

    refused = await control_server.turtles("run", 7, "go_to", 8, -60, -1000, "--wait")
    assert re.search(r"going to 8 -60 -1000 and then home takes 20\d\d fuel, and the turtle has 9\d\d$", refused.text)
    assert minecraft.turtle_is_at(7, 8, -60, 4, "south")


async def test_a_turtle_digs_its_way_around_what_turtles_leave_alone(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 10)
    minecraft.run("fill 2 -60 0 14 -54 8 minecraft:stone")
    minecraft.run("fill 7 -60 3 9 -58 5 minecraft:cobblestone hollow")
    control_server.write_rules("leave_alone = [[[7, -60, 3], [9, -58, 5]]]")
    await run(control_server, "go_to", 8, -60, 0, "dig=true")
    assert minecraft.turtle_is_at(7, 8, -60, 0, "north")
    shell = set(product(range(7, 10), range(-60, -57), range(3, 6))) - {(8, -59, 4)}
    assert all(minecraft.is_block("minecraft:cobblestone", *place) for place in shell)
    refused = await control_server.turtles("run", 7, "go_to", 8, -59, 4, "dig=true", "--wait")
    assert "no turtle touches anything at 8 -59 4" in refused.text


async def test_a_tunnel_goes_through_rock_and_falling_gravel(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 10)
    minecraft.run("fill 4 -60 2 12 -52 9 minecraft:stone")
    minecraft.run("fill 8 -59 5 8 -54 6 minecraft:gravel")
    await run(control_server, "tunnel", 7)
    assert minecraft.turtle_is_at(7, 8, -60, 10, "north")
    assert all(not minecraft.is_block("minecraft:stone", 8, -60, z) for z in range(3, 10))
    assert minecraft.is_block("minecraft:stone", 8, -60, 2)
    assert_map_matches(control_server, minecraft)


async def test_a_vein_is_dug_to_its_end(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -54, 8)
    minecraft.run("fill 2 -60 2 14 -48 14 minecraft:deepslate replace minecraft:air")
    vein = [(8, -53, 8), (8, -52, 8), (9, -52, 8), (9, -52, 9), (10, -52, 9), (10, -53, 9), (8, -52, 7), (7, -52, 7)]
    for x, y, z in vein:
        minecraft.run(f"setblock {x} {y} {z} minecraft:deepslate_iron_ore")
    # This one falls into the vein, once the ore below it is gone.
    minecraft.run("setblock 10 -51 9 minecraft:gravel")
    await run(control_server, "vein")
    assert minecraft.turtle_is_at(7, 8, -54, 8, "north")
    assert not any(minecraft.is_block("minecraft:deepslate_iron_ore", *place) for place in vein)
    assert "8 minecraft:raw_iron" in (await control_server.turtles("show", 7)).text
    assert_map_matches(control_server, minecraft)


async def test_a_strip_mine_leaves_no_ore_it_saw_and_the_map_right(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 24 -48 24 minecraft:deepslate")
    minecraft.run("fill 5 -47 5 24 -43 24 minecraft:gravel")
    chance = random.Random(4)
    for _ in range(60):
        x, y, z = chance.randrange(7, 20), chance.randrange(-57, -51), chance.randrange(7, 22)
        ore = chance.choice(["deepslate_iron_ore", "deepslate_redstone_ore", "deepslate_diamond_ore"])
        minecraft.run(f"fill {x} {y} {z} {x + 1} {y + chance.randrange(2)} {z + chance.randrange(2)} minecraft:{ore}")
    minecraft.run("setblock 8 -54 12 minecraft:chest")
    build_storage(minecraft, 4, -40, 5)
    minecraft.run("item replace block 3 -40 5 container.0 with minecraft:coal 64")
    control_server.write_base("[mines.hill]\ncorners = [[8, 8], [18, 20]]\ntop = -48\nshafts = [[8, 8]]\n")

    minecraft.run("tick rate 1000")
    await run(control_server, "strip_mine", 8, 8, 18, 20, -54)
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert minecraft.is_block("minecraft:chest", 8, -54, 12)
    assert_map_matches(control_server, minecraft)
    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT block, x, y, z FROM map").fetchall()
    assert not [(name, *place) for name, *place in seen if name.endswith("_ore")]


@has_scanners
async def test_a_turtle_brings_home_only_the_ores_it_is_told_to(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -38, 4, scans=True)
    build_storage(minecraft, 4, -38, 5)
    minecraft.run("item replace block 3 -38 5 container.0 with minecraft:coal 64")
    minecraft.run("fill 5 -60 0 30 -40 24 minecraft:deepslate")
    control_server.write_base("[mines.hill]\ncorners = [[6, 1], [25, 17]]\ntop = -41\nshafts = [[8, 4]]\n")
    chance = random.Random(4)
    for _ in range(60):
        x, y, z = chance.randrange(6, 28), chance.randrange(-58, -44), chance.randrange(1, 22)
        ore = chance.choice(["deepslate_iron_ore", "deepslate_gold_ore", "deepslate_diamond_ore", "gravel"])
        minecraft.run(f"fill {x} {y} {z} {x + 1} {y + chance.randrange(2)} {z + chance.randrange(2)} minecraft:{ore}")

    def count(ore: str) -> int:
        area = [(x, y, z) for x in range(6, 26) for y in range(-58, -41) for z in range(1, 18)]
        return sum(minecraft.is_block(f"minecraft:{ore}", *place) for place in area)

    iron, diamonds, gold = (count(f"deepslate_{kind}_ore") for kind in ("iron", "diamond", "gold"))
    minecraft.run("tick rate 200")
    await run(control_server, "mine_ore", 6, 1, 25, 17, -50, '["diamond", "gold"]')
    assert count("deepslate_diamond_ore") == count("deepslate_gold_ore") == 0
    assert minecraft.turtle_is_at(7, 4, -38, 4, "north")
    held = await stored(control_server)
    assert (held["minecraft:diamond"], held["minecraft:raw_gold"]) == (diamonds, gold)
    assert held["minecraft:raw_iron"] < iron / 2
    assert held["minecraft:cobbled_deepslate"] < 5 * (diamonds + gold)
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    assert_map_matches(control_server, minecraft)


@has_scanners
async def test_a_turtle_mines_from_a_door_and_opens_nothing_else_into_the_rooms(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 6, -38, 4, scans=True)
    build_storage(minecraft, 6, -38, 5)
    minecraft.run("item replace block 5 -38 5 container.0 with minecraft:coal 64")
    for slot in range(1, 4):
        minecraft.run(f"item replace block 5 -38 5 container.{slot} with minecraft:cobblestone 64")
    minecraft.run("fill 0 -60 0 30 -40 24 minecraft:deepslate")
    chance = random.Random(4)
    for _ in range(50):
        x, y, z = chance.randrange(6, 24), chance.randrange(-58, -44), chance.randrange(1, 13)
        ore = chance.choice(["deepslate_iron_ore", "deepslate_gold_ore", "deepslate_diamond_ore", "tuff"])
        minecraft.run(f"fill {x} {y} {z} {x + 1} {y + chance.randrange(2)} {z + chance.randrange(2)} minecraft:{ore}")
    # A shaft, and a gallery with a door in its south wall.
    minecraft.run("fill 8 -51 4 8 -39 4 minecraft:air")
    minecraft.run("fill 6 -51 3 18 -49 5 minecraft:air")
    rooms = {(x, y, z) for x in range(6, 19) for y in range(-51, -48) for z in range(3, 6)}
    rooms |= {(8, y, 4) for y in range(-48, -38)}
    door = 12, -50, 5
    control_server.write_base(
        "[mines.hill]\ncorners = [[2, 1], [24, 13]]\ntop = -42\nshafts = [[8, 4]]\n"
        f'doors = [[{", ".join(map(str, door))}, "south"]]\n'
    )

    rock = [(x, y, z) for x in range(2, 25) for y in range(-58, -41) for z in range(1, 14)]
    shown = {place for room in rooms for place in around(room)}

    def left(ore: str) -> set[Place]:
        return {place for place in rock if minecraft.is_block(f"minecraft:deepslate_{ore}_ore", *place)}

    in_the_walls = left("diamond") & shown
    minecraft.run("tick rate 200")
    await run(control_server, "scan_from", "[[6,-50,3],[18,-50,3],[6,-50,5],[18,-50,5]]")
    await control_server.turtles("goal", "mine_from_doors", "hill", '["diamond", "gold"]')
    await goal_says(control_server, "1 job done, done at", seconds=240)
    assert minecraft.turtle_is_at(7, 6, -38, 4, "north")
    assert left("diamond") == in_the_walls
    # Nobody has seen what is below the lowest layer that the scans show, or above the highest.
    assert left("gold") <= shown | {place for place in rock if place[1] in (-50 - SCAN_REACH, -50 + SCAN_REACH)}
    dug = {place for place in rock if minecraft.is_block("minecraft:air", *place)} - rooms
    assert dug & shown == {(12, -50, 6)}
    held = await stored(control_server)
    assert held["minecraft:diamond"] > 20
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    assert_map_matches(control_server, minecraft)


@has_scanners
async def test_a_turtle_takes_ore_from_under_gravel_unless_water_would_run_in(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 6, -38, 4, scans=True)
    build_storage(minecraft, 6, -38, 5)
    minecraft.run("item replace block 5 -38 5 container.0 with minecraft:coal 64")
    minecraft.run("fill 0 -60 0 24 -40 20 minecraft:deepslate")
    # A shaft, and a gallery with a door in its south wall.
    minecraft.run("fill 8 -51 4 8 -39 4 minecraft:air")
    minecraft.run("fill 6 -51 3 14 -49 5 minecraft:air")
    control_server.write_base(
        '[mines.hill]\ncorners = [[2, 1], [22, 15]]\ntop = -42\nshafts = [[8, 4]]\ndoors = [[10, -50, 5, "south"]]\n'
    )
    # No way leads past this gravel, and more of it lies on top of each ore.
    minecraft.run("fill 2 -58 8 22 -46 8 minecraft:gravel")
    below, above, below_water = (10, -52, 11), (7, -47, 11), (13, -52, 11)
    for x, y, z in (below, above, below_water):
        minecraft.run(f"setblock {x} {y} {z} minecraft:deepslate_diamond_ore")
        minecraft.run(f"fill {x} {y + 1} {z} {x} {y + 3} {z} minecraft:gravel")
    water = 13, -48, 11
    minecraft.run(f"setblock {' '.join(map(str, water))} minecraft:water")
    rock = list(product(range(2, 23), range(-59, -41), range(1, 14)))

    def places_of(block: str) -> set[Place]:
        return {place for place in rock if minecraft.is_block(f"minecraft:{block}", *place)}

    gravel = places_of("gravel")
    minecraft.run("tick rate 200")
    await run(control_server, "scan_from", "[[6,-50,3],[14,-50,3],[6,-50,5],[14,-50,5]]")
    await control_server.turtles("goal", "mine_from_doors", "hill", '["diamond"]')
    await goal_says(control_server, "1 job done, done at", seconds=240)
    assert minecraft.turtle_is_at(7, 6, -38, 4, "north")
    assert places_of("deepslate_diamond_ore") == {below_water}
    assert places_of("water") == {water}
    held = await stored(control_server)
    assert held["minecraft:diamond"] >= 2
    fell_or_dug = gravel - (gravel_left := places_of("gravel"))
    assert fell_or_dug
    assert held["minecraft:gravel"] + held["minecraft:flint"] == len(gravel) - len(gravel_left)
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_a_turtle_refuels_with_lava_from_a_cauldron_and_waits_for_more(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(8, -60, 8, slot4="minecraft:bucket 1")
    # Only the side away from the turtle is open.
    minecraft.run("fill 11 -60 3 13 -58 5 minecraft:stone")
    minecraft.run("setblock 12 -60 3 minecraft:air")
    cauldron = 12, -60, 4
    minecraft.run("setblock 12 -60 4 minecraft:lava_cauldron")

    async def refueled(*arguments: object) -> int:
        await run(control_server, "refuel_with_lava", *cauldron, *arguments)
        assert minecraft.is_block("minecraft:cauldron", *cauldron)
        assert minecraft.turtle_is_at(7, 8, -60, 8, "north")
        shown = (await control_server.turtles("show", 7)).text
        assert "holds 1 minecraft:bucket, 15 slots empty" in shown
        [fuel] = re.findall(r", fuel (\d+)", shown)
        return int(fuel)

    # It tries the closed sides first, and knows from then on which one is open.
    fuel = await refueled()
    assert 1900 < fuel < 2000

    waiting = asyncio.create_task(refueled("at_least=3500"))
    for _ in range(2):
        async with asyncio.timeout(30):
            while not minecraft.is_block("minecraft:cauldron", *cauldron):
                await asyncio.sleep(0.2)
        minecraft.run("setblock 12 -60 4 minecraft:lava_cauldron")
    assert fuel + 1970 < await waiting < fuel + 2000
    assert_map_matches(control_server, minecraft)


def build_storage(minecraft: Minecraft, x: int, y: int, z: int) -> None:
    """A wired modem that someone has switched on, with a chest to its west and a barrel below it."""
    minecraft.run(f"setblock {x - 1} {y} {z} minecraft:chest")
    minecraft.run(f"setblock {x} {y - 1} {z} minecraft:barrel")
    minecraft.run(f"setblock {x} {y} {z} computercraft:wired_modem_full[peripheral=true]")


async def stored(control_server: ControlServer, id: int = 7) -> Counter[str]:
    """What a turtle finds in the storage at its home."""
    told = await control_server.turtles("run", id, "storage", "--wait")
    assert told.exit_code == 0, told.text
    return Counter({name: int(count) for count, name in (line.split() for line in told.text.splitlines()[2:])})


async def test_a_turtle_puts_its_things_away_at_home_and_fetches_what_it_needs(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    # The modem touches the turtle's back, so the turtle has never looked at it.
    build_storage(minecraft, 8, -60, 9)
    minecraft.run("item replace block 7 -60 9 container.4 with minecraft:coal 64")
    minecraft.fill_turtle(
        8, -60, 8, slot0="minecraft:diamond 7", slot3="minecraft:cobblestone 64", slot9="minecraft:stick 5"
    )
    await run(control_server, "go_to", 12, -58, 2)

    await run(control_server, "put_away")
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")
    shown = (await control_server.turtles("show", 7)).text
    assert "holds nothing, 16 slots empty" in shown
    [fuel] = re.findall(r", fuel (\d+)", shown)
    assert 3000 <= int(fuel) < 3080
    everything = {"minecraft:diamond": 7, "minecraft:cobblestone": 64, "minecraft:stick": 5}
    assert (counts := await stored(control_server)).pop("minecraft:coal") < 64
    assert counts == everything

    # The modem stays on while the turtle is away, since it shares the chest too.
    await run(control_server, "go_to", 12, -58, 2)
    await run(control_server, "fetch", "diamond", 5)
    assert "holds 5 minecraft:diamond, 15 slots empty" in (await control_server.turtles("show", 7)).text
    refused = await control_server.turtles("run", 7, "fetch", "diamond", 3, "--wait")
    assert refused.text.endswith("the storage holds 2 minecraft:diamond, and not 3")
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_turtles_side_by_side_use_one_storage_at_the_same_time(
    control_server: ControlServer, minecraft: Minecraft
):
    # Behind each turtle is a modem on top of a barrel, and modems side by side join.
    homes = {7: 8, 8: 9, 9: 10, 10: 11}
    for id, x in homes.items():
        minecraft.run(f"setblock {x} -61 9 minecraft:barrel")
        minecraft.run(f"setblock {x} -60 9 computercraft:wired_modem_full[peripheral=true]")
        await install(control_server, minecraft, id, x, -60, 8)

    async def all_at_once(*arguments: object) -> list[str]:
        jobs = [control_server.turtles("run", id, *arguments, "--wait") for id in homes]
        return [job.text.split("seconds")[-1] for job in await asyncio.gather(*jobs)]

    for _ in range(2):
        for x in homes.values():
            stone = {f"slot{slot}": "minecraft:cobblestone 64" for slot in range(11)}
            minecraft.fill_turtle(x, -60, 8, **stone, slot11="minecraft:andesite 40", slot12="minecraft:coal 16")
        assert await all_at_once("put_away") == ["", "", "", ""]
    assert await all_at_once("fetch", "cobblestone", 500) == ["", "", "", ""]

    for id in homes:
        assert await stored(control_server, id) == {
            "minecraft:cobblestone": 2 * 4 * 11 * 64 - 4 * 500,
            "minecraft:andesite": 2 * 4 * 40,
        }
        assert "holds 500 minecraft:cobblestone, 8 slots empty" in (await control_server.turtles("show", id)).text
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_a_turtle_without_a_storage_says_what_is_missing(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)
    # Neither a chest beside the turtle nor a wireless modem is a wired one.
    minecraft.run("setblock 8 -60 7 minecraft:chest")
    minecraft.run("setblock 7 -60 8 computercraft:wireless_modem_advanced[facing=down]")
    none = await control_server.turtles("run", 7, "put_away", "--wait")
    assert none.text.endswith("no wired modem touches the turtle at 8 -60 8, so it has no storage")

    minecraft.run("setblock 8 -60 9 computercraft:wired_modem_full")
    minecraft.run("setblock 8 -60 10 minecraft:chest")
    off = await control_server.turtles("run", 7, "put_away", "--wait")
    assert off.text.endswith("the wired modem beside the turtle is off, and a right click turns it on")


def house() -> Plan:
    """A house with most of the ways that blocks turn, hang, and hold on to each other."""

    def block(name: str, **state: object) -> Block:
        return Block(f"minecraft:{name}", state)

    plan: Plan = {(x, 0, z): block("spruce_planks") for x in range(7) for z in range(7)}
    for x, z in product(range(7), range(7)):
        for y in (1, 2, 3):
            if x in (0, 6) and z in (0, 6):
                plan[x, y, z] = block("spruce_log", axis="y")
            elif x in (0, 6) or z in (0, 6):
                plan[x, y, z] = block("cobblestone")
        plan[x, 4, z] = block("stripped_spruce_log", axis="x" if z % 2 else "z")
        plan[x, 5, z] = block("oak_slab", type="double" if x == z else "bottom")
    for x in range(7):
        plan[x, 5, 0] = block("spruce_stairs", facing="south", half="bottom")
        plan[x, 5, 6] = block("spruce_stairs", facing="north", half="bottom")
    for half, y in (("lower", 1), ("upper", 2)):
        plan[3, y, 6] = block("oak_door", half=half, facing="north", open=False)
    for part, x in (("foot", 1), ("head", 2)):
        plan[x, 1, 1] = block("white_bed", part=part, facing="east")
    for z in (2, 3, 4):
        plan[0, 2, z] = block("glass_pane", north=True, south=True)
    plan[5, 1, 1] = block("furnace", facing="south")
    plan[5, 1, 2] = block("barrel", facing="west")
    plan[5, 2, 3] = block("wall_torch", facing="west")
    plan[5, 1, 4] = block("spruce_fence", east=True)
    plan[5, 2, 4] = block("lantern", hanging=False)
    plan[3, 3, 3] = block("lantern", hanging=True)
    plan[1, 3, 1] = block("spruce_trapdoor", facing="east", half="top", open=False)
    plan[4, 2, 1] = block("stone_button", face="wall", facing="south")
    return plan


async def test_a_turtle_builds_a_house_from_a_plan_as_the_game_itself_does(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_storage(minecraft, 8, -60, 9)
    write_plan(control_server.home / "plans/house.nbt", house())
    write_plan(minecraft.folder / "world/generated/minecraft/structures/house.nbt", house())
    assert minecraft.run("place template minecraft:house 30 -60 30").startswith("Loaded template")

    items = Counter(block.name.replace("stripped_", "") for block in house().values())
    items.update({"minecraft:oak_slab": 5, "minecraft:torch": 1, "minecraft:coal": 64, "minecraft:iron_axe": 1})
    items.update({"minecraft:oak_door": -1, "minecraft:white_bed": -1, "minecraft:wall_torch": -1})
    stacks = [(item, min(64, count - given)) for item, count in items.items() for given in range(0, count, 64)]
    for slot, (item, count) in enumerate(stacks):
        minecraft.run(f"item replace block 7 -60 9 container.{slot} with {item} {count}")

    # A mound where two of its walls go.
    minecraft.run("fill 14 -60 2 14 -58 4 minecraft:dirt")
    minecraft.run("fill 15 -60 2 17 -60 2 minecraft:dirt")
    minecraft.run("tick rate 1000")
    built = await control_server.turtles("run", 7, "build", "house", 14, -60, 2, "dig=true", "--wait")
    assert built.text.endswith(f"{len(house())} blocks are in place"), built.text
    # The game's own copy of the house stands 16 blocks to the east and 28 to the south.
    wrong = [
        (block, place)
        for (x, y, z), block in house().items()
        for place in [(14 + x, -60 + y, 2 + z)]
        if not minecraft.run(f"execute if blocks {f'{30 + x} {-60 + y} {30 + z} ' * 2}{written(place)} all").startswith(
            "Test passed"
        )
    ]
    assert not wrong
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")
    assert_map_matches(control_server, minecraft)
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


def build_workshop(minecraft: Minecraft, **stock: int) -> None:
    """The storage behind a turtle at 8 -60 8, with two furnaces on the same network and these items in its chest."""
    build_storage(minecraft, 8, -60, 9)
    minecraft.run("setblock 9 -60 9 minecraft:furnace")
    minecraft.run("setblock 8 -60 10 minecraft:furnace")
    for slot, (name, count) in enumerate(stock.items()):
        minecraft.run(f"item replace block 7 -60 9 container.{slot} with minecraft:{name} {count}")


async def test_a_turtle_crafts_another_one_from_what_the_ground_gives(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_workshop(
        minecraft, spruce_log=2, cobblestone=7, raw_iron=7, sand=6, redstone=1, coal=3, crafting_table=1, dirt=5
    )
    await run(control_server, "go_to", 8, -58, 6)  # it notices what a command put beside it once it comes back
    minecraft.run("tick rate 1000")
    made = await control_server.turtles("run", 7, "craft", "computercraft:turtle_normal", "--wait")
    assert made.text.endswith("the storage has 1 computercraft:turtle_normal now"), made.text
    assert await stored(control_server) == {
        "computercraft:turtle_normal": 1,
        "minecraft:glass_pane": 15,
        "minecraft:dirt": 5,
    }
    assert "holds nothing, 16 slots empty" in (await control_server.turtles("show", 7)).text
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"

    lacks = await control_server.turtles("run", 7, "craft", "lantern", 2, "--wait")
    assert lacks.text.endswith(": the storage lacks 2 minecraft:raw_iron, 2 minecraft:coal, 1 minecraft:oak_log")
    # It has made the first of these already.
    both = '{"computercraft:turtle_normal": 1, "chest": 1}'
    lacks = await control_server.turtles("run", 7, "craft_all", both, "--wait")
    assert lacks.text.endswith(": the storage lacks 2 minecraft:oak_log")


async def get_ready_for_a_lava_tower(control_server: ControlServer, minecraft: Minecraft) -> None:
    """A turtle at 8 -60 8, all the parts in the storage behind it, and a wooden deck for the tower."""
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_storage(minecraft, 8, -60, 9)
    parts = {
        "xycraft_machines:extractor": 1,
        "minecraft:dripstone_block": 1,
        "minecraft:copper_trapdoor": 8,
        "minecraft:cut_copper_slab": 1,
        "minecraft:lava_bucket": 1,
        "minecraft:water_bucket": 1,
        "minecraft:cauldron": 1,
    }
    for slot, (item, count) in enumerate(parts.items()):
        minecraft.run(f"item replace block 7 -60 9 container.{slot} with {item} {count}")
    minecraft.run("fill 10 -61 2 18 -61 10 minecraft:spruce_planks")


@has_extractors
async def test_a_turtle_builds_a_lava_tower_and_refuels_there(control_server: ControlServer, minecraft: Minecraft):
    await get_ready_for_a_lava_tower(control_server, minecraft)
    minecraft.run("tick rate 200")

    await run(control_server, "lava_tower", 14, -60, 6, "dripstones=2")

    for block, *place in (
        ("xycraft_machines:extractor[direction=up]", 14, -59, 6),
        ("minecraft:copper_trapdoor[facing=west,half=bottom,open=false]", 13, -57, 6),
        ("minecraft:lava[level=0]", 14, -57, 6),
        ("minecraft:cut_copper_slab[type=bottom]", 14, -56, 6),
    ):
        assert minecraft.is_block(block, *place), block
    for item in ("water", "fire", *(f"lava[level={level}]" for level in range(1, 16))):
        assert "No blocks" in minecraft.run(f"fill 10 -60 2 18 -52 10 minecraft:air replace minecraft:{item}")
    left = {"minecraft:pointed_dripstone": 2, "minecraft:water_bucket": 1, "minecraft:bucket": 1}
    assert await stored(control_server) == left

    # The lava would run out if a turtle dug one of the trapdoors around it.
    await run(control_server, "go_to", 13, -56, 6)
    refused = await control_server.turtles("send", 7, "digDown")
    assert "no turtle digs at 13 -57 6, since minecraft:lava at 14 -57 6 would run out" in refused.text
    assert minecraft.is_block("minecraft:copper_trapdoor", 13, -57, 6)

    await run(control_server, "fetch", "bucket")
    await run(control_server, "refuel_with_lava", 14, -60, 6)
    assert re.search(r", fuel 1[5-9]\d\d", (await control_server.turtles("show", 7)).text)


@has_extractors
async def test_no_lava_runs_out_of_a_lava_tower_that_loses_a_wall(control_server: ControlServer, minecraft: Minecraft):
    await get_ready_for_a_lava_tower(control_server, minecraft)
    minecraft.run("tick rate 100")

    building = asyncio.create_task(control_server.turtles("run", 7, "lava_tower", 14, -60, 6, "--wait"))
    async with asyncio.timeout(60):
        while not minecraft.is_block("minecraft:copper_trapdoor", 13, -57, 6):  # the last wall
            await asyncio.sleep(0.01)
    minecraft.run("setblock 14 -57 5 minecraft:air")

    failed = await building
    minecraft.run("tick rate 1000")
    await asyncio.sleep(2)  # so that lava would have run down to the deck
    for item in ("lava", "fire"):
        assert "No blocks" in minecraft.run(f"fill 10 -61 2 18 -52 10 minecraft:air replace minecraft:{item}")
    assert "there is minecraft:air at 14 -57 5 instead of minecraft:copper_trapdoor" in failed.text
    assert (await stored(control_server))["minecraft:lava_bucket"] == 1


@has_scanners
async def test_a_turtle_with_a_core_opens_trapdoors_and_switches_on_a_modem_and_lets_no_lava_out(
    control_server: ControlServer, minecraft: Minecraft
):
    core = "advancedperipherals:weak_automata_core"
    minecraft.run("fill 0 -61 0 20 -61 8 minecraft:stone")
    minecraft.run("setblock 12 -59 4 minecraft:spruce_trapdoor[open=false]")
    minecraft.run("setblock 14 -59 4 minecraft:copper_trapdoor[open=false]")
    minecraft.run("setblock 16 -60 3 minecraft:chest")
    minecraft.run("setblock 16 -60 4 computercraft:wired_modem_full")
    minecraft.run("fill 3 -60 3 5 -59 5 minecraft:dripstone_block")
    for x, z in ((3, 4), (5, 4), (4, 3), (4, 5)):
        minecraft.run(f"setblock {x} -58 {z} minecraft:copper_trapdoor[open=false]")
    minecraft.run("setblock 4 -58 4 minecraft:lava")
    minecraft.run("setblock 4 -57 4 minecraft:cut_copper_slab")
    await install(control_server, minecraft, 8, 6, -56, 7, scans=True)
    await control_server.turtles("send", 8, "scan")
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(8, -60, 8, slot0=f"{core} 1")
    await run(control_server, "put_on", core)

    trapdoors = [("minecraft:spruce_trapdoor", 12, -59, 4), ("minecraft:copper_trapdoor", 14, -59, 4)]
    opens = "click", "[[12,-59,4],[14,-59,4]]", '{"open": true}'
    await run(control_server, *opens)
    for name, *place in trapdoors:
        assert minecraft.is_block(f"{name}[open=true]", *place), name
    again = await control_server.turtles("run", 7, *opens, "--wait")
    assert again.text.endswith("clicked 0 blocks, and left 2 alone that were so already")
    for name, *place in trapdoors:
        assert minecraft.is_block(f"{name}[open=true]", *place), name

    assert minecraft.is_block("computercraft:wired_modem_full[peripheral=false]", 16, -60, 4)
    await run(control_server, "click", "[[16,-60,4]]", '{"peripheral": true}')
    assert minecraft.is_block("computercraft:wired_modem_full[peripheral=true]", 16, -60, 4)

    refused = await control_server.turtles("run", 7, "click", "[[5,-58,4]]", '{"open": true}', "--wait")
    reason = "minecraft:lava at 4 -58 4 would run out"
    assert refused.text.endswith(f"no core clicks minecraft:copper_trapdoor at 5 -58 4, since {reason}")
    await control_server.turtles("resume", 7)
    dug = await control_server.turtles("send", 7, "callPeripheral", "left", "digBlock", '{"pitch": 90}')
    assert dug.text == f"no turtle digs at 5 -58 4, since {reason}"
    assert minecraft.is_block("minecraft:copper_trapdoor[open=false]", 5, -58, 4)
    assert minecraft.is_block("minecraft:lava[level=0]", 4, -58, 4)


async def test_crafting_that_was_cut_off_carries_on_with_what_is_in_the_furnaces(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_workshop(minecraft, raw_iron=12, coal=2, crafting_table=1)
    minecraft.fill_turtle(8, -60, 8, slot0="computercraft:wireless_modem_normal 1")
    await run(control_server, "put_on", "computercraft:wireless_modem_normal")
    minecraft.run("tick rate 100")
    await control_server.turtles("run", 7, "craft_all", '{"iron_bars": 32}')
    async with asyncio.timeout(30):
        while not minecraft.is_block("minecraft:furnace[lit=true]", 9, -60, 9):
            await asyncio.sleep(0.1)
    await control_server.crash()
    await control_server.start()
    await control_server.wait_for("turtle 7, online", seconds=60)

    made = await control_server.turtles("run", 7, "craft_all", '{"iron_bars": 32}', "--wait")
    assert made.text.endswith("the storage has 32 minecraft:iron_bars now"), made.text
    # It wears the modem again, and not the crafting table.
    assert await stored(control_server) == {"minecraft:iron_bars": 32, "minecraft:crafting_table": 1}


async def test_a_turtle_smelts_in_every_furnace_and_puts_its_upgrade_back_on_after_crafting(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_workshop(minecraft, raw_iron=40, coal=5, oak_log=1, crafting_table=1)
    minecraft.fill_turtle(8, -60, 8, slot0="computercraft:wireless_modem_normal 1")
    await run(control_server, "put_on", "computercraft:wireless_modem_normal")
    minecraft.run("tick rate 1000")
    await run(control_server, "smelt", "raw_iron", 40)
    assert await stored(control_server) == {
        "minecraft:iron_ingot": 40,
        "minecraft:oak_log": 1,
        "minecraft:crafting_table": 1,
    }

    await run(control_server, "craft", "stick", 8)
    assert await stored(control_server) == {
        "minecraft:iron_ingot": 40,
        "minecraft:stick": 8,
        "minecraft:crafting_table": 1,
    }
    worn = 'LeftUpgrade:{id:"computercraft:wireless_modem_normal"},RightUpgrade:{id:"minecraft:diamond_pickaxe"}'
    assert minecraft.is_block(f"computercraft:turtle_normal{{{worn}}}", 8, -60, 8)


async def test_a_turtle_goes_by_the_recipes_of_the_pack_and_smelts_over_lava(
    control_server: ControlServer, minecraft: Minecraft
):
    milk, rest = ["minecraft:milk_bucket"], (["minecraft:sugar"], ["minecraft:egg"], ["minecraft:sugar"])
    write_recipes(
        control_server.home,
        [grid("minecraft:cake", 1, milk, milk, milk, *rest, *[["minecraft:wheat"]] * 3)],
        smelted={},
        stacks={"minecraft:milk_bucket": 1, "minecraft:cake": 1, "minecraft:egg": 16},
        leaves={"minecraft:milk_bucket": "minecraft:bucket"},
    )
    await install(control_server, minecraft, 7, 8, -60, 8)
    build_workshop(minecraft, sugar=4, egg=2, wheat=6, raw_iron=10, lava_bucket=1, crafting_table=1)
    for slot in range(10, 16):
        minecraft.run(f"item replace block 7 -60 9 container.{slot} with minecraft:milk_bucket")
    await run(control_server, "go_to", 8, -58, 6)
    minecraft.run("tick rate 1000")
    await run(control_server, "craft", "cake", 2)
    there = {"minecraft:cake": 2, "minecraft:bucket": 6}
    assert await stored(control_server) == there | {"minecraft:raw_iron": 10, "minecraft:lava_bucket": 1}

    await run(control_server, "smelt", "raw_iron", 10)
    assert await stored(control_server) == there | {"minecraft:iron_ingot": 10}
    # The bucket that was left in the furnace makes room for coal.
    minecraft.run("item replace block 7 -60 9 container.20 with minecraft:raw_iron 16")
    minecraft.run("item replace block 7 -60 9 container.21 with minecraft:coal 2")
    await run(control_server, "smelt", "raw_iron", 16)
    assert await stored(control_server) == {"minecraft:cake": 2, "minecraft:bucket": 7, "minecraft:iron_ingot": 26}
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"


async def test_a_mine_brings_all_it_finds_home_and_lives_on_coal(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 24 -41 24 minecraft:deepslate")
    build_storage(minecraft, 4, -40, 5)
    minecraft.run("item replace block 3 -40 5 container.0 with minecraft:coal 64")
    minecraft.fill_turtle(4, -40, 4, slot14="minecraft:bucket 1")
    ground = {(x, y, z): "deepslate" for x in range(5, 25) for y in range(-60, -40) for z in range(5, 25)}
    chance = random.Random(4)
    ores = ["coal", "iron", "copper", "gold", "redstone", "emerald", "lapis", "diamond"]
    for _ in range(160):
        x, y, z = chance.randrange(6, 22), chance.randrange(-58, -44), chance.randrange(6, 22)
        ore = chance.choice(
            [f"deepslate_{name}_ore" for name in ores] + ["tuff", "granite", "gravel", "dirt", "calcite"]
        )
        high, deep = y + chance.randrange(2), z + chance.randrange(2)
        minecraft.run(f"fill {x} {y} {z} {x + 1} {high} {deep} minecraft:{ore}")
        ground |= {(a, b, c): ore for a in (x, x + 1) for b in (y, high) for c in (z, deep)}

    control_server.write_base("[mines.hill]\ncorners = [[8, 8], [18, 20]]\ntop = -42\nshafts = [[13, 14]]\n")
    minecraft.run("tick rate 1000")
    await control_server.turtles("goal", "strip_mine", "hill", "[-50,-55]")
    await goal_says(control_server, "2 jobs done, done at", seconds=120)
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    shown = (await control_server.turtles("show", 7)).text
    assert "holds nothing, 16 slots empty" in shown
    # The only way in is the shaft, with none above the corner where each height starts.
    assert minecraft.is_block("minecraft:air", 13, -41, 14)
    assert minecraft.is_block("minecraft:deepslate", 8, -41, 8)
    [fuel] = re.findall(r", fuel (\d+)", shown)
    assert int(fuel) > 2000
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    assert_map_matches(control_server, minecraft)
    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT block, x, y, z FROM map").fetchall()
    assert not [(name, *place) for name, *place in seen if name.endswith("_ore")]
    dug = Counter(ground[place] for name, *at in seen if name == "minecraft:air" and (place := tuple(at)) in ground)
    counts = await stored(control_server)
    # These drop one item each. Coal is burned, gravel falls, and the other ores drop several.
    for kind, item in {
        "deepslate": "cobbled_deepslate",
        "deepslate_iron_ore": "raw_iron",
        "deepslate_gold_ore": "raw_gold",
        "deepslate_diamond_ore": "diamond",
        "deepslate_emerald_ore": "emerald",
        "tuff": "tuff",
        "calcite": "calcite",
    }.items():
        assert dug[kind] == counts[f"minecraft:{item}"], kind
    assert dug["deepslate"] > 100
    assert counts["minecraft:bucket"] == 1
    assert {"minecraft:raw_copper", "minecraft:redstone", "minecraft:lapis_lazuli"} <= counts.keys()


async def test_a_mine_that_cannot_go_on_comes_home_and_says_why(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 40 -41 40 minecraft:deepslate")
    build_storage(minecraft, 4, -40, 5)
    minecraft.run("tick rate 1000")
    control_server.write_base("[mines.hill]\ncorners = [[6, 6], [38, 38]]\ntop = -42\nshafts = [[6, 6]]\n")
    # What the turtle starts with lasts for one height, and for a part of the next.
    await run(control_server, "strip_mine", 6, 6, 38, 38, -48)
    mine = ("run", 7, "strip_mine", 6, 6, 38, 38, -54, "--wait")
    tired = await control_server.turtles(*mine)
    assert re.search(r"the storage has no coal left, and going to .* and the turtle has \d+$", tired.text), tired.text
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")

    minecraft.run("item replace block 3 -40 5 container.0 with minecraft:coal 64")
    for slot in range(1, 27):
        minecraft.run(f"item replace block 3 -40 5 container.{slot} with minecraft:wooden_pickaxe")
    for slot in range(27):
        minecraft.run(f"item replace block 4 -41 5 container.{slot} with minecraft:wooden_pickaxe")
    full = await control_server.turtles(*mine)
    assert full.text.endswith("the storage has no room left for minecraft:cobbled_deepslate")
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert_map_matches(control_server, minecraft)


async def test_a_quarry_fills_the_storage_and_lives_on_its_coal(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -38, 4)
    minecraft.run("fill 4 -60 8 20 -40 24 minecraft:stone")
    minecraft.run("fill 7 -55 12 16 -55 15 minecraft:diorite")
    # This falls in from above, behind the turtle.
    minecraft.run("fill 9 -48 12 12 -45 14 minecraft:gravel")
    minecraft.run("fill 13 -51 11 14 -49 12 minecraft:coal_ore")
    minecraft.run("setblock 10 -50 16 minecraft:chest")
    build_storage(minecraft, 8, -38, 5)
    minecraft.fill_turtle(8, -38, 4, slot3="minecraft:lava_bucket 1")
    control_server.write_base("[mines.hill]\ncorners = [[7, 10], [16, 19]]\ntop = -43\nshafts = [[8, 10]]\n")

    minecraft.run("tick rate 1000")
    await control_server.turtles("goal", "quarry", "hill", "[-50,-55,-44]")
    await goal_says(control_server, "3 jobs done, done at", seconds=120)
    assert minecraft.turtle_is_at(7, 8, -38, 4, "north")
    assert "holds nothing, 16 slots empty" in (await control_server.turtles("show", 7)).text
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"

    heights = (-51, -50, -49, -56, -55, -54, -45, -44, -43)
    dug = [(x, y, z) for x in range(7, 17) for y in heights for z in range(10, 20)]
    left = {place for place in dug if not minecraft.is_block("minecraft:air", *place)}
    gravel = {(x, y, z) for x in range(9, 13) for y in (-51, -50, -49) for z in range(12, 15)}
    assert minecraft.is_block("minecraft:chest", 10, -50, 16)
    assert left - gravel <= {(10, y, 16) for y in (-51, -50, -49)}
    # The shaft is the only way in.
    assert minecraft.is_block("minecraft:air", 8, -40, 10)
    assert minecraft.is_block("minecraft:stone", 8, -40, 11)

    counts = await stored(control_server)
    log = sqlite3.connect(control_server.home / "turtles.db")
    [[totals]] = log.execute("SELECT json_extract(totals, '$.dug') FROM turtles")
    coal = 12
    assert counts.total() == totals - coal + 1
    assert counts["minecraft:bucket"] == 1
    assert counts["minecraft:diorite"] > 0
    assert "minecraft:coal" not in counts


async def test_two_turtles_share_a_quarry_and_leave_the_third_one_out(
    control_server: ControlServer, minecraft: Minecraft
):
    minecraft.run("fill 4 -60 8 40 -40 20 minecraft:stone")
    homes = {7: 12, 8: 13, 9: 14}
    for id, x in homes.items():
        minecraft.run(f"setblock {x} -39 5 minecraft:barrel")
        minecraft.run(f"setblock {x} -38 5 computercraft:wired_modem_full[peripheral=true]")
        await install(control_server, minecraft, id, x, -38, 4)
        minecraft.fill_turtle(x, -38, 4, slot0="minecraft:coal 30")
    control_server.write_base("[mines.hill]\ncorners = [[6, 9], [35, 18]]\ntop = -45\nshafts = [[12, 10], [14, 10]]\n")

    minecraft.run("tick rate 1000")
    heights = (-46, -50, -54)
    is_set = await control_server.turtles("goal", "quarry", "hill", json.dumps(heights), "--turtles", 7, 8)
    assert is_set.exit_code == 0, is_set.text
    # Two parts at each height.
    done = await goal_says(control_server, "6 jobs done, .*done at", seconds=180)
    assert "failed" not in done, (await control_server.turtles("goals")).text
    jobs = (await control_server.turtles("jobs")).text
    assert "on turtle 7" in jobs
    assert "on turtle 8" in jobs
    assert "on turtle 9" not in jobs

    rock = [(x, y + up, z) for y in heights for up in (-1, 0, 1) for x in range(6, 36) for z in range(9, 19)]
    assert not [place for place in rock if not minecraft.is_block("minecraft:air", *place)]
    log = sqlite3.connect(control_server.home / "turtles.db")
    [[dug]] = log.execute("SELECT sum(json_extract(totals, '$.dug')) FROM turtles")
    assert await stored(control_server) == {"minecraft:cobblestone": dug}
    for id, x in homes.items():
        assert minecraft.turtle_is_at(id, x, -38, 4, "north")


async def test_a_goal_digs_its_mine_by_itself_whatever_cuts_it_off(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 24 -44 24 minecraft:deepslate")
    for x, y, z in [(8, -53, 14), (8, -52, 14), (11, -55, 16), (14, -54, 18), (17, -53, 12)]:
        minecraft.run(f"setblock {x} {y} {z} minecraft:deepslate_iron_ore")
    build_storage(minecraft, 4, -40, 5)
    minecraft.run("item replace block 3 -40 5 container.0 with minecraft:coal 64")
    control_server.write_base("[mines.hill]\ncorners = [[8, 8], [18, 20]]\ntop = -46\nshafts = [[8, 8]]\n")
    await control_server.turtles("goal", "strip_mine", "hill", "[-54]")

    # Each of these cuts its job off, and nobody gives it another command.
    await asyncio.sleep(25)
    await control_server.crash()
    await control_server.start()
    await asyncio.sleep(25)
    await unload(minecraft)
    await control_server.wait_for("running strip_mine", seconds=60)
    minecraft.run("tick rate 200")

    async with asyncio.timeout(120):
        while "done at" not in (goals := (await control_server.turtles("goals")).text):
            assert "cannot go on" not in goals
            await asyncio.sleep(0.5)
    assert "cut off" in (await control_server.turtles("jobs")).text
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert (await stored(control_server))["minecraft:raw_iron"] == 5
    assert_map_matches(control_server, minecraft)


async def test_a_job_stopped_half_way_leaves_the_position_right(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -60, 8)
    for _ in range(3):
        await control_server.turtles("run", 7, "go_to", 4, -56, 0)
        await asyncio.sleep(random.uniform(1, 5))
        await control_server.turtles("stop", 7)
        await asyncio.sleep(1)
        paused = (await control_server.turtles("list")).text
        assert "paused in go_to" in paused
        await assert_right(control_server, minecraft, 7)

        await control_server.turtles("resume", 7)
        await asyncio.sleep(random.uniform(0.5, 2))
        await control_server.turtles("cancel", 7)
        await asyncio.sleep(1)
        await assert_right(control_server, minecraft, 7)
        await run(control_server, "go_home")
        assert minecraft.turtle_is_at(7, 8, -60, 8, "north")


async def test_a_turtle_comes_back_by_itself_after_the_control_server_restarts(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    await control_server.turtles("send", 7, "forward")
    await control_server.stop()
    await asyncio.sleep(3)
    await control_server.start()
    await assert_right(control_server, minecraft, 7)
    assert (await control_server.turtles("send", 7, "back")).exit_code == 0
    await assert_right(control_server, minecraft, 7)


async def test_a_wall_gets_finished_although_the_control_server_goes_down_twice(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.fill_turtle(8, -60, 8, slot0="minecraft:stone_bricks 24")
    minecraft.run("tick rate 100")
    wall = [(x, y, 4) for x in range(4, 12) for y in range(-60, -57)]

    def laid() -> int:
        return sum(minecraft.is_block("minecraft:stone_bricks", *place) for place in wall)

    building = asyncio.create_task(
        control_server.turtles("run", 7, "fill", "stone_bricks", *wall[0], *wall[-1], "--wait")
    )
    for end, blocks in ((control_server.crash, 6), (control_server.stop, 12)):
        async with asyncio.timeout(60):
            while laid() < blocks:
                await asyncio.sleep(0.1)
        await end()
        assert laid() < len(wall)
        await control_server.start()
    built = await asyncio.wait_for(building, 60)
    assert built.exit_code == 0, built.text
    assert re.search("^job 1 .* done after", built.text, re.MULTILINE)
    assert laid() == len(wall)
    assert minecraft.turtle_is_at(7, 8, -60, 8, "north")
    assert_map_matches(control_server, minecraft)


async def test_a_command_the_game_never_carries_out_fails_at_its_limit(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 8, -60, 8)
    minecraft.run("tick freeze")
    assert (await control_server.turtles("send", 7, "forward", "--limit", 2)).text == "no answer within 2 seconds"
    minecraft.run("tick unfreeze")
    # The move was only late, so the turtle has to come back one block further on.
    await assert_right(control_server, minecraft, 7)
    assert minecraft.turtle_is_at(7, 8, -60, 7, "north")


async def crash(minecraft: Minecraft) -> None:
    await asyncio.to_thread(minecraft.run, "save-all flush")
    await asyncio.sleep(random.uniform(0, 2))
    await minecraft.crash()
    await minecraft.start()


async def stop(minecraft: Minecraft) -> None:
    await minecraft.stop()
    await minecraft.start()


async def unload(minecraft: Minecraft) -> None:
    minecraft.run("forceload remove all")
    await asyncio.sleep(2)
    minecraft.run(f"forceload add {FIELD}")


async def freeze(minecraft: Minecraft) -> None:
    """Keeps the chunks in memory without running them, as when a player is just too far away.

    A chunk two away from a loaded one is held that way, and after 5 seconds the mod shuts down the turtles in it.
    """
    minecraft.run("forceload add -32 -32 -32 79")
    minecraft.run("forceload add 79 -32 79 79")
    minecraft.run(f"forceload remove {FIELD}")
    await asyncio.sleep(7)
    minecraft.run(f"forceload add {FIELD}")
    minecraft.run("forceload remove -32 -32 -32 79")
    minecraft.run("forceload remove 79 -32 79 79")


@pytest.mark.parametrize("interrupt", [crash, stop, unload, freeze])
async def test_turtles_know_where_they_are_after_being_cut_off(
    control_server: ControlServer, minecraft: Minecraft, interrupt: Callable[[Minecraft], Awaitable[None]]
):
    # Each turtle keeps to its own chunk, since a crash can save two copies of one that is crossing into another.
    ids = range(1, 10)
    for id in ids:
        await install(control_server, minecraft, id, 16 * ((id - 1) % 3) + 8, -58, 16 * ((id - 1) // 3) + 8)

    async def wander(id: int, cut_off: asyncio.Event) -> None:
        while not cut_off.is_set():
            for action in random.choice([["forward", "back"], ["up", "down"], ["turnLeft"], ["turnRight"]]):
                if "offline" in (await control_server.turtles("send", id, action)).text:
                    await asyncio.sleep(0.5)

    for _ in range(3):
        cut_off = asyncio.Event()
        wandering = [asyncio.create_task(wander(id, cut_off)) for id in ids]
        await asyncio.sleep(random.uniform(2, 4))
        await interrupt(minecraft)
        cut_off.set()
        await asyncio.gather(*wandering)
        for id in ids:
            await assert_right(control_server, minecraft, id)
