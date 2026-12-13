from itertools import product

from scripts.build import build_blocks
from server.messages import Block
from server.script import Turtle


def fill(turtle: Turtle, block: str, x1: int, y1: int, z1: int, x2: int, y2: int, z2: int, dig: bool = False) -> str:
    """Fills all from one corner to another with a block, such as a line, a wall, or a floor, and comes home.

    A block of the game itself goes by its short name, such as `stone_bricks`, and one of a mod by its ID.
    """
    name = block if ":" in block else f"minecraft:{block}"
    sides = [range(min(a, b), max(a, b) + 1) for a, b in ((x1, x2), (y1, y2), (z1, z2))]
    return build_blocks(turtle, {(x, y, z): Block(name) for x, y, z in product(*sides)}, dig)
