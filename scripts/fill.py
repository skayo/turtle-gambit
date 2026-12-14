from itertools import product

from scripts.build import build_blocks
from server.messages import Block
from server.plan import Plan
from server.script import Preview, Turtle, carries_on


@carries_on
def fill(turtle: Turtle, block: str, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int, dig: bool = False) -> str:
    """Fills all from one corner to another with a block, such as a line, a wall, or a floor, and comes home.

    A block of the game itself goes by its short name, such as `stone_bricks`, and one of a mod by its ID.
    """
    return build_blocks(turtle, _blocks(block, x1, y1, z1, x2, y2, z2), dig)


def preview(turtle: Turtle, block: str, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int, **_: object) -> Preview:
    return Preview(places=_blocks(block, x1, y1, z1, x2, y2, z2))


def _blocks(block: str, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int) -> Plan:
    name = block if ":" in block else f"minecraft:{block}"
    sides = [range(min(a, b), max(a, b) + 1) for a, b in ((x1, x2), (y1, y2), (z1, z2))]
    return {(x, y, z): Block(name) for x, y, z in product(*sides)}
