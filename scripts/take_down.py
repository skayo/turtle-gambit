from collections import Counter
from contextlib import suppress

from scripts.go_beside import go_beside
from scripts.go_home import go_home
from scripts.put_on import wearing
from scripts.refuel import take_fuel
from scripts.storage import NoStorage, Storage
from server.connection import CommandFailed, ConnectionLost
from server.fleet import BLOCK_READER, CannotDig, NothingToDig
from server.messages import Place, written
from server.script import NoWay, Preview, ScriptFailed, Turtle, carries_on
from server.way import distance


def preview(turtle: Turtle, blocks: list[tuple[int, int, int, str]]) -> Preview:
    return Preview(digs=[((x, y, z), (x, y, z)) for x, y, z, _ in blocks])


@carries_on
def take_down(turtle: Turtle, blocks: list[tuple[int, int, int, str]]) -> str:
    """Digs protected blocks and brings them home. Only `turtles take-down` starts it with the permission for that.

    It looks at every block first, and digs none if one of them is refused, such as a chest that is not empty.
    """
    named = {(x, y, z): name for x, y, z, name in blocks}
    down = [place for place, name in named.items() if turtle.has_taken_down(place) and not _stands(turtle, place, name)]
    dug_before = Counter(named[place] for place in down)
    came, lost_sight_of = dug_before & _held(turtle), dug_before - _held(turtle)
    with wearing(turtle, BLOCK_READER):
        try:
            for place in _look_at_each(turtle, {place: name for place, name in named.items() if place not in down}):
                came += _dig(turtle, place, named[place])
        except ConnectionLost:
            raise
        except Exception as problem:
            with suppress(CommandFailed, ScriptFailed):
                go_home(turtle, look=False)
            if came and isinstance(problem, (CommandFailed, ScriptFailed)):
                raise ScriptFailed(f"{problem}, and before that it took down {_listed(came)}") from None
            raise
        go_home(turtle, look=False)
    report = f"all {len(named)} blocks are down, and the turtle brought home {_listed(came)}"
    if lost_sight_of:
        report += f", but not {_listed(lost_sight_of)}, dug before the job was cut off"
    with suppress(NoStorage):
        storage = Storage(turtle)
        for slot, stack in enumerate(turtle.slots, 1):
            if stack is not None and stack.name in came:
                storage.put(slot)
        report += ", into the storage"
        take_fuel(turtle, storage)
        storage.take_stock()
    return report


def _look_at_each(turtle: Turtle, named: dict[Place, str]) -> list[Place]:
    """Returns the blocks in the order to dig them, back along the way that it came. Raises if one may not be dug."""
    if turtle.slots.count(None) < len(named):
        raise ScriptFailed(f"the turtle has {turtle.slots.count(None)} empty slots for {len(named)} blocks")
    fuel, left = turtle.fuel, [*named]
    looked_at: list[Place] = []
    problems: list[str] = []
    while left:
        place = min(left, key=lambda place: distance(place, turtle.position.place))
        left.remove(place)
        try:
            go_beside(turtle, *place)
            there = turtle.inspect()
            if there.name != named[place]:
                problems.append(f"there is {there.name} at {written(place)} instead of {named[place]}")
                continue
            turtle.check_dig()
        except (NoWay, CannotDig, NothingToDig) as refusal:
            problems.append(str(refusal))
        looked_at.append(place)
    if problems:
        raise ScriptFailed(f"it digs nothing, since {', and '.join(problems)}")
    if looked_at:
        needed = fuel - turtle.fuel + distance(looked_at[0], turtle.home.place)
        if turtle.fuel < needed:
            raise ScriptFailed(
                f"it digs nothing, since that and the way home take {needed} fuel, and {turtle.fuel} is left"
            )
    return looked_at[::-1]


def _dig(turtle: Turtle, place: Place, name: str) -> Counter[str]:
    """Returns what came into the turtle."""
    go_beside(turtle, *place)
    before = _held(turtle)
    turtle.dig()
    came = _held(turtle) - before
    if _stands(turtle, place, name):
        raise ScriptFailed(f"{name} still stands at {written(place)}")
    if not came:
        raise ScriptFailed(f"{name} at {written(place)} is gone, and nothing of it came into the turtle")
    return came


def _stands(turtle: Turtle, place: Place, name: str) -> bool:
    there = turtle.map.at(place)
    return there is not None and there.name == name


def _held(turtle: Turtle) -> Counter[str]:
    counts: Counter[str] = Counter()
    for stack in filter(None, turtle.slots):
        counts[stack.name] += stack.count
    return counts


def _listed(items: Counter[str]) -> str:
    return ", ".join(f"{count} {name}" for name, count in items.items())
