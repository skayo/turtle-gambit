import time
from contextlib import suppress

from scripts.dig_step import DIG, INSPECT
from scripts.go_beside import go_beside
from scripts.go_to import go_to
from scripts.vein import IN_REACH
from server.fleet import CannotDig, NothingToDig
from server.messages import Block, Place, Position, Side, written
from server.script import Blocked, ScriptFailed, Turtle
from server.way import Step, around, find_nearest

# How far from the trunk the leaves of a tree reach. To look one block farther takes the turtle a lot longer.
REACH = 2
REACH_OF = {"minecraft:spruce_log": 3}

MOST_BUMPS = 20


def fell_tree(turtle: Turtle, x: int, y: int, z: int) -> None:
    """Cuts down the tree whose lowest log is at a place, leaves included, and plants a sapling there if it has one.

    The logs go last, from the top down. So if the job is cut off, the tree still stands on its lowest log, and the next
    try finds the rest of it from there.
    """
    started = time.time()
    go_beside(turtle, x, y, z)
    beside = turtle.position.place
    lowest = turtle.inspect()
    if not lowest.is_log:
        raise ScriptFailed(f"no tree stands at {written((x, y, z))}, where there is {lowest.name}")

    logs = _take_leaves(turtle, (x, y, z), REACH_OF.get(lowest.name, REACH), started)
    for log in sorted(logs, key=lambda log: log[1], reverse=True):
        go_to(turtle, *_above(log))
        with suppress(NothingToDig):
            turtle.digDown()
    _plant_below(turtle, lowest.name.replace("_log", "_sapling"))
    go_to(turtle, *beside)


def _take_leaves(turtle: Turtle, trunk: Place, reach: int, started: float) -> set[Place]:
    """Digs the leaves of the tree whose lowest log is ahead, and returns where its logs are."""
    beside = turtle.position.place
    logs: set[Place] = set()
    kept: set[Place] = set()
    # Where more of the tree can be. Around a trunk, the leaves at one height touch each other, so it is enough to
    # follow the trunk up on one side.
    edge = {trunk}

    def now_at(place: Place) -> Block | None:
        # Where a tree has grown back, the map still has the air from after the last one.
        return turtle.map.at(place, since=started)

    def is_near(place: Place) -> bool:
        # A log farther away can belong to the next tree.
        return max(abs(place[0] - trunk[0]), abs(place[2] - trunk[2])) <= reach

    def follow_logs() -> None:
        while found := {place for place in edge - logs if is_near(place) and (block := now_at(place)) and block.is_log}:
            logs.update(found)
            for x, y, z in found:
                side_x, side_z = x + beside[0] - trunk[0], z + beside[2] - trunk[2]
                edge.update([(x, y + 1, z), (x, y - 1, z), (side_x, y, side_z), (side_x, y + 1, side_z)])

    def is_left(place: Place) -> bool:
        if place not in edge or place in kept or not is_near(place) or place[1] < trunk[1]:
            return False
        block = now_at(place)
        return block is None or _is_grown_leaf(block)

    def side_left(position: Position) -> Side | None:
        return next((side for side in IN_REACH if is_left(position.beside(side))), None)

    def is_open(place: Place) -> bool:
        block = now_at(place)
        return block is not None and block.is_open

    bumps = 0
    while True:
        follow_logs()
        way = find_nearest(turtle.position, lambda position: side_left(position) is not None, is_open)
        if way is None:
            return logs
        if not _follow(turtle, way):
            bumps += 1
            if bumps > MOST_BUMPS:
                raise ScriptFailed(f"something keeps getting in the way of the turtle at {written(trunk)}")
            continue
        side = side_left(turtle.position)
        if side is None:
            continue  # what it saw on the way there is no leaf
        place = turtle.position.beside(side)
        if now_at(place) is None:
            INSPECT[IN_REACH[side]](turtle)
            continue
        try:
            with suppress(NothingToDig):
                DIG[IN_REACH[side]](turtle)
        except CannotDig:
            kept.add(place)
        else:
            edge.update(around(place))


def _follow(turtle: Turtle, way: list[Step]) -> bool:
    """Returns whether the turtle got there. Something other than a block can be in the way, such as a player."""
    for step in way:
        try:
            turtle.move(step)
        except Blocked:
            INSPECT[step](turtle)
            time.sleep(1)
            return False
    return True


def _plant_below(turtle: Turtle, sapling: str) -> None:
    slot = next((slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == sapling), None)
    if slot is not None:
        turtle.select(slot)
        turtle.placeDown()
        turtle.inspectDown()  # puts it on the map, so that no turtle tries to go through it


def _above(place: Place) -> Place:
    x, y, z = place
    return x, y + 1, z


def _is_grown_leaf(block: Block) -> bool:
    """Whether it grew there, since a leaf that a player put down is marked to stay."""
    return "minecraft:leaves" in block.tags and not block.state.get("persistent")
