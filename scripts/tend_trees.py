from contextlib import suppress

from scripts.burn_fuel import burn_fuel
from scripts.fell_tree import fell_tree, is_grown_leaf
from scripts.go_beside import go_beside
from scripts.plant_tree import plant, trunk_of
from scripts.put_away import put_away
from scripts.reports import listed
from scripts.storage import NoStorage
from server.connection import CommandFailed
from server.fleet import InventoryFull, TooLittleFuel
from server.messages import Block, Place
from server.script import UNSEEN, ScriptFailed, Turtle, carries_on

# Two for the most logs that a tree has, and the one that has to be empty for a turtle to dig.
SLOTS_FOR_A_TREE = 3


@carries_on
def tend_trees(
    turtle: Turtle,
    trees: list[Place],
    wide: int = 1,
    leaves: bool = True,
    sapling: str = "minecraft:spruce_sapling",
) -> str | None:
    """Goes around the trees once, cuts down those that have grown, plants one wherever none stands, and comes home.

    Each tree is named by the place of its lowest log, and `fell_tree` says what `wide` and `leaves` do. The turtle first
    burns the coal and lava that it holds. It puts all but its saplings into the storage at home, if there is one. When
    it runs short of saplings, room, or fuel, it comes home before the job fails. It tells where no tree stands now.
    """
    turtle.inspect()  # any command tells what it holds now, since a person may just have filled or emptied it
    burn_fuel(turtle)
    try:
        for tree in trees:
            _make_ready(turtle, sapling, wide * wide)
            while not _tend_until_full(turtle, tree, wide, leaves, sapling):
                _make_ready(turtle, sapling, wide * wide)
    except ScriptFailed, TooLittleFuel:
        with suppress(ScriptFailed, CommandFailed):
            _bring_home(turtle, sapling)
        raise
    _bring_home(turtle, sapling)
    there = {tree: turtle.map.at(tree) or UNSEEN for tree in trees}
    bare = [tree for tree, block in there.items() if not _is_a_tree(block, sapling)]
    return f"no tree stands where there is {listed(there, bare)}" if bare else None


def _is_a_tree(block: Block, sapling: str) -> bool:
    return block.is_log or block.name == sapling or "minecraft:saplings" in block.tags


def _make_ready(turtle: Turtle, sapling: str, saplings: int) -> None:
    """Makes room for another tree, and raises ScriptFailed if the turtle still has too little of something."""
    if turtle.slots.count(None) < SLOTS_FOR_A_TREE:
        _bring_home(turtle, sapling)
    held, empty = turtle.count(sapling), turtle.slots.count(None)
    if held < saplings or empty < SLOTS_FOR_A_TREE:
        raise ScriptFailed(
            f"a tree takes {saplings} {sapling} and {SLOTS_FOR_A_TREE} empty slots, "
            f"and the turtle has {held} and {empty}"
        )


def _bring_home(turtle: Turtle, sapling: str) -> None:
    with suppress(NoStorage):
        put_away(turtle, keep=(sapling, "minecraft:bucket"))


def _tend_until_full(turtle: Turtle, tree: Place, wide: int, leaves: bool, sapling: str) -> bool:
    """Returns whether it is done with the tree. If not, the turtle has no slot left for what it cuts."""
    try:
        go_beside(turtle, *tree, digs=is_grown_leaf)
        there = turtle.inspect()
        if there.is_log:
            fell_tree(turtle, *tree, wide, leaves)
        elif there.is_open or is_grown_leaf(there):
            plant(turtle, trunk_of(*tree, wide), sapling, digs=is_grown_leaf)
    except InventoryFull:
        return False
    return True
