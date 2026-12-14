import random
import time
from collections import Counter
from typing import Any

import msgspec

from scripts.go_home import go_home
from server.connection import CommandFailed
from server.messages import Stack, written
from server.script import NoPeripheral, ScriptFailed, Turtle, carries_on

RS_BRIDGE = "rs_bridge"
# A block is part of the storage if its name has one of these in it. A furnace on the same network would take items too.
CONTAINERS = ("chest", "barrel", "shulker_box", "crate", "vault")
# Not the trash cans for liquids and energy.
TRASH_CAN = "item_trash_can"
BUCKET, LAVA_BUCKET = "minecraft:bucket", "minecraft:lava_bucket"
# In the name of every block that holds lava and fills buckets with it, such as a `basicFluidTank`.
TANK = "tank"
LOOKS_AT_A_BUCKET = 5
SIDES = ("bottom", "top", "front", "back", "left", "right")
# A modem that is no full block shares its place with a cable, and then goes by that name.
MODEMS = ("computercraft:wired_modem", "computercraft:cable")
SINGLE_CHEST = 27
# A bridge takes a tick for each item that it is asked for, and three or four for all it has.
COUNTED_ONE_BY_ONE = 3
MOST_LOOKS_AT_A_MODEM = 5
BETWEEN_LOOKS = 0.2


class NoStorage(ScriptFailed):
    """Where the turtle stands, no wired modem touches it."""


@carries_on
def storage(turtle: Turtle) -> str:
    """Goes home, and counts what is in the storage there, which `turtles storage` then shows."""
    go_home(turtle)
    counts = Storage(turtle).take_stock()
    return "\n".join(f"{count} {name}" for name, count in counts.most_common()) or "the storage is empty"


class Storage:
    """What the wired network that touches the turtle keeps items in, as one place.

    That is the Refined Storage system behind an RS Bridge, or every chest and barrel if there is no bridge. It looks
    into those once, when it is opened. Other turtles and people can change what is there at any time.
    """

    def __init__(self, turtle: Turtle):
        self._turtle = turtle
        modem, self.turtle_name = _find_modem(turtle)
        self.network = names = sorted(turtle.callPeripheral(modem, "getNamesRemote") or [])
        self._trash_can = next((name for name in names if TRASH_CAN in name), None)
        self._bridge = next((name for name in names if RS_BRIDGE in name), None)
        if self._bridge is None:
            containers = [name for name in names if any(word in name for word in CONTAINERS)]
            if not containers:
                raise ScriptFailed("neither an RS Bridge nor a chest is on the wired network that touches the turtle")
        else:
            containers = []  # the system can show what is in these too
            # Without power, it would seem to be empty and to have no room.
            if not self._call(self._bridge, "isOnline"):
                raise ScriptFailed("the Refined Storage system has no power")
        self._held = {name: self._list(name) for name in containers}
        # Only a bridge gets buckets into and out of every kind of tank.
        self._tanks = [name for name in names if TANK in name.lower()] if self._bridge is not None else []

    @property
    def has_lava_tank(self) -> bool:
        return bool(self._tanks)

    def counts(self, *items: str) -> Counter[str]:
        """How many there are of each of these items, or of every item if none is named."""
        if self._bridge is not None:
            if 0 < len(items) <= COUNTED_ONE_BY_ONE:
                return Counter(self._turtle.countItems(self._bridge, *items))
            everything = self.take_stock()
            return Counter({item: everything[item] for item in items if item in everything}) if items else everything
        counts: Counter[str] = Counter()
        counted: list[list[Stack | None]] = []
        for container, stacks in self._held.items():
            # Modems that touch both halves of a double chest name it twice, and each half holds everything in it.
            if "chest" in container and stacks:
                if stacks in counted and self._call(container, "size") > SINGLE_CHEST:
                    continue
                counted.append(stacks)
            for stack in stacks:
                if stack is not None and (not items or stack.name in items):
                    counts[stack.name] += stack.count
        return counts

    def take_stock(self) -> Counter[str]:
        """Counts every item that is there now, and has the control server keep that."""
        if self._bridge is not None:
            counts = Counter(self._turtle.countItems(self._bridge))
            room = int(self._call(self._bridge, "getAvailableItemStorage"))
        else:
            self._held = {container: self._list(container) for container in self._held}
            counts, room = self.counts(), None
        self._turtle.keep_stock(counts, room)
        return counts

    def put(self, slot: int) -> None:
        """Puts away what a slot of the turtle holds, beside more of the same if there is any."""
        stack = self._turtle.slots[slot - 1]
        if stack is None:
            return
        if self._bridge is not None:
            self._call(self._bridge, "importItem", self.turtle_name, {"fromSlot": slot})
        for container in sorted(self._held, key=lambda name: self._held_in(name, stack.name), reverse=True):
            if self._turtle.slots[slot - 1] is not None:
                self._call(container, "pullItems", self.turtle_name, slot)
        if self._turtle.slots[slot - 1] is not None:
            raise ScriptFailed(f"the storage has no room left for {stack.name}")

    def put_everything(self) -> None:
        for slot in range(1, len(self._turtle.slots) + 1):
            self.put(slot)

    def throw_away(self, slot: int) -> None:
        """Destroys what a slot of the turtle holds, if a trash can on the same network takes it."""
        if self._trash_can is not None:
            self._call(self._trash_can, "pullItems", self.turtle_name, slot)

    def take(self, item: str, count: int, into: int | None = None) -> int:
        """Takes up to this many of an item into the turtle, and returns how many it got.

        They go into the slot `into`, or else wherever there is room.
        """
        if self._bridge is not None:
            wanted = {"name": item, "count": count} | ({} if into is None else {"toSlot": into})
            # It answers with nothing for an item that the game does not have.
            return self._call(self._bridge, "exportItem", self.turtle_name, wanted) or 0
        left = count
        for container in self._held:
            if not left or not self._held_in(container, item):
                continue
            # It looks again, since by now something else can be where the item was.
            for slot, stack in enumerate(self._list(container), 1):
                here = stack.count if stack is not None and stack.name == item else 0
                # Each call moves one stack at most, and some barrels keep thousands in a slot.
                while left and here and (moved := self._push(container, slot, left, into)):
                    left -= moved
                    here -= moved
        return count - left

    def fill_bucket(self) -> bool:
        """Has a tank on the network fill one of the storage's empty buckets with lava.

        Returns False if none of them has a whole bucket of it, or the storage has no bucket.
        """
        if self._bridge is None:
            return False
        # In any order, so that no tank is always full while turtles empty another.
        for tank in random.sample(self._tanks, len(self._tanks)):
            self._call(self._bridge, "exportItem", tank, {"name": BUCKET, "count": 1})
            for _ in range(LOOKS_AT_A_BUCKET):  # the tank fills it on the next tick
                if self._call(self._bridge, "importItem", tank, {"name": LAVA_BUCKET, "count": 1}):
                    return True
                time.sleep(BETWEEN_LOOKS)
            self._call(self._bridge, "importItem", tank, {"name": BUCKET, "count": 1})
        return False

    def _push(self, container: str, slot: int, count: int, into: int | None) -> int:
        target = () if into is None else (into,)
        return self._call(container, "pushItems", self.turtle_name, slot, count, *target)

    def _held_in(self, container: str, item: str) -> bool:
        return any(stack is not None and stack.name == item for stack in self._held[container])

    def _list(self, container: str) -> list[Stack | None]:
        # An empty chest is an empty object in JSON, as any empty Lua table is.
        return msgspec.convert(self._call(container, "list") or [], list[Stack | None])

    def _call(self, name: str, method: str, *arguments: str | int | dict[str, str | int]) -> Any:
        return self._turtle.callPeripheral(name, method, *arguments)


def _has_a_modem(turtle: Turtle, side: str) -> bool:
    """Whether the map has one there."""
    here = turtle.position
    match side:
        case "bottom":
            place = here.beside("down")
        case "top":
            place = here.beside("up")
        case "back":
            place = here.after("back").place
        case "left":
            place = here.after("turnLeft").beside("front")
        case "right":
            place = here.after("turnRight").beside("front")
        case _:
            place = here.beside("front")
    block = turtle.map.at(place)
    return block is not None and block.name.startswith(MODEMS)


def _find_modem(turtle: Turtle) -> tuple[str, str]:
    """Returns the side where a wired modem touches the turtle, and the turtle's name on its network."""
    # Asking a side takes a tick, so the one where the map has a modem comes first.
    for side in sorted(SIDES, key=lambda side: not _has_a_modem(turtle, side)):
        try:
            name = turtle.callPeripheral(side, "getNameLocal")
        except NoPeripheral:
            continue
        except CommandFailed as failure:
            if "No such method" not in str(failure):
                raise
            continue  # something else is there, such as a chest
        # A modem that is on takes a moment to notice a turtle that has just come home.
        for _ in range(MOST_LOOKS_AT_A_MODEM):
            if name is not None:
                return side, name
            time.sleep(BETWEEN_LOOKS)
            name = turtle.callPeripheral(side, "getNameLocal")
        raise ScriptFailed("the wired modem beside the turtle is off, and a right click turns it on")
    raise NoStorage(f"no wired modem touches the turtle at {written(turtle.position.place)}, so it has no storage")
