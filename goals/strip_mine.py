from collections.abc import Iterator

from scripts.dig_strip import Area, dig_strip
from scripts.go_home import go_home
from scripts.go_to import go_to
from server.goals import NextJob, job
from server.script import Turtle


def strip_mine(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> Iterator[NextJob]:
    """Digs tunnels all over an area at one height, and takes the ore that the turtles see."""
    turtle.must_carry("pickaxe")
    area = Area.between(x1, z1, x2, z2, y)
    for strip in area.strips_left(turtle.map):
        yield job(dig_strip, x1, z1, x2, z2, y, strip)
    if turtle.position == turtle.home:
        return
    if area.holds(turtle.position.place) and turtle.position.place != area.shaft:
        # Gravel can have fallen into a tunnel behind the turtle.
        yield job(go_to, *area.shaft, dig=True)
    else:
        yield job(go_home)
