from scripts.dig_step import dig_step
from scripts.go_home import go_home
from scripts.go_to import go_to
from server.script import Turtle


def tunnel(turtle: Turtle, length: int) -> None:
    """Digs straight ahead, then goes home."""
    start = turtle.position.place
    for _ in range(length):
        dig_step(turtle)
    # Gravel can have fallen into the tunnel behind the turtle.
    go_to(turtle, *start, dig=True)
    go_home(turtle)
