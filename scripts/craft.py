from collections import Counter
from collections.abc import Generator, Iterable, Mapping
from contextlib import contextmanager, nullcontext
from itertools import chain, groupby
from math import ceil

from msgspec import Struct

from scripts.go_home import go_home
from scripts.put_on import put_on
from scripts.recipes import WOODS, Recipe, named, recipe_for, smelted_from
from scripts.smelt import COAL, finish_smelting, fuel_for, smelt
from scripts.storage import Storage
from server.script import ScriptFailed, Turtle

TABLE = "minecraft:crafting_table"
# The slots of a turtle that its crafting grid is made of, row by row.
GRID = (1, 2, 3, 5, 6, 7, 9, 10, 11)


class Lacking(ScriptFailed):
    """The storage has too little to make something."""

    def __init__(self, missing: Mapping[str, int]):
        self.missing = Counter(missing)
        listed = ", ".join(f"{count} {item}" for item, count in self.missing.most_common())
        super().__init__(f"the storage lacks {listed}")


class Step(Struct):
    item: str
    times: int
    recipe: Recipe | None = None
    """How to craft it, unless it is smelted."""
    smelted_from: str | None = None


def craft(turtle: Turtle, item: str, count: int = 1) -> str:
    """Makes this many of an item out of what the storage at home has, and leaves them there.

    It first makes the parts that the storage lacks, and smelts some of them if it has to. An item of the game itself
    goes by its short name, such as `chest`, and one of a mod by its ID.
    """
    return make(turtle, {named(item): count}, besides_those_there=True)


def make(turtle: Turtle, wanted: Mapping[str, int], besides_those_there: bool = False) -> str:
    """Goes home and makes what the storage there lacks of each of these items, or that many more of them."""
    go_home(turtle)
    Storage(turtle).put_everything()
    parts = parts_of(wanted)
    stock = Storage(turtle).counts(TABLE, *parts)
    has_a_table = _wears_a_table(turtle) or stock[TABLE] > 0
    puts_on = Counter[str]() if _wears_a_table(turtle) else Counter([TABLE])
    stock -= puts_on
    if besides_those_there:
        wanted = {item: stock[item] + count for item, count in wanted.items()}
    try:
        steps = steps_to_have(wanted, stock)
    except Lacking:
        # It can be in a furnace, where a job that was cut off leaves its load.
        if not finish_smelting(turtle, parts):
            raise
        steps = steps_to_have(wanted, Storage(turtle).counts(*parts) - puts_on)
    if not has_a_table and any(step.recipe for step in steps):
        raise ScriptFailed("the turtle wears no crafting table, and the storage has none")
    # Smelting takes minutes, and a turtle that is cut off in the meantime should wear what it always does.
    for is_smelted, same in groupby(steps, key=lambda step: step.smelted_from is not None):
        with nullcontext() if is_smelted else _wearing_a_crafting_table(turtle):
            for step in same:
                _do(turtle, step)
    counts = Storage(turtle).counts(*wanted)
    return f"the storage has {', '.join(f'{counts[item]} {item}' for item in wanted)} now"


def parts_of(items: Iterable[str], woods: Iterable[str] = WOODS) -> list[str]:
    """These items and all that can go into making them, each one after its own parts."""
    found: dict[str, None] = {}
    seen: set[str] = set()

    def find(item: str) -> None:
        if item in seen:
            return
        seen.add(item)
        source = smelted_from(item)
        recipes = [recipe for wood in woods if (recipe := recipe_for(item, wood)) is not None]
        for part in [source, *COAL] if source is not None else chain(*(recipe.parts for recipe in recipes)):
            find(part)
        found[item] = None

    for item in items:
        find(item)
    return list(found)


def steps_to_have(wanted: Mapping[str, int], stock: Counter[str]) -> list[Step]:
    """What to craft and smelt, one after another, for the stock to have this many of each of these items.

    If that takes more than there is, it raises a Lacking that names all that is missing.
    """
    wood = max(WOODS, key=lambda wood: stock[f"minecraft:{wood}_planks"] + 4 * stock[f"minecraft:{wood}_log"])
    needed = Counter(wanted)
    missing: dict[str, int] = {}
    steps: list[Step] = []
    # An item comes before its parts here, so once a part is reached, all that is needed of it is known. It is then
    # made in one go, which takes less coal and keeps every furnace busy.
    for item in reversed(parts_of(wanted, [wood])):
        short = needed[item] - stock[item]
        if short <= 0:
            continue
        source, recipe = smelted_from(item), recipe_for(item, wood)
        if source is not None:
            coal, coals = fuel_for(short, stock - needed)
            needed.update({source: short, coal: coals})
            steps.append(Step(item, short, smelted_from=source))
        elif recipe is not None:
            times = ceil(short / recipe.makes)
            needed.update({part: number * times for part, number in recipe.parts.items()})
            steps.append(Step(item, times, recipe))
        else:
            missing[item] = short
    if missing:
        raise Lacking(dict(reversed(missing.items())))
    return steps[::-1]


def _do(turtle: Turtle, step: Step) -> None:
    if step.smelted_from is not None:
        smelt(turtle, step.smelted_from, step.times)
    elif step.recipe is not None:
        _craft(turtle, step.item, step.recipe, step.times)


def _craft(turtle: Turtle, item: str, recipe: Recipe, times: int) -> None:
    while times > 0:
        storage = Storage(turtle)
        batch = min(times, recipe.at_once)
        for slot, part in zip(GRID, recipe.grid, strict=True):
            if part is not None and storage.take(part, batch, into=slot) < batch:
                raise ScriptFailed(f"the storage has too few {part} left to craft {item}")
        turtle.select(1)
        turtle.craft(batch)
        made = turtle.count(item)
        storage.put_everything()
        if made != batch * recipe.makes:
            raise ScriptFailed(f"the recipe for {item} made {made} of them, and not {batch * recipe.makes}")
        times -= batch


@contextmanager
def _wearing_a_crafting_table(turtle: Turtle) -> Generator[None]:
    """Within this, the turtle wears one from the storage, where whatever it took off for that waits."""
    if _wears_a_table(turtle):
        yield
        return
    worn = turtle.equipment
    Storage(turtle).take(TABLE, 1)
    put_on(turtle, TABLE)
    Storage(turtle).put_everything()
    wears = turtle.equipment
    taken_off = [upgrade for upgrade in (worn.left, worn.right) if upgrade and upgrade not in (wears.left, wears.right)]
    try:
        yield
    finally:
        for upgrade in taken_off:
            Storage(turtle).put_everything()
            Storage(turtle).take(upgrade, 1)
            put_on(turtle, upgrade)
            Storage(turtle).put_everything()


def _wears_a_table(turtle: Turtle) -> bool:
    return TABLE in (turtle.equipment.left, turtle.equipment.right)
