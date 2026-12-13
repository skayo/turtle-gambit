from collections.abc import Iterator

from scripts import mine_ore as script
from scripts.survey import SPAN
from server import base
from server.base import LOWEST, Mine
from server.goals import NextJob, job
from server.script import SCAN_REACH, ScriptFailed, Turtle


def mine_ore(turtle: Turtle, mine: str, ores: tuple[str, ...], heights: tuple[int, ...] = ()) -> Iterator[NextJob]:
    """Digs only some kinds of ore out of a mine, such as ["diamond", "gold"], and brings them home. It takes a Geo
    Scanner, which finds them up to 8 blocks above and below each of the heights.

    Without heights, it starts at the bottom of the mine and goes all the way up.
    """
    turtle.must_carry("pickaxe")
    turtle.must_carry("scanner")
    known = turtle.map.kinds_of_ore()
    if unknown := [ore for ore in ores if ore not in known]:
        seen = ", ".join(sorted(known)) or "none at all"
        raise ScriptFailed(f"no turtle has seen an ore called {' or '.join(unknown)} yet, only {seen}")
    place = base.load().mine(mine)
    for y in place.levels(heights or _from_the_bottom_up(place), SPAN):
        for part in place.parts():
            if not script.is_done(turtle, *part, y, ores):
                yield job(script.mine_ore, *part, y, ores)


def _from_the_bottom_up(mine: Mine) -> list[int]:
    """The heights where scans show all of a mine, the lowest first, since the rarest ores lie deep."""
    return [min(y, mine.top) for y in range(LOWEST + SCAN_REACH, mine.top + SCAN_REACH + 1, SPAN)]
