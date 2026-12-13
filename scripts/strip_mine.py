from scripts.dig_strip import Area, dig_strip
from scripts.go_home import go_home
from scripts.go_to import go_to
from server.script import Preview, Turtle


def strip_mine(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> None:
    """Digs tunnels all over an area at one height, takes the ore it sees, and comes home.

    Started again, it carries on where it stopped.
    """
    area = Area.between(x1, z1, x2, z2, y)
    for strip in area.strips_left(turtle.map):
        dig_strip(turtle, x1, z1, x2, z2, y, strip)
    if area.holds(turtle.position.place):
        # Gravel can have fallen into a tunnel behind the turtle.
        go_to(turtle, *area.shaft, dig=True)
    go_home(turtle)


def preview(turtle: Turtle, x1: int, z1: int, x2: int, z2: int, y: int) -> Preview:
    area = Area.between(x1, z1, x2, z2, y)
    return Preview(digs=[box for strip in area.strips for box in area.digs(strip)])
