from contextlib import suppress

from scripts.go_to import go_to
from server.fleet import InventoryFull
from server.script import ContainerFull, ScriptFailed, Turtle

CHEST = "minecraft:chest"
TRASH_CAN = "trashcans:item_trash_can"
COAL = "minecraft:coal"
KEPT = {CHEST, TRASH_CAN, "minecraft:bucket"}  # the turtle refuels with the bucket

# The turtle throws these away. Stone drops cobblestone.
JUNK = {
    "minecraft:cobblestone",
    "minecraft:cobbled_deepslate",
    "minecraft:tuff",
    "minecraft:granite",
    "minecraft:diorite",
    "minecraft:andesite",
    "minecraft:dirt",
    "minecraft:gravel",
}


def unload(turtle: Turtle, x: int, y: int, z: int) -> None:
    """Empties the turtle into a row of chests in the floor, which runs east from here.

    The trash can is in the floor right here, and takes the junk. Without one, the chests take the junk too. The turtle
    puts them down itself, from the ones it carries, and always leaves one more chest than it needed.
    """
    burn_coal(turtle)
    try:
        go_to(turtle, x, y, z, look=False, dig=True)
    except InventoryFull:
        go_to(turtle, x, y, z)
    if _is_below(turtle, TRASH_CAN):
        _drop(turtle, _slots_with(turtle, JUNK))
    chest_x = x + 1
    while _slots_to_empty(turtle):
        if not _go_to_chest(turtle, chest_x, y, z):
            raise ScriptFailed("every chest is full, and the turtle has no more of them to put down")
        # Getting here can have dug up more.
        _drop(turtle, _slots_to_empty(turtle))
        chest_x += 1
    # Digging the hole for a chest takes an empty slot. The turtle has one now, and may come back without one.
    if not _has_chest(turtle, chest_x, y, z):
        _go_to_chest(turtle, chest_x, y, z)


def is_set_up(turtle: Turtle, x: int, y: int, z: int) -> bool:
    """Whether a turtle has unloaded here before."""
    return _has_chest(turtle, x + 1, y, z)


def burn_coal(turtle: Turtle) -> bool:
    """Burns the coal that the turtle holds, as far as its tank has room, and returns whether there was any."""
    fuel = turtle.fuel
    for slot in _slots_with(turtle, {COAL}):
        turtle.select(slot)
        turtle.refuel()
    return turtle.fuel > fuel


def _go_to_chest(turtle: Turtle, x: int, y: int, z: int) -> bool:
    """Returns whether there is a chest below that place, where the turtle puts one if it can."""
    if not _has_chest(turtle, x, y, z) and not _slots_with(turtle, {CHEST}):
        return False
    go_to(turtle, x, y, z, dig=True)
    return _is_below(turtle, CHEST)


def _has_chest(turtle: Turtle, x: int, y: int, z: int) -> bool:
    block = turtle.map.at((x, y - 1, z))
    return block is not None and block.name == CHEST


def _is_below(turtle: Turtle, name: str) -> bool:
    """Whether the block below is this one, which the turtle puts there if it has one."""
    block = turtle.inspectDown()
    if block.name == name:
        return True
    slots = _slots_with(turtle, {name})
    if not slots:
        return False
    if not block.is_open:
        turtle.digDown()
    turtle.select(slots[0])
    turtle.placeDown()
    turtle.inspectDown()  # puts it on the map, so that no turtle tries to go through it
    return True


def _drop(turtle: Turtle, slots: list[int]) -> None:
    for slot in slots:
        turtle.select(slot)
        with suppress(ContainerFull):
            turtle.dropDown()


def _slots_to_empty(turtle: Turtle) -> list[int]:
    return [slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name not in KEPT]


def _slots_with(turtle: Turtle, names: set[str]) -> list[int]:
    return [slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name in names]
