from collections.abc import Iterator

from scripts import mine_levels as script
from scripts.dig_strip import Area
from server.goals import NextJob, job
from server.script import Turtle


def mine_levels(
    turtle: Turtle, x1: int, z1: int, x2: int, z2: int, heights: list[int], shaft_x: int, shaft_z: int
) -> Iterator[NextJob]:
    """Has one turtle mine an area at one height after another, and bring all that it finds home."""
    turtle.must_carry("pickaxe")
    if any(Area.between(x1, z1, x2, z2, y).strips_left(turtle.map) for y in heights):
        yield job(script.mine_levels, x1, z1, x2, z2, heights, shaft_x, shaft_z)
