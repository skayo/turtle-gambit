from collections import defaultdict
from collections.abc import Iterable, Mapping

from server.messages import Block, Place, written
from server.script import UNSEEN, Turtle


def what_stays(turtle: Turtle, places: Iterable[Place]) -> str | None:
    """Says what the map still has at places that a job was to empty, for its report, or None if all of them are open."""
    there = {place: turtle.map.at(place) or UNSEEN for place in places if not turtle.map.is_open(place)}
    return f"left there: {listed(there, there)}" if there else None


def listed(blocks: Mapping[Place, Block], places: Iterable[Place]) -> str:
    by_name: defaultdict[str, list[Place]] = defaultdict(list)
    for place in places:
        by_name[blocks[place].name].append(place)
    return ", ".join(example(*kind) for kind in by_name.items())


def example(what: str, places: list[Place]) -> str:
    return f"{len(places)} {what} (one at {written(places[0])})"
