from scripts.go_to import go_to
from server.messages import LEFT_OF
from server.script import Turtle


def go_home(turtle: Turtle, look: bool = True) -> None:
    """Goes home, and faces the way it faced there."""
    home = turtle.home
    go_to(turtle, *home.place, look=look)
    while turtle.position.facing != home.facing:
        if LEFT_OF[turtle.position.facing] == home.facing:
            turtle.turnLeft()
        else:
            turtle.turnRight()
