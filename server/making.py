"""Works out what to craft and smelt, one thing after another, to have some items out of a stock."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from math import ceil, inf

from msgspec import Struct

from server.recipes import OF_THE_GAME, STEPS_TO_GATHER, Book, Choice, Way, changes_only_size

type OwnWays = Callable[[str], list[Way]]
"""The ways to make an item that come before the pack's own."""

# Of the items that would do for one part, only so many are tried.
MOST_TRIES = 4
# With this many looks at what is there, no other way is tried anymore.
MOST_LOOKS = 5000


class Step(Struct, frozen=True):
    item: str
    times: int
    way: Way
    """With just one item for each of its parts."""
    fuel: str | None = None
    """What a furnace burns for it."""

    @property
    def parts(self) -> set[str]:
        return {item for choice in self.way.choices for item in choice}


class Attempt:
    """One attempt to have some items, either out of the stock alone or with what has to be gathered for that."""

    def __init__(self, stock: Mapping[str, int], own_ways: OwnWays, book: Book, gathers: bool):
        self._stock = stock
        self._left = Counter(stock)
        """What nothing is made out of yet."""
        self.missing: Counter[str] = Counter()
        """What has to be gathered."""
        self.asked: set[str] = set()
        """Every item that would have been of use."""
        self._steps: list[Step] = []
        self._own_ways = own_ways
        self._book = book
        self._gathers = gathers
        self._looks = 0
        self._near: dict[str, int] = {}
        """How many steps each item is away that can be made out of the stock alone, whatever the amounts."""
        self._far: dict[str, int] = {}
        """The same with what has to be gathered."""
        self._sorted_ways: dict[tuple[str, bool], list[Way]] = {}

    def have_all(self, wanted: Mapping[str, int]) -> bool:
        self._work_out_steps(wanted)
        for item, count in wanted.items():
            if not self._have(item, count, frozenset()):
                if not self._gathers:
                    return False
                self.missing[item] += count
        return True

    @property
    def spare(self) -> Counter[str]:
        """What the stock has from the start and nothing is made out of, so that a furnace can burn it at any time."""
        return Counter({item: min(count, self._left[item]) for item, count in self._stock.items()})

    @property
    def steps(self) -> list[Step]:
        """Each thing is made in one go, which takes less coal and keeps every furnace busy."""
        times: Counter[tuple[str, Way]] = Counter()
        for step in self._steps:
            times[step.item, step.way] += step.times
        waiting = [Step(item, count, way) for (item, way), count in times.items()]
        in_order: list[Step] = []
        while waiting:
            to_come = {step.item for step in waiting}
            ready = next((step for step in waiting if not step.parts & to_come - {step.item}), None)
            if ready is None:
                return self._steps  # some go in a circle, such as out of a block and back into one
            waiting.remove(ready)
            in_order.append(ready)
        return in_order

    @property
    def _steps_away(self) -> dict[str, int]:
        return self._far if self._gathers else self._near

    def _work_out_steps(self, wanted: Iterable[str]) -> None:
        own: dict[str, list[Way]] = {}
        to_look_at = [*wanted]
        while to_look_at:
            item = to_look_at.pop()
            if item not in own:
                own[item] = self._own_ways(item)
                to_look_at += [part for way in own[item] for choice in way.choices for part in choice]
        stock = {item: 0 for item, count in self._left.items() if count > 0}
        self._near = self._book.steps_away(stock, own)
        if self._gathers:
            without_a_way = {item for item, ways in own.items() if not ways and not self._book.ways(item)}
            gathered = dict.fromkeys(without_a_way, STEPS_TO_GATHER) | self._book.gathered
            self._far = self._book.steps_away(gathered | stock, own)

    def _have(self, item: str, count: int, above: frozenset[str]) -> bool:
        """Sets this many of an item aside, and makes what is missing of them. Returns whether that works.

        `above` has what is being made out of it, since nothing is made out of itself.
        """
        self._looks += 1
        self.asked.add(item)
        there = min(self._left[item], count)
        self._left[item] -= there
        short = count - there
        if not short:
            return True
        if not self._gathers:
            return self._make_some_way(item, short, above)
        if item in self._book.gathered or item not in self._steps_away or not self._ways(item):
            self._gathers = False
            is_made = self._make_some_way(item, short, above)
            self._gathers = True
            self.missing.update({} if is_made else {item: short})
            return True
        return self._make_some_way(item, short, above)

    def _make_some_way(self, item: str, count: int, above: frozenset[str]) -> bool:
        if item in above or self._looks > MOST_LOOKS:
            return False
        return any(self._try(lambda way=way: self._make(item, count, way, above | {item})) for way in self._ways(item))

    def _make(self, item: str, count: int, way: Way, above: frozenset[str]) -> bool:
        times = ceil(count / way.makes)
        picked: dict[Choice, str] = {}
        left_over: Counter[str] = Counter({item: times * way.makes - count})
        for choice, number in way.choices.items():
            for part in self._easiest(choice, number * times):
                stays = self._book.leaves.get(part)
                needed = number if stays == part else number * times
                if self._try(lambda part=part, needed=needed: self._have(part, needed, above)):
                    picked[choice] = part
                    left_over.update({stays: needed} if stays else {})
                    break
            else:
                return False
        parts = tuple(None if choice is None else (picked[choice],) for choice in way.parts)
        self._steps.append(Step(item, times, Way(parts, way.makes, way.is_smelted)))
        self._left.update(left_over)
        return True

    def _try(self, do: Callable[[], bool]) -> bool:
        """Does something, and leaves everything as it was if that does not work."""
        before = self._left.copy(), self.missing.copy(), len(self._steps)
        if do():
            return True
        self._left, self.missing, count = before
        del self._steps[count:]
        return False

    def _ways(self, item: str) -> list[Way]:
        """Those whose parts can be had, with the own ones first, and then those that are the fewest steps away."""
        if (item, self._gathers) not in self._sorted_ways:
            own, pack = self._own_ways(item), self._book.ways(item)
            same = [way for way in pack if any(_is_same(way, other) for other in own)]
            new = [way for way in own if not any(_is_same(other, way) for other in pack)]
            others = sorted((way for way in pack if way not in same), key=self._effort)
            ways = [way for way in (*new, *same, *others) if self._steps_to_parts(way) < inf]
            self._sorted_ways[item, self._gathers] = ways
        return self._sorted_ways[item, self._gathers]

    def _effort(self, way: Way) -> tuple[float, bool, int, float]:
        """What the stock has the parts for comes first, then what takes parts of the game itself."""
        near = max(min(self._near.get(item, inf) for item in choice) for choice in way.choices)
        from_mods = sum(not any(item.startswith(OF_THE_GAME) for item in choice) for choice in way.choices)
        return near, changes_only_size(way), from_mods, self._steps_to_parts(way)

    def _steps_to_parts(self, way: Way) -> float:
        return max(min(self._steps_away.get(item, inf) for item in choice) for choice in way.choices)

    def _easiest(self, choice: Choice, count: int) -> list[str]:
        """Those of these items that can be had. What there is enough of comes first, and then what the stock can make."""

        def effort(item: str) -> tuple[float, bool, float, int]:
            if self._left[item] >= count:
                return -1, False, 0, -self._left[item]
            near = self._near.get(item, inf)
            return near, not item.startswith(OF_THE_GAME), self._steps_away[item], -self._left[item]

        return sorted((item for item in choice if item in self._steps_away), key=effort)[:MOST_TRIES]


def _is_same(of_the_pack: Way, own: Way) -> bool:
    """Whether the pack's way to make something is one of the own ones, where the pack can let more items do."""
    return of_the_pack.is_smelted == own.is_smelted and all(
        set(ours or ()) <= set(theirs or ()) and (ours is None) == (theirs is None)
        for theirs, ours in zip(of_the_pack.parts, own.parts, strict=True)
    )
