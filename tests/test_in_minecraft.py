"""Real turtles in a real Minecraft server. `docs/testing.md` says how to install one."""

import asyncio
import random
import re
import shutil
import sqlite3
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest

from tests.conftest import ControlServer
from tests.minecraft import FIELD, INSTALL, Minecraft
from tests.test_goals import goal_says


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


async def install(
    control_server: ControlServer,
    minecraft: Minecraft,
    id: int,
    x: int,
    y: int,
    z: int,
    tool: str = "diamond_pickaxe",
    scans: bool = False,
) -> None:
    line = (await control_server.turtles("install")).text
    minecraft.place_turtle(id, x, y, z, types=line, tool=tool, scans=scans)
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


async def test_a_tree_farm_goes_on_whatever_cuts_it_off(control_server: ControlServer, minecraft: Minecraft):
    def grow(z: int) -> None:
        for x in (20, 21):
            minecraft.run(f"fill {x} -60 {z} {x} -60 {z + 1} minecraft:air")
        while "Placed" not in minecraft.run(f"place feature minecraft:mega_spruce 20 -60 {z}"):
            pass

    def is_planted(z: int) -> bool:
        trunk = [(x, y, b) for x in (20, 21) for y in range(-59, -25) for b in (z, z + 1)]
        saplings = [(x, -60, b) for x in (20, 21) for b in (z, z + 1)]
        return not any(minecraft.is_block("#minecraft:logs", *place) for place in trunk) and all(
            minecraft.is_block("minecraft:spruce_sapling", *place) for place in saplings
        )

    await install(control_server, minecraft, 7, 8, -60, 20, tool="diamond_axe")
    minecraft.fill_turtle(8, -60, 20, slot0="minecraft:spruce_sapling 12")
    minecraft.run("gamerule randomTickSpeed 0")
    minecraft.run("fill 20 -61 20 21 -61 23 minecraft:dirt")
    grow(20)
    grow(22)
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
    assert is_planted(20)
    assert is_planted(22)
    assert minecraft.turtle_is_at(7, 8, -60, 20, "north")

    grow(20)  # the other one cannot grow as long as there are saplings to its north
    control_server.let_minutes_pass(10)
    await goal_says(control_server, "2 jobs done, waiting for the trees to grow", seconds=120)
    assert is_planted(20)
    assert is_planted(22)
    assert minecraft.turtle_is_at(7, 8, -60, 20, "north")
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

        await control_server.turtles("send", 7, "place")
        news = await page.wait_for(id=7)
        [known] = news["turtles"]
        assert known["slots"][1] is None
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

    minecraft.run("tick rate 1000")
    await run(control_server, "strip_mine", 8, 8, 18, 20, -54)
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert minecraft.is_block("minecraft:chest", 8, -54, 12)
    assert_map_matches(control_server, minecraft)
    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT block, x, y, z FROM map").fetchall()
    assert not [(name, *place) for name, *place in seen if name.endswith("_ore")]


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


async def test_a_mine_lives_on_its_coal_and_stores_the_rest_in_chests(
    control_server: ControlServer, minecraft: Minecraft
):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 24 -41 24 minecraft:deepslate")
    chance = random.Random(4)
    ores = ["coal", "iron", "copper", "gold", "redstone", "emerald", "lapis", "diamond"]
    for _ in range(160):
        x, y, z = chance.randrange(6, 22), chance.randrange(-58, -44), chance.randrange(6, 22)
        ore = chance.choice(
            [f"deepslate_{name}_ore" for name in ores] + ["tuff", "granite", "gravel", "dirt", "calcite"]
        )
        minecraft.run(f"fill {x} {y} {z} {x + 1} {y + chance.randrange(2)} {z + chance.randrange(2)} minecraft:{ore}")
    minecraft.run("item replace block 4 -40 4 container.5 with minecraft:chest 3")
    for slot in range(6, 14):
        minecraft.run(f"item replace block 4 -40 4 container.{slot} with minecraft:wooden_pickaxe")
    minecraft.run("item replace block 4 -40 4 container.14 with minecraft:bucket")
    # An earlier run left this chest, and filled it.
    minecraft.run("setblock 15 -47 14 minecraft:chest")
    for slot in range(27):
        minecraft.run(f"item replace block 15 -47 14 container.{slot} with minecraft:wooden_pickaxe")

    # Each of these takes a slot of its own, so a turtle that came here nearly full could not dig the hole for a chest.
    for x, y, block in (
        (14, -46, "bricks"),
        (15, -46, "emerald_block"),
        (16, -46, "lapis_block"),
        (16, -47, "cut_copper"),
    ):
        minecraft.run(f"setblock {x} {y} 14 minecraft:{block}")

    minecraft.run("tick rate 1000")
    await run(control_server, "mine_levels", 8, 8, 18, 20, [-50, -55], 13, -46, 14)
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    shown = (await control_server.turtles("show", 7)).text
    # The turtle used the chest at 16, so it has put down the next one.
    assert minecraft.is_block("minecraft:chest", 17, -47, 14)
    # The only way in is the shaft, with none above the corner where each height starts.
    assert minecraft.is_block("minecraft:air", 13, -41, 14)
    assert minecraft.is_block("minecraft:deepslate", 8, -41, 8)
    [fuel] = re.findall(r"fuel (\d+)", shown)
    assert int(fuel) > 1000
    assert minecraft.run("execute if entity @e[type=item]") == "Test failed"
    stored = minecraft.run("data get block 16 -47 14 Items") + minecraft.run("data get block 17 -47 14 Items")
    for item in ("raw_iron", "raw_copper", "raw_gold", "redstone", "emerald", "lapis_lazuli", "diamond"):
        assert f'"minecraft:{item}"' in stored
        assert f"minecraft:{item}" not in shown
    assert '"minecraft:coal"' not in stored
    assert "1 minecraft:bucket" in shown
    assert_map_matches(control_server, minecraft)
    seen = sqlite3.connect(control_server.home / "turtles.db").execute("SELECT block, x, y, z FROM map").fetchall()
    assert not [(name, *place) for name, *place in seen if name.endswith("_ore")]


async def test_a_mine_that_cannot_go_on_comes_home_and_says_why(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 40 -41 40 minecraft:deepslate")
    minecraft.run("tick rate 1000")

    full = await control_server.turtles("run", 7, "mine_levels", 6, 6, 38, 38, [-42, -48, -54], 6, -42, 6, "--wait")
    assert full.text.endswith("every chest is full, and the turtle has no more of them to put down")
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")

    for slot in range(16):
        minecraft.run(f"item replace block 4 -40 4 container.{slot} with minecraft:air")
    minecraft.run("item replace block 4 -40 4 container.0 with minecraft:chest 2")
    await control_server.turtles("send", 7, "detect")
    tired = await control_server.turtles("run", 7, "mine_levels", 6, 6, 38, 38, [-42, -48, -54], 6, -42, 6, "--wait")
    assert re.search(r"takes \d+ fuel, and the turtle has \d+$|needs \d+ to get home from there$", tired.text), (
        tired.text
    )
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert_map_matches(control_server, minecraft)


async def test_a_quarry_fills_the_chests_and_lives_on_its_coal(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 8, -38, 4)
    minecraft.run("fill 4 -60 8 20 -40 24 minecraft:stone")
    minecraft.run("fill 7 -55 12 16 -55 15 minecraft:diorite")
    # This falls in from above, behind the turtle.
    minecraft.run("fill 9 -48 12 12 -45 14 minecraft:gravel")
    minecraft.run("fill 13 -51 11 14 -49 12 minecraft:coal_ore")
    minecraft.run("setblock 10 -50 16 minecraft:chest")
    chests = [(6, -38, 2), (10, -38, 2)]
    for x, y, z in chests:
        minecraft.run(f"setblock {x} {y} {z} minecraft:chest")
    minecraft.fill_turtle(8, -38, 4, slot3="minecraft:lava_bucket 1")

    minecraft.run("tick rate 1000")
    await run(control_server, "quarry", 7, 10, 16, 19, [-50, -55, -44], 8, 10, [list(chest) for chest in chests])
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

    stored = "".join(minecraft.run(f"data get block {x} {y} {z} Items") for x, y, z in chests)
    log = sqlite3.connect(control_server.home / "turtles.db")
    [[totals]] = log.execute("SELECT json_extract(totals, '$.dug') FROM turtles")
    coal = 12
    assert sum(map(int, re.findall(r"count: (\d+)", stored))) == totals - coal + 1
    assert '"minecraft:bucket"' in stored
    assert '"minecraft:diorite"' in stored
    assert '"minecraft:coal"' not in stored


async def test_a_goal_digs_its_mine_by_itself_whatever_cuts_it_off(control_server: ControlServer, minecraft: Minecraft):
    await install(control_server, minecraft, 7, 4, -40, 4)
    minecraft.run("fill 5 -60 5 24 -44 24 minecraft:deepslate")
    for x, y, z in [(8, -53, 14), (8, -52, 14), (11, -55, 16), (14, -54, 18), (17, -53, 12)]:
        minecraft.run(f"setblock {x} {y} {z} minecraft:deepslate_iron_ore")
    await control_server.turtles("goal", "strip_mine", 8, 8, 18, 20, -54)

    # Each of these cuts its job off, and nobody gives it another command.
    await asyncio.sleep(25)
    await control_server.crash()
    await control_server.start()
    await asyncio.sleep(25)
    await unload(minecraft)
    await control_server.wait_for("running dig_strip", seconds=60)
    minecraft.run("tick rate 200")

    async with asyncio.timeout(120):
        while "done at" not in (goals := (await control_server.turtles("goals")).text):
            assert "cannot go on" not in goals
            await asyncio.sleep(0.5)
    assert "cut off" in (await control_server.turtles("jobs")).text
    assert minecraft.turtle_is_at(7, 4, -40, 4, "north")
    assert "5 minecraft:raw_iron" in (await control_server.turtles("show", 7)).text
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
