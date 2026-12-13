"""What turtles make things out of.

To add a recipe, copy it from the game: up to three rows of the crafting grid, with a letter for each item and a space for
an empty place. An item of the game itself goes by its short name, and one of a mod by its ID. WOOD stands for any wood.
"""

from collections import Counter

from msgspec import Struct

WOODS = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry")


class Recipe(Struct, frozen=True):
    grid: tuple[str | None, ...]
    """What goes into each of the nine places of the crafting grid, row by row."""
    makes: int
    at_once: int
    """How often it can be crafted in one go, which is less for what does not stack."""

    @property
    def parts(self) -> Counter[str]:
        return Counter(part for part in self.grid if part is not None)


def named(item: str) -> str:
    return item if ":" in item else f"minecraft:{item}"


def recipe(*rows: str, makes: int = 1, at_once: int = 64, **items: str) -> Recipe:
    letters = "".join(row.ljust(3) for row in rows).ljust(9)
    return Recipe(tuple(named(items[letter]) if letter != " " else None for letter in letters), makes, at_once)


SMELTED_FROM = {
    "stone": "cobblestone",
    "smooth_stone": "stone",
    "glass": "sand",
    "iron_ingot": "raw_iron",
    "gold_ingot": "raw_gold",
    "copper_ingot": "raw_copper",
}

RECIPES = {
    "stick": recipe("P", "P", P="WOOD_planks", makes=4),
    "crafting_table": recipe("PP", "PP", P="WOOD_planks"),
    "chest": recipe("PPP", "P P", "PPP", P="WOOD_planks"),
    "barrel": recipe("PSP", "P P", "PSP", P="WOOD_planks", S="WOOD_slab"),
    "ladder": recipe("S S", "SSS", "S S", S="stick", makes=3),
    "torch": recipe("C", "S", C="coal", S="stick", makes=4),
    "lantern": recipe("NNN", "NTN", "NNN", N="iron_nugget", T="torch"),
    "iron_nugget": recipe("I", I="iron_ingot", makes=9),
    "iron_bars": recipe("III", "III", I="iron_ingot", makes=16),
    "bucket": recipe("I I", " I ", I="iron_ingot", at_once=16),
    "hopper": recipe("I I", "ICI", " I ", I="iron_ingot", C="chest"),
    "furnace": recipe("CCC", "C C", "CCC", C="cobblestone"),
    "stone_bricks": recipe("SS", "SS", S="stone", makes=4),
    "glass_pane": recipe("GGG", "GGG", G="glass", makes=16),
    "paper": recipe("SSS", S="sugar_cane", makes=3),
    "redstone_block": recipe("RRR", "RRR", "RRR", R="redstone"),
    "observer": recipe("CCC", "RRQ", "CCC", C="cobblestone", R="redstone", Q="quartz"),
    "iron_axe": recipe("II", "IS", " S", I="iron_ingot", S="stick", at_once=1),
    "diamond_axe": recipe("DD", "DS", " S", D="diamond", S="stick", at_once=1),
    "diamond_pickaxe": recipe("DDD", " S ", " S ", D="diamond", S="stick", at_once=1),
    "computercraft:computer_normal": recipe("SSS", "SRS", "SGS", S="stone", R="redstone", G="glass_pane"),
    "computercraft:turtle_normal": recipe(
        "III", "ICI", "IHI", I="iron_ingot", C="computercraft:computer_normal", H="chest"
    ),
    "computercraft:disk_drive": recipe("SSS", "SRS", "SRS", S="stone", R="redstone"),
    "computercraft:disk": recipe("RP", R="redstone", P="paper", at_once=1),
    "computercraft:wired_modem": recipe("SSS", "SRS", "SSS", S="stone", R="redstone"),
    "computercraft:wired_modem_full": recipe("M", M="computercraft:wired_modem"),
    "computercraft:cable": recipe(" S ", "SRS", " S ", S="stone", R="redstone", makes=6),
    "advancedperipherals:peripheral_casing": recipe(
        "IBI", "BRB", "IBI", I="iron_ingot", B="iron_bars", R="redstone_block"
    ),
    "advancedperipherals:geo_scanner": recipe(
        "DMD",
        "DCD",
        "ROR",
        D="diamond",
        M="computercraft:wired_modem_full",
        C="advancedperipherals:peripheral_casing",
        R="redstone_block",
        O="observer",
    ),
    "advancedperipherals:chunk_controller": recipe("IRI", "RER", "IRI", I="iron_ingot", R="redstone", E="ender_eye"),
}

# What is made the same way out of every wood, such as `spruce_stairs`.
OF_WOOD = {
    "planks": recipe("L", L="WOOD_log", makes=4),
    "slab": recipe("PPP", P="WOOD_planks", makes=6),
    "stairs": recipe("P", "PP", "PPP", P="WOOD_planks", makes=4),
    "fence": recipe("PSP", "PSP", P="WOOD_planks", S="stick", makes=3),
    "fence_gate": recipe("SPS", "SPS", P="WOOD_planks", S="stick"),
    "door": recipe("PP", "PP", "PP", P="WOOD_planks", makes=3),
    "trapdoor": recipe("PPP", "PPP", P="WOOD_planks", makes=2),
    "pressure_plate": recipe("PP", P="WOOD_planks"),
    "button": recipe("P", P="WOOD_planks"),
    "sign": recipe("PPP", "PPP", " S ", P="WOOD_planks", S="stick", makes=3, at_once=16),
}

# And out of every kind of stone and brick, such as `stone_brick_wall`.
OF_STONE = {
    "slab": recipe("SSS", S="STONE", makes=6),
    "stairs": recipe("S", "SS", "SSS", S="STONE", makes=4),
    "wall": recipe("SSS", "SSS", S="STONE", makes=6),
}


def smelted_from(item: str) -> str | None:
    """What becomes this item in a furnace, if anything here says."""
    source = SMELTED_FROM.get(item.removeprefix("minecraft:"))
    return None if source is None else named(source)


def recipe_for(item: str, any_wood: str) -> Recipe | None:
    """How to craft an item, if anything here says. Where any wood will do, it takes the one that is given."""
    short = item.removeprefix("minecraft:")
    if short in RECIPES:
        return _out_of(RECIPES[short], WOOD=any_wood)
    for wood in WOODS:
        if (kind := short.removeprefix(f"{wood}_")) != short and kind in OF_WOOD:
            return _out_of(OF_WOOD[kind], WOOD=wood)
    stone, _, kind = short.rpartition("_")
    if kind in OF_STONE and ":" not in stone:
        # The item for a wall of stone bricks is a `stone_brick_wall`.
        return _out_of(OF_STONE[kind], STONE=f"{stone}s" if stone.endswith(("brick", "tile")) else stone)
    return None


def _out_of(recipe: Recipe, **kinds: str) -> Recipe:
    def chosen(part: str | None) -> str | None:
        for letters, kind in kinds.items():
            part = part and part.replace(letters, kind)
        return part

    return Recipe(tuple(map(chosen, recipe.grid)), recipe.makes, recipe.at_once)
