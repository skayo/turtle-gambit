"""A pretend turtle that scans the blocks around it."""

import sqlite3
from typing import Any

import pytest

from tests.conftest import SCANNER, WATER, ControlServer, FakeTurtle

LOG = {"name": "minecraft:oak_log", "state": {"axis": "x"}, "tags": {"minecraft:logs": True}}
OTHER_LOG = LOG | {"state": {"axis": "y"}}


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    turtle.other_tool = SCANNER
    await control_server.turtles("position", 7, 100, 64, -100, "north")


async def test_a_scan_puts_everything_around_the_turtle_on_the_map(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {
        (92, 56, -108): LOG,
        (93, 56, -108): LOG,
        (94, 56, -108): OTHER_LOG,
        (108, 72, -92): WATER,
        (109, 64, -100): LOG,
    }
    scanned = await control_server.turtles("send", 7, "scan")
    assert (scanned.text, scanned.exit_code) == ("true\nturtle 7, online, 100 64 -100 north, fuel 1000", 0)

    async def block(*place: int) -> str:
        return (await control_server.turtles("block", *place)).text

    assert await block(92, 56, -108) == 'minecraft:oak_log {"axis": "x"}'
    assert await block(93, 56, -108) == 'minecraft:oak_log {"axis": "x"}'
    assert await block(94, 56, -108) == 'minecraft:oak_log {"axis": "y"}'
    assert await block(108, 72, -92) == 'minecraft:water {"level": 0}'
    assert await block(95, 56, -108) == await block(100, 64, -100) == "minecraft:air"
    assert await block(109, 64, -100) == "no turtle has looked there"
    log = sqlite3.connect(control_server.home / "turtles.db")
    assert log.execute("SELECT count(*) FROM map").fetchone() == (17**3,)
    assert log.execute("SELECT tags FROM blocks WHERE name = 'minecraft:oak_log'").fetchone() == (
        '{"minecraft:logs":true}',
    )


async def test_a_turtle_is_asked_for_the_tags_of_a_block_only_once(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(100 + i % 8, 65, -100 + i // 8): named(f"minecraft:block_{i}") for i in range(45)}

    async def names_asked_for() -> list[int]:
        turtle.seen.clear()
        await control_server.turtles("send", 7, "scan")
        return [len(command["arguments"]) for command in turtle.seen if command["action"] == "tagsOf"]

    # The 45 blocks and the turtle itself.
    assert await names_asked_for() == [20, 20, 6]
    assert await names_asked_for() == []
    turtle.blocks[100, 66, -100] = named("minecraft:another")
    assert await names_asked_for() == [1]


def named(name: str) -> dict[str, Any]:
    return {"name": name, "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}


async def test_a_scan_leaves_turtles_off_the_map(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[101, 64, -100] = {
        "name": "computercraft:turtle_advanced",
        "state": {"facing": "north"},
        "tags": {"computercraft:turtle": True},
    }
    await control_server.turtles("send", 7, "scan")
    assert (await control_server.turtles("block", 101, 64, -100)).text == "minecraft:air"


async def test_a_scan_keeps_the_water_that_a_turtle_is_in(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[101, 64, -100] = {
        "name": "computercraft:turtle_advanced",
        "state": {"facing": "north", "waterlogged": True},
        "tags": {"computercraft:turtle": True},
    }
    turtle.blocks[102, 64, -100] = WATER | {"tags": WATER["tags"] | {"minecraft:enderman_holdable": True}}
    await control_server.turtles("send", 7, "scan")
    assert (await control_server.turtles("block", 101, 64, -100)).text == 'minecraft:water {"level": 0}'
    [(tags,)] = sqlite3.connect(control_server.home / "turtles.db").execute(
        "SELECT tags FROM blocks WHERE name = 'minecraft:water'"
    )
    assert "minecraft:enderman_holdable" in tags


async def test_a_scan_takes_a_scanner(control_server: ControlServer, turtle: FakeTurtle):
    turtle.other_tool = None
    refused = await control_server.turtles("send", 7, "scan")
    assert refused.text.startswith('false "No Geo Scanner to scan with"')
    assert refused.exit_code == 1

    control_server.write_script("looks", "def looks(turtle):\n    turtle.scan()\n")
    failed = await control_server.turtles("run", 7, "looks", "--wait")
    assert failed.text.endswith("scan failed: No Geo Scanner to scan with")


async def test_a_page_hears_of_a_scan_once_for_each_kind_of_block(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks = {(x, 63, -100): LOG for x in range(95, 105)}
    async with control_server.open_page() as page:
        await control_server.turtles("send", 7, "scan")
        news = await page.read()
        while len(news["blocks"]) < 2:
            news = await page.read()
        told = {block["name"]: block["places"] for block in news["blocks"]}
        assert len(news["blocks"]) == 2
        assert sorted(told["minecraft:oak_log"]) == [[x, 63, -100] for x in range(95, 105)]
        assert len(told["minecraft:air"]) == 17**3 - 10

        [known] = news["turtles"]
        [scan] = [command for command in known["commands"] if command["action"] == "scan"]
        assert "scan" not in scan["result"]


async def test_a_turtle_that_scans_outside_of_a_mine_goes_around_a_wall_and_digs_nothing(
    control_server: ControlServer, turtle: FakeTurtle
):
    wall = {(x, y, -103): LOG for x in range(97, 104) for y in range(62, 67)}
    room = {(x, y, z): LOG for x in range(107, 110) for y in range(63, 66) for z in range(-101, -98)}
    del room[108, 64, -100]
    turtle.blocks = built = wall | room
    before = dict(built)
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0

    done = await control_server.turtles("run", 7, "scan_from", "[[100, 64, -106]]", "--wait")
    assert done.exit_code == 0, done.text
    assert turtle.blocks == before
    refused = await control_server.turtles("run", 7, "scan_from", "[[108, 64, -100]]", "--wait")
    assert refused.text.endswith("no way leads to 108 64 -100 without digging")
    assert turtle.blocks == before
