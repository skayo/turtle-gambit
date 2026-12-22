from contextlib import suppress

from scripts.go_beside import go_beside
from scripts.go_home import go_home
from scripts.put_on import wearing
from scripts.refuel import take_fuel
from scripts.storage import NoStorage, Storage
from server.fleet import TooLittleFuel
from server.messages import Place, written
from server.script import NoWay, ScriptFailed, Turtle, carries_on
from server.way import distance

READER = "advancedperipherals:block_reader"


@carries_on
def look_into_pots(turtle: Turtle, pots: list[Place]) -> str:
    """Goes beside each of these Botany Pots with a Block Reader, so that the map knows what is in them, and comes home.

    A turtle that only carries the reader puts it on for that. It digs nothing, and tells which pots it could not reach
    or read. At home, it refuels if it is low on fuel.
    """
    with wearing(turtle, READER):
        try:
            unreached, unread = _go_around(turtle, pots)
        except TooLittleFuel:
            go_home(turtle, look=False)
            raise
        go_home(turtle, look=False)
    with suppress(NoStorage):
        take_fuel(turtle, Storage(turtle))
    read = len(pots) - len(unreached) - len(unread)
    report = f"looked into {read} of {len(pots)} pots"
    for problem, places in (("no way leads beside", unreached), ("no pot could be read at", unread)):
        if places:
            report += f", {problem} {', '.join(map(written, places))}"
    if not read:
        raise ScriptFailed(report)
    return report


def _go_around(turtle: Turtle, pots: list[Place]) -> tuple[list[Place], list[Place]]:
    """Returns the pots that it could not reach, and those that it could not read."""
    left = [*pots]
    unreached: list[Place] = []
    unread: list[Place] = []
    while left:
        pot = min(left, key=lambda pot: distance(pot, turtle.position.place))
        left.remove(pot)
        try:
            with turtle.not_looking():
                go_beside(turtle, *pot)
        except NoWay:
            unreached.append(pot)
            continue
        if "soil" not in turtle.inspect().state:
            unread.append(pot)
    return unreached, unread
