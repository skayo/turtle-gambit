from math import ceil

from scripts.go_home import go_home
from scripts.storage import Storage
from server.script import Turtle

COAL = ("minecraft:charcoal", "minecraft:coal")
FUEL_IN_COAL = 80
# Enough for a few loads from deep down, so that the coal goes around when several turtles live on it.
ENOUGH_FUEL = 3000

# The turtle throws these away if it can. Stone drops cobblestone.
# Diorite is not one of them, since Create's Crushing Wheels get quartz out of it.
JUNK = {
    "minecraft:cobblestone",
    "minecraft:cobbled_deepslate",
    "minecraft:tuff",
    "minecraft:granite",
    "minecraft:andesite",
    "minecraft:dirt",
    "minecraft:gravel",
}


def put_away(turtle: Turtle, keep: tuple[str, ...] = ()) -> None:
    """Goes home, puts all that it carries into the storage there, and takes coal out if its fuel is low.

    Stone goes into the trash can on the same network, or into the storage if there is none.
    The items that `keep` names by their ID stay in the turtle.
    """
    go_home(turtle, look=False)
    storage = Storage(turtle)
    burn_coal(turtle)
    for slot, stack in enumerate(turtle.slots, 1):
        if stack is None or stack.name in keep:
            continue
        if stack.name in JUNK:
            storage.throw_away(slot)
        storage.put(slot)
    _take_coal(turtle, storage)


def burn_coal(turtle: Turtle) -> bool:
    """Burns the coal that the turtle holds, as far as its tank has room, and returns whether there was any."""
    fuel = turtle.fuel
    for slot, stack in enumerate(turtle.slots, 1):
        if stack is not None and stack.name in COAL:
            turtle.select(slot)
            turtle.refuel()
    return turtle.fuel > fuel


def _take_coal(turtle: Turtle, storage: Storage) -> None:
    for coal in COAL:
        missing = ceil((ENOUGH_FUEL - turtle.fuel) / FUEL_IN_COAL)
        if missing > 0 and storage.take(coal, missing):
            burn_coal(turtle)
