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
    """Returns whether the turtle had a sapling for each place, since with fewer no such tree would grow.

    The place that names the tree comes last. So once a sapling stands there, none is missing, and after a job that was
    cut off, the next one plants only what is left.
    """
    if sum(stack.count for stack in turtle.slots if stack and stack.name == sapling) < len(trunk):
        return False
    left = set(trunk)
    while left:
        place = min(left, key=lambda place: (place == trunk[0], distance(place, turtle.position.place)))
        left.remove(place)
        x, y, z = place
        go_to(turtle, x, y + 1, z, digs=digs)
        there = turtle.inspectDown()
        if there.name == sapling:
            continue
        if digs is not None and digs(there):
            turtle.digDown()
        turtle.select(next(slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == sapling))
        turtle.placeDown()
        turtle.inspectDown()  # puts it on the map, so that no turtle tries to go through it
    return True
