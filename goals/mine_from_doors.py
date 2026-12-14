from collections.abc import Iterator

from scripts import mine_from_door as script
from server import base
from server.goals import NextJob, job
from server.script import ScriptFailed, Turtle


def mine_from_doors(turtle: Turtle, mine: str, ores: tuple[str, ...] = ()) -> Iterator[NextJob]:
    """Has each turtle dig ore out of its own share of a mine, through the doors nearest to its shaft, and close every
    hole again. It takes the ores that the map knows, or only some kinds, such as ["diamond", "gold"].
    """
    turtle.must_carry("pickaxe")
    place = base.load().mine(mine)
    if not place.doors:
        raise ScriptFailed(f"the mine {mine} has no doors in {base.path()}")
    for door in place.doors_of(turtle.home.place):
        if not script.is_done(turtle, *door.place, ores):
            yield job(script.mine_from_door, *door.place, ores)
