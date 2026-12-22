"""Finds ways through the map. A turn takes a turtle as long as a move, and only a move costs fuel."""

import heapq
from collections.abc import Callable, Hashable, Iterable, Iterator
from functools import cache
from itertools import count
from typing import Literal

from server.messages import AHEAD, LEFT_OF, RIGHT_OF, Block, Facing, Move, Place, Position

type Step = Literal["forward", "up", "down", "turnLeft", "turnRight"]
type IsOpen = Callable[[Place], bool | None]
"""Whether a turtle can move into a place, or None where no turtle has looked."""
type Pose = tuple[Place, Facing]
type Goal = tuple[int, int | None, int]
"""A place, or None for y where any height will do."""

MOST_SEARCHED = 200_000
MOST_SEARCHED_BACKWARD = 5_000
LARGEST_ROOM = 2_000
# A fluid takes these along where it runs, besides rails, grass, and the like.
WASHED_AWAY = {"minecraft:torch", "minecraft:wall_torch", "minecraft:cobweb"}
FAR_MORE_THAN_A_TURN = 1_000_000


def find_way(start: Position, goal: Goal, is_open: IsOpen) -> list[Step] | None:
    """The quickest way to a place, or None if none was found.

    A place no turtle has looked at may turn out to be blocked, and then the turtle has to come back. So a way through
    such places is taken only when it is less than half as long as a way that is known to be open.
    """
    is_open = cache(is_open)
    known = _cheapest(start, goal, lambda place: is_open(place) is True)
    guess = _cheapest(start, goal, lambda place: is_open(place) is not False)
    if known is not None and (guess is None or len(known) <= 2 * len(guess)):
        return known
    return guess


def find_way_on_least_fuel(start: Position, goal: Goal, is_open: IsOpen) -> list[Step] | None:
    """The way with the fewest moves through places known to be open, or None if none was found."""
    is_open = cache(is_open)
    return _cheapest(start, goal, lambda place: is_open(place) is True, move_cost=FAR_MORE_THAN_A_TURN)


def find_nearest(
    start: Position, is_there: Callable[[Position], bool], may_enter: Callable[[Place], bool]
) -> list[Step] | None:
    """The quickest way to any position that will do, or None if none can be reached."""
    return _search(
        (start.place, start.facing),
        lambda pose: _steps_from(pose, may_enter),
        lambda pose: 0 if is_there(Position(*pose[0], pose[1])) else 1,
    )


def find_way_to_face(start: Position, goal: Position, may_enter: Callable[[Place], bool]) -> list[Move] | None:
    """The quickest way to a place that ends facing the way that the goal does, or None if there is no short one.

    It also goes backward, where a turtle sees nothing, so it is for ways through places that the map knows.
    """
    may_enter = cache(may_enter)

    def following(pose: Pose) -> Iterator[tuple[int, Move, Pose]]:
        yield from _steps_from(pose, may_enter)
        behind = Position(*pose[0], pose[1]).after("back").place
        if may_enter(behind):
            yield 1, "back", (behind, pose[1])

    def least_left(pose: Pose) -> int:
        return distance(pose[0], goal.place) + _quarters(pose[1], goal.facing)

    return _search((start.place, start.facing), following, least_left, MOST_SEARCHED_BACKWARD)


def fewest_moves(start: Place, goal: Place, is_open: IsOpen) -> int | None:
    """The fuel it takes to reach a place through places known to be open, or None if no such way was found."""

    def following(place: Place) -> Iterator[tuple[int, None, Place]]:
        return ((1, None, beside) for beside in around(place) if is_open(beside))

    way = _search(start, following, lambda place: distance(place, goal))
    return None if way is None else len(way)


def _cheapest(start: Position, goal: Goal, may_enter: Callable[[Place], bool], move_cost: int = 1) -> list[Step] | None:
    x, y, z = goal
    if y is not None and (not may_enter((x, y, z)) or _is_walled_off((x, y, z), start.place, may_enter)):
        return None

    def least_left(pose: Pose) -> int:
        place, facing = pose
        turns = _fewest_turns(facing, _sign(x - place[0]), _sign(z - place[2]))
        return move_cost * distance(place, (x, place[1] if y is None else y, z)) + turns

    return _search((start.place, start.facing), lambda pose: _steps_from(pose, may_enter, move_cost), least_left)


def _steps_from(pose: Pose, may_enter: Callable[[Place], bool], move_cost: int = 1) -> Iterator[tuple[int, Step, Pose]]:
    (x, y, z), facing = pose
    ahead_x, _, ahead_z = AHEAD[facing]
    # Up comes before down, since a wall in the open has an end above it and rarely one below.
    moves: list[tuple[Step, Place]] = [
        ("forward", (x + ahead_x, y, z + ahead_z)),
        ("up", (x, y + 1, z)),
        ("down", (x, y - 1, z)),
    ]
    for step, place in moves:
        if may_enter(place):
            yield move_cost, step, (place, facing)
    yield 1, "turnLeft", (pose[0], LEFT_OF[facing])
    yield 1, "turnRight", (pose[0], RIGHT_OF[facing])


def _search[Spot: Hashable, Label](
    start: Spot,
    following: Callable[[Spot], Iterable[tuple[int, Label, Spot]]],
    least_left: Callable[[Spot], int],
    most: int = MOST_SEARCHED,
) -> list[Label] | None:
    """An A* search. `least_left` is 0 only at the goal, and nowhere more than what is really left."""
    cost_to = {start: 0}
    reached_by: dict[Spot, tuple[Label, Spot]] = {}
    order = count()
    # Of two spots that look equally good, the one further along comes first, and then the one found first.
    ahead = [(least_left(start), 0, next(order), start)]
    while ahead and len(cost_to) < most:
        _, negative_cost, _, spot = heapq.heappop(ahead)
        if least_left(spot) == 0:
            return _retraced(spot, reached_by)
        if -negative_cost > cost_to[spot]:
            continue
        for step_cost, label, following_spot in following(spot):
            cost = step_cost - negative_cost
            if following_spot not in cost_to or cost < cost_to[following_spot]:
                cost_to[following_spot] = cost
                reached_by[following_spot] = label, spot
                heapq.heappush(ahead, (cost + least_left(following_spot), -cost, next(order), following_spot))
    return None


def _retraced[Spot: Hashable, Label](spot: Spot, reached_by: dict[Spot, tuple[Label, Spot]]) -> list[Label]:
    labels: list[Label] = []
    while spot in reached_by:
        label, spot = reached_by[spot]
        labels.append(label)
    return labels[::-1]


def _is_walled_off(goal: Place, start: Place, may_enter: Callable[[Place], bool]) -> bool:
    """Whether the goal lies in a small closed room without the turtle.

    Without this, a search from the turtle would go through all the open space outside before giving up.
    """
    found = {goal}
    edge = [goal]
    while edge:
        if len(found) > LARGEST_ROOM:
            return False
        for place in around(edge.pop()):
            if place not in found and may_enter(place):
                found.add(place)
                edge.append(place)
    return start not in found


def what_could_run_in(
    hole: Place,
    seen: Callable[[Place], Block | None],
    sideways: int = 7,
    up: int = 8,
    lets_through: dict[Place, bool | None] | None = None,
) -> Iterator[Place]:
    """The fluids near enough to run into a new hole, and the places where nobody has looked and there could be one.

    It follows open places the way that a fluid would come, only backward: sideways and up, and never down. No fluid
    runs more than 7 blocks sideways from its source, but it starts anew wherever it falls, so each level counts again.
    What has a way down takes it at once. So a new hole draws only what stands level with it or right above, and going
    farther up is for a map that is out of date.

    `lets_through` keeps whether a fluid runs through each place that was looked at, or None where one could be. Give the
    same one for each of many holes in the same rock, which is a lot faster.
    """
    if lets_through is None:
        lets_through = {}
    level = {hole}
    for _ in range(up + 1):
        reached, edge = set(level), level
        above: set[Place] = set()
        for step in range(sideways + 1):
            if not edge:
                break
            further: set[Place] = set()
            for here in edge:
                higher, _, *beside = around(here)
                for place in (higher, *beside) if step < sideways else (higher,):
                    if place in reached:
                        continue
                    reached.add(place)
                    if place not in lets_through:
                        there = seen(place)
                        lets_through[place] = None if there is None or there.spills else _lets_through(there)
                    if lets_through[place] is None:
                        yield place
                    elif lets_through[place]:
                        (above if place == higher else further).add(place)
            edge = further
        level = above


def _lets_through(block: Block) -> bool:
    """Whether a fluid can run through there. A turtle that is in its way goes on some time."""
    return block.is_open or block.is_turtle or "minecraft:rails" in block.tags or block.name in WASHED_AWAY


def around(place: Place) -> tuple[Place, ...]:
    """The places above, below, to the north, to the east, to the south, and to the west."""
    x, y, z = place
    return (x, y + 1, z), (x, y - 1, z), (x, y, z - 1), (x + 1, y, z), (x, y, z + 1), (x - 1, y, z)


def distance(a: Place, b: Place) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def _sign(number: int) -> int:
    return (number > 0) - (number < 0)


@cache
def _fewest_turns(facing: Facing, x: int, z: int) -> int:
    """The turns needed to go east or west by the sign of x, and south or north by the sign of z."""
    wanted: list[Facing] = [side for side, (ahead_x, _, ahead_z) in AHEAD.items() if ahead_x * x > 0 or ahead_z * z > 0]
    if not wanted:
        return 0
    return min(_quarters(facing, side) for side in wanted) + len(wanted) - 1


def _quarters(a: Facing, b: Facing) -> int:
    if a == b:
        return 0
    return 1 if b in (LEFT_OF[a], RIGHT_OF[a]) else 2
