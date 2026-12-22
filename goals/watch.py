import time
from collections.abc import Iterator

from scripts.refuel import refuel
from scripts.scan_around import scan_around
from server.goals import NextJob, Waiting, job
from server.messages import Place
from server.script import SURE_REACH, Turtle

LEAST_FUEL = 1000  # so that a turtle that this goal took still has enough for whoever needs it next


def watch(turtle: Turtle, places: list[Place], minutes: int) -> Iterator[NextJob]:
    """Has turtles with a Geo Scanner keep the map up to date around some places, until it is dropped.

    One scans around a place again once the map's last look there is some minutes old, whichever turtle that was.
    """
    turtle.must_carry("scanner")
    if turtle.fuel < LEAST_FUEL:
        yield job(refuel)
    looks = {place: turtle.map.last_look_around(place, SURE_REACH) or 0 for place in places}
    for place in sorted(looks, key=looks.__getitem__):
        if time.time() - looks[place] >= 60 * minutes:
            yield job(scan_around, *place)
    raise Waiting("for the map to get old again")
