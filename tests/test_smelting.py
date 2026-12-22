"""Crafting and smelting with furnaces that several turtles use, on pretend turtles, chests, and furnaces."""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

import pytest

from tests.conftest import Command, ControlServer, FakeTurtle
from tests.test_storage import HOME, Network, Slots, chest, failure_of, run, stack

SMELTED = {
    "minecraft:raw_iron": "minecraft:iron_ingot",
    "minecraft:raw_copper": "minecraft:copper_ingot",
    "a_mod:raw_zinc": "a_mod:zinc_ingot",
}
SMELTS = {"minecraft:coal": 8, "minecraft:lava_bucket": 100, "minecraft:oak_planks": 1}
INPUT, FUEL, OUTPUT = 0, 1, 2

# What the parts in the grid make, and how many of it.
CRAFTED = {
    (*["minecraft:iron_ingot"] * 3,): ("minecraft:bucket", 1),
    (*["minecraft:cobblestone"] * 3, *["minecraft:stick"] * 2): ("minecraft:stone_axe", 1),
    (*["minecraft:oak_planks"] * 4,): ("minecraft:crafting_table", 1),
    (*["minecraft:string"] * 2,): ("a_mod:rope", 2),
    ("a_mod:rope", "a_mod:zinc_ingot"): ("a_mod:bell", 1),
}

MAKE = """
from scripts.craft import craft
from scripts.recipes import RECIPES, recipe

def make(turtle, item: str):
    RECIPES["stone_axe"] = recipe("CC", "CS", " S", C="cobblestone", S="stick")
    return craft(turtle, item)
"""

# As `smelt`, but it gives up on furnaces that stand still after 2 seconds instead of 60.
SMELT_SOON = """
import scripts.smelt as smelting

def smelt_soon(turtle, item: str, count: int):
    smelting.LONGEST_STANDSTILL = 2.0
    smelting.smelt(turtle, item, count)
"""


class Furnace:
    """Smelts an item every so many seconds."""

    def __init__(self, *held: dict[str, Any] | None, seconds: float = 0.05):
        self._slots: Slots = [*held, *[None] * (3 - len(held))]
        self._seconds = seconds
        self._burns = 0
        self._last = time.monotonic()

    @property
    def slots(self) -> Slots:
        """What is in it by now."""
        while time.monotonic() - self._last >= self._seconds:
            self._last += self._seconds
            loaded = self._slots[INPUT]
            if loaded is None or not self._is_lit():
                self._last = time.monotonic()
                break
            self._burns -= 1
            self._slots[INPUT] = less(loaded, 1)
            self._slots[OUTPUT] = more(self._slots[OUTPUT], {"name": SMELTED[loaded["name"]], "count": 1})
        return self._slots

    def _is_lit(self) -> bool:
        fuel = self._slots[FUEL]
        if not self._burns and fuel is not None and fuel["name"] in SMELTS:
            is_lava = fuel["name"] == "minecraft:lava_bucket"
            self._slots[FUEL], self._burns = stack("bucket", 1) if is_lava else less(fuel, 1), SMELTS[fuel["name"]]
        return self._burns > 0


def less(held: dict[str, Any], count: int) -> dict[str, Any] | None:
    return held | {"count": held["count"] - count} if held["count"] > count else None


def more(held: dict[str, Any] | None, added: dict[str, Any]) -> dict[str, Any]:
    return added | {"count": added["count"] + (held["count"] if held else 0)}


class Workshop(Network):
    """A storage with furnaces, and a turtle there that can craft a few things."""

    def __init__(self, turtle: FakeTurtle, chests: dict[str, Slots], furnaces: dict[str, Furnace]):
        super().__init__(turtle, chests)
        self.furnaces = furnaces
        self._worker = turtle

    def __call__(self, command: Command) -> dict[str, Any] | None:
        match command["action"], command["arguments"]:
            case "callPeripheral", ["back", "getNamesRemote"]:
                return {"returned": [[*self.containers, *self.furnaces]]}
            case "callPeripheral", [name, "list"] if name in self.furnaces:
                slots = self.furnaces[name].slots
                last = max((slot for slot, held in enumerate(slots, 1) if held), default=0)
                return {"returned": [slots[:last] or {}]}
            case "callPeripheral", [name, "pullItems", "turtle_0", held, count, slot] if name in self.furnaces:
                return {"returned": [self._move(self._worker.slots, held, self.furnaces[name].slots, slot, count)]}
            case "callPeripheral", [name, "pushItems", "turtle_0", slot] if name in self.furnaces:
                return {"returned": [self._push(self.furnaces[name].slots, slot - 1, 64)]}
            case "callPeripheral", [name, "pushItems", "turtle_0", slot, count, into]:
                return {"returned": [self._move(self.containers[name], slot, self._worker.slots, into, count)]}
            case "craft", [times]:
                item, count = CRAFTED[tuple(sorted(held["name"] for held in self._worker.slots if held))]
                self._worker.slots = [{"name": item, "count": count * times}, *[None] * 15]
                return {"returned": [True]}
            case _:
                return super().__call__(command)

    def _move(self, source: Slots, slot: int, target: Slots, into: int, count: int) -> int:
        given, there = source[slot - 1], target[into - 1]
        assert given
        if there is not None and there["name"] != given["name"]:
            return 0
        moved = min(count, given["count"], 64 - (there["count"] if there else 0))
        target[into - 1] = more(there, given | {"count": moved})
        source[slot - 1] = less(given, moved)
        return moved


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_script("make", MAKE)
    control_server.write_script("smelt_soon", SMELT_SOON)
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    turtle.other_tool = "minecraft:crafting_table"
    await control_server.turtles("send", 7, "status")  # tells what it wears


@pytest.fixture
async def other(control_server: ControlServer) -> AsyncIterator[FakeTurtle]:
    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 8, *HOME.place, HOME.facing)
    yield other
    await other.leave()


async def test_a_turtle_crafts_while_the_furnaces_are_busy_for_another_one(
    control_server: ControlServer, turtle: FakeTurtle
):
    busy = Furnace(stack("raw_copper", 64), stack("coal", 8), seconds=10)
    turtle.answers = Workshop(
        turtle, {"minecraft:chest_0": chest(stack("cobblestone", 3), stack("stick", 2))}, {"minecraft:furnace_0": busy}
    )
    started = time.monotonic()
    assert await run(control_server, "make", "stone_axe") == "the storage has 1 minecraft:stone_axe now"
    assert time.monotonic() - started < 5
    assert busy.slots[INPUT] == stack("raw_copper", 64)


async def test_what_a_job_left_in_a_furnace_goes_into_the_next_one(control_server: ControlServer, turtle: FakeTurtle):
    left = Furnace(stack("raw_iron", 2), stack("coal", 1), stack("iron_ingot", 1))
    turtle.answers = workshop = Workshop(turtle, {"minecraft:chest_0": chest()}, {"minecraft:furnace_0": left})
    assert await run(control_server, "make", "bucket") == "the storage has 1 minecraft:bucket now"
    assert +workshop.held() == {"minecraft:bucket": 1}

    # With nothing in there, it doesn't wait, and says what is missing.
    started = time.monotonic()
    assert await failure_of(control_server, "make", "bucket") == (
        "the storage lacks 3 minecraft:raw_iron, 1 minecraft:coal"
    )
    assert time.monotonic() - started < 3


async def test_a_turtle_waits_for_a_furnace_that_is_free(control_server: ControlServer, turtle: FakeTurtle):
    busy = Furnace(stack("raw_copper", 40), stack("coal", 5))
    turtle.answers = workshop = Workshop(
        turtle, {"minecraft:chest_0": chest(stack("raw_iron", 20), stack("coal", 3))}, {"minecraft:furnace_0": busy}
    )
    await run(control_server, "smelt", "raw_iron", 20)
    # Nobody came for the copper, so it is in the storage too.
    assert +workshop.held() == {"minecraft:iron_ingot": 20, "minecraft:copper_ingot": 40}


async def test_two_turtles_smelt_different_things_at_the_same_time(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    stored = chest(stack("raw_iron", 64), stack("raw_iron", 36), stack("raw_copper", 64), stack("raw_copper", 36))
    stored[4] = stack("coal", 26)
    chests, furnaces = {"minecraft:chest_0": stored}, {f"minecraft:furnace_{number}": Furnace() for number in range(2)}
    turtle.answers = workshop = Workshop(turtle, chests, furnaces)
    other.answers = Workshop(other, chests, furnaces)
    iron, copper = await asyncio.gather(
        control_server.turtles("run", 7, "smelt", "raw_iron", 100, "--wait"),
        control_server.turtles("run", 8, "smelt", "raw_copper", 100, "--wait"),
    )
    assert iron.exit_code == 0, iron.text
    assert copper.exit_code == 0, copper.text
    assert +workshop.held() == {"minecraft:iron_ingot": 100, "minecraft:copper_ingot": 100}


async def test_without_coal_the_furnaces_burn_lava_and_then_planks(control_server: ControlServer, turtle: FakeTurtle):
    stored = chest(stack("raw_iron", 40), stack("lava_bucket", 1), stack("oak_planks", 64))
    turtle.answers = workshop = Workshop(turtle, {"minecraft:chest_0": stored}, {"minecraft:furnace_0": Furnace()})
    await run(control_server, "smelt", "raw_iron", 32)
    assert +workshop.held() == {"minecraft:iron_ingot": 32, "minecraft:raw_iron": 8, "minecraft:oak_planks": 64}

    # The bucket that the lava left in the furnace would keep the planks out.
    await run(control_server, "smelt", "raw_iron", 8)
    assert +workshop.held() == {"minecraft:iron_ingot": 40, "minecraft:bucket": 1, "minecraft:oak_planks": 56}


async def test_a_turtle_gives_up_on_furnaces_that_stand_still(control_server: ControlServer, turtle: FakeTurtle):
    without_coal = Furnace(stack("raw_copper", 64))
    turtle.answers = workshop = Workshop(
        turtle,
        {"minecraft:chest_0": chest(stack("raw_iron", 8), stack("coal", 1))},
        {"minecraft:furnace_0": without_coal},
    )
    reason = await failure_of(control_server, "smelt_soon", "raw_iron", 8)
    assert reason == "every furnace on the network stands still with something else in it"
    assert workshop.held() == {"minecraft:raw_iron": 8, "minecraft:coal": 1}

    workshop.furnaces["minecraft:furnace_0"] = Furnace()
    reason = await failure_of(control_server, "smelt_soon", "raw_iron", 9)
    assert reason == "the storage has fewer than 2 minecraft:coal for the furnace"
    assert workshop.furnaces["minecraft:furnace_0"].slots == [None] * 3


async def test_a_job_tells_what_somebody_took_out_of_its_furnace(control_server: ControlServer, turtle: FakeTurtle):
    furnace = Furnace(seconds=0.2)
    turtle.answers = workshop = Workshop(
        turtle, {"minecraft:chest_0": chest(stack("raw_iron", 20), stack("coal", 3))}, {"minecraft:furnace_0": furnace}
    )
    job = asyncio.create_task(run(control_server, "smelt", "raw_iron", 20))
    async with asyncio.timeout(20):
        while furnace.slots[OUTPUT] is None:
            await asyncio.sleep(0.01)
    furnace.slots[INPUT] = None
    told = await job
    made = workshop.held()["minecraft:iron_ingot"]
    assert 0 < made < 20
    assert told == f"{made} of 20 came out, and someone else took the rest from the furnaces"
