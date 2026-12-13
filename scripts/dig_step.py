from collections.abc import Callable
from contextlib import suppress

from server.fleet import NothingToDig
from server.messages import Block
from server.script import Blocked, Turtle
from server.way import Step

type Digs = Callable[[Block], bool]
"""Whether a turtle digs a block that is in its way."""

DIG = {"forward": Turtle.dig, "up": Turtle.digUp, "down": Turtle.digDown}
INSPECT = {"forward": Turtle.inspect, "up": Turtle.inspectUp, "down": Turtle.inspectDown}


def dig_step(turtle: Turtle, step: Step = "forward", digs: Digs = lambda _: True) -> None:
    """Takes a step, and digs the block that is in the way. With `digs`, a script picks the blocks it may dig."""
    place = turtle.position.after(step).place
    while True:
        # A turn stays in place, where another turtle may just have put this one on the map.
        block = turtle.map.at(place) if step in DIG else None
        if block is not None and not block.is_open and digs(block):
            # The map can be out of date, and taking the step shows what is there next, such as gravel that fell.
            with turtle.not_looking(), suppress(NothingToDig):
                DIG[step](turtle)
        try:
            return turtle.move(step)
        except Blocked:
            there = INSPECT[step](turtle)
            # What is in the way can be something other than a block, such as a player.
            if there.is_open or not digs(there):
                raise
