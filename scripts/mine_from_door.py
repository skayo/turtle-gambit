import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from functools import cache
from itertools import pairwise
from typing import NamedTuple

from scripts.dig_step import DIG, INSPECT, dig_step
from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.place_block import PLACE
from scripts.storage import Storage
from scripts.turn_to import turn_to
from server import base
from server.base import Door, Mine
from server.fleet import CannotDig, InventoryFull, NothingToDig, TooLittleFuel
from server.messages import AHEAD, Block, Place, written
from server.placing import Action
from server.script import SCAN_REACH, Blocked, CannotPlace, ScriptFailed, Turtle
from server.way import Step, around

# How far from its door a turtle digs. Up and down, this is as far as a Geo Scanner sees from there.
SIDEWAYS = 12
UP_AND_DOWN = SCAN_REACH

# What closes the rock again. Sand and gravel would fall.
STONE = tuple(
    f"minecraft:{kind}"
    for kind in ("cobblestone", "cobbled_deepslate", "stone", "andesite", "diorite", "granite", "tuff", "dirt")
)
FALLING = ("#c:gravels", "#c:sands")
# More than the ore that a turtle has room for, since digging stone gives back what closing the hole takes.
STONE_TO_TAKE_ALONG = 64
MOST_WAITS = 5


class OutOfStone(InventoryFull):
    """As when it is full, the turtle goes home, and brings stone along when it comes back."""


@in_trips
def mine_from_door(turtle: Turtle, x: int, y: int, z: int, ores: tuple[str, ...] = ()) -> None:
    """Digs these kinds of ore out of the rock behind a door of a mine, or all kinds that the map knows there, and closes
    every hole again. It leaves what is nearer to another door, and what shows in a room.
    """
    share = share_behind(turtle, (x, y, z))
    _close_what_is_open(turtle, share)
    way = _way_past(share, _ores_of(turtle, share, ores))
    if not way.turns:
        return
    if turtle.position.place == turtle.home.place:
        _take_stone_along(turtle)
    go_to(turtle, *share.door.place, look=False, dig=True)
    _dig(turtle, share.door, way)


def is_done(turtle: Turtle, x: int, y: int, z: int, ores: tuple[str, ...] = ()) -> bool:
    """Whether the map shows none of these ores behind the door that a turtle could get to."""
    share = share_behind(turtle, (x, y, z))
    return _nearest(share, {share.door.place}, _ores_of(turtle, share, ores)) is None


class Share(NamedTuple):
    """The rock that a turtle digs in behind one door."""

    door: Door
    is_in_it: Callable[[Place], bool]
    """Whether a place is nearer to this door than to any other, and in no room and beside none."""
    may_enter: Callable[[Place], bool]


class Way(NamedTuple):
    """A tunnel that branches, and what a turtle does on its way through."""

    turns: dict[Place, list[Place]]
    """Where the tunnel goes on from each of its places."""
    beside: dict[Place, list[Place]]
    """The ores that the turtle digs from a place without going there."""


def share_behind(turtle: Turtle, place: Place) -> Share:
    mine = base.mine_around(place)
    door = next((door for door in mine.doors if door.place == place), None)
    if door is None:
        raise ScriptFailed(f"{base.path()} names no door at {written(place)}")
    x, y, z = place
    low = x - SIDEWAYS, y - UP_AND_DOWN, z - SIDEWAYS
    high = x + SIDEWAYS, y + UP_AND_DOWN, z + SIDEWAYS
    seen = turtle.map.between(low, high)
    rooms = _open_from(place, lambda beside: beside != door.behind and beside in seen and seen[beside].is_open)

    @cache
    def is_in_it(place: Place) -> bool:
        return (
            place in seen
            and _is_dug_from(mine, door, place)
            and place not in rooms
            and (place == door.behind or not any(beside in rooms for beside in around(place)))
        )

    @cache
    def may_enter(place: Place) -> bool:
        return is_in_it(place) and (
            seen[place].is_open or (turtle.has_to_dig(place) and not _lets_something_in(seen, place))
        )

    return Share(door, is_in_it, may_enter)


def _is_dug_from(mine: Mine, door: Door, place: Place) -> bool:
    return mine.covers(place) and mine.door_of(place) == door


def _lets_something_in(seen: Mapping[Place, Block], place: Place) -> bool:
    """Whether water or lava would run into a hole there, or gravel would fall in and leave a hole where it was."""
    x, y, z = place
    above = seen.get((x, y + 1, z))
    if above and above.is_listed(FALLING):
        return True
    return any(beside in seen and seen[beside].spills for beside in around(place) if beside != (x, y - 1, z))


def _open_from(start: Place, is_open: Callable[[Place], bool]) -> dict[Place, Place | None]:
    """Every place that open ones lead to from a start, each with the one before it."""
    before: dict[Place, Place | None] = {start: None}
    ahead = deque([start])
    while ahead:
        here = ahead.popleft()
        for place in around(here):
            if place not in before and is_open(place):
                before[place] = here
                ahead.append(place)
    return before


def _ores_of(turtle: Turtle, share: Share, kinds: tuple[str, ...]) -> set[Place]:
    x, y, z = share.door.place
    low = x - SIDEWAYS, y - UP_AND_DOWN, z - SIDEWAYS
    high = x + SIDEWAYS, y + UP_AND_DOWN, z + SIDEWAYS
    return {place for place in turtle.map.ores(low, high, kinds or None) if share.may_enter(place)}


def _way_past(share: Share, ores: set[Place]) -> Way:
    """A tunnel past all of these ores that can be reached. From wherever it is so far, it always goes to the nearest."""
    start = share.door.place
    tunnel = {start}
    turns: defaultdict[Place, list[Place]] = defaultdict(list)
    dug_from: dict[Place, Place] = {}
    left = set(ores)
    while left and (branch := _nearest(share, tunnel, left)) is not None:
        for before, place in pairwise(branch):
            turns[before].append(place)
            tunnel.add(place)
            left.discard(place)
            dug_from.pop(place, None)
            # In the doorway itself, whatever is beside the turtle belongs to the room.
            for ore in left & set(around(place)):
                dug_from[ore] = place
            left -= dug_from.keys()
    beside: defaultdict[Place, list[Place]] = defaultdict(list)
    for ore, place in dug_from.items():
        beside[place].append(ore)
    return Way(dict(turns), dict(beside))


def _nearest(share: Share, tunnel: Iterable[Place], ores: set[Place]) -> list[Place] | None:
    """The shortest way from a tunnel to a place that is an ore or beside one, or None if no way leads to any."""
    start = share.door.place
    before: dict[Place, Place | None] = dict.fromkeys(tunnel)
    ahead = deque(before)
    while ahead:
        here = ahead.popleft()
        if here != start and (here in ores or not ores.isdisjoint(around(here))):
            way = [here]
            while (place := before[way[-1]]) is not None:
                way.append(place)
            return way[::-1]
        # Through a door, the only way into the rock is straight ahead.
        for place in [share.door.behind] if here == start else around(here):
            if place not in before and share.may_enter(place):
                before[place] = here
                ahead.append(place)
    return None


def _dig(turtle: Turtle, door: Door, way: Way) -> None:
    """Goes all the way through a tunnel and back out of the door, and closes each place as it leaves it."""
    trail = [door.place]
    was_open: set[Place] = set()
    left = {place: [*turns] for place, turns in way.turns.items()}
    try:
        while True:
            here = trail[-1]
            if left.get(here):
                place = left[here].pop()
                if turtle.map.is_open(place):
                    was_open.add(place)
                _keep_enough_stone(turtle, len(trail))
                with suppress(CannotDig):
                    _go_into(turtle, place)
                    trail.append(place)
                    for ore in way.beside.get(place, []):
                        _keep_enough_stone(turtle, len(trail))
                        _swap_for_stone(turtle, ore)
            elif len(trail) > 1:
                _back_out(turtle, trail, was_open)
            else:
                return
    except InventoryFull, TooLittleFuel:
        with turtle.keeping_a_way_out(keeps=False):
            while len(trail) > 1:
                _back_out(turtle, trail, was_open)
        raise


def _close_what_is_open(turtle: Turtle, share: Share) -> None:
    """Closes the tunnel that the turtle is in, after a job that was cut off."""
    here = turtle.position.place
    if not share.is_in_it(here):
        return
    start = share.door.place
    before = _open_from(
        start, lambda place: place == share.door.behind or (share.is_in_it(place) and bool(turtle.map.is_open(place)))
    )
    if here not in before:
        raise ScriptFailed(f"no open way leads from {written(here)} to the door at {written(start)}")
    trail = [here]
    while (place := before[trail[-1]]) is not None:
        trail.append(place)
    trail.reverse()
    with turtle.keeping_a_way_out(keeps=False):
        # It can have been cut off between a dig and the step or the stone that was to follow.
        for place in around(here):
            if place != trail[-2] and share.is_in_it(place):
                side = _face(turtle, place, seen_from=here)
                if INSPECT[side](turtle).is_open:
                    _close(turtle, place)
        while len(trail) > 1:
            _back_out(turtle, trail, was_open=set())


def _back_out(turtle: Turtle, trail: list[Place], was_open: set[Place]) -> None:
    """Goes back to the place before this one, and closes this one unless it was open all along."""
    here, before = trail[-1], trail[-2]
    step = _face(turtle, here, seen_from=before)
    if step == "forward":
        try:
            turtle.back()
        except Blocked:
            # Gravel fell into the way.
            _go_into(turtle, before)
    else:
        dig_step(turtle, "down" if step == "up" else "up")
    trail.pop()
    if here not in was_open:
        _close(turtle, here)


def _go_into(turtle: Turtle, place: Place) -> None:
    dig_step(turtle, _face(turtle, place, seen_from=turtle.position.place))


def _swap_for_stone(turtle: Turtle, ore: Place) -> None:
    side = _face(turtle, ore, seen_from=turtle.position.place)
    with suppress(CannotDig, NothingToDig):
        DIG[side](turtle)
        _close(turtle, ore)


def _face(turtle: Turtle, place: Place, seen_from: Place) -> Step:
    """Turns the turtle the way that leads to a place from the one beside it, and returns the step that does."""
    x, y, z = (a - b for a, b in zip(place, seen_from, strict=True))
    if y:
        return "up" if y > 0 else "down"
    turn_to(turtle, next(facing for facing, ahead in AHEAD.items() if ahead == (x, y, z)))
    return "forward"


ACTIONS: dict[Step, Action] = {"forward": "place", "up": "placeUp", "down": "placeDown"}


def _close(turtle: Turtle, place: Place) -> None:
    """Puts stone into a place beside the turtle."""
    action = ACTIONS[_face(turtle, place, seen_from=turtle.position.place)]
    for _ in range(MOST_WAITS):
        stones = [(stack.count, slot) for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name in STONE]
        if not stones:
            raise ScriptFailed("the turtle holds no stone to close the rock with")
        # The fewest first, so that a kind of stone takes up no slot for long.
        turtle.select(min(stones)[1])
        try:
            return PLACE[action](turtle)
        except CannotPlace:
            if turtle.map.is_open(place) is False:
                return  # gravel fell in
            time.sleep(1)  # a bat or a player in the way moves on
    raise ScriptFailed(f"nothing can be placed at {written(place)}")


def _keep_enough_stone(turtle: Turtle, open_places: int) -> None:
    """Before the turtle opens one more place, it has to hold enough to close all that are open."""
    if sum(map(turtle.count, STONE)) < open_places:
        raise OutOfStone("the turtle has too little stone left to close the rock behind it")


def _take_stone_along(turtle: Turtle) -> None:
    storage = Storage(turtle)
    stored = storage.counts(*STONE)
    missing = STONE_TO_TAKE_ALONG
    for kind in STONE:
        if missing and stored[kind]:
            missing -= storage.take(kind, min(missing, stored[kind]))
    if missing == STONE_TO_TAKE_ALONG:
        raise ScriptFailed("the storage has no stone, which closes the rock behind the turtle")
