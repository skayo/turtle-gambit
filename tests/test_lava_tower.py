"""The script that builds a tower of lava, on a pretend turtle whose blocks and buckets do what the game does with them."""

from collections.abc import Callable
from typing import Any

import pytest

from server.messages import Place
from tests.conftest import NOTHING, WATER, Command, ControlServer, FakeTurtle
from tests.test_digging import LAVA, TRAPDOOR, block
from tests.test_storage import HOME, Network, chest, failure_of, run, stack

FOOT = 4, 64, -6
IN_THE_TOWER = 4, 67, -6
WALL = 4, 67, -7
BESIDE = 5, 64, -7

EXTRACTOR = {"name": "xycraft_machines:extractor", "count": 1}
PARTS = (
    stack("dripstone_block", 1),
    stack("copper_trapdoor", 8),
    stack("lava_bucket", 1),
    stack("cut_copper_slab", 1),
    EXTRACTOR,
    stack("cauldron", 1),
    stack("water_bucket", 1),
)
IN_BUCKETS = {"minecraft:lava_bucket": LAVA, "minecraft:water_bucket": WATER}
AS_BLOCKS = {
    "minecraft:copper_trapdoor": TRAPDOOR,
    "minecraft:dripstone_block": block("minecraft:dripstone_block", "minecraft:mineable/pickaxe"),
}

# The same script, which waits less for the Extractor.
QUICK = """
from scripts import lava_tower

def quick_tower(turtle, x: int, y: int, z: int, dripstones: int):
    lava_tower.BETWEEN_LOOKS = 0.05
    return lava_tower.lava_tower(turtle, x, y, z, dripstones=dripstones)
"""


class Game(Network):
    """The pretend chest at home, and what the game makes of the parts of a tower."""

    def __init__(self, turtle: FakeTurtle):
        super().__init__(turtle, {"minecraft:chest_0": chest(*PARTS)})
        self.extractor_faces = "up"
        self.poured: list[tuple[str, Place]] = []
        self.after: Callable[[Command], None] = lambda command: None
        """What someone else does once a command is done."""

    def __call__(self, command: Command) -> dict[str, Any] | None:
        answer = self._answer(command)
        self.after(command)
        return answer

    def _answer(self, command: Command) -> dict[str, Any] | None:
        turtle, action = self._turtle, command["action"]
        held = turtle.slots[turtle.selected]
        if action not in ("placeUp", "placeDown", "place") or held is None or turtle.position is None:
            self._extract()
            return super().__call__(command)
        side = {"placeUp": "up", "placeDown": "down", "place": "front"}[action]
        place = turtle.position.beside(side)  # pyright: ignore[reportArgumentType]
        if fluid := IN_BUCKETS.get(held["name"]):
            self.poured.append((held["name"], place))
            turtle.blocks[place] = fluid
            turtle.slots[turtle.selected] = stack("bucket", 1)
            return {"returned": [True]}
        if held["name"] == "minecraft:bucket":
            fluid = turtle.blocks.pop(place)
            turtle.slots[turtle.selected] = stack(fluid["name"].removeprefix("minecraft:") + "_bucket", 1)
            return {"returned": [True]}
        answer = super().__call__(command)
        if place in turtle.blocks and turtle.blocks[place] == {"name": held["name"]}:
            made = AS_BLOCKS.get(held["name"], block(held["name"]))
            state = {"direction": self.extractor_faces} if held["name"] == EXTRACTOR["name"] else {}
            turtle.blocks[place] = made | {"state": state}
        return answer

    def _extract(self) -> None:
        """Gives a turtle below an Extractor under water what that makes."""
        x, y, z = FOOT
        turtle = self._turtle
        there = turtle.blocks.get((x, y + 1, z), NOTHING)["name"], turtle.blocks.get(IN_THE_TOWER)
        if turtle.position and turtle.position.place == FOOT and there == (EXTRACTOR["name"], WATER):
            turtle.slots[turtle.slots.index(None)] = stack("pointed_dripstone", 1)

    def fluids(self) -> dict[Place, str]:
        fluids = LAVA["name"], WATER["name"]
        return {place: there["name"] for place, there in self._turtle.blocks.items() if there["name"] in fluids}


@pytest.fixture
async def game(control_server: ControlServer, turtle: FakeTurtle) -> Game:
    await control_server.turtles("position", 7, *HOME.place, HOME.facing)
    control_server.write_script("quick_tower", QUICK)
    turtle.answers = game = Game(turtle)
    return game


async def test_a_turtle_looks_at_every_wall_from_inside_before_it_pours(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    told = await run(control_server, "lava_tower", *FOOT)
    assert told == "the tower at 4 64 -6 stands, and the turtle saw no lava beside it"
    assert game.poured == [("minecraft:lava_bucket", IN_THE_TOWER)]
    assert game.fluids() == {IN_THE_TOWER: "minecraft:lava"}
    assert len(turtle.blocks) == 13
    assert +game.held() == {"minecraft:bucket": 1, "minecraft:water_bucket": 1}
    assert turtle.position == HOME

    # Started again, it only looks.
    await run(control_server, "lava_tower", *FOOT)
    assert len(game.poured) == 1


async def test_no_lava_goes_into_a_tower_whose_wall_someone_took_away(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    def take_one_away(command: Command) -> None:
        walls = [place for place, there in turtle.blocks.items() if there["name"] == TRAPDOOR["name"]]
        if len(walls) == 8:
            del turtle.blocks[WALL]

    game.after = take_one_away
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == (
        "nothing was poured at 4 67 -6, since there is minecraft:air at 4 67 -7 instead of minecraft:copper_trapdoor"
    )
    assert (game.poured, game.fluids()) == ([], {})
    assert game.held()["minecraft:lava_bucket"] == 1
    assert turtle.position == HOME


async def test_lava_that_only_flows_is_not_what_the_turtle_poured(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    def let_it_flow(command: Command) -> None:
        if IN_THE_TOWER in turtle.blocks:
            turtle.blocks[IN_THE_TOWER] = LAVA | {"state": {"level": 2}}

    game.after = let_it_flow
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == "there is minecraft:lava at 4 67 -6 with level=2 instead of 0"

    # The map has the lava that flows by now, and none is poured on top of it.
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == "the storage lacks 1 minecraft:lava_bucket"


async def test_an_extractor_that_faces_sideways_is_no_part_of_a_tower(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    game.extractor_faces = "north"
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == "there is xycraft_machines:extractor at 4 65 -6 with direction=north instead of up"


@pytest.mark.parametrize("place", [BESIDE, (5, 66, -5), (3, 67, -6)], ids=str)
async def test_a_tower_with_lava_beside_it_does_not_stand(
    control_server: ControlServer, turtle: FakeTurtle, game: Game, place: Place
):
    def let_it_run_out(command: Command) -> None:
        if (turtle.blocks.get(FOOT) or NOTHING)["name"] == "minecraft:cauldron":
            turtle.blocks[place] = LAVA | {"state": {"level": 4}}

    game.after = let_it_run_out
    x, y, z = place
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == f"lava is beside the tower at 4 64 -6: 1 minecraft:lava (one at {x} {y} {z})"


async def test_a_storage_that_gives_too_little_is_named(control_server: ControlServer, turtle: FakeTurtle, game: Game):
    def take_some(command: Command) -> None:
        # Another turtle is faster, once this one has counted what is there.
        if command["arguments"][1:2] == ["pushItems"]:
            slots = game.containers["minecraft:chest_0"]
            slots[1] = slots[1] and stack("copper_trapdoor", 5)

    game.after = take_some
    failure = await failure_of(control_server, "lava_tower", *FOOT)
    assert failure == "the storage gave 5 of 8 minecraft:copper_trapdoor"
    assert turtle.blocks == {}


async def test_a_turtle_makes_dripstones_out_of_water_before_it_pours_the_lava(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    await run(control_server, "quick_tower", *FOOT, 2)
    assert game.poured == [("minecraft:water_bucket", IN_THE_TOWER), ("minecraft:lava_bucket", IN_THE_TOWER)]
    assert game.held()["minecraft:pointed_dripstone"] >= 2
    assert game.fluids() == {IN_THE_TOWER: "minecraft:lava"}


async def test_no_lava_goes_into_water_that_did_not_come_out(
    control_server: ControlServer, turtle: FakeTurtle, game: Game
):
    def keep_the_water(command: Command) -> None:
        if game.poured and IN_THE_TOWER not in turtle.blocks:
            turtle.blocks[IN_THE_TOWER] = WATER

    game.after = keep_the_water
    failure = await failure_of(control_server, "quick_tower", *FOOT, 1)
    assert failure == "there is minecraft:water at 4 67 -6 instead of minecraft:air"
    assert game.fluids() == {IN_THE_TOWER: "minecraft:water"}
