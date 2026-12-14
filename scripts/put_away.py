from scripts.burn_fuel import FUEL, burn_fuel
from scripts.go_home import go_home
from scripts.refuel import take_fuel
from scripts.storage import LAVA_BUCKET, Storage
from server.script import Turtle, carries_on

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


@carries_on
def put_away(turtle: Turtle, keep: tuple[str, ...] = ()) -> None:
    """Goes home, puts all that it carries into the storage there, and refuels if it is low on fuel.

    It burns lava from the tanks on the network and leaves the coal to the furnaces, or coal if there is no tank.
    Stone goes into the trash can on the same network, or into the storage if there is none.
    The items that `keep` names by their ID stay in the turtle.
    """
    go_home(turtle, look=False)
    storage = Storage(turtle)
    burn_fuel(turtle, (LAVA_BUCKET,) if storage.has_lava_tank else FUEL)
    for slot, stack in enumerate(turtle.slots, 1):
        if stack is None or stack.name in keep:
            continue
        if stack.name in JUNK:
            storage.throw_away(slot)
        storage.put(slot)
    take_fuel(turtle, storage)
    storage.take_stock()
