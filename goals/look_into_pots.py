import time
from collections.abc import Iterator

from scripts import look_into_pots as script
from server.goals import NextJob, Waiting, job
from server.messages import Place
from server.script import Turtle


def look_into_pots(turtle: Turtle, pots: list[Place], minutes: float = 30) -> Iterator[NextJob]:
    """Has a turtle with a Block Reader look into these Botany Pots, and again some minutes after each round, until it is
    dropped."""
    if not turtle.count(script.READER):
        turtle.must_carry("reader")
    if turtle.map.last_look_into(pots) < time.time() - 60 * minutes:
        yield job(script.look_into_pots, pots)
    raise Waiting("until the next look into the pots")
