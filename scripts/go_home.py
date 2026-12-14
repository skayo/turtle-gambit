from contextlib import suppress

from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server import base
from server.fleet import InventoryFull, TooLittleFuel
from server.script import NoWay, Turtle, carries_on


@carries_on
def go_home(turtle: Turtle, look: bool = True) -> None:
    """Goes home, and faces the way it faced there. Out of a mine that `base.toml` names, it digs its way if it has to."""
    if base.load().mine_at(turtle.home.place, turtle.position.place) is not None:
        # Gravel can have fallen into the way. Without the fuel or an empty slot to get through, another way has to do.
        with suppress(TooLittleFuel, InventoryFull, NoWay):
            go_to(turtle, *turtle.home.place, look=look, dig=True)
    go_to(turtle, *turtle.home.place, look=look)
    turn_to(turtle, turtle.home.facing)
