from server.messages import LEFT_OF, Facing
from server.script import Turtle


def turn_to(turtle: Turtle, facing: Facing) -> None:
    """Turns the turtle the short way round, until it faces there."""
    while turtle.position.facing != facing:
        if LEFT_OF[turtle.position.facing] == facing:
            turtle.turnLeft()
        else:
            turtle.turnRight()
