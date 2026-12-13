from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager, nullcontext
from math import ceil

from msgspec import Struct

from scripts.go_home import go_home
from scripts.put_on import put_on
from scripts.recipes import WOODS, Recipe, named, recipe_for, smelted_from
from scripts.smelt import COAL, fuel_for, smelt
from scripts.storage import Storage
from server.script import ScriptFailed, Turtle

TABLE = "minecraft:crafting_table"
# The slots of a turtle that its crafting grid is made of, row by row.
GRID = (1, 2, 3, 5, 6, 7, 9, 10, 11)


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
    go_home(turtle)
    Storage(turtle).put_everything()
    name = named(item)
    steps = steps_to_make(name, count, Storage(turtle).counts(*parts_of(name)))
    with _wearing_a_crafting_table(turtle) if any(step.recipe for step in steps) else nullcontext():
        for step in steps:
            if step.smelted_from is not None:
                smelt(turtle, step.smelted_from, step.times)
            elif step.recipe is not None:
                _craft(turtle, step.item, step.recipe, step.times)
    return f"the storage has {Storage(turtle).counts(name)[name]} {name} now"


def parts_of(item: str) -> set[str]:
    """All that can go into making an item, with the parts of its parts and every kind of wood."""
    found: set[str] = set()
    left = [item]
    while left:
        part = left.pop()
        if part in found:
            continue
        found.add(part)
        source = smelted_from(part)
        if source is not None:
            left += [source, *COAL]
        for wood in WOODS:
            recipe = recipe_for(part, wood)
            left += recipe.parts if recipe is not None else ()
    return found


def steps_to_make(item: str, count: int, stock: Counter[str]) -> list[Step]:
    """What to craft and smelt, one after another, or a ScriptFailed that names all that is missing."""
    wood = max(WOODS, key=lambda wood: stock[f"minecraft:{wood}_planks"] + 4 * stock[f"minecraft:{wood}_log"])
    left = Counter(stock)
    steps: list[Step] = []
    missing: Counter[str] = Counter()

    def make(item: str, count: int) -> None:
        source, recipe = smelted_from(item), recipe_for(item, wood)
        if source is not None:
            use(source, count)
            use(*fuel_for(count, left))
            steps.append(Step(item, count, smelted_from=source))
        elif recipe is not None:
            times = ceil(count / recipe.makes)
            for part, number in recipe.parts.items():
                use(part, number * times)
            steps.append(Step(item, times, recipe))
            left[item] += times * recipe.makes - count
        else:
            missing[item] += count

    def use(item: str, count: int) -> None:
        there = min(left[item], count)
        left[item] -= there
        if there < count:
            make(item, count - there)

    make(item, count)
    if missing:
        lacks = ", ".join(f"{count} {name}" for name, count in missing.most_common())
        raise ScriptFailed(f"for {count} {item}, the storage lacks {lacks}")
    return steps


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
    worn = turtle.equipment
    if TABLE in (worn.left, worn.right):
        yield
        return
    if not Storage(turtle).take(TABLE, 1):
        raise ScriptFailed("the turtle wears no crafting table, and the storage has none")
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
