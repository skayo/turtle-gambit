from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import suppress
from functools import cache
from heapq import heappop, heappush
from itertools import pairwise, product
from typing import NamedTuple

from scripts.dig_step import DIG, dig_step
from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.reports import what_stays
from scripts.turn_to import turn_to
from server import base
from server.base import Door, Mine
from server.fleet import CannotDig, InventoryFull, NothingToDig, TooLittleFuel
from server.goals import Waiting
from server.messages import AHEAD, Block, Box, Chunk, Place, chunk_of, is_in, written
from server.script import SCAN_REACH, Blocked, ScriptFailed, Turtle
from server.way import Step, around, distance, what_could_run_in

# How far from its door a turtle digs. Sideways, the search for a way takes up to 5 seconds from here on. Up and down,
# this is as far as a Geo Scanner sees from there.
SIDEWAYS = 48
UP_AND_DOWN = SCAN_REACH

# So many places does a search for a way find from its start before it also goes on from its goal.
MANY = 100

# So many seconds later does a goal look again whether the player has come closer to ore that is too far away.
LOOKS_AGAIN = 10.0

# What a turtle without a pickaxe may not dig, which is all that turtles of one goal can differ in here.
ROCK = Block("minecraft:stone", tags={"minecraft:mineable/pickaxe": True})

# What `doors_with_ore` found out, for each other turtle that the same goal is asked about right after. The control
# server loads a goal anew before it asks, and this file with it, so nothing in here gets old. It never says where to dig.
_has_ore: dict[tuple[Mine, Door, tuple[str, ...], bool, frozenset[Chunk]], bool] = {}

FALLING = ("#c:gravels", "#c:sands")
# A block shows what is behind it if it can hold water, since only one that doesn't fill its place can. So do these.
SEEN_PAST = {
    "#c:glass_blocks",
    "#minecraft:beds",
    "#minecraft:doors",
    "#minecraft:fence_gates",
    "#minecraft:wall_post_override",  # torches and pressure plates
    "#minecraft:wool_carpets",
    "minecraft:wall_torch",
    "minecraft:soul_wall_torch",
    "minecraft:redstone_wall_torch",
}


@in_trips
def mine_from_door(turtle: Turtle, x: int, y: int, z: int, ores: tuple[str, ...] = ()) -> str | None:
    """Digs these kinds of ore out of the rock behind a door of a mine, or all kinds that the map knows there. Its
    tunnels stay open. It leaves what is nearer to another door, and what shows in a room, and tells what else stays.
    It goes only as far as it may from the player right now.
    """
    share = share_behind(turtle, (x, y, z))
    _come_out(turtle, share)
    near = _within(share, _chunks_near_player(turtle, share.door))
    way = _way_past(near, set(filter(near.may_enter, _ores_of(turtle, share, ores))))
    if way.turns:
        go_to(turtle, *share.door.place, look=False, dig=True)
        _dig(turtle, share.door, way)
    return what_stays(turtle, _ores_of(turtle, share, ores))


def doors_with_ore(turtle: Turtle, mine: Mine, ores: tuple[str, ...] = ()) -> Iterator[Door]:
    """The doors behind which the map shows any of these ores that a turtle could get to, its own doors first.

    After those, it raises Waiting if there are more that only the distance from the player keeps it from.
    """
    xs, ys, zs = zip(*(corner for door in mine.doors for corner in _reach_of(door)), strict=True)
    ores_of: defaultdict[Door, list[Place]] = defaultdict(list)
    for ore in turtle.map.ores((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)), ores or None):
        ores_of[mine.door_of(ore)].append(ore)
    seen, lets_through = cache(turtle.map.at), dict[Place, bool | None]()

    def has_ore(door: Door, chunks: frozenset[Chunk]) -> bool:
        asked = mine, door, ores, turtle.may_dig(ROCK), chunks
        if asked not in _has_ore:
            share = _share_of(turtle, mine, door, seen, lets_through)
            _has_ore[asked] = _can_get_to_any(_within(share, chunks), ores_of[door])
        return _has_ore[asked]

    has_more = False
    for door in mine.doors_of(turtle.home.place):
        if door not in ores_of:
            continue
        if has_ore(door, _chunks_near_player(turtle, door)):
            yield door
        else:
            has_more = has_more or has_ore(door, _chunks_around(door))
    if has_more:
        raise Waiting("for the player to come closer to more ore", seconds=LOOKS_AGAIN)


class Share(NamedTuple):
    """The rock that a turtle digs in behind one door."""

    door: Door
    is_in_it: Callable[[Place], bool]
    """Whether a place is nearer to this door than to any other, and in no room and beside none."""
    may_enter: Callable[[Place], bool]
    """Whether a turtle may go there too, through what is open or by digging. It digs nothing that shows behind what
    stands in a room, such as the floor under a rail."""


class Way(NamedTuple):
    """A tunnel that branches, and what a turtle does on its way through."""

    turns: dict[Place, list[Place]]
    """Where the tunnel goes on from each of its places."""
    beside: dict[Place, list[Place]]
    """The ores that the turtle digs from a place without going there."""


def share_behind(turtle: Turtle, place: Place, reads_all: bool = True) -> Share:
    """Reads all the rock in reach from the map at once, or else each place when it is asked for, which suits a few."""
    mine = base.mine_around(place)
    door = next((door for door in mine.doors if door.place == place), None)
    if door is None:
        raise ScriptFailed(f"{base.path()} names no door at {written(place)}")
    if not reads_all:
        return _share_of(turtle, mine, door, cache(turtle.map.at), {})
    looked_at = _looked_at_from(door)
    read = turtle.map.between(*looked_at)

    @cache
    def seen(place: Place) -> Block | None:
        return read.get(place) if is_in(place, looked_at) else turtle.map.at(place)

    return _share_of(turtle, mine, door, seen, {})


def _share_of(
    turtle: Turtle,
    mine: Mine,
    door: Door,
    seen: Callable[[Place], Block | None],
    lets_through: dict[Place, bool | None],
) -> Share:
    """`lets_through` is for `what_could_run_in`. Shares that read the map with the same `seen` can have the same one."""
    reach, looked_at = _reach_of(door), _looked_at_from(door)
    # The tunnels behind the doors stay open, and are no rooms.
    behind_doors = {door.behind for door in mine.doors}

    def is_open(place: Place) -> bool:
        there = seen(place) if is_in(place, looked_at) and place not in behind_doors else None
        return place == door.place or (there is not None and there.is_open)

    leads_to_door = _leads_to(door.place, is_open)

    def is_in_a_room(place: Place) -> bool:
        return is_open(place) and leads_to_door(place)

    def is_seen_past(place: Place) -> bool:
        there = seen(place) if is_in(place, looked_at) and place not in behind_doors else None
        return there is not None and ("waterlogged" in there.state or there.is_listed(SEEN_PAST))

    @cache
    def stands_in_a_room(place: Place) -> bool:
        """Whether something there shows what is behind it to the room that it is in, such as a rail on the floor."""
        found = {place} if is_seen_past(place) else set[Place]()
        ahead = deque(found)
        while ahead:
            beside = [*around(ahead.popleft())]
            if any(map(is_in_a_room, beside)):
                return True
            more = {place for place in beside if place not in found and is_seen_past(place)}
            found |= more
            ahead.extend(more)
        return False

    @cache
    def is_its_own(place: Place) -> bool:
        return is_in(place, reach) and _is_dug_from(mine, door, place) and seen(place) is not None

    @cache
    def is_in_it(place: Place) -> bool:
        return (
            is_its_own(place)
            and not is_in_a_room(place)
            and (place == door.behind or not any(map(is_in_a_room, around(place))))
        )

    def opens_safely(place: Place) -> bool:
        beside = {beside: seen(beside) for beside in around(place)}
        known = {beside: there for beside, there in beside.items() if there is not None}
        # What nobody has seen can be water, or a cave below. Gravel on top may fall if a turtle could dig it too.
        if len(known) < len(beside) or _lets_something_in(known, place, may_fall=may_enter):
            return False
        return next(what_could_run_in(place, seen, lets_through=lets_through), None) is None

    @cache
    def may_enter(place: Place) -> bool:
        if not is_its_own(place) or (there := seen(place)) is None:
            return False
        # Whether it is in a room comes last, since that can take a search through a whole cave.
        if there.is_open:
            return not turtle.leaves_alone(place) and is_in_it(place)
        return (
            turtle.has_to_dig(place)
            and opens_safely(place)
            and is_in_it(place)
            and (place == door.behind or not any(map(stands_in_a_room, around(place))))
        )

    return Share(door, is_in_it, may_enter)


def _reach_of(door: Door, margin: int = 0) -> Box:
    x, y, z = door.place
    sideways, up_and_down = SIDEWAYS + margin, UP_AND_DOWN + margin
    return (x - sideways, y - up_and_down, z - sideways), (x + sideways, y + up_and_down, z + sideways)


def _looked_at_from(door: Door) -> Box:
    """What lies right outside of its reach can run or fall in too, or be a room that something stands in."""
    return _reach_of(door, margin=2)


def _chunks_around(door: Door) -> frozenset[Chunk]:
    """Every chunk that a turtle digs in from a door."""
    (x1, z1), (x2, z2) = map(chunk_of, _reach_of(door))
    return frozenset(product(range(x1, x2 + 1), range(z1, z2 + 1)))


def _chunks_near_player(turtle: Turtle, door: Door) -> frozenset[Chunk]:
    """Those of them that are close enough to the player right now, or none if the door or the turtle's home isn't."""
    if not (turtle.is_near_player(door.place) and turtle.is_near_player(turtle.home.place)):
        return frozenset()
    return frozenset((x, z) for x, z in _chunks_around(door) if turtle.is_near_player((16 * x, 0, 16 * z)))


def _within(share: Share, chunks: frozenset[Chunk]) -> Share:
    """The same share, where a turtle may only go in some chunks. What would run or fall in stays the same."""
    if chunks == _chunks_around(share.door):
        return share

    def may_enter(place: Place) -> bool:
        return chunk_of(place) in chunks and share.may_enter(place)

    return share._replace(may_enter=may_enter)


def _is_dug_from(mine: Mine, door: Door, place: Place) -> bool:
    return mine.covers(place) and mine.door_of(place) == door


def _lets_something_in(
    seen: Mapping[Place, Block], place: Place, may_fall: Callable[[Place], bool] = lambda _: False
) -> bool:
    """Whether water or lava would run into a hole there, or gravel would fall in that has to stay where it is."""
    x, y, z = place
    above = seen.get((x, y + 1, z))
    if above and above.is_listed(FALLING) and not may_fall((x, y + 1, z)):
        return True
    return any(beside in seen and seen[beside].spills for beside in around(place) if beside != (x, y - 1, z))


def _can_get_to_any(share: Share, ores: Iterable[Place]) -> bool:
    behind = share.door.behind
    leads_out = _leads_to(behind, share.may_enter)
    return share.may_enter(behind) and any(share.may_enter(ore) and leads_out(ore) for ore in ores)


def _leads_to(goal: Place, may_enter: Callable[[Place], bool]) -> Callable[[Place], bool]:
    """Tells of any place that may be entered whether a way leads from there to the goal.

    It searches from that place first, since what is closed off is mostly small. Once it has found many, it goes on from
    both ends in turn, since the goal can be closed off too. So it looks at few places, and at none twice.
    """
    known = {goal: True}
    # All places from which a way is known, and whose neighbors nobody has looked at yet. Once there are none, every place
    # with a way is known.
    reached = deque([goal])

    def leads(start: Place) -> bool:
        if start in known:
            return known[start]
        found = {start}
        ahead = [(distance(start, goal), start)]
        is_there = False
        while ahead and reached and not is_there:
            _, here = heappop(ahead)
            for place in around(here):
                if place not in found and may_enter(place):
                    is_there |= place in known
                    found.add(place)
                    heappush(ahead, (distance(place, goal), place))
            if len(found) < MANY:
                continue
            for place in around(reached.popleft()):
                if place not in known and may_enter(place):
                    is_there |= place in found
                    known[place] = True
                    reached.append(place)
        # Ways lead from each of these places to every other, so what holds for one holds for all.
        known.update(dict.fromkeys(found, is_there))
        if is_there:
            reached.extend(place for _, place in ahead)
        return is_there

    return leads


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
    return {place for place in turtle.map.ores(*_reach_of(share.door), kinds or None) if share.is_in_it(place)}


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
    """Goes all the way through a tunnel and back out of the door."""
    trail = [door.place]
    left = {place: [*turns] for place, turns in way.turns.items()}
    try:
        while True:
            here = trail[-1]
            if left.get(here):
                place = left[here].pop()
                # The player can have moved since the way was found. Past the edge, the turtle only goes back.
                if not turtle.is_near_player(place):
                    continue
                with suppress(CannotDig):
                    _go_into(turtle, place)
                    trail.append(place)
                    for ore in filter(turtle.is_near_player, way.beside.get(place, [])):
                        _dig_out(turtle, ore)
            elif len(trail) > 1:
                _go_back(turtle, trail)
            else:
                return
    except InventoryFull, TooLittleFuel:
        with turtle.keeping_a_way_out(keeps=False):
            while len(trail) > 1:
                _go_back(turtle, trail)
        raise


def _come_out(turtle: Turtle, share: Share) -> None:
    """Goes back to the door from inside the tunnel, after a job that was cut off."""
    here = turtle.position.place
    if not share.is_in_it(here):
        return
    start = share.door.place

    def leads_out(place: Place) -> bool:
        there = turtle.map.at(place)
        if there is None or not share.is_in_it(place):
            return False
        # Gravel can have fallen in behind the turtle.
        return there.is_open or place == share.door.behind or (there.is_listed(FALLING) and share.may_enter(place))

    before = _open_from(start, leads_out)
    if here not in before:
        raise ScriptFailed(f"no open way leads from {written(here)} to the door at {written(start)}")
    trail = [here]
    while (place := before[trail[-1]]) is not None:
        trail.append(place)
    trail.reverse()
    with turtle.keeping_a_way_out(keeps=False):
        while len(trail) > 1:
            _go_back(turtle, trail)


def _go_back(turtle: Turtle, trail: list[Place]) -> None:
    """Goes back to the place before this one."""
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


def _go_into(turtle: Turtle, place: Place) -> None:
    dig_step(turtle, _face(turtle, place, seen_from=turtle.position.place))


def _dig_out(turtle: Turtle, ore: Place) -> None:
    side = _face(turtle, ore, seen_from=turtle.position.place)
    with suppress(CannotDig, NothingToDig):
        DIG[side](turtle)


def _face(turtle: Turtle, place: Place, seen_from: Place) -> Step:
    """Turns the turtle the way that leads to a place from the one beside it, and returns the step that does."""
    x, y, z = (a - b for a, b in zip(place, seen_from, strict=True))
    if y:
        return "up" if y > 0 else "down"
    turn_to(turtle, next(facing for facing, ahead in AHEAD.items() if ahead == (x, y, z)))
    return "forward"
