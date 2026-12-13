from contextlib import suppress

from server.fleet import NothingToDig
from server.script import Blocked, Turtle
from server.way import Step

DIG = {"forward": Turtle.dig, "up": Turtle.digUp, "down": Turtle.digDown}
INSPECT = {"forward": Turtle.inspect, "up": Turtle.inspectUp, "down": Turtle.inspectDown}


def dig_step(turtle: Turtle, step: Step = "forward") -> None:
    """Takes a step, and digs the block that is in the way."""
    place = turtle.position.after(step).place
    while True:
        # A turn stays in place, where another turtle may just have put this one on the map.
        if step in DIG and turtle.map.is_open(place) is False:
            # The map can be out of date, and taking the step shows what is there next, such as gravel that fell.
            with turtle.not_looking(), suppress(NothingToDig):
                DIG[step](turtle)
        try:
            return turtle.move(step)
        except Blocked:
            # What is in the way can be something other than a block, such as a player.
            if INSPECT[step](turtle).is_open:
                raise
