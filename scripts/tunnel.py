from scripts.dig_step import dig_step
from scripts.go_home import go_home
from scripts.go_to import go_to
from server.messages import AHEAD
from server.script import Preview, Turtle


def tunnel(turtle: Turtle, length: int) -> None:
    """Digs straight ahead, then goes home."""
    start = turtle.position.place
    for _ in range(length):
        dig_step(turtle)
    # Gravel can have fallen into the tunnel behind the turtle.
    go_to(turtle, *start, dig=True)
    go_home(turtle)


def preview(turtle: Turtle, length: int) -> Preview:
    here = turtle.position
    x, y, z = AHEAD[here.facing]
    return Preview(digs=[(here.beside("front"), (here.x + x * length, here.y + y * length, here.z + z * length))])
