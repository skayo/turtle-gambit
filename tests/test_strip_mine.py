"""The strip mine, on a pretend turtle over a small piece of ground."""

import re
from typing import Any

import pytest

from scripts.strip_mine import Area
from server.fleet import MOVES
from server.messages import Place, Position
from tests.conftest import SCANNER, ControlServer, FakeTurtle
from tests.test_digging import CHEST, IRON, STONE
from tests.test_previews import shown_digs
from tests.test_storage import Network, chest, stack

GROUND = {(x, y, z): STONE for x in range(16) for y in range(45, 62) for z in range(-14, 2)}
HOME = Position(0, 64, 0, "north")
AREA = (3, -12, 12, -2, 52)
BASE = """
[mines.hill]
corners = [[3, -12], [12, -2]]
top = 55
shafts = [[3, -12]]
"""

# One vein leads up and away from a tunnel, one lies below where the second strip starts, one in front of a tunnel's end,
# just outside the area, and one above the corridor between the two strips.
VEINS: list[Place] = [
    *[(3, 53, -7), (3, 54, -7), (4, 54, -7), (4, 55, -7), (4, 55, -8)],
    *[(9, 51, -12), (9, 50, -12)],
    *[(6, 52, -1), (6, 53, -1)],
    (7, 53, -12),
]


@pytest.fixture(autouse=True)
async def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """The storage at the turtle's home."""
    control_server.write_base(BASE)
    turtle.blocks = GROUND | dict.fromkeys(VEINS, IRON)
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64))})
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    return network


def dug(turtle: FakeTurtle) -> set[Place]:
    return set(GROUND) - set(turtle.blocks)


def mine() -> set[Place]:
    """The shaft, the tunnels, and the veins."""
    area = Area.between(*AREA)
    shaft: set[Place] = {(3, y, -12) for y in range(52, 62)}
    corridor: set[Place] = {(x, 52, -12) for x in range(3, 13)}
    return shaft | corridor | {place for strip in area.strips for place in area.tunnels(strip)} | set(VEINS)


def test_strips_lie_side_by_side_and_stay_inside_the_area():
    area = Area.between(20, 5, 0, 9, 12)
    assert [sorted({x for x, _, _ in area.tunnels(strip)}) for strip in area.strips] == [
        [0, 1, 2, 3],
        [6, 7, 8, 9],
        [12, 13, 14, 15],
        [18],
    ]
    assert {z for strip in area.strips for _, _, z in area.tunnels(strip)} == set(range(5, 10))
    assert Area.between(4, 4, 4, 4, 12).tunnels(0) == [(4, 12, 4)]


async def run(control_server: ControlServer, *area: int) -> str:
    done = await control_server.turtles("run", 7, "strip_mine", *area, "--wait")
    assert done.exit_code == 0, done.text
    return "\n".join(done.text.splitlines()[2:])


async def test_a_strip_mine_takes_the_ore_it_sees_and_brings_it_home(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    await run(control_server, *AREA)
    assert dug(turtle) == mine()
    assert turtle.position == HOME
    assert turtle.slots == [None] * 16
    assert network.held()["minecraft:iron_ore"] == len(VEINS)

    fuel = turtle.fuel
    await run(control_server, *AREA)
    assert turtle.fuel == fuel


async def test_the_map_shows_ahead_what_a_strip_mine_digs_besides_its_shaft_and_the_ore(
    control_server: ControlServer, turtle: FakeTurtle
):
    ahead = await shown_digs(control_server, "strip_mine", *AREA)
    await run(control_server, *AREA)
    assert ahead - dug(turtle) == set()
    assert dug(turtle) - ahead == {(3, y, -12) for y in range(53, 62)} | set(VEINS)


async def test_gravel_that_fell_into_a_tunnel_does_not_keep_the_turtle_from_home(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    gravel = {"name": "minecraft:gravel", "state": {}, "tags": {"minecraft:mineable/shovel": True}}
    at_the_last_tunnels_end = Position(9, 52, -11, "north")

    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        answer = network(command)
        if turtle.position == at_the_last_tunnels_end:
            turtle.blocks |= {(7, 52, -12): gravel, (5, 52, -12): gravel}
        return answer

    turtle.answers = obey
    await run(control_server, *AREA)
    assert gravel not in turtle.blocks.values()
    assert turtle.position == HOME


async def test_a_strip_mine_goes_around_a_chest(control_server: ControlServer, turtle: FakeTurtle):
    chests: list[Place] = [(3, 52, -9), (6, 52, -12), (6, 52, -11)]
    turtle.blocks |= dict.fromkeys(chests, CHEST)
    assert await run(control_server, *AREA) == "left there: 3 minecraft:chest (one at 6 52 -12)"
    assert mine() - dug(turtle) == set(chests)
    assert turtle.position == HOME

    # No turtle digs those, so the mine counts as done.
    fuel = turtle.fuel
    await run(control_server, *AREA)
    assert turtle.fuel == fuel


async def test_a_strip_mine_gets_past_a_chest_that_was_put_into_its_corridor(
    control_server: ControlServer, turtle: FakeTurtle
):
    x1, z1, _, z2, y = AREA
    await run(control_server, x1, z1, x1 + 5, z2, y)
    turtle.blocks[6, 52, -12] = CHEST
    await run(control_server, *AREA)
    assert turtle.blocks[6, 52, -12] == CHEST
    assert mine() - dug(turtle) == {(6, 52, -12)}


@pytest.mark.parametrize("somewhere", [(3, 52, -6), (4, 54, -7), (6, 52, -12)], ids=["tunnel", "vein", "corridor"])
async def test_a_strip_mine_gets_past_what_is_not_a_block(
    control_server: ControlServer, turtle: FakeTurtle, network: Network, somewhere: Place
):
    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        before = turtle.position
        if before is not None and command["action"] in MOVES:
            after = before.after(command["action"])
            if after.place == somewhere != before.place and somewhere not in turtle.blocks:
                return {"returned": [False, "Movement obstructed"]}
        return network(command)

    turtle.answers = obey
    await run(control_server, *AREA)
    tunnels = {place for strip in (0, 1) for place in Area.between(*AREA).tunnels(strip)}
    assert tunnels <= dug(turtle)
    assert turtle.position == HOME


async def test_rock_that_a_scanner_saw_is_dug_all_the_same(control_server: ControlServer, turtle: FakeTurtle):
    turtle.other_tool = SCANNER
    await control_server.turtles("run", 7, "go_to", 3, 54, -12, "dig=true", "--wait")
    await control_server.turtles("send", 7, "scan")
    assert (await control_server.turtles("block", 9, 52, -5)).text == "minecraft:stone"
    await run(control_server, *AREA)
    # It started in the shaft, and went from there to the tunnels without digging the shaft to its end.
    assert mine() - dug(turtle) <= {(3, 53, -12)}


async def test_mines_at_two_heights_share_a_shaft(control_server: ControlServer, turtle: FakeTurtle):
    *corners, height = AREA
    await run(control_server, *corners, height)
    await run(control_server, *corners, height - 6)
    assert {place for place in dug(turtle) if place[1] > 55} == {(3, y, -12) for y in range(56, 62)}
    assert dug(turtle) >= {(3, y, -12) for y in range(height - 6, 62)}


async def test_a_strip_mine_leaves_the_ore_above_its_mine(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_base(BASE.replace("top = 55", "top = 54"))
    await run(control_server, *AREA)
    assert mine() - dug(turtle) == {(4, 55, -7), (4, 55, -8)}


async def test_an_area_outside_of_any_mine_is_refused(control_server: ControlServer, turtle: FakeTurtle):
    for area in [(3, -12, 40, -2, 52), (3, -12, 12, -2, 56)]:
        refused = await control_server.turtles("run", 7, "strip_mine", *area, "--wait")
        assert re.search(r"no mine in \S+/base.toml holds 3 5\d -12 and \d+ 5\d -2$", refused.text)
    assert dug(turtle) == set()
    assert turtle.position == HOME


async def test_a_strip_mine_stops_at_a_claim_and_comes_home(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    def obey(command: dict[str, Any]) -> dict[str, Any] | None:
        claimed = turtle.position is not None and turtle.position.beside("front")[0] >= 6
        if command["action"] == "dig" and claimed:
            return {"returned": [False, "Cannot break protected block"]}
        return network(command)

    turtle.answers = obey
    stopped = await control_server.turtles("run", 7, "strip_mine", *AREA, "--wait")
    assert stopped.text.endswith("dig failed: Cannot break protected block")
    assert [command["action"] for command in turtle.seen].count("dig") < 30
    assert turtle.position == HOME
