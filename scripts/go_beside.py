from scripts.dig_step import Digs
from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.messages import AHEAD, Facing, Place, written
from server.script import NoWay, Turtle, carries_on
from server.way import distance


@carries_on
def go_beside(turtle: Turtle, x: int, y: int, z: int, room_above: bool = False, digs: Digs | None = None) -> None:
    """Goes next to a place, to the nearest side that a way leads to, and faces it.

    With `room_above`, it picks a side where it can go up. With `digs`, it goes through the blocks that a script picks.
    """
    sides: list[tuple[Place, Facing]] = [((x - ahead[0], y, z - ahead[2]), facing) for facing, ahead in AHEAD.items()]
    for place, facing in sorted(sides, key=lambda side: distance(side[0], turtle.position.place)):
        try:
            go_to(turtle, *place, digs=digs)
        except NoWay:
            continue
        if not room_above or not turtle.detectUp():
            return turn_to(turtle, facing)
    raise NoWay(
        f"no way leads beside {written((x, y, z))}" + (" to where there is room to go up" if room_above else "")
    )
