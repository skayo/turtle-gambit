from scripts.go_to import Digs, go_to
from server.messages import Place, written
from server.script import ScriptFailed, Turtle
from server.way import distance


def plant_tree(
    turtle: Turtle, x: int, y: int, z: int, wide: int = 1, sapling: str = "minecraft:spruce_sapling"
) -> None:
    """Plants a tree at a place, where its lowest log will be. With `wide=2`, that takes four saplings in a square.

    The place is the corner of the square with the lowest x and z.
    """
    if not plant(turtle, trunk_of(x, y, z, wide), sapling):
        raise ScriptFailed(f"a tree at {written((x, y, z))} takes {wide * wide} {sapling}, and the turtle has fewer")


def trunk_of(x: int, y: int, z: int, wide: int) -> list[Place]:
    """The places of a tree's lowest logs, of which the first is the one that names the tree."""
    return [(x + a, y, z + b) for a in range(wide) for b in range(wide)]


def plant(turtle: Turtle, trunk: list[Place], sapling: str, digs: Digs | None = None) -> bool:
    """Returns whether the turtle had a sapling for each place, since with fewer no such tree would grow."""
    if sum(stack.count for stack in turtle.slots if stack and stack.name == sapling) < len(trunk):
        return False
    for x, y, z in sorted(trunk, key=lambda place: distance(place, turtle.position.place)):
        go_to(turtle, x, y + 1, z, digs=digs)
        turtle.select(next(slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == sapling))
        turtle.placeDown()
        turtle.inspectDown()  # puts it on the map, so that no turtle tries to go through it
    return True
