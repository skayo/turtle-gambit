import time
from contextlib import suppress

from scripts.dig_step import DIG, INSPECT, dig_step
from scripts.go_beside import go_beside
from scripts.go_to import go_to
from scripts.vein import IN_REACH
from server.fleet import CannotDig, NothingToDig
from server.messages import Block, Place, Position, Side, written
from server.script import Blocked, ScriptFailed, Turtle
from server.way import Step, around, distance, find_nearest

# How far from the trunk the leaves of a tree reach. To look one block farther takes the turtle a lot longer.
REACH = 2
REACH_OF = {"minecraft:spruce_log": 3}
# A tree with a trunk of 2 by 2 has hundreds of leaves. These are enough to drop the four saplings for the next one.
REACH_OF_WIDE_TREES = 1

MOST_BUMPS = 20


def fell_tree(turtle: Turtle, x: int, y: int, z: int, wide: int = 1, leaves: bool = True) -> None:
    """Cuts down the tree whose lowest log is at a place, leaves included, and plants the next one if it has the saplings.

    With `wide=2`, the trunk is 2 by 2, and the place is its corner with the lowest x and z. Such a tree loses only the
    leaves around its trunk. Without `leaves`, it digs only those in its way, which is a lot faster and drops too few
    saplings to go on like that.

    The logs go last, from the top down. So if the job is cut off, the tree still stands on its lowest logs, and the next
    try finds the rest of it from there.
    """
    started = time.time()
    # The leaves of a spruce can reach down to the ground, all around its trunk.
    go_beside(turtle, x, y, z, digs=_is_grown_leaf)
    beside = turtle.position.place
    lowest = turtle.inspect()
    if not lowest.is_log:
        raise ScriptFailed(f"no tree stands at {written((x, y, z))}, where there is {lowest.name}")

    trunk = [(x + a, y, z + b) for a in range(wide) for b in range(wide)]
    reach = REACH_OF.get(lowest.name, REACH) if wide == 1 else REACH_OF_WIDE_TREES
    logs = _take_leaves(turtle, trunk, reach, started) if leaves else _climb(turtle)
    if wide > 1:
        # No way leads beside some of them, so that nobody has seen those. The corner is the highest.
        top = max(height for _, height, _ in logs)
        logs = {(a, height, b) for a, _, b in trunk for height in range(y, top + 1)}
    _take_logs(turtle, logs)
    _plant(turtle, trunk, lowest.name.replace("_log", "_sapling"))
    go_to(turtle, *beside, digs=_is_grown_leaf)


def _climb(turtle: Turtle) -> set[Place]:
    """Goes up along the trunk ahead until it ends, and returns where its logs are."""
    logs: set[Place] = set()
    while (block := turtle.map.at(turtle.position.beside("front"))) is not None and block.is_log:
        logs.add(turtle.position.beside("front"))
        dig_step(turtle, "up", digs=_is_grown_leaf)
    return logs


def _take_leaves(turtle: Turtle, trunk: list[Place], reach: int, started: float) -> set[Place]:
    """Digs the leaves of the tree whose lowest log is ahead, and returns where its logs are, as far as it saw them."""
    ahead = trunk[0]
    beside = turtle.position.place
    columns = {(x, z) for x, _, z in trunk}
    logs: set[Place] = set()
    kept: set[Place] = set()
    # Where more of the tree can be. Around a trunk, the leaves at one height touch each other, so it is enough to
    # follow the trunk up on one side.
    edge = {ahead}

    def now_at(place: Place) -> Block | None:
        # Where a tree has grown back, the map still has the air from after the last one.
        return turtle.map.at(place, since=started)

    def is_near(place: Place) -> bool:
        return any(max(abs(place[0] - x), abs(place[2] - z)) <= reach for x, z in columns)

    def is_of_this_tree(log: Place) -> bool:
        # A wide trunk has no branches, and the next tree can stand right beside it.
        return is_near(log) if len(trunk) == 1 else (log[0], log[2]) in columns

    def follow_logs() -> None:
        while found := {
            place
            for place in edge - logs
            if is_of_this_tree(place) and (block := now_at(place)) is not None and block.is_log
        }:
            logs.update(found)
            for x, y, z in found:
                side_x, side_z = x + beside[0] - ahead[0], z + beside[2] - ahead[2]
                edge.update([(x, y + 1, z), (x, y - 1, z), (side_x, y, side_z), (side_x, y + 1, side_z)])

    def is_left(place: Place) -> bool:
        if place not in edge or place in kept or not is_near(place) or place[1] < ahead[1]:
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
                raise ScriptFailed(f"something keeps getting in the way of the turtle at {written(ahead)}")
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


def _take_logs(turtle: Turtle, logs: set[Place]) -> None:
    """Digs each of them from above, one height after the other, from the top down."""
    left = set(logs)
    while left:
        highest = max(height for _, height, _ in left)
        log = min(
            (log for log in left if log[1] == highest), key=lambda log: distance(_above(log), turtle.position.place)
        )
        left.remove(log)
        go_to(turtle, *_above(log), look=False, digs=_is_grown_leaf)
        with suppress(NothingToDig):
            turtle.digDown()


def _plant(turtle: Turtle, trunk: list[Place], sapling: str) -> None:
    """Puts a sapling where each log stood on the ground. With too few for all of them, no such tree would grow."""
    if sum(stack.count for stack in turtle.slots if stack and stack.name == sapling) < len(trunk):
        return
    for place in sorted(trunk, key=lambda place: distance(_above(place), turtle.position.place)):
        go_to(turtle, *_above(place), digs=_is_grown_leaf)
        turtle.select(next(slot for slot, stack in enumerate(turtle.slots, 1) if stack and stack.name == sapling))
        turtle.placeDown()
        turtle.inspectDown()  # puts it on the map, so that no turtle tries to go through it


def _above(place: Place) -> Place:
    x, y, z = place
    return x, y + 1, z


def _is_grown_leaf(block: Block) -> bool:
    """Whether it grew there, since a leaf that a player put down is marked to stay."""
    return "minecraft:leaves" in block.tags and not block.state.get("persistent")
