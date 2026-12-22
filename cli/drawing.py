"""Draws a part of the map as text, with a letter for each kind of block."""

from collections import Counter
from collections.abc import Iterator, Mapping
from string import ascii_lowercase, ascii_uppercase, digits

from server.messages import Place

NOT_SEEN = "not seen yet"
TURTLE = "turtle "
SELECTED = "the selected place"
SIGNS = {
    "minecraft:air": ".",
    "minecraft:cave_air": ".",
    "minecraft:water": "~",
    "minecraft:lava": "!",
    NOT_SEEN: "?",
    SELECTED: "*",
}
LETTERS = ascii_uppercase + ascii_lowercase + digits

X, Y, Z = 0, 1, 2
# What each drawing shows, by the side that the box is cut across: its title, what goes down, and what goes across.
VIEWS = {
    Y: ("height {}, with north at the top", Z, X),
    Z: ("z {}, seen from the south", Y, X),
    X: ("x {}, seen from the west", Y, Z),
}


def drawn(there: Mapping[Place, str], low: Place, high: Place) -> Iterator[str]:
    """The lines of one drawing after another, cut across the shortest side of the box."""
    sides = [range(a, b + 1) for a, b in zip(low, high, strict=True)]
    sides[Y] = sides[Y][::-1]
    signs = _signs(there)
    cut = min(VIEWS, key=lambda axis: len(sides[axis]))
    title, down, across = VIEWS[cut]
    margin = max(len(str(row)) for row in sides[down])
    columns = [str(column) for column in sides[across]]

    def sign_at(number: int, row: int, column: int) -> str:
        at = {cut: number, down: row, across: column}
        return signs[there.get((at[X], at[Y], at[Z]), NOT_SEEN)]

    for number in sides[cut]:
        rows = ["".join(sign_at(number, row, column) for column in sides[across]) for row in sides[down]]
        if len(set("".join(rows))) == 1:
            yield f"{title.format(number)}: {rows[0][0]} everywhere"
            continue
        yield title.format(number)
        # The number of each column, written downward.
        for digit in range(longest := max(map(len, columns))):
            yield " " * (margin + 2) + "".join(column.rjust(longest)[digit] for column in columns)
        yield from (f"{place:>{margin}}  {row}" for place, row in zip(sides[down], rows, strict=True))


def key(there: Mapping[Place, str], size: int) -> Iterator[str]:
    """What is in the box, with its sign and how often it is there."""
    signs = _signs(there)
    counts = Counter(there.values()) + Counter({NOT_SEEN: size - len(there)})
    yield from (f"{signs[name]}  {counts[name]:>5}  {name}" for name in _most_first(counts))


def kinds_of(there: Mapping[Place, str]) -> Iterator[str]:
    """Each sign with what it stands for, the most frequent first."""
    signs = _signs(there)
    yield from (f"{signs[name]} {name}" for name in _most_first(Counter(there.values())))


def _signs(there: Mapping[Place, str]) -> dict[str, str]:
    letters = iter(LETTERS)
    names = [name for name in _most_first(Counter(there.values())) if name not in SIGNS]
    return SIGNS | {name: "@" if name.startswith(TURTLE) else next(letters, "#") for name in names}


def _most_first(counts: Counter[str]) -> list[str]:
    return sorted(counts, key=lambda name: (-counts[name], name))
