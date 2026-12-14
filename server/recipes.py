"""Every way to make an item that the pack has, as far as a turtle can take it, from the file that `recipes.js` writes."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from difflib import get_close_matches
from functools import cached_property, lru_cache
from pathlib import Path

import msgspec
from msgspec import Struct

from server import config

OF_THE_GAME = "minecraft:"
# Something to dig, grow, or hunt is worth as many steps of making it out of what is there, and something that only a
# machine or another mod's own way makes is worth more.
STEPS_TO_GATHER = 2
STEPS_TO_A_MACHINE = 10

type Choice = tuple[str, ...]
"""Items, any of which will do."""


class Way(Struct, frozen=True, dict=True):
    """One way to make an item."""

    parts: tuple[Choice | None, ...]
    """What goes into each of the nine places of the crafting grid, row by row, or the one thing that a furnace takes."""
    makes: int = 1
    is_smelted: bool = False

    @cached_property
    def choices(self) -> dict[Choice, int]:
        """What it takes, and how many of each."""
        counts: dict[Choice, int] = {}
        for part in self.parts:
            if part is not None:
                counts[part] = counts.get(part, 0) + 1
        return counts


class RecipeFile(Struct):
    choices: tuple[Choice, ...] = ((),)
    """The first one is nothing."""
    # KubeJS writes whole numbers that a script counted with a dot.
    grid: list[tuple[str, int, tuple[float, ...]]] = []
    """What each recipe makes, how many, and which of the choices goes into each place."""
    furnace: list[tuple[str, int, float]] = []
    stacks: dict[str, int] = {}
    leaves: dict[str, str] = {}
    gathered: frozenset[str] = frozenset()
    ores: frozenset[str] = frozenset()


class Book:
    """The recipes of the pack, ready to be searched. Without the file, there are none."""

    def __init__(self, file: RecipeFile):
        self.stacks = file.stacks
        """How many of an item fit into a slot, where that is not 64."""
        self.leaves = file.leaves
        """What an item leaves in the crafting grid, such as a bucket of lava its bucket, or a tool itself."""
        self._choices = file.choices
        in_furnace = ((item, makes, (part,)) for item, makes, part in file.furnace)
        self._recipes = [(item, makes, tuple(map(int, parts))) for item, makes, parts in (*file.grid, *in_furnace)]
        self._first_smelted = len(file.grid)
        self._numbers: defaultdict[str, list[int]] = defaultdict(list)
        self._choices_with: defaultdict[str, list[int]] = defaultdict(list)
        self._recipes_with: defaultdict[int, list[int]] = defaultdict(list)
        self._takes: list[int] = []
        """How many different choices each recipe takes."""
        for number, choice in enumerate(self._choices):
            for item in choice:
                self._choices_with[item].append(number)
        for number, (item, _, parts) in enumerate(self._recipes):
            self._numbers[item].append(number)
            takes = {part for part in parts if part}
            self._takes.append(len(takes))
            for part in takes:
                self._recipes_with[part].append(number)

        self._ids: defaultdict[str, set[str]] = defaultdict(set)
        for item in (*self._numbers, *self._choices_with, *self.stacks):
            self._ids[item.partition(":")[2]].add(item)
        self.gathered = self._worked_out(file)
        """What has to come from somewhere else, and how many steps of making something that is worth."""

    def called(self, name: str) -> set[str]:
        """The IDs of all items that have this name, in whatever mod."""
        return self._ids.get(name, set())

    def names_like(self, item: str) -> list[str]:
        """The IDs that come closest to one that no recipe knows, or nothing if one does, or if there are no recipes."""
        name = item.partition(":")[2]
        if item in self.called(name):
            return []
        return sorted(id for close in get_close_matches(name, self._ids) for id in self._ids[close])

    def ways(self, item: str) -> list[Way]:
        return [self._way(number) for number in self._numbers.get(item, ())]

    def steps_away(self, start: Mapping[str, int], own: Mapping[str, Iterable[Way]]) -> dict[str, int]:
        """How many steps it takes to make each item that can be made, whatever the amounts, out of those to start with.

        Those come with a number of steps of their own. `own` has more ways for some of the items.
        """
        steps = dict(start)
        found_at: defaultdict[int, list[str]] = defaultdict(list)
        for item, number in start.items():
            found_at[number].append(item)
        takes = self._takes.copy()
        has_choice = bytearray(len(self._choices))
        left = [(item, way) for item, ways in own.items() for way in ways]

        def found(item: str, number: int) -> None:
            if number < steps.get(item, number + 1):
                steps[item] = number
                found_at[number].append(item)

        number = 0
        while number <= max(found_at, default=-1):
            for item in found_at.get(number, ()):
                for choice in self._choices_with.get(item, ()):
                    if has_choice[choice]:
                        continue
                    has_choice[choice] = True
                    for recipe in self._recipes_with[choice]:
                        takes[recipe] -= 1
                        if not takes[recipe]:
                            found(self._recipes[recipe][0], number + 1)
            ready = [one for one in left if all(_is_there(choice, steps, number) for choice in one[1].choices)]
            left = [one for one in left if one not in ready]
            for item, _ in ready:
                found(item, number + 1)
            number += 1
        return steps

    def _worked_out(self, file: RecipeFile) -> dict[str, int]:
        # A dug ore drops something else, so no turtle has any.
        without_a_way = self._choices_with.keys() - self._numbers.keys() - file.ores
        of_the_game = {item for item in self._choices_with if item.startswith(OF_THE_GAME)} - file.ores
        found = {*file.gathered, *(without_a_way & of_the_game)}

        def is_no_help(way: Way, item: str) -> bool:
            """Whether it makes an item only out of a block of it, out of an ore, or out of what comes from nowhere."""
            if changes_only_size(way):
                return True
            if item.startswith(OF_THE_GAME):
                # Mods can make much of what a player gets without them, such as a name tag, out of their own things.
                return any(of_the_game.isdisjoint(choice) for choice in way.choices)
            return way.is_smelted and all(part in without_a_way or part in file.ores for part in way.parts[0] or ())

        made = self.steps_away(dict.fromkeys(found, 0), {})
        left = [item for item in self._numbers if item not in made]
        found |= {item for item in left if all(is_no_help(way, item) for way in self.ways(item))}
        return dict.fromkeys(without_a_way, STEPS_TO_A_MACHINE) | dict.fromkeys(found, STEPS_TO_GATHER)

    def _way(self, number: int) -> Way:
        _, makes, parts = self._recipes[number]
        choices = tuple(self._choices[part] or None for part in parts)
        return Way(choices, makes, is_smelted=number >= self._first_smelted)


def book() -> Book:
    """The recipes as the file has them now."""
    path = config.home() / "recipes.json"
    return _read(path, path.stat().st_mtime_ns) if path.exists() else _EMPTY


@lru_cache(maxsize=1)
def _read(path: Path, changed: int) -> Book:
    return Book(msgspec.json.decode(path.read_bytes(), type=RecipeFile))


def changes_only_size(way: Way) -> bool:
    """Whether it turns a block into nine of something, or nine of them into a block."""
    number = sum(way.choices.values())
    return len(way.choices) == 1 and ((number == 1 and way.makes > 1) or (number >= 4 and way.makes == 1))


def _is_there(choice: Choice, steps: Mapping[str, int], number: int) -> bool:
    return any(steps.get(item, number + 1) <= number for item in choice)


_EMPTY = Book(RecipeFile())
