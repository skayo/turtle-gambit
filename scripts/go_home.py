from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.script import Turtle


def go_home(turtle: Turtle, look: bool = True) -> None:
    """Goes home, and faces the way it faced there."""
    go_to(turtle, *turtle.home.place, look=look)
    turn_to(turtle, turtle.home.facing)
