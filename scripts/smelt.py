import time
from collections import Counter
from math import ceil
from typing import Any

import msgspec

from scripts.go_home import go_home
from scripts.recipes import named
from scripts.storage import Storage
from server.messages import Stack
from server.script import ScriptFailed, Turtle

INPUT, FUEL, OUTPUT = 1, 2, 3  # the slots of a furnace
A_STACK = 64
SMELTED_BY_ONE_COAL = 8
COAL = ("minecraft:charcoal", "minecraft:coal")

# In seconds. A furnace takes 10 for each item, and longer on a busy server.
BETWEEN_LOOKS = 1.0
LONGEST_STANDSTILL = 60.0


def smelt(turtle: Turtle, item: str, count: int = 1) -> None:
    """Smelts this many of an item from the storage at home, such as `raw_iron`, and puts what comes out there.

    It spreads them over all furnaces on the storage's network that are free, and takes the coal out of the storage.
    """
    go_home(turtle)
    storage = Storage(turtle)
    storage.put_everything()
    furnaces = _furnaces_of(turtle, storage)
    if not furnaces:
        raise ScriptFailed("no furnace is on the wired network that touches the turtle")
    free = [furnace for furnace in furnaces if furnace.is_free]
    if not free:
        raise ScriptFailed("every furnace on the network is smelting something else")
    for furnace in free:
        furnace.empty()

    left = count
    changed = time.monotonic()
    while left or any(furnace.due for furnace in free):
        idle = [furnace for furnace in free if not furnace.due]
        for number, furnace in enumerate(idle):
            # Whole coals only, so that it takes as few of them for several furnaces as for one.
            coals = ceil(left / SMELTED_BY_ONE_COAL / (len(idle) - number))
            load = min(left, A_STACK, SMELTED_BY_ONE_COAL * coals)
            if load:
                furnace.load(named(item), load)
                left -= load
                changed = time.monotonic()
        time.sleep(BETWEEN_LOOKS)
        progress = [furnace.has_progressed() for furnace in free]
        if any(progress):
            changed = time.monotonic()
        elif time.monotonic() - changed > LONGEST_STANDSTILL:
            raise ScriptFailed(f"the furnaces stopped with {left + sum(furnace.due for furnace in free)} left to smelt")


def finish_smelting(turtle: Turtle) -> None:
    """Waits for the furnaces at home, where a job that was cut off leaves its load, and empties them into the storage."""
    for furnace in _furnaces_of(turtle, Storage(turtle)):
        furnace.finish()
        furnace.empty()


def fuel_for(count: int, stock: Counter[str]) -> tuple[str, int]:
    """The kind of coal and how many of it smelt this many items. It is charcoal only if there is enough of that."""
    needed = ceil(count / SMELTED_BY_ONE_COAL)
    return next((coal for coal in COAL if stock[coal] >= needed), COAL[-1]), needed


def _furnaces_of(turtle: Turtle, storage: Storage) -> list[_Furnace]:
    return [_Furnace(turtle, storage, name) for name in storage.network if name.startswith("minecraft:furnace")]


class _Furnace:
    def __init__(self, turtle: Turtle, storage: Storage, name: str):
        self.due = 0
        """How many it still has to smelt for this job."""
        self._turtle = turtle
        self._storage = storage
        self._name = name
        self._smelted = 0

    @property
    def is_free(self) -> bool:
        return self._slot(INPUT) is None

    def load(self, item: str, count: int) -> None:
        self._put(INPUT, item, count)
        self._put(FUEL, *fuel_for(count, self._storage.counts(*COAL)))
        self.due, self._smelted = count, 0

    def has_progressed(self) -> bool:
        """Whether it has smelted more since the last look. Once it has smelted its load, it is emptied."""
        if not self.due:
            return False
        output = self._slot(OUTPUT)
        smelted = 0 if output is None else output.count
        has_progressed = smelted > self._smelted
        self._smelted = smelted
        if smelted >= self.due:
            self.empty()
            self.due = 0
        return has_progressed

    def finish(self) -> None:
        """Waits until it has smelted all that is in it, unless it stands still, such as without coal."""
        before, changed = self._slot(INPUT), time.monotonic()
        while before is not None and time.monotonic() - changed < LONGEST_STANDSTILL:
            time.sleep(BETWEEN_LOOKS)
            now = self._slot(INPUT)
            if now != before:
                before, changed = now, time.monotonic()

    def empty(self) -> None:
        """Puts what it has smelted into the storage."""
        if self._slot(OUTPUT) is not None:
            self._call("pushItems", self._storage.turtle_name, OUTPUT)
            self._storage.put_everything()

    def _put(self, slot: int, item: str, count: int) -> None:
        if self._storage.take(item, count) < count:
            raise ScriptFailed(f"the storage has fewer than {count} {item} for the furnace")
        for held, stack in enumerate(self._turtle.slots, 1):
            if stack is not None and stack.name == item:
                self._call("pullItems", self._storage.turtle_name, held, count, slot)

    def _slot(self, slot: int) -> Stack | None:
        # An empty furnace is an empty object in JSON, as any empty Lua table is.
        slots = msgspec.convert(self._call("list") or [], list[Stack | None])
        return slots[slot - 1] if len(slots) >= slot else None

    def _call(self, method: str, *arguments: str | int) -> Any:
        return self._turtle.callPeripheral(self._name, method, *arguments)
