"""How turtles make things by the recipes of the whole pack, of which this one has a few."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import msgspec
import pytest

from scripts.craft import Lacking, steps_to_have
from server.recipes import Book, RecipeFile
from tests.conftest import ControlServer, FakeTurtle
from tests.test_smelting import Furnace, Workshop
from tests.test_storage import HOME, chest, failure_of, run, stack

PLANKS = ["minecraft:oak_planks", "minecraft:spruce_planks", "a_mod:palm_planks"]


def grid(makes: str, count: int, *parts: list[str]) -> dict[str, Any]:
    """A recipe whose parts fill the grid from its first place on, each one any of several items."""
    return {"makes": makes, "count": count, "parts": parts}


RECIPES = [
    grid("a_mod:palm_planks", 4, ["a_mod:palm_log"]),
    grid("a_mod:stool", 1, PLANKS, PLANKS, ["minecraft:stick"]),
    grid("a_mod:rope", 2, ["minecraft:string"], ["minecraft:string"]),
    grid("a_mod:rope", 1, ["a_mod:hemp"]),
    grid("a_mod:zinc_block", 1, *[["a_mod:zinc_ingot"]] * 9),
    grid("a_mod:zinc_ingot", 9, ["a_mod:zinc_block"]),
    grid("a_mod:bell", 1, ["a_mod:zinc_ingot"], ["a_mod:rope"]),
    grid("a_mod:engine", 1, ["a_mod:casing"], ["a_mod:zinc_ingot"]),
    grid("a_mod:gem", 1, ["a_mod:shard"], ["a_mod:crystal"]),
    grid("a_mod:clock", 1, ["minecraft:gold_ingot"], ["minecraft:redstone"]),
    grid("another_mod:clock", 1, ["minecraft:iron_ingot"], ["minecraft:redstone"]),
]
SMELTED = {"a_mod:zinc_ingot": ["a_mod:raw_zinc", "a_mod:zinc_ore"]}


def write_recipes(
    folder: Path,
    recipes: list[dict[str, Any]],
    smelted: dict[str, list[str]],
    stacks: dict[str, int],
    leaves: dict[str, str],
    **others: list[str],
) -> bytes:
    """Writes the file that the script for KubeJS would write."""
    choices: list[list[str]] = [[]]

    def number(choice: list[str]) -> float:
        if choice not in choices:
            choices.append(choice)
        return float(choices.index(choice))

    def places(parts: list[list[str]]) -> list[float]:
        return [*map(number, parts), *[0.0] * (9 - len(parts))]

    grid = [[one["makes"], one["count"], places(one["parts"])] for one in recipes]
    furnace = [[item, 1, number(sources)] for item, sources in smelted.items()]
    file = {"grid": grid, "furnace": furnace, "stacks": stacks, "leaves": leaves, "choices": choices} | others
    (folder / "recipes.json").write_text(json.dumps(file))
    return (folder / "recipes.json").read_bytes()


def write_pack(folder: Path) -> bytes:
    return write_recipes(
        folder,
        RECIPES,
        SMELTED,
        {"a_mod:crystal": 1},
        {"a_mod:crystal": "a_mod:crystal", "minecraft:lava_bucket": "minecraft:bucket"},
        gathered=["a_mod:raw_zinc", "minecraft:string", "a_mod:palm_log"],
        ores=["a_mod:zinc_ore"],
    )


@pytest.fixture
def pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Book:
    book = Book(msgspec.json.decode(write_pack(tmp_path), type=RecipeFile))
    monkeypatch.setattr("scripts.craft.book", lambda: book)
    return book


def steps(wanted: dict[str, int], stock: dict[str, int]) -> list[tuple[str, int, set[str]]]:
    return [(step.item, step.times, step.parts) for step in steps_to_have(wanted, stock)]


def missing(wanted: dict[str, int], stock: dict[str, int]) -> Counter[str]:
    with pytest.raises(Lacking) as lack:
        steps_to_have(wanted, stock)
    return lack.value.missing


def test_of_several_ways_it_takes_one_that_the_stock_has_enough_for(pack: Book):
    string, hemp = {"minecraft:string": 3}, {"a_mod:hemp": 2}
    assert steps({"a_mod:rope": 2}, string | hemp) == [("a_mod:rope", 1, {"minecraft:string"})]
    assert steps({"a_mod:rope": 4}, string | {"a_mod:hemp": 4}) == [("a_mod:rope", 4, {"a_mod:hemp"})]


def test_for_a_part_that_can_be_several_things_it_takes_what_there_is_most_of(pack: Book):
    sticks = {"minecraft:stick": 9}
    assert steps({"a_mod:stool": 1}, sticks | {"minecraft:oak_planks": 1, "a_mod:palm_log": 1}) == [
        ("a_mod:palm_planks", 1, {"a_mod:palm_log"}),
        ("a_mod:stool", 1, {"a_mod:palm_planks", "minecraft:stick"}),
    ]
    planks = {"minecraft:oak_planks": 8, "minecraft:spruce_planks": 9}
    assert steps({"a_mod:stool": 4}, sticks | planks) == [
        ("a_mod:stool", 4, {"minecraft:spruce_planks", "minecraft:stick"})
    ]


def test_a_tool_stays_in_the_grid_so_it_takes_one(pack: Book):
    assert steps({"a_mod:gem": 64}, {"a_mod:shard": 64, "a_mod:crystal": 1})
    assert missing({"a_mod:gem": 2}, {"a_mod:shard": 2}) == {"a_mod:crystal": 1}


def test_nothing_is_made_out_of_itself(pack: Book):
    assert steps({"a_mod:bell": 1}, {"a_mod:zinc_block": 1, "a_mod:rope": 1})[0][:2] == ("a_mod:zinc_ingot", 1)
    assert missing({"a_mod:bell": 2}, {"a_mod:rope": 2, "minecraft:coal": 1}) == {"a_mod:raw_zinc": 2}


def test_a_furnace_burns_only_what_is_there_before_anything_is_made(pack: Book):
    # The bell takes no planks, so they smelt its zinc, and those that the stool leaves over come too late.
    raw, sticks = {"a_mod:raw_zinc": 1, "a_mod:rope": 1}, {"minecraft:stick": 1}
    assert steps({"a_mod:bell": 1}, raw | {"minecraft:oak_planks": 1})
    assert missing({"a_mod:stool": 1, "a_mod:bell": 1}, raw | sticks | {"a_mod:palm_log": 1}) == {"minecraft:coal": 1}


def test_it_names_what_comes_from_somewhere_else_and_no_ore_since_turtles_get_what_is_in_it(pack: Book):
    assert missing({"a_mod:engine": 3}, {}) == {"a_mod:raw_zinc": 3, "a_mod:casing": 3, "minecraft:coal": 1}


async def test_a_turtle_crafts_what_only_the_pack_knows(control_server: ControlServer, turtle: FakeTurtle):
    write_pack(control_server.home)
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    turtle.other_tool = "minecraft:crafting_table"
    await control_server.turtles("send", 7, "status")
    stored = chest(
        stack("string", 4), stack("lava_bucket", 1), stack("oak_planks", 4), {"name": "a_mod:raw_zinc", "count": 2}
    )
    furnace = Furnace()
    turtle.answers = workshop = Workshop(turtle, {"minecraft:chest_0": stored}, {"minecraft:furnace_0": furnace})
    # A mod's item goes by its short name too, if no other one has it.
    assert await run(control_server, "craft", "bell", 2) == "the storage has 2 a_mod:bell now"
    # The turtle that wears a table left one there for those that wear none.
    assert +workshop.held() == {"a_mod:bell": 2, "minecraft:string": 2, "minecraft:crafting_table": 1}

    assert await failure_of(control_server, "craft", "clock") == (
        "several mods have something called clock: a_mod:clock, another_mod:clock"
    )
    unknown = "no recipe of the pack has minecraft:stol. These come close: a_mod:stool"
    assert await failure_of(control_server, "craft", "stol") == unknown
    assert (await control_server.turtles("recipe", "stol")).text == unknown


async def test_a_person_asks_how_turtles_would_make_something(control_server: ControlServer, turtle: FakeTurtle):
    write_pack(control_server.home)
    nothing = await control_server.turtles("recipe", "bell", 2)
    assert (nothing.exit_code, nothing.text.splitlines()) == (
        1,
        [
            "left to gather, since no turtle has counted the storage yet:",
            "  2 a_mod:raw_zinc",
            "  2 minecraft:string",
            "  1 minecraft:coal",
        ],
    )
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    stored = chest(stack("string", 4), stack("lava_bucket", 1), {"name": "a_mod:raw_zinc", "count": 2})
    turtle.answers = Workshop(turtle, {"minecraft:chest_0": stored}, {})
    await run(control_server, "storage")
    assert (await control_server.turtles("recipe", "bell", 2)).text.splitlines() == [
        "smelt 2 a_mod:zinc_ingot out of 2 a_mod:raw_zinc over minecraft:lava_bucket",
        "craft 2 a_mod:rope out of 2 minecraft:string",
        "craft 2 a_mod:bell out of 2 a_mod:zinc_ingot, 2 a_mod:rope",
        "`turtles run ID craft a_mod:bell 2` has a turtle do that",
    ]
