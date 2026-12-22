"""What a turtle may do with an automata core, and the script that clicks with one, on a pretend turtle."""

from typing import Any

import pytest

from server.messages import AHEAD, Place, Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import CHEST, LAVA, OIL, PLANKS, STONE, TRAPDOOR, block

CORE = "advancedperipherals:weak_automata_core"
CLOSED = TRAPDOOR | {"state": {"open": False, "half": "bottom"}}
OPEN = TRAPDOOR | {"state": {"open": True, "half": "bottom"}}
MODEM = block("computercraft:wired_modem_full") | {"state": {"modem": False, "peripheral": False}}
DOOR = block("minecraft:oak_door", "minecraft:doors")
DOWN = '{"pitch": 90}'


class Core:
    """Stands in for the core on a turtle's right side, which reaches 4 blocks and past whatever leaves a gap."""

    def __init__(self, turtle: FakeTurtle):
        self.turtle = turtle
        self.resting = 0
        """How many of the next clicks come too early."""
        self.is_broken = False
        self.done: list[str] = []

    def obey(self, command: dict[str, Any]) -> dict[str, Any] | None:
        match command["action"], command["arguments"]:
            case "callPeripheral", ["right", method, *options]:
                return {"returned": self._call(method, *options)}
            case "callPeripheral", [_, "pushItems" | "turnOn" as method, *_]:
                self.done.append(method)
                return {"returned": [64]}
            case _:
                return self.turtle.obey(command)

    def _call(self, method: str, options: dict[str, float] | None = None) -> list[Any]:
        place, offset = self._target((options or {}).get("pitch", 0))
        there = self.turtle.blocks.get(place)
        if method == "lookAtBlock":
            return [there | offset] if there else [None, "No block find"]
        if method == "useOnBlock" and self.resting:
            self.resting -= 1
            return [None, "useOnBlock is on cooldown"]
        self.done.append(method)
        if method == "digBlock":
            return [self.turtle.blocks.pop(place, None) is not None, "block"]
        if method == "useOnBlock":
            state = dict(there["state"]) if there else {}
            toggled = {name: not state[name] for name in ("open", "peripheral") if name in state}
            if there is None or not toggled or self.is_broken:
                return [False, "PASS"]
            self.turtle.fuel -= 1
            self.turtle.blocks[place] = there | {"state": state | toggled}
            return [True, "CONSUME"]
        return [True]

    def _target(self, pitch: float) -> tuple[Place, dict[str, float]]:
        assert self.turtle.position
        x, y, z = self.turtle.position.place
        ahead = {0: AHEAD[self.turtle.position.facing], 90: (0, -1, 0), -90: (0, 1, 0)}[int(pitch)]
        for step in range(1, 5):
            place = x + step * ahead[0], y + step * ahead[1], z + step * ahead[2]
            there = self.turtle.blocks.get(place)
            is_in_the_way = there is not None and there.get("state", {}).get("open") is not bool(pitch)
            if is_in_the_way and there != LAVA:
                return place, {axis: way * (step - 0.5) for axis, way in zip("xyz", ahead, strict=True)}
        return (x, y - 9, z), {}


@pytest.fixture
async def core(control_server: ControlServer, turtle: FakeTurtle) -> Core:
    await turtle.leave()
    turtle.other_tool = CORE
    core = Core(turtle)
    turtle.answers = core.obey
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    await control_server.turtles("send", 7, "status")  # its answer tells what the turtle wears
    return core


async def see(control_server: ControlServer, turtle: FakeTurtle, blocks: dict[Place, dict[str, Any]]) -> None:
    """Puts blocks there that other turtles have seen."""
    other = FakeTurtle(control_server, 8)
    other.other_tool = "advancedperipherals:geo_scanner"
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 8, 0, 70, 0, "north")
    turtle.blocks |= blocks
    other.blocks = turtle.blocks
    assert (await control_server.turtles("send", 8, "scan")).exit_code == 0
    await other.leave()


async def call(control_server: ControlServer, *arguments: object) -> str:
    return (await control_server.turtles("send", 7, "callPeripheral", "right", *arguments)).text


async def test_a_core_digs_stone_and_the_map_shows_it_at_once(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    turtle.blocks[0, 64, -1] = STONE
    assert (await call(control_server, "digBlock")).startswith('true "block"')
    assert turtle.blocks == {}
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:air"


@pytest.mark.parametrize(
    ("blocks", "rules", "options", "reason"),
    [
        ({(0, 64, -1): CHEST}, "", [], "no turtle digs minecraft:chest, and there is one at 0 64 -1"),
        ({(0, 63, 0): CLOSED, (1, 63, 0): LAVA}, "", [DOWN], "minecraft:lava at 1 63 0 would run out"),
        ({(0, 64, -1): STONE}, "leave_alone = [[[0, 64, -1], [0, 64, -1]]]", [], "`leave_alone` in the config file"),
        ({(0, 64, -3): STONE}, "", [], "it points at minecraft:stone, which is not right ahead"),
        ({(0, 63, 0): OPEN, (0, 62, 0): STONE}, "", [DOWN], "it points at minecraft:stone, which is not right ahead"),
        ({}, "", [], "it points at nothing"),
    ],
    ids=["chest", "wall of lava", "left alone", "far away", "behind an open trapdoor", "nothing"],
)
async def test_a_core_digs_only_what_the_turtle_itself_may_dig(
    control_server: ControlServer,
    turtle: FakeTurtle,
    core: Core,
    blocks: dict[Place, dict[str, Any]],
    rules: str,
    options: list[str],
    reason: str,
):
    control_server.write_rules(rules)
    await see(control_server, turtle, blocks)
    assert reason in await call(control_server, "digBlock", *options)
    assert turtle.blocks == blocks
    assert core.done == []


async def test_a_core_does_not_dig_for_a_turtle_without_an_empty_slot(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    turtle.slots = [{"name": "minecraft:dirt", "count": 64}] * 16
    turtle.blocks[0, 64, -1] = STONE
    assert "has no empty slot left" in await call(control_server, "digBlock")
    assert turtle.blocks == {(0, 64, -1): STONE}


async def test_a_core_opens_a_trapdoor_and_the_map_shows_it_at_once(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    turtle.blocks[0, 63, 0] = CLOSED
    assert (await call(control_server, "useOnBlock", DOWN)).startswith('true "CONSUME"')
    assert turtle.blocks == {(0, 63, 0): OPEN}
    assert '"open": true' in (await control_server.turtles("block", 0, 63, 0)).text


@pytest.mark.parametrize(
    ("blocks", "reason"),
    [
        ({(0, 63, 0): CLOSED, (0, 63, -1): LAVA}, "minecraft:lava at 0 63 -1 would run out"),
        ({(0, 63, 0): CLOSED, (0, 63, -1): OIL}, "oritech:still_oil_block at 0 63 -1 would run out"),
        ({(0, 63, 0): CLOSED, (2, 63, 0): LAVA}, "minecraft:lava at 2 63 0 would run out"),
        (
            {(0, 63, 0): DOOR | {"state": {"open": False, "half": "upper"}}, (0, 62, -1): LAVA},
            "minecraft:lava at 0 62 -1 would run out",
        ),
        (
            {(0, 63, 0): block("some_mod:door") | {"state": {"open": False}}, (1, 63, 0): LAVA},
            "minecraft:lava at 1 63 0 would run out",
        ),
    ],
    ids=["lava", "oil", "lava across open space", "lava behind the other half of a door", "door without a tag"],
)
async def test_no_core_opens_what_holds_lava_in(
    control_server: ControlServer,
    turtle: FakeTurtle,
    core: Core,
    blocks: dict[Place, dict[str, Any]],
    reason: str,
):
    await see(control_server, turtle, blocks)
    refused = await call(control_server, "useOnBlock", DOWN)
    assert refused == f"no core clicks {blocks[0, 63, 0]['name']} at 0 63 0, since {reason}"
    assert turtle.blocks == blocks
    assert core.done == []


async def test_a_core_clicks_no_place_to_leave_alone_and_empties_no_lava(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    control_server.write_rules("leave_alone = [[[0, 64, -1], [0, 64, -1]]]")
    turtle.blocks = {(0, 64, -1): MODEM, (0, 63, 0): PLANKS}
    assert "`leave_alone` in the config file" in await call(control_server, "useOnBlock")

    turtle.slots[0] = {"name": "minecraft:lava_bucket", "count": 1}
    refused = await call(control_server, "useOnBlock", DOWN)
    assert refused == "no turtle empties minecraft:lava_bucket at 0 63 0, since there is minecraft:oak_planks"
    turtle.blocks = {(0, 61, 0): STONE}
    assert "which is not right ahead of the turtle, above it, or below it" in await call(
        control_server, "useOnBlock", DOWN
    )
    assert core.done == []


async def test_a_click_leaves_enough_fuel_to_get_home(control_server: ControlServer, turtle: FakeTurtle, core: Core):
    for _ in range(3):
        await control_server.turtles("send", 7, "up")
    turtle.blocks[0, 66, 0] = CLOSED
    turtle.fuel = 3
    await control_server.turtles("send", 7, "inspectDown")
    refused = await call(control_server, "useOnBlock", DOWN)
    assert refused.startswith("the click would leave turtle 7 with 2 fuel, and it needs ")
    assert core.done == []


@pytest.mark.parametrize("method", ["placeBlock", "collectItems", "warpToPoint", "feedSoul", "somethingNew"])
async def test_what_no_rule_covers_is_refused_by_its_name(control_server: ControlServer, core: Core, method: str):
    refused = await call(control_server, method)
    assert refused == f"no turtle calls {method} of its core, since no rule covers what that does"
    assert core.done == []


async def test_calls_that_are_no_dig_and_no_click_go_on(control_server: ControlServer, core: Core):
    assert (await call(control_server, "getConfiguration")).startswith("true")
    for name, method in (("minecraft:chest_0", "pushItems"), ("front", "turnOn"), ("left", "pushItems")):
        assert (await control_server.turtles("send", 7, "callPeripheral", name, method)).exit_code == 0
    assert core.done == ["getConfiguration", "pushItems", "turnOn", "pushItems"]


FLOOR = {(x, 62, z): STONE for x in range(-2, 7) for z in range(-6, 3)}


async def test_a_turtle_clicks_only_what_is_not_yet_as_wanted(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    turtle.blocks = FLOOR | {(2, 63, -2): CLOSED, (4, 63, -2): OPEN, (4, 63, -4): CLOSED}
    core.resting = 2
    clicked = await control_server.turtles(
        "run", 7, "click", "[[2,63,-2],[4,63,-2],[4,63,-4]]", '{"open": true}', "--wait"
    )
    assert clicked.text.endswith("clicked 2 blocks, and left 1 alone that were so already")
    assert turtle.blocks == FLOOR | dict.fromkeys([(2, 63, -2), (4, 63, -2), (4, 63, -4)], OPEN)
    assert core.done == ["useOnBlock"] * 2
    assert turtle.position is not None and turtle.position.place == (0, 64, 0)


async def test_a_turtle_switches_on_a_modem_from_beside_it_if_something_is_on_top(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    turtle.blocks = FLOOR | {(2, 64, -2): MODEM, (2, 65, -2): CHEST}
    clicked = await control_server.turtles("run", 7, "click", "[[2,64,-2]]", '{"peripheral": true}', "--wait")
    assert clicked.exit_code == 0, clicked.text
    assert turtle.blocks[2, 64, -2]["state"] == {"modem": False, "peripheral": True}


async def test_a_click_that_changes_nothing_fails_the_job(
    control_server: ControlServer, turtle: FakeTurtle, core: Core
):
    async def clicked() -> str:
        return (await control_server.turtles("run", 7, "click", "[[2,63,-2]]", '{"open": true}', "--wait")).text

    turtle.blocks = FLOOR | {(2, 63, -2): CLOSED}
    core.is_broken = True
    assert (await clicked()).endswith(
        "a click left minecraft:copper_trapdoor {'open': False, 'half': 'bottom'} at 2 63 -2"
    )
    turtle.blocks[2, 63, -2] = STONE
    assert (await clicked()).endswith("minecraft:stone {} at 2 63 -2 has no open in its state")


async def test_a_turtle_without_a_core_clicks_nothing(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    failed = await control_server.turtles("run", 7, "click", "[[2,63,-2]]", '{"open": true}', "--wait")
    assert failed.text.endswith("the turtle has to wear an automata core, which `put_on` puts on")
    assert turtle.position == Position(0, 64, 0, "north")
