import time
from collections.abc import Iterator

from scripts.tend_trees import tend_trees
from server.goals import NextJob, Waiting, job
from server.messages import Place
from server.script import Turtle


def tree_farm(
    turtle: Turtle,
    trees: list[Place],
    wide: int = 1,
    leaves: bool = True,
    sapling: str = "minecraft:spruce_sapling",
    minutes: int = 10,
) -> Iterator[NextJob]:
    """Has a turtle with an axe go around the trees, and again some minutes after each round, until it is dropped."""
    # Any turtle could cut a tree, but the ones with a pickaxe are for the mines.
    turtle.must_carry("axe")
    # A round ends at the last tree. If that one still stands, the round was cut short.
    last = turtle.map.at(trees[-1], since=time.time() - 60 * minutes)
    if last is None or last.is_log:
        yield job(tend_trees, trees, wide, leaves, sapling)
    raise Waiting("for the trees to grow")
