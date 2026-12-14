"""What turtles make things out of before anything else. With the file that `server/recipes.js` writes, they know every
recipe of the pack, and these here say which of several comes first.

To add a recipe, copy it from the game: up to three rows of the crafting grid, with a letter for each item and a space for
an empty place. An item of the game itself goes by its short name, and one of a mod by its ID. WOOD stands for any wood.
"""

from collections import Counter

from msgspec import Struct

from server.recipes import Choice, Way, book
from server.script import ScriptFailed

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
    """The ID of an item. One of the game itself goes by its short name, and so does one that only a single mod has."""
    if ":" in item:
        return item
    of_the_game, all_called_so = f"minecraft:{item}", book().called(item)
    if of_the_game in all_called_so or not all_called_so:
        return of_the_game
    if len(all_called_so) > 1:
        raise ScriptFailed(f"several mods have something called {item}: {', '.join(sorted(all_called_so))}")
    [its_id] = all_called_so
    return its_id


def named_in_a_recipe(item: str) -> str:
    """The same for an item to make, where a name that no recipe has is a wrong one."""
    its_id = named(item)
    if names := book().names_like(its_id):
        raise ScriptFailed(f"no recipe of the pack has {its_id}. These come close: {', '.join(names)}")
    return its_id


def recipe(*rows: str, makes: int = 1, at_once: int = 64, **items: str) -> Recipe:
    letters = "".join(row.ljust(3) for row in rows).ljust(9)
    ids = {letter: item if ":" in item else f"minecraft:{item}" for letter, item in items.items()}
    return Recipe(tuple(ids[letter] if letter != " " else None for letter in letters), makes, at_once)


SMELTED_FROM = {
    "stone": "cobblestone",
    "smooth_stone": "stone",
    "brick": "clay_ball",
    "glass": "sand",
    "iron_ingot": "raw_iron",
    "gold_ingot": "raw_gold",
    "copper_ingot": "raw_copper",
    "alltheores:aluminum_ingot": "alltheores:raw_aluminum",
    "alltheores:lead_ingot": "alltheores:raw_lead",
    "red_dye": "alltheores:lead_nugget",
    "ae2:silicon": "quartz",
    "refinedstorage:basic_processor": "refinedstorage:raw_basic_processor",
    "refinedstorage:improved_processor": "refinedstorage:raw_improved_processor",
    "refinedstorage:advanced_processor": "refinedstorage:raw_advanced_processor",
}

RECIPES = {
    "stick": recipe("P", "P", P="WOOD_planks", makes=4),
    "crafting_table": recipe("PP", "PP", P="WOOD_planks"),
    "chest": recipe("PPP", "P P", "PPP", P="WOOD_planks"),
    "barrel": recipe("PSP", "P P", "PSP", P="WOOD_planks", S="WOOD_slab"),
    "ladder": recipe("S S", "SSS", "S S", S="stick", makes=3),
    "lever": recipe("S", "C", S="stick", C="cobblestone"),
    "torch": recipe("C", "S", C="coal", S="stick", makes=4),
    "lantern": recipe("NNN", "NTN", "NNN", N="iron_nugget", T="torch"),
    "iron_nugget": recipe("I", I="iron_ingot", makes=9),
    "iron_bars": recipe("III", "III", I="iron_ingot", makes=16),
    "bucket": recipe("I I", " I ", I="iron_ingot", at_once=16),
    "hopper": recipe("I I", "ICI", " I ", I="iron_ingot", C="chest"),
    "furnace": recipe("CCC", "C C", "CCC", C="cobblestone"),
    "stone_bricks": recipe("SS", "SS", S="stone", makes=4),
    "flower_pot": recipe("B B", " B ", B="brick"),
    "glass_pane": recipe("GGG", "GGG", G="glass", makes=16),
    "paper": recipe("SSS", S="sugar_cane", makes=3),
    "string": recipe("FFF", F="immersiveengineering:hemp_fiber"),
    "white_wool": recipe("SS", "SS", S="string"),
    "redstone_block": recipe("RRR", "RRR", "RRR", R="redstone"),
    "redstone_torch": recipe("R", "S", R="redstone", S="stick"),
    "comparator": recipe(" T ", "TQT", "SSS", T="redstone_torch", Q="quartz", S="stone"),
    "observer": recipe("CCC", "RRQ", "CCC", C="cobblestone", R="redstone", Q="quartz"),
    "piston": recipe("PPP", "CIC", "CRC", P="WOOD_planks", C="cobblestone", I="iron_ingot", R="redstone"),
    "dripstone_block": recipe("DD", "DD", D="pointed_dripstone"),
    "copper_block": recipe("CCC", "CCC", "CCC", C="copper_ingot"),
    "cut_copper": recipe("BB", "BB", B="copper_block", makes=4),
    "copper_trapdoor": recipe("CCC", "CCC", C="copper_ingot", makes=2),
    "waxed_copper_trapdoor": recipe("TH", T="copper_trapdoor", H="honeycomb"),
    "waxed_cut_copper_slab": recipe("SH", S="cut_copper_slab", H="honeycomb"),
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
    "advancedperipherals:rs_bridge": recipe(
        "PXP",
        "ECR",
        "PIP",
        P="refinedstorage:advanced_processor",
        X="refinedstorage:external_storage",
        E="refinedstorage:exporter",
        C="advancedperipherals:peripheral_casing",
        R="refinedstorage:importer",
        I="refinedstorage:interface",
    ),
    "refinedstorage:quartz_enriched_iron": recipe("II", "IQ", I="iron_ingot", Q="quartz", makes=4),
    "refinedstorage:quartz_enriched_copper": recipe("CC", "CQ", C="copper_ingot", Q="quartz", makes=4),
    "refinedstorage:processor_binding": recipe("SLS", S="string", L="slime_ball", makes=8),
    "refinedstorage:raw_basic_processor": recipe(
        "BI", "SR", B="refinedstorage:processor_binding", I="iron_ingot", S="ae2:silicon", R="redstone"
    ),
    "refinedstorage:raw_improved_processor": recipe(
        "BG", "SR", B="refinedstorage:processor_binding", G="gold_ingot", S="ae2:silicon", R="redstone"
    ),
    "refinedstorage:raw_advanced_processor": recipe(
        "BD", "SR", B="refinedstorage:processor_binding", D="diamond", S="ae2:silicon", R="redstone"
    ),
    "refinedstorage:construction_core": recipe("PG", P="refinedstorage:basic_processor", G="glowstone_dust"),
    "refinedstorage:destruction_core": recipe("PQ", P="refinedstorage:basic_processor", Q="quartz"),
    "refinedstorage:machine_casing": recipe("III", "ISI", "III", I="refinedstorage:quartz_enriched_iron", S="stone"),
    "refinedstorage:cable": recipe(
        "CCC", "GRG", "CCC", C="refinedstorage:quartz_enriched_copper", G="glass", R="redstone", makes=12
    ),
    "refinedstorage:importer": recipe(
        "CDP",
        C="refinedstorage:cable",
        D="refinedstorage:destruction_core",
        P="refinedstorage:improved_processor",
    ),
    "refinedstorage:exporter": recipe(
        "CDP",
        C="refinedstorage:cable",
        D="refinedstorage:construction_core",
        P="refinedstorage:improved_processor",
    ),
    "refinedstorage:interface": recipe(
        "QIQ",
        "RMR",
        "QEQ",
        Q="refinedstorage:quartz_enriched_iron",
        I="refinedstorage:importer",
        R="redstone",
        M="refinedstorage:machine_casing",
        E="refinedstorage:exporter",
    ),
    "refinedstorage:external_storage": recipe(
        "CQD",
        "HLH",
        "QPQ",
        C="refinedstorage:construction_core",
        Q="refinedstorage:quartz_enriched_iron",
        D="refinedstorage:destruction_core",
        H="chest",
        L="refinedstorage:cable",
        P="refinedstorage:improved_processor",
    ),
    "refinedstorage:grid": recipe(
        "PCG",
        "QMG",
        "PDG",
        P="refinedstorage:improved_processor",
        C="refinedstorage:construction_core",
        G="glass",
        Q="refinedstorage:quartz_enriched_iron",
        M="refinedstorage:machine_casing",
        D="refinedstorage:destruction_core",
    ),
    "refinedstorage:crafting_grid": recipe(
        "GPT", G="refinedstorage:grid", P="refinedstorage:advanced_processor", T="crafting_table"
    ),
    "refinedstorage:controller": recipe(
        "QPQ",
        "SMS",
        "QSQ",
        Q="refinedstorage:quartz_enriched_iron",
        P="refinedstorage:advanced_processor",
        S="ae2:silicon",
        M="refinedstorage:machine_casing",
    ),
    "refinedstorage:disk_drive": recipe(
        "QCQ",
        "QMQ",
        "QPQ",
        Q="refinedstorage:quartz_enriched_iron",
        C="chest",
        M="refinedstorage:machine_casing",
        P="refinedstorage:advanced_processor",
    ),
    "refinedstorage:1k_storage_part": recipe(
        "SQS", "GRG", "SGS", S="ae2:silicon", Q="refinedstorage:quartz_enriched_iron", G="glass", R="redstone"
    ),
    "refinedstorage:4k_storage_part": recipe(
        "PQP",
        "SRS",
        "PSP",
        P="refinedstorage:basic_processor",
        Q="refinedstorage:quartz_enriched_iron",
        S="refinedstorage:1k_storage_part",
        R="redstone",
    ),
    "refinedstorage:16k_storage_part": recipe(
        "PQP",
        "SRS",
        "PSP",
        P="refinedstorage:improved_processor",
        Q="refinedstorage:quartz_enriched_iron",
        S="refinedstorage:4k_storage_part",
        R="redstone",
    ),
    "refinedstorage:16k_storage_disk": recipe(
        "GRG",
        "RPR",
        "QQQ",
        G="glass",
        R="redstone",
        P="refinedstorage:16k_storage_part",
        Q="refinedstorage:quartz_enriched_iron",
        at_once=1,
    ),
    # The bucket stays behind, and a full one doesn't stack.
    "powah:dielectric_paste": recipe("CCC", "BBL", C="coal", B="clay_ball", L="lava_bucket", makes=24, at_once=1),
    "powah:dielectric_rod": recipe("PBP", "PBP", "PBP", P="powah:dielectric_paste", B="iron_bars", makes=8),
    "powah:dielectric_rod_horizontal": recipe("PPP", "BBB", "PPP", P="powah:dielectric_paste", B="iron_bars", makes=8),
    "powah:dielectric_casing": recipe(
        "IHI", "R R", "IHI", I="iron_ingot", H="powah:dielectric_rod_horizontal", R="powah:dielectric_rod"
    ),
    "powah:capacitor_basic": recipe(
        " IP", "IRI", "PI ", I="iron_ingot", P="powah:dielectric_paste", R="redstone_block", makes=4
    ),
    "powah:capacitor_basic_tiny": recipe("C", C="powah:capacitor_basic", makes=2),
    "powah:magmator_starter": recipe(
        "PPP",
        "CDC",
        "PBP",
        P="powah:dielectric_paste",
        C="powah:capacitor_basic_tiny",
        D="powah:dielectric_casing",
        B="bucket",
        at_once=16,
    ),
    "powah:energy_cell_starter": recipe(
        "ICI", "CDC", "ICI", I="iron_ingot", C="powah:capacitor_basic_tiny", D="powah:dielectric_casing"
    ),
    "alltheores:aluminum_nugget": recipe("I", I="alltheores:aluminum_ingot", makes=9),
    "alltheores:lead_nugget": recipe("I", I="alltheores:lead_ingot", makes=9),
    "xycraft_machines:port_fluid": recipe("NNB", N="alltheores:aluminum_nugget", B="bucket", makes=4, at_once=16),
    "xycraft_machines:extractor": recipe(
        "KFK",
        "APA",
        "ADA",
        K="xycraft_world:kivi",
        F="xycraft_machines:port_fluid",
        A="alltheores:aluminum_ingot",
        P="piston",
        D="pointed_dripstone",
    ),
    "sophisticatedstorage:barrel": recipe("PSP", "PLP", "PSP", P="spruce_planks", S="spruce_slab", L="lever"),
    "sophisticatedstorage:spruce_storage_connector": recipe("SPS", "PSP", "SPS", S="stick", P="spruce_planks", makes=4),
    "sophisticatedstorage:controller": recipe(
        "SCS", "PBP", "SCS", S="stone", C="comparator", P="WOOD_planks", B="sophisticatedstorage:barrel"
    ),
    "botanypots:stone_bricks_botany_pot": recipe("S S", "SPS", " S ", S="stone_bricks", P="flower_pot"),
    "botanypots:stone_bricks_hopper_botany_pot": recipe("HP", H="hopper", P="botanypots:stone_bricks_botany_pot"),
    "red_wool": recipe("DW", D="red_dye", W="white_wool"),
    "mysticalagriculture:infusion_altar": recipe("GWG", " S ", "SSS", G="gold_ingot", W="red_wool", S="stone"),
    "mysticalagriculture:infusion_pedestal": recipe("GWG", " S ", " S ", G="gold_ingot", W="red_wool", S="stone"),
    "mysticalagriculture:inferium_seeds": recipe(
        "EEE", "EWE", "EEE", E="mysticalagriculture:inferium_essence", W="wheat_seeds"
    ),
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


def ways_to_make(item: str) -> list[Way]:
    """The ways to make an item that this file has."""
    if (source := smelted_from(item)) is not None:
        return [Way(((source,),), is_smelted=True)]
    found = RECIPES.get(item.removeprefix("minecraft:")) or recipe_for(item, WOODS[0])
    return [] if found is None else [Way(tuple(map(_choice, found.grid)), found.makes)]


def _choice(part: str | None) -> Choice | None:
    if part is None:
        return None
    return tuple(part.replace("WOOD", wood) for wood in WOODS) if "WOOD" in part else (part,)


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
