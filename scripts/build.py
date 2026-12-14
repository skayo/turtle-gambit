import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from contextlib import suppress
from math import ceil

from scripts.dig_step import DIG, INSPECT
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.place_block import AXES, leads_home, place_block, strip
from scripts.put_away import put_away
from scripts.storage import Storage
from scripts.turn_to import turn_to
from server.connection import CommandFailed
from server.fleet import CannotDig, InventoryFull, NothingToDig, TooLittleFuel, why_left_alone
from server.messages import AHEAD, Block, Place, written
from server.placing import building_order, is_door
from server.plan import Plan, is_stripped, items_for, read_plan, unstripped
from server.script import NoWay, Preview, ScriptFailed, Turtle, carries_on

# One slot stays empty, since a dig takes one, and each kind of block that is dug away fills another.
SLOTS_TO_FILL = 15
SLOTS_TO_FILL_BEFORE_DIGGING = 13
A_STACK = 64
MOST_DIGS = 3


@carries_on
def build(turtle: Turtle, plan: str, x: int, y: int, z: int, without: tuple[str, ...] = (), dig: bool = False) -> str:
    """Builds a plan from the folder `plans`, whose corner with the lowest x, y, and z goes to this place.

    It leaves out the blocks that `without` names. With `dig`, it digs away what is in the way.
    """
    return build_blocks(turtle, _blocks_at(x, y, z, plan, without), dig)


def preview(turtle: Turtle, plan: str, x: int, y: int, z: int, without: tuple[str, ...] = (), **_: object) -> Preview:
    return Preview(places=_blocks_at(x, y, z, plan, without))


def build_blocks(turtle: Turtle, plan: Plan, dig: bool = False) -> str:
    """Places every block of a plan that is not there yet, comes home, and tells which ones came out different.

    It takes the blocks from the storage at home, unless the turtle holds them all. Started again, it carries on.
    """
    if turtle.home.place in plan:
        raise ScriptFailed(f"the plan has a block at {written(turtle.home.place)}, which is the turtle's home")
    for place in _left(turtle, plan, plan):
        if turtle.leaves_alone(place):
            raise ScriptFailed(why_left_alone(place))
    started = time.time()
    try:
        _place_all(turtle, plan, dig)
    except ScriptFailed, TooLittleFuel, InventoryFull, CannotDig:
        with suppress(ScriptFailed, CommandFailed):
            go_home(turtle)
        raise
    go_home(turtle)

    missing = [place for place, block in plan.items() if items_for(block) and not _is_done(turtle, plan, place)]
    if missing:
        raise ScriptFailed(f"the turtle could not place {_listed(plan, missing)}")
    return _report(turtle, plan, started)


def _blocks_at(x: int, y: int, z: int, plan: str, without: tuple[str, ...]) -> Plan:
    return {(x + a, y + b, z + c): block for (a, b, c), block in read_plan(plan).items() if block.name not in without}


def _place_all(turtle: Turtle, plan: Plan, dig: bool) -> None:
    turtle.select(1)  # the turtle then tells what it holds, which someone can have changed since it last did
    order = building_order(plan, lambda place: turtle.map.is_open(place) is False)
    if not dig:
        _refuse_if_in_the_way(turtle, plan)
    if _lacks(turtle, plan, _left(turtle, plan, order)):
        _stock_up(turtle, plan, order)
    if dig:
        _clear(turtle, plan)

    doors = [place for place in order if is_door(plan[place])]
    others = [place for place in order if not is_door(plan[place])]
    # Behind its doors, the turtle no longer gets to see the inside, so it looks there before it puts them in.
    for part in (others, doors):
        _place_each(turtle, plan, part, order, dig)
        if _left(turtle, plan, part):
            # What did not work can hold on to something that is there by now, or had something in its way.
            if dig:
                _clear(turtle, plan)
            _place_each(turtle, plan, part, order, dig)
        _look_again(turtle, plan, part)


def _place_each(turtle: Turtle, plan: Plan, part: list[Place], order: list[Place], dig: bool) -> None:
    for place in _left(turtle, plan, part):
        if _lacks(turtle, plan, [place]):
            _stock_up(turtle, plan, order)
        _with_a_trip_home(lambda place=place: _place(turtle, plan, place, dig), lambda: _stock_up(turtle, plan, order))


def _place(turtle: Turtle, plan: Plan, place: Place, dig: bool) -> None:
    if not items_for(plan[place]) or _is_done(turtle, plan, place):
        return
    if _only_needs_stripping(turtle, plan, place):
        step = _go_next_to(turtle, place)
        if step is not None:
            strip(turtle, "placeDown" if step == "down" else "place")
        return
    # Kelp can grow back before the turtle gets there, and later the blocks around this place could be in its way.
    for _ in range(MOST_DIGS):
        if _is_in_the_way(turtle, plan, place):
            if not dig:
                _refuse_if_in_the_way(turtle, plan)
            _dig(turtle, place)
        digs = _is_kelp if dig else None
        if place_block(turtle, place, plan[place], digs) or not _is_in_the_way(turtle, plan, place):
            return


def _is_kelp(block: Block) -> bool:
    return block.name in ("minecraft:kelp", "minecraft:kelp_plant")


def _with_a_trip_home(do: Callable[[], None], go_home_first: Callable[[], None]) -> None:
    """Does something, and once more after a trip home if the turtle was too full or too low on fuel for it."""
    try:
        do()
    except TooLittleFuel, InventoryFull:
        go_home_first()
        do()


def _stock_up(turtle: Turtle, plan: Plan, order: list[Place]) -> None:
    """Goes home for fuel, empties the turtle, and takes as many of the blocks that come next as fit."""
    left = _left(turtle, plan, order)
    needed = _needed(plan, left)
    try:
        put_away(turtle, keep=tuple(needed))
        storage = Storage(turtle)
    except ScriptFailed as problem:
        lacks = _counted(needed - _held(turtle)) or "fuel"
        raise ScriptFailed(f"the turtle still needs {lacks}, and {problem}") from None
    # What it needs later would otherwise take the room of what it needs next.
    storage.put_everything()
    storage = Storage(turtle)
    stored = storage.counts(*needed, *AXES)
    missing = needed - stored
    if missing:
        raise ScriptFailed(f"the storage at home lacks {_counted(missing)}")

    slots_to_fill = SLOTS_TO_FILL_BEFORE_DIGGING if _in_the_way(turtle, plan) else SLOTS_TO_FILL
    load: Counter[str] = Counter()
    if _has_logs_to_strip(plan, left):
        axe = next((name for name in AXES if stored[name]), None)
        if axe is None:
            raise ScriptFailed("the storage at home lacks an axe, which strips the logs")
        load[axe] = 1
    for place in left:
        more = load + _needed(plan, [place])
        if sum(ceil(count / A_STACK) for count in more.values()) > slots_to_fill:
            break
        load = more
    for item, count in load.items():
        storage.take(item, count)


def _left(turtle: Turtle, plan: Plan, places: Iterable[Place]) -> list[Place]:
    return [place for place in places if not _is_done(turtle, plan, place)]


def _lacks(turtle: Turtle, plan: Plan, places: list[Place]) -> bool:
    has_axe = any(turtle.count(axe) for axe in AXES)
    return bool(_needed(plan, places) - _held(turtle)) or (_has_logs_to_strip(plan, places) and not has_axe)


def _has_logs_to_strip(plan: Plan, places: list[Place]) -> bool:
    return any(is_stripped(plan[place]) for place in places)


def _needed(plan: Plan, places: Iterable[Place]) -> Counter[str]:
    return Counter(item for place in places for item in items_for(plan[place]))


def _held(turtle: Turtle) -> Counter[str]:
    held: Counter[str] = Counter()
    for stack in filter(None, turtle.slots):
        held[stack.name] += stack.count
    return held


def _is_done(turtle: Turtle, plan: Plan, place: Place) -> bool:
    there, block = turtle.map.at(place), plan[place]
    if there is None or there.name != block.name:
        return False
    # Half of a double slab can be there already.
    return block.state.get("type") != "double" or there.state.get("type") == "double"


def _only_needs_stripping(turtle: Turtle, plan: Plan, place: Place) -> bool:
    there, block = turtle.map.at(place), plan[place]
    return there is not None and is_stripped(block) and there.name == unstripped(block.name)


def _is_in_the_way(turtle: Turtle, plan: Plan, place: Place) -> bool:
    there = turtle.map.at(place)
    if there is None or there.is_open or _only_needs_stripping(turtle, plan, place):
        return False
    return there.name != plan[place].name


def _in_the_way(turtle: Turtle, plan: Plan) -> list[Place]:
    """From the top down, since the turtle gets to a block from above where it can."""
    places = [place for place in plan if _is_in_the_way(turtle, plan, place)]
    return sorted(places, key=lambda place: (-place[1], place[0], place[2] if place[0] % 2 else -place[2]))


def _refuse_if_in_the_way(turtle: Turtle, plan: Plan) -> None:
    for place in _in_the_way(turtle, plan):
        _look_at(turtle, place)  # someone can have cleared it since a turtle last saw it
        if _is_in_the_way(turtle, plan, place):
            there = {place: block for place in _in_the_way(turtle, plan) if (block := turtle.map.at(place))}
            raise ScriptFailed(
                f"in the way of the plan: {_listed(there, there)}. With dig=true, the turtle digs it away"
            )


def _clear(turtle: Turtle, plan: Plan) -> None:
    """Digs away what the map has in the way of the plan."""
    for place in _in_the_way(turtle, plan):
        _with_a_trip_home(
            lambda place=place: _dig(turtle, place), lambda: put_away(turtle, keep=tuple(_needed(plan, plan)))
        )


def _dig(turtle: Turtle, place: Place) -> None:
    step = _go_next_to(turtle, place)
    if step is not None:
        with suppress(NothingToDig):
            DIG[step](turtle)


def _look_again(turtle: Turtle, plan: Plan, places: list[Place]) -> None:
    """Looks at the blocks that the map has otherwise than the plan, since a fence joins up with one that came later."""
    # With too little fuel for a look, the turtle still has enough to come home.
    with suppress(TooLittleFuel):
        for place in places:
            if not _is_done(turtle, plan, place) or _difference(turtle, plan, place):
                _look_at(turtle, place)


def _look_at(turtle: Turtle, place: Place) -> None:
    step = _go_next_to(turtle, place)
    if step is not None:
        INSPECT[step](turtle)


def _go_next_to(turtle: Turtle, place: Place) -> str | None:
    """Goes above a block, or else beside it, and returns which way it is from there, or None if the map knows no way."""
    x, y, z = place
    with suppress(NoWay):
        if leads_home(turtle, (x, y + 1, z)):
            go_to(turtle, x, y + 1, z, look=False)
            return "down"
    for facing, (ahead_x, _, ahead_z) in AHEAD.items():
        beside = x - ahead_x, y, z - ahead_z
        with suppress(NoWay):
            if leads_home(turtle, beside):
                go_to(turtle, *beside, look=False)
                turn_to(turtle, facing)
                return "forward"
    return None


def _report(turtle: Turtle, plan: Plan, started: float) -> str:
    seen_before = sum(1 for place in plan if items_for(plan[place]) and turtle.map.at(place, started) is None)
    in_place = f"{len(plan)} blocks are in place"
    if seen_before:
        in_place += f", {seen_before} of them as last seen before this job"
    different: defaultdict[str, list[Place]] = defaultdict(list)
    for place, block in plan.items():
        if difference := _difference(turtle, plan, place):
            different[f"{block.name} with {difference}"].append(place)
    if not different:
        return in_place
    return "\n".join([f"{in_place}, and these came out different:", *(_example(*kind) for kind in different.items())])


def _difference(turtle: Turtle, plan: Plan, place: Place) -> str:
    there = turtle.map.at(place)
    state = there.state if there else {}
    return " and ".join(
        f"{key}={str(state[key]).lower()} instead of {str(value).lower()}"
        for key, value in plan[place].state.items()
        if key in state and state[key] != value
    )


def _listed(blocks: dict[Place, Block], places: Iterable[Place]) -> str:
    by_name: defaultdict[str, list[Place]] = defaultdict(list)
    for place in places:
        by_name[blocks[place].name].append(place)
    return ", ".join(_example(*kind) for kind in by_name.items())


def _example(what: str, places: list[Place]) -> str:
    return f"{len(places)} {what} (one at {written(places[0])})"


def _counted(items: Counter[str]) -> str:
    return ", ".join(f"{count} {name}" for name, count in items.most_common())
