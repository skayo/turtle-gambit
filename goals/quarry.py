from collections.abc import Iterator

from scripts import quarry as script
from server import base
from server.goals import NextJob, job
from server.script import Turtle


def quarry(turtle: Turtle, mine: str, heights: tuple[int, ...] = ()) -> Iterator[NextJob]:
    """Digs out all the rock of a mine, three blocks high around each of the heights, and brings it home.

    Without heights, it starts at the top of the mine and goes all the way down.
    """
    turtle.must_carry("pickaxe")
    place = base.load().mine(mine)
    for y in place.levels(heights, apart=3, above=1):
        for part in place.parts():
            if not script.is_dug_out(turtle, *part, y):
                yield job(script.quarry, *part, y)
