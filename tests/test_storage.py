"""The storage at a turtle's home, and the scripts that use it, on a pretend turtle and pretend chests."""

import asyncio
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

import pytest

from server.messages import Position
from tests.conftest import Command, ControlServer, FakeTurtle
from tests.test_digging import block

HOME = Position(0, 64, 0, "north")

# So many kinds of block that the turtle's slots fill up again and again.
GROUND = {
    (x, y, z): block(f"minecraft:rock_{(7 * x + 3 * y + 5 * z) % 23}", "minecraft:mineable/pickaxe")
    for x in range(1, 16)
    for y in range(50, 64)
    for z in range(-14, 1)
}
MINE = ("strip_mine", "hill", "[60,55]")
BASE = """
[mines.hill]
corners = [[3, -11], [13, -2]]
top = 62
shafts = [[8, -6]]
"""

EMPTY, FULL = "minecraft:bucket", "minecraft:lava_bucket"

type Slots = list[dict[str, Any] | None]


def stack(name: str, count: int) -> dict[str, Any]:
    return {"name": f"minecraft:{name}", "count": count}


class Network:
    """What a wired modem at home gives the turtle. Give it to the turtle as its `answers`."""

    def __init__(
        self,
        turtle: FakeTurtle,
        containers: dict[str, Slots],
        room: int = 64,
        system: dict[str, int] | None = None,
        lava: dict[str, int] | None = None,
    ):
        self.containers = containers
        self.system = None if system is None else Counter(system)
        """What a Refined Storage system holds, if its bridge is on the network too."""
        self.lava = lava or {}
        """How many buckets of lava are in each tank on the network."""
        self.in_the_tanks: Counter[tuple[str, str]] = Counter()
        """How many of which bucket are in which tank."""
        self.system_room = 10_000
        self.system_has_power = True
        self.modem_is_on = True
        self.trash_can_takes = True
        self.thrown_away: Counter[str] = Counter()
        self._turtle = turtle
        self._room = room
        """How many items fit into one slot of a container."""

    def __call__(self, command: Command) -> dict[str, Any] | None:
        match command["action"], command["arguments"]:
            case "callPeripheral", [name, method, *arguments]:
                return self._call(name, method, arguments)
            case "countItems", ["rs_bridge_0", filters]:
                assert self.system is not None
                return {
                    "returned": [{name: self.system[name] for wanted in filters for name in self._matching(wanted)}]
                }
            case "getFuelLimit", []:
                return {"returned": [20000]}
            case "refuel", [_]:
                fuel = self._turtle.slots[self._turtle.selected]
                assert fuel
                is_lava = fuel["name"] == "minecraft:lava_bucket"
                self._turtle.fuel += 1000 if is_lava else 80 * fuel["count"]
                self._turtle.slots[self._turtle.selected] = stack("bucket", 1) if is_lava else None
                return {"returned": [True]}
            case _:
                return self._turtle.obey(command)

    def held(self) -> Counter[str]:
        counts: Counter[str] = Counter()
        for slots in self.containers.values():
            counts.update({held["name"]: 0 for held in slots if held})
            for held in filter(None, slots):
                counts[held["name"]] += held["count"]
        return counts

    def _call(self, name: str, method: str, arguments: list[Any]) -> dict[str, Any]:
        if self._turtle.position != HOME or name in ("bottom", "top"):
            return {"returned": [False, "No peripheral to call"]}
        if name == "front" or "liquid" in name:
            return {"error": f"No such method {method}"}  # a chest that is not on the network, or a tank
        if name == "back":
            if method == "getNamesRemote":
                bridge = ["rs_bridge_0"] if self.system is not None else []
                return {"returned": [[*self.containers, *bridge, *self.lava]]}
            return {"returned": ["turtle_0"] if self.modem_is_on else []}
        if name == "rs_bridge_0":
            return {"returned": [self._call_bridge(method, arguments)]}
        slots = self.containers[name]
        match method, arguments:
            case "list", []:
                last = max((slot for slot, held in enumerate(slots, 1) if held), default=0)
                return {"returned": [slots[:last] or {}]}
            case "size", []:
                return {"returned": [len(slots)]}
            case "pullItems", ["turtle_0", slot]:
                return {"returned": [self._pull(name, slot - 1)]}
            case "pushItems", ["turtle_0", slot, limit]:
                return {"returned": [self._push(slots, slot - 1, min(limit, 64))]}
            case _:
                raise AssertionError((name, method, arguments))

    def _matching(self, wanted: dict[str, str]) -> list[str]:
        assert self.system is not None
        return [name for name in self.system if wanted.get("name", name) == name]

    def _call_bridge(self, method: str, arguments: list[Any]) -> bool | int:
        assert self.system is not None
        match method, arguments:
            case "isOnline", []:
                return self.system_has_power
            case "getAvailableItemStorage", []:
                return self.system_room - self.system.total()
            case "exportItem", [tank, {"name": item, "count": 1}] if tank in self.lava:
                moved = min(1, self.system[item])
                self.system[item] -= moved
                self.in_the_tanks[tank, item] += moved
                return moved
            case "importItem", [tank, {"name": item, "count": 1}] if tank in self.lava:
                if self.in_the_tanks[tank, EMPTY] and not self.in_the_tanks[tank, FULL] and self.lava[tank]:
                    self.lava[tank] -= 1
                    self.in_the_tanks.update({(tank, EMPTY): -1, (tank, FULL): 1})
                moved = min(1, self.in_the_tanks[tank, item])
                self.in_the_tanks[tank, item] -= moved
                self.system[item] += moved
                return moved
            case "importItem", ["turtle_0", wanted]:
                slot: int = wanted["fromSlot"] - 1
                given = self._turtle.slots[slot]
                assert given
                moved = min(given["count"], self.system_room - self.system.total())
                self.system[given["name"]] += moved
                left = given["count"] - moved
                self._turtle.slots[slot] = {"name": given["name"], "count": left} if left else None
                return moved
            case "exportItem", ["turtle_0", wanted]:
                name, count, moved = wanted["name"], wanted["count"], 0
                while None in self._turtle.slots and (stack := min(64, count - moved, self.system[name])):
                    self._turtle.slots[self._turtle.slots.index(None)] = {"name": name, "count": stack}
                    self.system[name] -= stack
                    moved += stack
                self.system = +self.system
                return moved
            case _:
                raise AssertionError((method, arguments))

    def _pull(self, name: str, slot: int) -> int:
        given = self._turtle.slots[slot]
        assert given
        if "item_trash_can" in name:
            if not self.trash_can_takes:
                return 0
            self.thrown_away[given["name"]] += given["count"]
            self._turtle.slots[slot] = None
            return given["count"]
        slots, left = self.containers[name], given["count"]
        for index, held in enumerate(slots):
            if held is None or held["name"] == given["name"]:
                here = 0 if held is None else held["count"]
                moved = min(left, self._room - here)
                if moved:
                    slots[index] = {"name": given["name"], "count": here + moved}
                    left -= moved
        self._turtle.slots[slot] = {"name": given["name"], "count": left} if left else None
        return given["count"] - left

    def _push(self, slots: Slots, slot: int, limit: int) -> int:
        held = slots[slot]
        if held is None or None not in self._turtle.slots:
            return 0
        moved = min(limit, held["count"])
        self._turtle.slots[self._turtle.slots.index(None)] = {"name": held["name"], "count": moved}
        slots[slot] = {"name": held["name"], "count": held["count"] - moved} if held["count"] > moved else None
        return moved


def chest(*held: dict[str, Any], size: int = 27) -> Slots:
    return [*held, *[None] * (size - len(held))]


def carries(turtle: FakeTurtle, *held: dict[str, Any]) -> None:
    turtle.slots = [*held, *[None] * (16 - len(held))]


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)


async def run(control_server: ControlServer, *arguments: object) -> str:
    """Runs a script that has to work, and returns what it tells."""
    done = await control_server.turtles("run", 7, *arguments, "--wait")
    assert done.exit_code == 0, done.text
    return "\n".join(done.text.splitlines()[2:])


async def failure_of(control_server: ControlServer, *arguments: object) -> str:
    failed = await control_server.turtles("run", 7, *arguments, "--wait")
    assert failed.exit_code == 1, failed.text
    return failed.text.split("seconds: ")[-1]


async def test_a_turtle_puts_each_item_beside_more_of_it_and_throws_stone_away(
    control_server: ControlServer, turtle: FakeTurtle
):
    network = Network(
        turtle,
        {
            "minecraft:chest_0": chest(stack("dirt", 5)),
            "minecraft:chest_1": chest(stack("raw_iron", 60)),
            "minecraft:furnace_0": chest(size=3),
            "trashcans:item_trash_can_tile_0": chest(size=1),
            "trashcans:a_liquid_trash_can_tile_0": chest(size=1),
        },
    )
    turtle.answers = network
    turtle.fuel = 9000
    carries(turtle, stack("raw_iron", 10), stack("cobblestone", 64), stack("diorite", 3), stack("tuff", 7))
    await run(control_server, "put_away")

    assert turtle.slots == [None] * 16
    assert network.containers["minecraft:chest_1"][:2] == [stack("raw_iron", 64), stack("raw_iron", 6)]
    assert network.containers["minecraft:chest_0"][:2] == [stack("dirt", 5), stack("diorite", 3)]
    assert network.containers["minecraft:furnace_0"] == [None] * 3
    assert network.thrown_away == {"minecraft:cobblestone": 64, "minecraft:tuff": 7}


async def test_a_turtle_keeps_what_it_is_told_to(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest()})
    turtle.fuel = 9000
    carries(turtle, stack("spruce_log", 9), stack("bucket", 1), stack("spruce_sapling", 4))
    await run(control_server, "put_away", '["minecraft:bucket", "minecraft:spruce_sapling"]')
    assert turtle.slots[:3] == [None, stack("bucket", 1), stack("spruce_sapling", 4)]
    assert network.held() == {"minecraft:spruce_log": 9}


async def test_the_storage_takes_the_stone_that_no_trash_can_takes(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {"minecraft:barrel_0": chest()})
    turtle.fuel = 9000
    carries(turtle, stack("cobblestone", 64))
    await run(control_server, "put_away")
    assert network.held() == {"minecraft:cobblestone": 64}

    # A trash can can have a filter.
    network.containers["trashcans:item_trash_can_tile_0"] = chest(size=1)
    network.trash_can_takes = False
    carries(turtle, stack("cobblestone", 64))
    await run(control_server, "put_away")
    assert network.held() == {"minecraft:cobblestone": 128}
    assert turtle.slots == [None] * 16


async def test_a_turtle_burns_its_coal_and_takes_more_only_while_its_fuel_is_low(
    control_server: ControlServer, turtle: FakeTurtle
):
    network = Network(turtle, {"minecraft:chest_0": chest(stack("charcoal", 10), stack("coal", 64))})
    turtle.answers = network
    carries(turtle, stack("coal", 2))
    await run(control_server, "put_away")
    # It had 1,000, and burned 2 of its own, the 10 charcoal, and 13 coal.
    assert turtle.fuel == 1000 + 25 * 80
    assert network.held() == {"minecraft:coal": 64 - 13}

    await run(control_server, "put_away")
    assert network.held() == {"minecraft:coal": 64 - 13}


async def test_a_turtle_carries_on_when_another_one_takes_the_last_coal_first(
    control_server: ControlServer, turtle: FakeTurtle
):
    network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 5)), "minecraft:chest_1": chest()})

    def answer(command: Command) -> dict[str, Any] | None:
        answered = network(command)
        slots = network.containers["minecraft:chest_0"]
        if command["arguments"] == ["minecraft:chest_1", "list"] and slots[0] == stack("coal", 5):
            slots[0] = None
        return answered

    turtle.answers = answer
    carries(turtle, stack("diamond", 3))
    await run(control_server, "put_away")
    assert network.held() == {"minecraft:diamond": 3}


async def test_a_turtle_whose_storage_is_full_keeps_what_does_not_fit(
    control_server: ControlServer, turtle: FakeTurtle
):
    full = [stack("dirt", 64)] * 26
    turtle.answers = Network(turtle, {"minecraft:chest_0": [*full, stack("raw_iron", 60)]})
    carries(turtle, stack("raw_iron", 10), stack("diamond", 3))
    assert await failure_of(control_server, "put_away") == "the storage has no room left for minecraft:raw_iron"
    assert turtle.slots[:2] == [stack("raw_iron", 6), stack("diamond", 3)]


async def test_a_turtle_fetches_exactly_what_it_is_asked_for(control_server: ControlServer, turtle: FakeTurtle):
    network = Network(
        turtle,
        {
            "minecraft:chest_0": chest(stack("dirt", 64), stack("coal", 30)),
            "sophisticatedstorage:barrel_0": chest(stack("coal", 900), {"name": "create:cogwheel", "count": 5}),
        },
    )
    turtle.answers = network
    await run(control_server, "fetch", "coal", 200)
    assert sum(held["count"] for held in turtle.slots if held) == 200
    assert network.held()["minecraft:coal"] == 730

    await run(control_server, "fetch", "create:cogwheel", 5)
    assert {"name": "create:cogwheel", "count": 5} in turtle.slots


async def test_a_turtle_takes_nothing_when_there_is_too_little(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("diamond", 2))})
    reason = await failure_of(control_server, "fetch", "diamond", 3)
    assert reason == "the storage holds 2 minecraft:diamond, and not 3"
    assert turtle.slots == [None] * 16
    assert network.held() == {"minecraft:diamond": 2}


async def test_a_turtle_without_room_says_how_much_is_missing(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest(stack("diamond", 64), stack("diamond", 64))})
    turtle.slots = [stack("dirt", 64)] * 15 + [None]
    reason = await failure_of(control_server, "fetch", "diamond", 100)
    assert reason == "36 of 100 minecraft:diamond did not fit into the turtle, or were gone already"


async def test_the_storage_tells_what_it_holds_and_counts_a_double_chest_once(
    control_server: ControlServer, turtle: FakeTurtle
):
    double = chest(stack("coal", 64), stack("diamond", 3), size=54)
    single = chest(stack("raw_iron", 64))
    turtle.answers = Network(
        turtle,
        {
            # Modems touch both halves of the double chest, and the two single ones happen to hold the same.
            "minecraft:chest_0": double,
            "minecraft:chest_1": double,
            "minecraft:chest_2": single,
            "minecraft:chest_3": [*single],
            # No barrel is ever half of a bigger one.
            "sophisticatedstorage:barrel_0": chest(stack("emerald", 1), size=81),
            "sophisticatedstorage:barrel_1": chest(stack("emerald", 1), size=81),
        },
    )
    assert (await run(control_server, "storage")).splitlines() == [
        "128 minecraft:raw_iron",
        "64 minecraft:coal",
        "3 minecraft:diamond",
        "2 minecraft:emerald",
    ]


async def test_a_turtle_uses_the_refined_storage_system_on_its_network_and_no_chest_beside_it(
    control_server: ControlServer, turtle: FakeTurtle
):
    network = Network(
        turtle,
        {"minecraft:chest_0": chest(stack("dirt", 5)), "trashcans:item_trash_can_tile_0": chest(size=1)},
        system={"minecraft:coal": 100, "minecraft:raw_iron": 60},
    )
    turtle.answers = network
    carries(turtle, stack("raw_iron", 10), stack("tuff", 7), stack("bucket", 1), stack("coal", 1), stack("diorite", 3))
    await run(control_server, "put_away", '["minecraft:bucket"]')
    # It had 1,000 fuel, burned its own coal, and took 24 more.
    assert turtle.fuel == 1000 + 25 * 80
    assert [held for held in turtle.slots if held] == [stack("bucket", 1)]
    assert network.thrown_away == {"minecraft:tuff": 7}
    assert network.system == {"minecraft:coal": 76, "minecraft:raw_iron": 70, "minecraft:diorite": 3}
    assert network.containers["minecraft:chest_0"][0] == stack("dirt", 5)

    assert (await run(control_server, "storage")).splitlines() == [
        "76 minecraft:coal",
        "70 minecraft:raw_iron",
        "3 minecraft:diorite",
    ]
    await run(control_server, "fetch", "raw_iron", 68)
    assert sum(held["count"] for held in turtle.slots if held and held["name"] == "minecraft:raw_iron") == 68
    assert await failure_of(control_server, "fetch", "raw_iron", 3) == (
        "the storage holds 2 minecraft:raw_iron, and not 3"
    )
    assert network.system == {"minecraft:coal": 76, "minecraft:raw_iron": 2, "minecraft:diorite": 3}


async def test_a_turtle_says_when_the_system_is_full_or_has_no_power(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {}, system={"minecraft:dirt": 9_996})
    turtle.fuel = 9000
    carries(turtle, stack("raw_iron", 10), stack("diamond", 3))
    assert await failure_of(control_server, "put_away") == "the storage has no room left for minecraft:raw_iron"
    assert turtle.slots[:2] == [stack("raw_iron", 6), stack("diamond", 3)]

    network.system_has_power = False
    assert await failure_of(control_server, "put_away") == "the Refined Storage system has no power"


async def test_whoever_comes_home_counts_the_storage_for_everyone(control_server: ControlServer, turtle: FakeTurtle):
    nobody_yet = await control_server.turtles("storage")
    assert (nobody_yet.text, nobody_yet.exit_code) == ("no turtle has counted the storage yet", 1)

    turtle.answers = network = Network(turtle, {}, system={"minecraft:raw_iron": 60, "minecraft:raw_gold": 5})
    turtle.fuel = 9000
    await run(control_server, "put_away")
    first, *held = (await control_server.turtles("storage")).text.splitlines()
    assert re.fullmatch(r"turtle 7 counted 65 items at \S+, with room for 9935 more", first)
    assert held == ["60 minecraft:raw_iron", "5 minecraft:raw_gold"]
    assert (await control_server.turtles("storage", "raw_g")).text.splitlines()[1:] == ["5 minecraft:raw_gold"]

    control_server.let_minutes_pass(20)
    carries(turtle, stack("raw_iron", 10), stack("diamond", 3))
    network.system = Counter({"minecraft:raw_iron": 60})
    await run(control_server, "put_away")
    ten_minutes_ago = f"{datetime.now() - timedelta(minutes=10):%H:%M}"
    _, since, *changes = (await control_server.turtles("storage", "--since", ten_minutes_ago)).text.splitlines()
    assert re.fullmatch(r"since \S+:", since)
    assert changes == ["+10 minecraft:raw_iron, 70 now", "-5 minecraft:raw_gold, 0 now", "+3 minecraft:diamond, 3 now"]
    iron = await control_server.turtles("storage", "iron", "--since", ten_minutes_ago)
    assert iron.text.splitlines()[2:] == ["+10 minecraft:raw_iron, 70 now"]


async def test_a_storage_of_chests_is_counted_too(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest(stack("dirt", 5))})
    turtle.fuel = 9000
    carries(turtle, stack("raw_iron", 10))
    await run(control_server, "put_away")
    first, *held = (await control_server.turtles("storage")).text.splitlines()
    assert re.fullmatch(r"turtle 7 counted 15 items at \S+", first)
    assert held == ["10 minecraft:raw_iron", "5 minecraft:dirt"]


async def test_a_bridge_counts_everything_at_once_for_many_items(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {}, system={"minecraft:coal": 7, "minecraft:dirt": 5})
    control_server.write_script(
        "counts",
        "from scripts.storage import Storage\n\n\n"
        "def counts(turtle, items: list[str]) -> str:\n    return str(dict(Storage(turtle).counts(*items)))\n",
    )

    async def asks_for(*items: str) -> list[Any]:
        told = await run(control_server, "counts", json.dumps(items))
        assert told == "{'minecraft:coal': 7}"
        return [command["arguments"][1] for command in turtle.seen if command["action"] == "countItems"][-1]

    assert await asks_for("minecraft:coal", "a:b") == [{"name": "minecraft:coal"}, {"name": "a:b"}]
    assert await asks_for("minecraft:coal", "a:b", "a:c", "a:d") == [{}]


async def test_a_turtle_asks_first_for_the_modem_that_the_map_has(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest()})

    async def asked() -> list[str]:
        """The sides that the turtle tries before it finds its storage."""
        turtle.seen.clear()
        await run(control_server, "storage")
        return [command["arguments"][0] for command in turtle.seen if command["arguments"][1:] == ["getNameLocal"]]

    assert await asked() == ["bottom", "top", "front", "back"]
    turtle.blocks[0, 64, 1] = block("computercraft:wired_modem_full", "turtle-gambit:peripheral")
    for _ in range(4):
        await control_server.turtles("send", 7, "turnLeft")
    assert await asked() == ["back"]


async def test_an_empty_storage_says_so(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest()})
    assert await run(control_server, "storage") == "the storage is empty"


async def test_a_turtle_says_what_is_missing_at_its_home(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = network = Network(turtle, {"minecraft:furnace_0": chest(size=3)})
    assert await failure_of(control_server, "storage") == (
        "neither an RS Bridge nor a chest is on the wired network that touches the turtle"
    )
    network.modem_is_on = False
    assert "a right click turns it on" in await failure_of(control_server, "storage")

    # Away from home there is no modem, and none was ever put here either.
    await control_server.turtles("send", 7, "forward")
    await control_server.turtles("home", 7)
    assert await failure_of(control_server, "storage") == (
        "no wired modem touches the turtle at 0 64 -1, so it has no storage"
    )


async def test_a_modem_that_notices_the_turtle_late_is_asked_again(control_server: ControlServer, turtle: FakeTurtle):
    network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 3))})
    network.modem_is_on = False

    def notice_the_turtle_late(command: Command) -> dict[str, Any] | None:
        answer = network(command)
        network.modem_is_on = network.modem_is_on or command["arguments"] == ["back", "getNameLocal"]
        return answer

    turtle.answers = notice_the_turtle_late
    assert await run(control_server, "storage") == "3 minecraft:coal"


async def test_a_mine_brings_everything_home_and_lives_on_the_coal_there(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base(BASE)
    turtle.blocks = dict(GROUND)
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 640), size=108)}, room=1024)
    await control_server.turtles("goal", *MINE)
    await control_server.wait_for("running strip_mine")
    async with asyncio.timeout(60):
        while "2 jobs done, done at" not in (await control_server.turtles("goals")).text:
            await asyncio.sleep(0.1)

    assert turtle.position == HOME
    assert turtle.slots == [None] * 16
    dug = Counter(kept["name"] for place, kept in GROUND.items() if place not in turtle.blocks)
    stored = network.held()
    assert 0 < stored.pop("minecraft:coal") < 640
    assert len(dug) == 23
    assert stored == dug


async def test_a_mine_stops_at_home_when_its_fuel_is_low_and_the_coal_is_gone(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base(BASE)
    turtle.blocks = dict(GROUND)
    turtle.answers = Network(turtle, {"minecraft:chest_0": chest(size=108)}, room=1024)
    turtle.fuel = 300
    await control_server.turtles("goal", *MINE)
    await control_server.wait_for("needs help: the storage has no coal left, and going to ", seconds=60)
    assert turtle.position == HOME


async def test_a_goal_has_a_turtle_mine_every_height_whatever_cuts_it_off(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_base(BASE)
    turtle.blocks = dict(GROUND)
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 640), size=108)}, room=1024)
    turtle.seconds_per_command = 0.002
    await control_server.turtles("goal", *MINE)
    await control_server.wait_for("-?\\d+ 6\\d -\\d+ \\w+, fuel \\d+, running strip_mine")
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    turtle.seconds_per_command = 0
    await turtle.connect()

    async with asyncio.timeout(60):
        while "done at" not in (goals := (await control_server.turtles("goals")).text):
            assert "cannot go on" not in goals
            await asyncio.sleep(0.1)
    assert "cut off" in (await control_server.turtles("jobs")).text
    assert turtle.position == HOME
    dug = Counter(kept["name"] for place, kept in GROUND.items() if place not in turtle.blocks)
    stored = network.held()
    del stored["minecraft:coal"]
    assert stored == dug
