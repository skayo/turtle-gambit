from contextlib import suppress
from itertools import count

from scripts.go_to import go_to
from server.fleet import InventoryFull
from server.script import ContainerFull, ScriptFailed, Turtle

CHEST = "minecraft:chest"
TRASH_CAN = "trashcans:item_trash_can"
COAL = "minecraft:coal"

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

    The trash can is in the floor right here, and takes the junk. Both are put there the first time they are needed, from
    the ones that the turtle carries. Without a trash can, the chests take the junk too.
    """
    burn_coal(turtle)
    try:
        go_to(turtle, x, y, z, look=False, dig=True)
    except InventoryFull:
        go_to(turtle, x, y, z)
    if _is_below(turtle, TRASH_CAN):
        _drop(turtle, _slots_with(turtle, JUNK))
    for chest_x in count(x + 1):
        if not _slots_to_empty(turtle):
            return
        go_to(turtle, chest_x, y, z, dig=True)
        if not _is_below(turtle, CHEST):
            raise ScriptFailed("every chest is full, and the turtle has no more of them to put down")
        # Getting here can have dug up more.
        _drop(turtle, _slots_to_empty(turtle))


def burn_coal(turtle: Turtle) -> bool:
    """Burns the coal that the turtle holds, as far as its tank has room, and returns whether there was any."""
    fuel = turtle.fuel
    for slot in _slots_with(turtle, {COAL}):
        turtle.select(slot)
        turtle.refuel()
    return turtle.fuel > fuel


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
    return [slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name not in (CHEST, TRASH_CAN)]


def _slots_with(turtle: Turtle, names: set[str]) -> list[int]:
    return [slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name in names]
