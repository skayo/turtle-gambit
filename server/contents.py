"""What a block still holds that would be lost if a turtle dug it, by what the game saves about the block."""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from typing import Any, cast

from server.messages import Block

# What these keep in the item that they drop, by its key in what the game saves.
# A Magmator saves its energy twice. Its item keeps the lava too, but not what it is burning, which nothing shows.
KEPT_IN_THE_ITEM = {"#powah:magmators": {"energy_stored_main_energy", "energy_stored_energy_buffer"}}

NOTHING = {"minecraft:air", "minecraft:empty"}
AMOUNTS = {"count": "", "Count": "", "amount": " mB of", "Amount": " mB of"}

# Mods name their energy as they like, so whatever sounds like it counts, but for what only says how much could be there.
ENERGY = re.compile(r"energy|^(fe|rf)$", re.IGNORECASE)
NOT_STORED = re.compile(r"capacity|max|usage|rate|transfer|per|limit|required|needed|cost|mode$", re.IGNORECASE)
STORED = {"stored", "amount"}


def lost_with(block: Block, saved: Mapping[str, Any]) -> list[str]:
    """Names each item, fluid, or energy in it, with how much there is.

    It misses what a mod keeps in another place, such as the fluid of a tank that is several blocks big.
    """
    # The game saves nothing about these, since the name of the block already says what is in it.
    if block.is_listed({"#minecraft:cauldrons"}) and block.name != "minecraft:cauldron":
        return [block.name.removesuffix("_cauldron")]
    kept = {key for name, keys in KEPT_IN_THE_ITEM.items() if block.is_listed({name}) for key in keys}
    found: defaultdict[str, float] = defaultdict(float)
    for key, value in saved.items():
        if key != "id" and key not in kept:  # the ID at the top is the block's own
            for what, amount in _held_in(value, key):
                found[what] += amount
    return [f"{amount:.0f}{what}" for what, amount in found.items()]


def _held_in(value: Any, key: str, within_energy: bool = False) -> Iterator[tuple[str, float]]:
    match value:
        case {"id": str(id)}:
            unit, amount = next(((AMOUNTS[name], value[name]) for name in AMOUNTS if name in value), ("", 1))
            if id not in NOTHING and amount > 0:
                yield f"{unit} {id}", amount
        case dict():
            is_energy = within_energy or _is_energy(key)
            for name, inner in cast(dict[str, Any], value).items():
                yield from _held_in(inner, name, is_energy)
        case list():
            for inner in cast(list[Any], value):
                yield from _held_in(inner, key, within_energy)
        case bool():
            return
        case int() | float() if value > 0 and (_is_energy(key) or (within_energy and key in STORED)):
            yield " energy", value
        case str() if key == "LootTable":
            yield " load of loot that nobody has seen yet", 1
        case _:
            return


def _is_energy(key: str) -> bool:
    return ENERGY.search(key) is not None and NOT_STORED.search(key) is None
