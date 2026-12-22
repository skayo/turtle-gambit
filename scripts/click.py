import time
from typing import Any

from scripts.go_beside import go_beside
from scripts.go_home import go_home
from scripts.go_to import go_to
from server.connection import CommandFailed
from server.messages import Block, Place, written
from server.script import UNSEEN, NoWay, ScriptFailed, Turtle, carries_on

CORE = "_automata_core"
# What a core returns after a click that did nothing.
MISSED = ("PASS", "FAIL")

BETWEEN_TRIES = 1.0  # in seconds
MOST_TRIES = 8  # a core rests for 5 seconds after each click


@carries_on
def click(turtle: Turtle, places: list[Place], wanted: dict[str, Any]) -> str:
    """Right clicks blocks with an automata core until each has the wanted state, such as an open trapdoor, and comes home.

    It leaves a block alone that has that state already, since another click could undo it. It digs nothing.
    """
    side = _side_of_core(turtle)
    if None not in turtle.slots:
        raise ScriptFailed("the turtle has no empty slot, and a click would use what is in the selected one")
    turtle.select(turtle.slots.index(None) + 1)

    clicked = 0
    for place in places:
        pitch = _go_where_it_reaches(turtle, place)
        before = turtle.inspectDown() if pitch else turtle.inspect()
        if lacking := [name for name in wanted if name not in before.state]:
            raise ScriptFailed(f"{_told(before, place)} has no {' or '.join(lacking)} in its state")
        if _is_as(before, wanted):
            continue
        _click(turtle, side, pitch)
        if not _is_as(after := turtle.map.at(place) or UNSEEN, wanted):
            raise ScriptFailed(f"a click left {_told(after, place)}")
        clicked += 1
    go_home(turtle)
    left_alone = len(places) - clicked
    return f"clicked {clicked} blocks" + (f", and left {left_alone} alone that were so already" if left_alone else "")


def _side_of_core(turtle: Turtle) -> str:
    turtle.inspect()  # its answer tells what the turtle holds by now
    worn = {"left": turtle.equipment.left, "right": turtle.equipment.right}
    side = next((side for side, item in worn.items() if item is not None and item.endswith(CORE)), None)
    if side is None:
        raise ScriptFailed("the turtle has to wear an automata core, which `put_on` puts on")
    return side


def _go_where_it_reaches(turtle: Turtle, place: Place) -> int:
    """Goes above the block, or else beside it, and returns how far down the core has to look from there, in degrees.

    Above comes first, since a click from beside a closed trapdoor goes past it.
    """
    x, y, z = place
    try:
        go_to(turtle, x, y + 1, z)
    except NoWay:
        go_beside(turtle, x, y, z)
        return 0
    return 90


def _click(turtle: Turtle, side: str, pitch: int) -> None:
    for _ in range(MOST_TRIES):
        try:
            if turtle.callPeripheral(side, "useOnBlock", {"pitch": pitch}) is not None:
                return
        except CommandFailed as failure:
            if not str(failure).endswith(MISSED):
                raise
            return
        time.sleep(BETWEEN_TRIES)


def _is_as(block: Block, wanted: dict[str, Any]) -> bool:
    return all(block.state.get(name) == value for name, value in wanted.items())


def _told(block: Block, place: Place) -> str:
    return f"{block.name} {block.state} at {written(place)}"
