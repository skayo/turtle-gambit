"""The commands that show what turtles have seen, as a drawing or as a list."""

import pytest

from cli.drawing import drawn, key
from server.messages import Place
from tests.conftest import SCANNER, ControlServer, FakeTurtle
from tests.test_digging import STONE, block

LADDER = {"name": "minecraft:ladder", "state": {"facing": "east"}, "tags": {}}


def test_a_flat_box_is_drawn_from_above():
    there: dict[Place, str] = {(x, 64, z): "minecraft:air" for x in range(-1, 2) for z in (9, 10)}
    there |= {(-1, 64, 9): "minecraft:stone", (0, 64, 9): "minecraft:stone", (1, 64, 10): "minecraft:dirt"}
    del there[0, 64, 10]
    assert list(drawn(there, (-1, 64, 9), (1, 64, 10))) == [
        "height 64, with north at the top",
        "    -  ",
        "    101",
        " 9  AA.",
        "10  .?B",
    ]
    assert list(key(there, 6)) == [
        ".      2  minecraft:air",
        "A      2  minecraft:stone",
        "B      1  minecraft:dirt",
        "?      1  not seen yet",
    ]


def test_a_high_and_narrow_box_is_drawn_from_the_side():
    there: dict[Place, str] = {(5, y, z): "minecraft:water" for y in range(1, 4) for z in range(2)}
    there[5, 3, 1] = "turtle 7"
    assert list(drawn(there, (5, 1, 0), (5, 3, 1))) == ["x 5, seen from the west", "   01", "3  ~@", "2  ~~", "1  ~~"]
    from_the_south = {(z, y, x): name for (x, y, z), name in there.items()}
    assert next(drawn(from_the_south, (0, 1, 5), (1, 3, 5))) == "z 5, seen from the south"
    assert list(drawn({}, (0, 1, 0), (9, 2, 9))) == [
        "height 2, with north at the top: ? everywhere",
        "height 1, with north at the top: ? everywhere",
    ]


@pytest.fixture
async def sees(control_server: ControlServer, turtle: FakeTurtle) -> None:
    """The turtle has scanned a wall with a ladder, far from any other block."""
    await turtle.leave()
    turtle.other_tool = SCANNER
    turtle.blocks = {(x, y, -3): STONE for x in range(-2, 3) for y in range(64, 67)}
    turtle.blocks |= {(0, 65, -2): LADDER, (5, 64, 5): block("minecraft:smooth_stone_slab")}
    await turtle.connect()
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0


@pytest.mark.usefixtures("sees")
async def test_the_map_is_drawn_between_two_places(control_server: ControlServer):
    shown = await control_server.turtles("map", 2, 62, -3, -2, 66, 0)
    assert shown.text.splitlines() == [
        "z -3, seen from the south",
        "    --   ",
        "    21012",
        "66  AAAAA",
        "65  AAAAA",
        "64  AAAAA",
        "63  .....",
        "62  .....",
        "z -2, seen from the south",
        "    --   ",
        "    21012",
        "66  .....",
        "65  ..B..",
        "64  .....",
        "63  .....",
        "62  .....",
        "z -1, seen from the south: . everywhere",
        "z 0, seen from the south",
        "    --   ",
        "    21012",
        "66  .....",
        "65  .....",
        "64  ..@..",
        "63  .....",
        "62  .....",
        "",
        ".     83  minecraft:air",
        "A     15  minecraft:stone",
        "B      1  minecraft:ladder",
        "@      1  turtle 7",
    ]
    listed = await control_server.turtles("map", -1, 65, -3, 0, 65, 0, "--list")
    assert listed.text.splitlines() == [
        "-1 65 -3  minecraft:stone",
        "0 65 -3  minecraft:stone",
        '0 65 -2  minecraft:ladder {"facing": "east"}',
    ]
    large = (await control_server.turtles("map", -20, 50, -20, 20, 70, 20)).text.splitlines()
    assert large[0] == "a box of 35301 places is too large to draw, and this is what is in there:"
    assert "A     15  minecraft:stone" in large


@pytest.mark.usefixtures("sees")
async def test_blocks_are_found_by_a_word_in_their_name(control_server: ControlServer):
    found = await control_server.turtles("find", "stone", "--last", 2)
    assert found.text.splitlines() == [
        "15 minecraft:stone, between -2 64 -3 and 2 66 -3",
        "1 minecraft:smooth_stone_slab, between 5 64 5 and 5 64 5",
        "nearest to 0 64 0:",
        "  0 64 -3  minecraft:stone",
        "  -1 64 -3  minecraft:stone",
    ]
    near = await control_server.turtles("find", "stone", "--last", 1, "--near", 5, 70, 5)
    assert near.text.endswith("nearest to 5 70 5:\n  5 64 5  minecraft:smooth_stone_slab")
    none = await control_server.turtles("find", "diamond")
    assert (none.text, none.exit_code) == ("no turtle has seen a block with diamond in its name", 1)
