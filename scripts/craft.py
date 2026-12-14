from collections import Counter
from collections.abc import Collection, Generator, Mapping
from contextlib import contextmanager, nullcontext, suppress
from itertools import groupby

from scripts.go_home import go_home
from scripts.put_on import put_on
from scripts.recipes import WOODS, Recipe, named_in_a_recipe, recipe_for, ways_to_make
from scripts.smelt import finish_smelting, fuel_for, smelt
from scripts.storage import Storage
from server.making import Attempt, Step
from server.recipes import book
from server.script import ScriptFailed, Turtle

TABLE = "minecraft:crafting_table"
# The slots of a turtle that its crafting grid is made of, row by row.
GRID = (1, 2, 3, 5, 6, 7, 9, 10, 11)
OTHER_SLOTS = 7
A_STACK = 64


class Lacking(ScriptFailed):
    """The storage has too little to make something."""

    def __init__(self, missing: Mapping[str, int], asked: Collection[str] = ()):
        self.missing = Counter(missing)
        self.asked = asked
        """Every item that would have been of use."""
        listed = ", ".join(f"{count} {item}" for item, count in self.missing.most_common())
        super().__init__(f"the storage lacks {listed}")


def craft(turtle: Turtle, item: str, count: int = 1) -> str:
    """Makes this many of an item out of what the storage at home has, and leaves them there.

    It first makes the parts that the storage lacks, and smelts some of them if it has to. An item of the game itself
    goes by its short name, such as `chest`, and one of a mod by its ID.
    """
    return make(turtle, {named_in_a_recipe(item): count}, besides_those_there=True)


def make(turtle: Turtle, wanted: Mapping[str, int], besides_those_there: bool = False) -> str:
    """Goes home and makes what the storage there lacks of each of these items, or that many more of them."""
    go_home(turtle)
    Storage(turtle).put_everything()
    wears_a_table = _wears_a_table(turtle)
    puts_on = Counter[str]() if wears_a_table else Counter([TABLE])
    stock = Storage(turtle).counts()
    has_a_table = wears_a_table or stock[TABLE] > 0
    stock -= puts_on
    if besides_those_there:
        wanted = {item: stock[item] + count for item, count in wanted.items()}
    try:
        steps = steps_to_have(wanted, stock)
    except Lacking as lack:
        # It can be in a furnace, where a job that was cut off leaves its load.
        if not finish_smelting(turtle, lack.asked):
            raise
        stock = Storage(turtle).counts() - puts_on
        steps = steps_to_have(wanted, stock)
    crafts = any(not step.way.is_smelted for step in steps)
    if crafts and not has_a_table:
        raise ScriptFailed(
            "the turtle wears no crafting table, and the storage has none. "
            "A turtle that wears one leaves a spare there the next time it crafts something"
        )
    if crafts and not stock[TABLE] and wears_a_table:
        with suppress(Lacking):
            steps = steps_to_have({TABLE: 1, **wanted}, stock)
    # Smelting takes minutes, and a turtle that is cut off in the meantime should wear what it always does.
    for is_smelted, same in groupby(steps, key=lambda step: step.way.is_smelted):
        with nullcontext() if is_smelted else _wearing_a_crafting_table(turtle):
            for step in same:
                _do(turtle, step)
    counts = Storage(turtle).counts()
    return f"the storage has {', '.join(f'{counts[item]} {item}' for item in wanted)} now"


def steps_to_have(wanted: Mapping[str, int], stock: Mapping[str, int]) -> list[Step]:
    """What to craft and smelt, one after another, for the stock to have this many of each of these items.

    If that takes more than there is, it raises a Lacking that names all that is missing.
    """
    for gathers in (False, True):
        attempt = Attempt(stock, ways_to_make, book(), gathers)
        if not attempt.have_all(wanted):
            continue
        steps = attempt.steps
        fuel, coal_missing = fuel_for([step.times for step in steps if step.way.is_smelted], attempt.spare)
        missing = attempt.missing + Counter({fuel: coal_missing})
        if not missing:
            return [Step(step.item, step.times, step.way, fuel) for step in steps]
        if gathers:
            raise Lacking(missing, attempt.asked)
    return []


def _do(turtle: Turtle, step: Step) -> None:
    parts = [None if choice is None else choice[0] for choice in step.way.parts]
    if step.way.is_smelted:
        smelt(turtle, str(parts[0]), step.times, step.fuel)
    else:
        _craft(turtle, step.item, Recipe(tuple(parts), step.way.makes, _at_once(step)), step.times)


def _at_once(step: Step) -> int:
    """How often it can be crafted in one go, which is less for what does not stack."""
    known = recipe_for(step.item, WOODS[0])
    stacks, leaves = book().stacks, book().leaves
    taken = [stacks.get(part, A_STACK) for part in step.parts if leaves.get(part) != part]
    room = OTHER_SLOTS * stacks.get(step.item, A_STACK) // step.way.makes
    return max(1, min([known.at_once if known else A_STACK, room, *taken]))


def _craft(turtle: Turtle, item: str, recipe: Recipe, times: int) -> None:
    while times > 0:
        storage = Storage(turtle)
        batch = min(times, recipe.at_once)
        for slot, part in zip(GRID, recipe.grid, strict=True):
            # A tool stays in its place, however often the turtle crafts with it.
            count = 1 if part is not None and book().leaves.get(part) == part else batch
            if part is not None and storage.take(part, count, into=slot) < count:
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
