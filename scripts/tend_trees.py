from contextlib import suppress

from scripts.burn_fuel import burn_fuel
from scripts.fell_tree import fell_tree, is_grown_leaf
from scripts.go_beside import go_beside
from scripts.go_home import go_home
from scripts.plant_tree import plant, trunk_of
from server.connection import CommandFailed
from server.fleet import InventoryFull, TooLittleFuel
from server.messages import Place
from server.script import ScriptFailed, Turtle

# Two for the most logs that a tree has, and the one that has to be empty for a turtle to dig.
SLOTS_FOR_A_TREE = 3


def tend_trees(
    turtle: Turtle,
    trees: list[Place],
    wide: int = 1,
    leaves: bool = True,
    sapling: str = "minecraft:spruce_sapling",
) -> None:
    """Goes around the trees once, cuts down those that have grown, plants one wherever none stands, and comes home.

    Each tree is named by the place of its lowest log, and `fell_tree` says what `wide` and `leaves` do. The turtle first
    burns the coal and lava that it holds. When it runs short of saplings, room, or fuel, it comes home before the job
    fails.
    """
    turtle.inspect()  # any command tells what it holds now, since a person may just have filled or emptied it
    burn_fuel(turtle)
    try:
        for tree in trees:
            _refuse_if_short(turtle, sapling, wide * wide)
            _tend(turtle, tree, wide, leaves, sapling)
    except ScriptFailed, InventoryFull, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            go_home(turtle)
        raise
    go_home(turtle)


def _refuse_if_short(turtle: Turtle, sapling: str, saplings: int) -> None:
    held, empty = turtle.count(sapling), turtle.slots.count(None)
    if held < saplings or empty < SLOTS_FOR_A_TREE:
        raise ScriptFailed(
            f"a tree takes {saplings} {sapling} and {SLOTS_FOR_A_TREE} empty slots, "
            f"and the turtle has {held} and {empty}"
        )


def _tend(turtle: Turtle, tree: Place, wide: int, leaves: bool, sapling: str) -> None:
    go_beside(turtle, *tree, digs=is_grown_leaf)
    there = turtle.inspect()
    if there.is_log:
        fell_tree(turtle, *tree, wide, leaves)
    elif there.is_open or is_grown_leaf(there):
        plant(turtle, trunk_of(*tree, wide), sapling, digs=is_grown_leaf)
