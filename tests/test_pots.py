"""What is in a Botany Pot, on the map and on the page, with a pretend turtle that wears a Block Reader."""

import asyncio
import json
from typing import Any

import pytest

from server.feed import Feed
from server.map import Map
from server.messages import Block, Place
from tests.conftest import SCANNER, Command, ControlServer, FakeTurtle, Page
from tests.test_goals import goal_says

NAME = "botanypots:stone_bricks_hopper_botany_pot"
READER = "advancedperipherals:block_reader"
FROM_AFAR = {"facing": "north", "level": 0, "waterlogged": False}
WHEAT = {"soil": "minecraft:dirt", "seed": "minecraft:wheat_seeds", "grown": 0.4}
EMPTY = {"soil": None, "seed": None, "grown": 0}
POT, OTHER = (100, 64, -101), (103, 64, -101)


def pot(**inside: Any) -> dict[str, Any]:
    return {"name": NAME, "state": FROM_AFAR | inside, "tags": {}}


@pytest.fixture
def map(tmp_path: Any) -> Map:
    return Map(tmp_path / "turtles.db", Feed())


def test_the_map_keeps_what_is_in_a_pot_until_somebody_looks_inside_again(map: Map):
    map.see(POT, Block(NAME, FROM_AFAR | WHEAT))
    map.see(POT, Block(NAME, FROM_AFAR | {"level": 7}))
    assert map.at(POT) == Block(NAME, FROM_AFAR | {"level": 7} | WHEAT)
    map.see(POT, Block(NAME, FROM_AFAR | EMPTY))
    map.see(POT, Block(NAME, FROM_AFAR))
    assert map.at(POT) == Block(NAME, FROM_AFAR | EMPTY)


@pytest.mark.parametrize("other", ["minecraft:air", "minecraft:stone", "botanypots:terracotta_botany_pot"])
def test_the_map_forgets_what_was_in_a_pot_once_another_block_is_there(map: Map, other: str):
    map.see(POT, Block(NAME, FROM_AFAR | WHEAT))
    map.see(POT, Block(other, {"facing": "north"}))
    assert map.at(POT) == Block(other, {"facing": "north"})
    map.see(POT, Block(NAME, FROM_AFAR))
    assert map.at(POT) == Block(NAME, FROM_AFAR)


def test_nobody_has_looked_into_a_pot_that_was_only_seen(map: Map):
    map.see_all({POT: Block(NAME, FROM_AFAR), OTHER: Block(NAME, FROM_AFAR | WHEAT)})
    assert map.at(POT) == Block(NAME, FROM_AFAR)
    assert map.last_look_into([POT]) == 0
    assert map.last_look_into([POT, OTHER]) > 0


@pytest.fixture
async def gardener(control_server: ControlServer, turtle: FakeTurtle) -> FakeTurtle:
    def obey(command: Command) -> dict[str, Any] | None:
        return {"returned": [20000]} if command["action"] == "getFuelLimit" else turtle.obey(command)

    turtle.answers = obey
    turtle.other_tool = READER
    await control_server.turtles("position", 7, 100, 64, -100, "north")
    await control_server.turtles("send", 7, "status")
    return turtle


async def test_a_page_hears_what_is_in_a_pot_and_a_scan_changes_none_of_it(
    control_server: ControlServer, gardener: FakeTurtle
):
    gardener.blocks = {POT: pot(**WHEAT)}
    async with control_server.open_page() as page:
        await control_server.turtles("send", 7, "inspect")
        assert await told(page) == FROM_AFAR | WHEAT
        gardener.blocks = {POT: pot()}
        gardener.other_tool = SCANNER
        await control_server.turtles("send", 7, "scan")
        assert await told(page) == FROM_AFAR | WHEAT
    async with control_server.open_page() as later:
        [state] = [block["state"] for block in later.everything["blocks"] if block["name"] == NAME]
        assert state == FROM_AFAR | WHEAT


async def told(page: Page) -> dict[str, Any]:
    """The state of the next pot that a page hears of."""
    async with asyncio.timeout(10):
        while True:
            for block in (await page.read())["blocks"]:
                if block["name"] == NAME:
                    return block["state"]


async def test_a_round_tells_which_pots_it_could_not_reach_or_read(control_server: ControlServer, gardener: FakeTurtle):
    walled_in: Place = (110, 64, -100)
    x, y, z = walled_in
    stone: dict[str, Any] = {"name": "minecraft:stone", "state": {}, "tags": {}}
    sides = [(x + 1, y, z), (x - 1, y, z), (x, y, z + 1), (x, y, z - 1)]
    gardener.blocks = {POT: pot(**WHEAT), OTHER: pot(), walled_in: pot(**WHEAT)} | dict.fromkeys(sides, stone)
    before = dict(gardener.blocks)

    looked = await control_server.turtles("run", 7, "look_into_pots", json.dumps([walled_in, OTHER, POT]), "--wait")
    assert looked.exit_code == 0, looked.text
    assert looked.text.endswith(
        "looked into 1 of 3 pots, no way leads beside 110 64 -100, no pot could be read at 103 64 -101"
    )
    assert gardener.blocks == before
    assert gardener.position is not None
    assert gardener.position.place == (100, 64, -100)

    failed = await control_server.turtles("run", 7, "look_into_pots", json.dumps([OTHER]), "--wait")
    assert failed.exit_code == 1
    assert "looked into 0 of 1 pots, no pot could be read at 103 64 -101" in failed.text


async def test_the_goal_has_a_turtle_look_into_the_pots_again_after_some_time(
    control_server: ControlServer, gardener: FakeTurtle
):
    gardener.blocks = {POT: pot(**WHEAT)}
    await control_server.turtles("goal", "look_into_pots", json.dumps([POT]), "minutes=0.05", "--spare")
    await goal_says(control_server, "1 job done, waiting until the next look into the pots")

    gardener.blocks = {POT: pot(**WHEAT | {"seed": "minecraft:carrot"})}
    control_server.let_minutes_pass(5)  # a turtle does the same job again only after that
    await goal_says(control_server, "2 jobs done, waiting until the next look into the pots")
    assert '"seed": "minecraft:carrot"' in (await control_server.turtles("block", *POT)).text


async def test_the_goal_waits_for_a_turtle_with_a_block_reader(control_server: ControlServer, gardener: FakeTurtle):
    gardener.other_tool = None
    await control_server.turtles("send", 7, "status")
    await control_server.turtles("goal", "look_into_pots", json.dumps([POT]))
    await goal_says(control_server, "waiting for an idle turtle, since turtle 7 carries no reader")
