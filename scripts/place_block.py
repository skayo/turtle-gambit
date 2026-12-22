import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from itertools import islice

from scripts.dig_step import Digs
from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.fleet import PLACINGS, TooLittleFuel
from server.messages import AHEAD, Block, Place, Position, written
from server.placing import Action, Way, ways_to_place
from server.plan import is_stripped, items_for
from server.script import Blocked, CannotPlace, NoWay, ScriptFailed, Turtle
from server.way import distance, fewest_moves, find_way_to_face

# After as many ways to place a block have failed, another one rarely works.
MOST_TRIES = 4
MOST_WAITS = 5

PLACE: dict[Action, Callable[[Turtle], None]] = {
    "place": Turtle.place,
    "placeUp": Turtle.placeUp,
    "placeDown": Turtle.placeDown,
}
AXES = [f"minecraft:{kind}_axe" for kind in ("iron", "diamond", "netherite", "stone", "golden", "wooden")]

# No turtle digs these, so one that stood in as a prop would stay.
HOLDS_ITEMS = ("barrel", "dispenser", "dropper", "shulker_box")
# More than the moves it takes to put a prop down, place the block, and take the prop away.
FUEL_FOR_A_PROP = 20


def place_block(turtle: Turtle, place: Place, block: Block, digs: Digs | None = None) -> Block:
    """Places a block that the turtle holds, in the state that it should have if there is a way, such as a log on its side.

    Returns the block as it came out, and fails if none could be placed. With `digs`, it digs its way through the blocks
    that a script picks.
    """
    is_placed = try_to_place(turtle, place, block, digs)
    there = turtle.map.at(place)
    if not is_placed or there is None:
        raise ScriptFailed(f"{block.name} could not be placed at {written(place)}")
    return there


def try_to_place(turtle: Turtle, place: Place, block: Block, digs: Digs | None = None) -> bool:
    """Does what `place_block` does for a script that has another way, and returns whether there is a block now."""
    x, y, z = place
    if block.state.get("type") == "double":
        there = turtle.map.at(place)
        has_a_half = there is not None and there.name == block.name
        from_above = Way((x, y + 1, z), turtle.position.facing, "placeDown")
        return (has_a_half or try_to_place(turtle, place, Block(block.name, {"type": "bottom"}), digs)) and _take(
            turtle, from_above, block, digs
        )

    is_placed = _take_one_of(turtle, _ways(turtle, place, block, digs), block, digs)
    if is_placed is None and turtle.map.at((x, y - 1, z)) is None and leads_home(turtle, place, digs=digs):
        # How the block comes out can depend on what is below it, and the turtle sees that from here.
        with suppress(NoWay):
            go_to(turtle, *place, digs=digs)
        is_placed = _take_one_of(turtle, _ways(turtle, place, block, digs), block, digs)
    if is_placed is None:
        is_placed = _place_with_a_prop(turtle, place, block, digs)
    if is_placed is None:
        # Nothing gives it the right state, so any way has to do.
        is_placed = _take_one_of(turtle, _ways(turtle, place, Block(block.name), digs), block, digs)
    return is_placed or False


def leads_home(turtle: Turtle, start: Place, without: Place | None = None, digs: Digs | None = None) -> bool:
    """Whether the turtle can get home from a place, and so also there, once there is a block at `without`.

    It goes by the map alone, since `go_to` would try every wall of a closed room before it gives up.
    """

    def is_open(place: Place) -> bool:
        if place == without or not turtle.may_enter(place):
            return False
        block = turtle.map.at(place)
        return block is None or block.is_open or (digs is not None and digs(block))

    return is_open(start) and fewest_moves(start, turtle.home.place, is_open) is not None


def _ways(turtle: Turtle, place: Place, block: Block, digs: Digs | None, prop: Place | None = None) -> Iterator[Way]:
    """The ways that give a block its state and don't shut the turtle in, the easiest first."""
    is_open = turtle.map.is_open
    # Beside a place where no turtle has looked, only a way that works with and without a block there will do.
    ways = set(ways_to_place(place, block, lambda beside: beside == prop or is_open(beside) is False))
    ways &= set(ways_to_place(place, block, lambda beside: beside == prop or is_open(beside) is not True))
    here = turtle.position

    def effort(way: Way) -> tuple[bool, bool, int, bool, str]:
        # From below comes last, since under a floor the turtle is in the sea or on its way around the whole build.
        is_from_below, is_too_far = way.action == "placeUp", not turtle.is_in_reach(way.stand)
        return is_too_far, is_from_below, distance(way.stand, here.place), way.facing != here.facing, way.facing

    for way in sorted(ways, key=effort):
        if leads_home(turtle, way.stand, without=place, digs=digs):
            yield way


def _take_one_of(turtle: Turtle, ways: Iterator[Way], block: Block, digs: Digs | None) -> bool | None:
    """Returns whether one of the ways worked, or None if there was none."""
    is_placed = None
    for way in islice(ways, MOST_TRIES):
        is_placed = _take(turtle, way, block, digs)
        if is_placed:
            break
    return is_placed


def _take(turtle: Turtle, way: Way, block: Block, digs: Digs | None) -> bool:
    try:
        _stand(turtle, way, digs)
    except NoWay:
        return False
    _select(turtle, items_for(block)[0])
    for _ in range(MOST_WAITS):
        try:
            PLACE[way.action](turtle)
        except CannotPlace:
            if turtle.map.is_open(turtle.position.beside(PLACINGS[way.action])) is False:
                return False
            time.sleep(1)  # a fish or a player in the way moves on
        else:
            if is_stripped(block):
                strip(turtle, way.action)
            return True
    return False


def strip(turtle: Turtle, action: Action) -> None:
    """Strips the log that is there, by using an axe on it that the turtle carries, unless it is stripped already."""
    axe = next((name for name in AXES if turtle.count(name)), None)
    if axe is None:
        raise ScriptFailed("the turtle has to carry an axe, which strips the logs")
    _select(turtle, axe)
    with suppress(CannotPlace):  # a log that stays as it is shows on the map
        PLACE[action](turtle)


def _stand(turtle: Turtle, way: Way, digs: Digs | None) -> None:
    """Goes to where the way starts, also backward, since a turtle backs away from each log of a row that it lays."""
    goal = Position(*way.stand, way.facing)

    def may_enter(place: Place) -> bool:
        return turtle.may_enter(place) and turtle.map.is_open(place) is not False and turtle.is_in_reach(place)

    steps = find_way_to_face(turtle.position, goal, may_enter)
    with turtle.not_looking(), suppress(Blocked):
        for step in steps or []:
            turtle.move(step)
    # Unless something was in the way that the map did not know, the turtle is there by now.
    go_to(turtle, *way.stand, look=False, digs=digs)
    turn_to(turtle, way.facing)


def _place_with_a_prop(turtle: Turtle, place: Place, block: Block, digs: Digs | None) -> bool | None:
    """Puts another one behind the place for as long as it takes. Returns whether that worked, or None if it can't.

    On a floor, the first log of a row stands on end unless there is something behind it.
    """
    item = items_for(block)[0]
    held = sum(stack.count for stack in turtle.slots if stack and stack.name == item)
    if held < 2 or None not in turtle.slots or item.endswith(HOLDS_ITEMS):
        return None
    if turtle.fuel < distance(place, turtle.home.place) + FUEL_FOR_A_PROP:
        raise TooLittleFuel(f"with {turtle.fuel} fuel, the turtle could have to leave a prop behind")

    x, y, z = place
    for ahead_x, _, ahead_z in AHEAD.values():
        prop, above_it = (x + ahead_x, y, z + ahead_z), (x + ahead_x, y + 1, z + ahead_z)
        way = next((way for way in _ways(turtle, place, block, digs, prop) if way.action == "place"), None)
        if way is None or not leads_home(turtle, place, digs=digs) or not leads_home(turtle, above_it):
            continue
        if turtle.leaves_alone(prop):
            continue
        try:
            _stand(turtle, way, digs)
            turtle.forward()
            needs_prop = turtle.map.is_open(prop) is not False
            if needs_prop:
                _select(turtle, item)
                turtle.place()
        except NoWay, Blocked, CannotPlace:
            continue
        turtle.back()
        is_placed = _take(turtle, way, block, digs)
        if needs_prop:
            go_to(turtle, *above_it, look=False)
            turtle.digDown()
        return is_placed
    return None


def _select(turtle: Turtle, item: str) -> None:
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name == item:
            return turtle.select(slot)
    raise ScriptFailed(f"the turtle has no {item} left")
