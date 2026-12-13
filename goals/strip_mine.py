from collections.abc import Iterator

from scripts import strip_mine as script
from server import base
from server.goals import NextJob, job
from server.script import Turtle

# Far enough apart that the tunnels at one height don't see the ore that the ones above it took.
APART = 6


def strip_mine(turtle: Turtle, mine: str, heights: tuple[int, ...] = ()) -> Iterator[NextJob]:
    """Digs tunnels all over a mine at each of the heights, takes the ore that the turtles see, and brings it home.

    Without heights, it starts at the top of the mine and goes all the way down.
    """
    turtle.must_carry("pickaxe")
    place = base.load().mine(mine)
    for y in place.levels(heights, APART):
        for part in place.parts():
            if script.Area.between(*part, y).strips_left(turtle):
                yield job(script.strip_mine, *part, y)
