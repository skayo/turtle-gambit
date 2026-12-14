import time
from collections import Counter
from collections.abc import Collection
from math import ceil
from typing import Any, NamedTuple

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
# Whoever smelts something comes for it sooner than that, unless the job was cut off.
LEFT_BEHIND_AFTER = 5.0


def smelt(turtle: Turtle, item: str, count: int = 1) -> None:
    """Smelts this many of an item from the storage at home, such as `raw_iron`, and puts what comes out there.

    It spreads them over the furnaces on the storage's network that no other turtle uses, or waits for one, and takes
    the coal out of the storage.
    """
    go_home(turtle)
    storage = Storage(turtle)
    storage.put_everything()
    furnaces = _furnaces_of(turtle, storage)
    if not furnaces:
        raise ScriptFailed("no furnace is on the wired network that touches the turtle")

    left = count
    changed = time.monotonic()
    while left or any(furnace.due for furnace in furnaces):
        idle = [furnace for furnace in furnaces if furnace.is_free]
        for number, furnace in enumerate(idle):
            # Whole coals only, so that it takes as few of them for several furnaces as for one.
            coals = ceil(left / SMELTED_BY_ONE_COAL / (len(idle) - number))
            load = min(left, A_STACK, SMELTED_BY_ONE_COAL * coals)
            if load:
                left -= furnace.load(named(item), load)

        # Until it has a furnace, it waits for any of the others.
        watched = [furnace for furnace in furnaces if furnace.due] or furnaces
        time.sleep(BETWEEN_LOOKS)
        changes = [furnace for furnace in furnaces if furnace.look()]
        if any(furnace in changes for furnace in watched):
            changed = time.monotonic()
        elif time.monotonic() - changed > LONGEST_STANDSTILL:
            due = sum(furnace.due for furnace in furnaces)
            if not due:
                raise ScriptFailed("every furnace on the network stands still with something else in it")
            raise ScriptFailed(f"the furnaces stopped with {left + due} left to smelt")


def finish_smelting(turtle: Turtle, items: Collection[str]) -> bool:
    """Waits for the furnaces at home that have any of these items in them, and empties them into the storage.

    A job that was cut off leaves its load there. Returns whether there were any.
    """
    furnaces = [furnace for furnace in _furnaces_of(turtle, Storage(turtle)) if furnace.has_any(items)]
    changed = time.monotonic()
    while not all(furnace.is_free for furnace in furnaces) and time.monotonic() - changed < LONGEST_STANDSTILL:
        time.sleep(BETWEEN_LOOKS)
        changes = [furnace for furnace in furnaces if furnace.look()]
        if changes:
            changed = time.monotonic()
    return bool(furnaces)


def fuel_for(count: int, stock: Counter[str]) -> tuple[str, int]:
    """The kind of coal and how many of it smelt this many items. It is charcoal only if there is enough of that."""
    needed = ceil(count / SMELTED_BY_ONE_COAL)
    return next((coal for coal in COAL if stock[coal] >= needed), COAL[-1]), needed


def _furnaces_of(turtle: Turtle, storage: Storage) -> list[_Furnace]:
    return [_Furnace(turtle, storage, name) for name in storage.network if name.startswith("minecraft:furnace")]


class _Held(NamedTuple):
    """What is in each slot of a furnace."""

    input: Stack | None = None
    fuel: Stack | None = None
    output: Stack | None = None


class _Furnace:
    """A furnace on the storage's network, as it was when last looked at. Other turtles there use it too."""

    def __init__(self, turtle: Turtle, storage: Storage, name: str):
        self.due = 0
        """How many it was loaded with for this job, until they are smelted."""
        self._turtle = turtle
        self._storage = storage
        self._name = name
        self._held = self._list()
        self._since = time.monotonic()
        """Since when it holds just that."""

    @property
    def is_free(self) -> bool:
        # Whoever loaded it may not have come for what it made yet.
        return not self.due and self._held.input is None and self._held.output is None

    def has_any(self, items: Collection[str]) -> bool:
        return any(stack is not None and stack.name in items for stack in (self._held.input, self._held.output))

    def load(self, item: str, count: int) -> int:
        """Puts this many of an item in, and the coal for them, and returns how many it took."""
        fuel, coals = fuel_for(count, self._storage.counts(*COAL))
        self._take(fuel, coals)
        self._take(item, count)
        self.due = self._put(INPUT, item, count)
        if self.due:
            self._put(FUEL, fuel, coals)
        self._storage.put_everything()  # another turtle can have loaded it first
        return self.due

    def look(self) -> bool:
        """Returns whether anything in it has changed since the last look.

        It empties the furnace into the storage once this job's load is smelted, or if somebody left something behind.
        """
        before, self._held = self._held, self._list()
        if self._held != before:
            self._since = time.monotonic()
        is_left_behind = time.monotonic() - self._since > LEFT_BEHIND_AFTER
        if self._held.input is None and self._held.output is not None and (self.due or is_left_behind):
            self._call("pushItems", self._storage.turtle_name, OUTPUT)
            self._storage.put_everything()
            self._held = self._held._replace(output=None)
        if self._held.input is None:
            self.due = 0
        return self._held != before

    def _take(self, item: str, count: int) -> None:
        if self._storage.take(item, count) < count:
            self._storage.put_everything()
            raise ScriptFailed(f"the storage has fewer than {count} {item} for the furnace")

    def _put(self, slot: int, item: str, count: int) -> int:
        moved = 0
        for held, stack in enumerate(self._turtle.slots, 1):
            if stack is not None and stack.name == item:
                moved += self._call("pullItems", self._storage.turtle_name, held, count - moved, slot)
        return moved

    def _list(self) -> _Held:
        # An empty furnace is an empty object in JSON, as any empty Lua table is.
        return _Held(*msgspec.convert(self._call("list") or [], list[Stack | None]))

    def _call(self, method: str, *arguments: str | int) -> Any:
        return self._turtle.callPeripheral(self._name, method, *arguments)
