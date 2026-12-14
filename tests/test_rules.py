"""The rules in the config file, which hold as soon as they are written down, and the places that turtles leave alone."""

import pytest

from server.messages import Place, Position
from tests.conftest import SCANNER, ControlServer, FakeTurtle
from tests.test_digging import STONE

A_WALL = "leave_alone = [[[3, 68, -2], [-3, 60, -2]]]"
WHY_NOT = "since `leave_alone` in the config file covers that place"


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    await control_server.turtles("position", 7, 0, 64, 0, "north")


async def test_a_wrong_config_file_leaves_the_rules_as_they_were_and_every_command_says_so(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks = {(0, 64, -1): STONE}
    control_server.write_rules("dig_in_chunks = [[[5, 5], [5, 5]]]")
    refused = "no turtle digs at 0 64 -1, since `dig_in_chunks` in the config file leaves that chunk out"
    assert (await control_server.turtles("send", 7, "dig")).text == refused

    config = control_server.home / "config.toml"
    for wrong, problem in {
        "dig_in_chunks = [[[0, -1]": "Unclosed array",
        "dig_in_chunk = [[[0, -1], [0, -1]]]": "Object contains unknown field `dig_in_chunk`",
    }.items():
        control_server.write_rules(wrong)
        told, *rest = (await control_server.turtles("send", 7, "dig")).text.splitlines()
        assert told.startswith(f"{config} is wrong: {problem}")
        assert rest == ["Until that is right, the control server goes by the rules from before.", refused]

    control_server.write_rules("dig_in_chunks = [[[0, -1], [0, -1]]]")
    assert (await control_server.turtles("send", 7, "dig")).exit_code == 0


@pytest.mark.parametrize(
    ("box", "actions"),
    [
        ([[0, 64, -1], [0, 64, -1]], ("forward", "dig", "place", "drop", "suck", "attack")),
        ([[9, 70, 9], [-9, 65, -9]], ("up", "digUp", "placeUp", "dropUp", "suckUp", "attackUp")),
        ([[-9, 1, -9], [9, 63, 9]], ("down", "digDown", "placeDown", "dropDown", "suckDown", "attackDown")),
        ([[0, 64, 1], [0, 64, 5]], ("back",)),
    ],
)
async def test_no_turtle_touches_a_place_to_leave_alone(
    control_server: ControlServer, turtle: FakeTurtle, box: list[Place], actions: tuple[str, ...]
):
    for (x, y, z), action in {(0, 64, -1): "dig", (0, 65, 0): "digUp", (0, 63, 0): "digDown"}.items():
        if action in actions:
            turtle.blocks[x, y, z] = STONE
    control_server.write_rules(f"leave_alone = [{box}]")
    for action in actions:
        refused = await control_server.turtles("send", 7, action)
        assert (refused.text.endswith(WHY_NOT), refused.exit_code) == (True, 1), (action, refused.text)
    assert not any(command["action"] in actions for command in turtle.seen)
    for action in ("turnLeft", "inspect"):
        assert "no turtle" not in (await control_server.turtles("send", 7, action)).text


async def test_a_turtle_goes_around_a_place_to_leave_alone(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_rules(A_WALL)
    been: list[Place] = []

    def remember(command: dict[str, object]) -> dict[str, object] | None:
        answer = turtle.obey(command)
        if turtle.position:
            been.append(turtle.position.place)
        return answer

    turtle.answers = remember
    gone = await control_server.turtles("run", 7, "go_to", 0, 64, -5, "dig=true", "--wait")
    assert gone.exit_code == 0, gone.text
    assert turtle.position and turtle.position.place == (0, 64, -5)
    assert not any(z == -2 and abs(x) <= 3 and 60 <= y <= 68 for x, y, z in been)

    refused = await control_server.turtles("run", 7, "go_to", 1, 64, -2, "--wait")
    assert refused.text.endswith(f"no turtle touches anything at 1 64 -2, {WHY_NOT}")


async def test_a_turtle_that_stands_where_turtles_leave_everything_alone_gets_out(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_rules("leave_alone = [[[-2, 62, -2], [2, 66, 2]]]")
    assert (await control_server.turtles("run", 7, "go_to", 0, 64, -5, "--wait")).exit_code == 0
    assert turtle.position == Position(0, 64, -5, "north")
    assert (await control_server.turtles("run", 7, "go_home", "--wait")).text.endswith(WHY_NOT)


async def test_the_way_home_is_counted_around_a_place_to_leave_alone(control_server: ControlServer, turtle: FakeTurtle):
    await turtle.leave()
    turtle.other_tool = SCANNER
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    turtle.fuel = 12
    for action in ("scan", "forward", "forward", "forward"):
        assert (await control_server.turtles("send", 7, action)).exit_code == 0
    control_server.write_rules(A_WALL)
    refused = await control_server.turtles("send", 7, "forward")
    assert refused.text == "the move would leave turtle 7 with 8 fuel, and it needs 12 to get home from there"


async def test_a_plan_that_touches_such_a_place_is_refused_before_its_first_block(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.slots[0] = {"name": "minecraft:stone", "count": 64}
    control_server.write_rules("leave_alone = [[[4, 63, 0], [4, 63, 0]]]")
    refused = await control_server.turtles("run", 7, "fill", "minecraft:stone", 1, 63, 0, 5, 63, 0, "--wait")
    assert refused.text.endswith(f"no turtle touches anything at 4 63 0, {WHY_NOT}")
    assert turtle.blocks == {}

    control_server.write_rules("leave_alone = [[[6, 63, 0], [6, 70, 0]]]")
    built = await control_server.turtles("run", 7, "fill", "minecraft:stone", 1, 63, 0, 5, 63, 0, "--wait")
    assert built.exit_code == 0, built.text
    assert set(turtle.blocks) == {(x, 63, 0) for x in range(1, 6)}


async def test_one_command_shows_the_rules_that_hold(control_server: ControlServer):
    control_server.write_rules(f"dig_in_chunks = [[[-1, 0], [0, 1]], [[5, 5], [5, 5]]]\n{A_WALL}")
    assert (await control_server.turtles("base")).text.splitlines()[-2:] == [
        "turtles dig only in the chunks -1 0 to 0 1, 5 5 to 5 5",
        "no turtle touches anything from 3 68 -2 to -3 60 -2",
    ]
