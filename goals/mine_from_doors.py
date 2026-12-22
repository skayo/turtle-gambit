from collections.abc import Iterator

from scripts import mine_from_door as script
from server import base
from server.goals import NextJob, Waiting, job
from server.script import ScriptFailed, Turtle


def mine_from_doors(turtle: Turtle, mine: str, ores: tuple[str, ...] = (), minutes: float = 0) -> Iterator[NextJob]:
    """Has each turtle dig ore out of its own share of a mine, through the doors nearest to its shaft. Its tunnels
    stay open. It takes the ores that the map knows, or only some kinds, such as ["diamond", "gold"].

    It is done once no ore is left, or with `minutes`, it looks for new ore that often until it is dropped.
    """
    turtle.must_carry("pickaxe")
    place = base.load().mine(mine)
    if not place.doors:
        raise ScriptFailed(f"the mine {mine} has no doors in {base.path()}")
    for door in script.doors_with_ore(turtle, place, ores):
        yield job(script.mine_from_door, *door.place, ores)
    if minutes:
        raise Waiting("for new ore on the map", seconds=60 * minutes)
