from collections.abc import Generator
from contextlib import contextmanager

from server.messages import Equipment
from server.script import ScriptFailed, Turtle

TOOLS = ("_pickaxe", "_axe", "_shovel", "_hoe", "_sword")
UPGRADES = (*TOOLS, ":crafting_table", ":geo_scanner", ":block_reader", ":player_detector", "_automata_core")


def put_on(turtle: Turtle, item: str) -> None:
    """Puts on an upgrade that the turtle carries, such as a Geo Scanner, and keeps its tool on the other side.

    What it takes off for that goes into the slot where the upgrade was.
    """
    turtle.getFuelLimit()  # its answer tells what the turtle holds by now, such as an upgrade that it was just given
    worn = turtle.equipment
    if item in (worn.left, worn.right):
        return
    slot = next((slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == item), None)
    if slot is None:
        raise ScriptFailed(f"the turtle has to carry a {item}")
    turtle.select(slot)
    if _is_left_free(worn):
        turtle.equipLeft()
    else:
        turtle.equipRight()


@contextmanager
def wearing(turtle: Turtle, item: str) -> Generator[None]:
    """Within this, the turtle wears an upgrade that it carries, and afterwards what it took off for that."""
    put_on(turtle, item)
    try:
        yield
    finally:
        # It goes by the slots, since a script that starts over after it was cut off finds the upgrade on already.
        held = [stack.name for stack in turtle.slots if stack]
        if taken_off := next((name for name in held if name.endswith(UPGRADES)), None):
            put_on(turtle, taken_off)


def _is_left_free(worn: Equipment) -> bool:
    """Whether the upgrade goes on the left: an empty side comes first, and then the one without a tool."""
    if worn.left is None or worn.right is None:
        return worn.left is None
    return not worn.left.endswith(TOOLS)
