"""What a turtle makes things from, and in which order."""

from collections import Counter

import pytest

from scripts.craft import steps_to_have
from scripts.recipes import OF_STONE, OF_WOOD, RECIPES, SMELTED_FROM, named, recipe_for, smelted_from
from server.script import ScriptFailed


def steps(item: str, count: int, **stock: int) -> list[tuple[str, int]]:
    """Each thing to make and how often for that many more, out of a stock of the game's own items."""
    there = Counter({named(name): number for name, number in stock.items()})
    wanted = {named(item): there[named(item)] + count}
    return [(step.item.removeprefix("minecraft:"), step.times) for step in steps_to_have(wanted, there)]


def test_the_parts_that_are_missing_are_made_first():
    assert steps("chest", 2, spruce_log=10) == [("spruce_planks", 4), ("chest", 2)]
    assert steps("chest", 2, spruce_log=10, spruce_planks=14) == [("spruce_planks", 1), ("chest", 2)]
    assert steps("stick", 6, oak_planks=64) == [("stick", 2)]
    # What is left over from one part goes into the next.
    assert steps("ladder", 3, birch_log=2) == [("birch_planks", 1), ("stick", 2), ("ladder", 1)]


def test_it_makes_new_ones_although_some_are_there():
    assert steps("chest", 1, chest=5, oak_planks=8) == [("chest", 1)]


def test_any_wood_is_the_one_there_is_most_of_and_a_named_wood_is_that_one():
    assert steps("chest", 1, oak_planks=7, spruce_log=2) == [("spruce_planks", 2), ("chest", 1)]
    assert steps("dark_oak_trapdoor", 2, dark_oak_log=2, spruce_log=64) == [
        ("dark_oak_planks", 2),
        ("dark_oak_trapdoor", 1),
    ]


def test_a_turtle_is_made_from_what_the_ground_gives():
    made = steps("computercraft:turtle_normal", 1, cobblestone=7, raw_iron=7, sand=6, spruce_log=2, redstone=1, coal=3)
    assert made == [
        ("iron_ingot", 7),
        ("stone", 7),
        ("glass", 6),
        ("glass_pane", 1),
        ("computercraft:computer_normal", 1),
        ("spruce_planks", 2),
        ("chest", 1),
        ("computercraft:turtle_normal", 1),
    ]


def test_a_part_that_goes_into_several_things_is_made_in_one_go():
    stock = Counter({"minecraft:spruce_log": 64, "minecraft:raw_iron": 64, "minecraft:coal": 9, "minecraft:chest": 1})
    wanted = {"minecraft:hopper": 2, "minecraft:chest": 2, "minecraft:bucket": 1}
    # Each hopper takes a chest too, and 1 of the 4 is there.
    assert [(step.item, step.times) for step in steps_to_have(wanted, stock)] == [
        ("minecraft:iron_ingot", 13),
        ("minecraft:spruce_planks", 6),
        ("minecraft:chest", 3),
        ("minecraft:hopper", 2),
        ("minecraft:bucket", 1),
    ]
    assert steps_to_have({"minecraft:chest": 1}, stock) == []


def test_a_storage_system_takes_what_the_docs_say():
    blocks = ("controller", "crafting_grid", "disk_drive", "16k_storage_disk", "external_storage")
    system = {f"refinedstorage:{block}": 1 for block in blocks} | {"refinedstorage:cable": 12}
    system["advancedperipherals:rs_bridge"] = 1
    materials = {
        "quartz": 106,
        "iron_ingot": 86,
        "redstone": 70,
        "glass": 36,
        "gold_ingot": 12,
        "string": 12,
        "copper_ingot": 9,
        "diamond": 7,
        "slime_ball": 6,
        "chest": 5,
        "glowstone_dust": 5,
        "stone": 4,
        "crafting_table": 1,
        "coal": 16,
    }
    stock = Counter({named(item): count for item, count in materials.items()})
    assert steps_to_have(system, stock)
    for item in stock:
        with pytest.raises(ScriptFailed, match="^the storage lacks "):
            steps_to_have(system, stock - Counter([item]))


def test_all_that_is_missing_is_named_at_once():
    with pytest.raises(ScriptFailed) as failure:
        steps("diamond_pickaxe", 2, diamond=1, oak_log=1)
    assert str(failure.value) == "the storage lacks 5 minecraft:diamond"
    with pytest.raises(ScriptFailed, match="lacks 8 minecraft:raw_iron, 1 minecraft:coal$"):
        steps("iron_ingot", 8)


def test_smelting_takes_charcoal_only_if_there_is_enough():
    assert steps("iron_ingot", 16, raw_iron=16, charcoal=2) == [("iron_ingot", 16)]
    assert steps("iron_ingot", 16, raw_iron=16, charcoal=1, coal=2) == [("iron_ingot", 16)]


def test_bricks_lose_their_s_in_what_is_made_of_them():
    wall = recipe_for("minecraft:stone_brick_wall", "oak")
    slab = recipe_for("minecraft:smooth_stone_slab", "oak")
    assert wall is not None
    assert slab is not None
    assert wall.parts == {"minecraft:stone_bricks": 6}
    assert slab.parts == {"minecraft:smooth_stone": 3}


def test_every_recipe_names_whole_items():
    names = [*RECIPES, *(f"spruce_{kind}" for kind in OF_WOOD), *(f"stone_{kind}" for kind in OF_STONE)]
    for name in names:
        recipe = recipe_for(named(name), "spruce")
        assert recipe is not None, name
        assert all(":" in part and not any(letter.isupper() for letter in part) for part in recipe.parts), name
    assert all(smelted_from(named(name)) for name in SMELTED_FROM)
