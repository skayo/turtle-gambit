import asyncio
from collections.abc import AsyncIterator, Callable
from time import monotonic
from typing import Any

import aiohttp
import msgspec
import pytest

from server.fleet import MOVES
from server.messages import Place, Position
from tests.conftest import ControlServer

type Command = dict[str, Any]

FURNACE = {
    "name": "minecraft:furnace",
    "state": {"facing": "east", "lit": False},
    "tags": {"minecraft:mineable/pickaxe": True},
}


class FakeTurtle:
    """Speaks for a turtle program, in a world that is empty apart from `blocks`."""

    def __init__(self, server: ControlServer, id: int):
        self._server = server
        self._id = id
        self.blocks: dict[Place, dict[str, Any]] = {}
        self.position: Position | None = None
        self.fuel = 1000
        self.seen: list[Command] = []
        self.answers: Callable[[Command], dict[str, Any] | None] = self.obey

    def obey(self, command: Command) -> dict[str, Any] | None:
        action = command["action"]
        if action == "setPosition":
            self.position = Position(*command["arguments"])
        elif action in MOVES:
            assert self.position
            after = self.position.after(action)
            if after.place in self.blocks:
                return {"returned": [False, "Movement obstructed"]}
            self.fuel -= after.place != self.position.place
            self.position = after
            return {"returned": [True]}
        return {"returned": []}

    async def connect(self, token: str = ControlServer.token) -> None:
        self._client = aiohttp.ClientSession()
        try:
            self._socket = await self._client.ws_connect(
                f"{self._server.address}/turtles/{self._id}", headers={"Authorization": f"Bearer {token}"}
            )
        except aiohttp.WSServerHandshakeError:
            await self._client.close()
            raise
        self._running = asyncio.create_task(self._run())

    async def _run(self) -> None:
        async for message in self._socket:
            command = message.json()
            self.seen.append(command)
            answer = self.answers(command)
            if answer is not None:
                state = {"position": msgspec.to_builtins(self.position), "fuel": self.fuel}
                await self._socket.send_json({"id": command["id"], "seen": self._look(command)} | state | answer)

    def _look(self, command: Command) -> dict[str, Any]:
        return {side: self.blocks.get(self.position.beside(side)) for side in command.get("look", []) if self.position}

    async def leave(self) -> None:
        await self._socket.close()
        await self._client.close()

    @property
    def hung_up_on(self) -> bool:
        return self._running.done()


@pytest.fixture
async def turtle(control_server: ControlServer) -> AsyncIterator[FakeTurtle]:
    turtle = FakeTurtle(control_server, 7)
    await turtle.connect()
    await control_server.wait_for("turtle 7, online, no position yet, fuel 1000")
    yield turtle
    await turtle.leave()


async def test_a_command_changes_the_state_and_lands_in_the_log(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 120, 63, -40, "north")
    sent = await control_server.turtles("send", 7, "up")
    assert (sent.text, sent.exit_code) == ("true\nturtle 7, online, 120 64 -40 north, fuel 999", 0)
    shown = (await control_server.turtles("show", 7)).text
    assert shown.splitlines()[1].endswith("up: true")
    assert shown.splitlines()[2].endswith('setPosition 120 63 -40 "north": done')


async def test_arguments_reach_the_turtle_with_their_types(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("send", 7, "getItemDetail", 3, "true")
    await control_server.turtles("send", 7, "dig", "left")
    assert [command["arguments"] for command in turtle.seen if command["action"] != "status"] == [[3, True], ["left"]]


async def test_a_move_is_refused_until_the_position_is_set(control_server: ControlServer, turtle: FakeTurtle):
    sent = await control_server.turtles("send", 7, "up")
    assert sent.exit_code == 1
    assert "has no position yet" in sent.text
    assert "up" not in [command["action"] for command in turtle.seen]


async def test_what_a_turtle_sees_after_a_move_goes_on_the_map(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 120, 63, -40, "north")
    turtle.blocks[120, 64, -41] = FURNACE
    await control_server.turtles("send", 7, "up")
    await control_server.stop()
    await control_server.start()

    async def block(x: int, y: int, z: int) -> str:
        return (await control_server.turtles("block", x, y, z)).text

    assert await block(120, 64, -41) == 'minecraft:furnace {"facing": "east", "lit": false}'
    assert await block(120, 65, -40) == "minecraft:air"
    assert await block(120, 64, -40) == "minecraft:air"
    assert await block(121, 64, -40) == "no turtle has looked there"


async def test_what_a_turtle_inspects_goes_on_the_map(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 120, 63, -40, "north")
    turtle.answers = lambda command: {"returned": [True, FURNACE]}
    await control_server.turtles("send", 7, "inspectDown")
    assert "minecraft:furnace" in (await control_server.turtles("block", 120, 62, -40)).text
    turtle.answers = lambda command: {"returned": [False, "No block to inspect"]}
    await control_server.turtles("send", 7, "inspectDown")
    assert (await control_server.turtles("block", 120, 62, -40)).text == "minecraft:air"


async def test_home_is_where_the_position_was_first_set_until_another_is_picked(
    control_server: ControlServer, turtle: FakeTurtle
):
    async def home() -> str:
        return (await control_server.turtles("show", 7)).text.splitlines()[0].partition("home ")[2]

    await control_server.turtles("position", 7, 120, 63, -40, "north")
    await control_server.turtles("send", 7, "up")
    assert await home() == "120 63 -40 north"
    await control_server.turtles("home", 7)
    assert await home() == "120 64 -40 north"
    await control_server.stop()
    await control_server.start()
    assert await home() == "120 64 -40 north"


async def test_a_move_that_leaves_too_little_fuel_to_get_home_is_refused(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.fuel = 3
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    assert (await control_server.turtles("send", 7, "up")).exit_code == 0

    refused = await control_server.turtles("send", 7, "up")
    reason = "the move would leave turtle 7 with 1 fuel, and it needs 2 to get home from there"
    assert (refused.text, refused.exit_code) == (reason, 1)
    assert turtle.position == Position(0, 65, 0, "north")

    assert (await control_server.turtles("send", 7, "turnLeft")).exit_code == 0
    assert (await control_server.turtles("send", 7, "down")).exit_code == 0


async def test_the_way_home_is_counted_around_blocks(control_server: ControlServer, turtle: FakeTurtle):
    turtle.fuel = 7
    turtle.blocks[0, 64, -1] = FURNACE
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    for move in ("up", "forward", "forward"):
        assert (await control_server.turtles("send", 7, move)).exit_code == 0
    # Home is 2 blocks away in a straight line.
    refused = await control_server.turtles("send", 7, "down")
    assert refused.text == "the move would leave turtle 7 with 3 fuel, and it needs 4 to get home from there"


async def test_a_turtle_function_that_fails_exits_with_1(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: {"returned": [False, "Movement obstructed"]}
    sent = await control_server.turtles("send", 7, "dig")
    assert sent.text.startswith('false "Movement obstructed"')
    assert sent.exit_code == 1


async def test_a_false_answer_to_a_question_is_no_failure(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: {"returned": [False]}
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0


async def test_an_error_on_the_turtle_is_reported(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: {"error": "Slot number 99 out of range"}
    sent = await control_server.turtles("send", 7, "select", 99)
    assert (sent.text, sent.exit_code) == ("Slot number 99 out of range", 1)
    assert "Slot number 99 out of range" in (await control_server.turtles("show", 7)).text


async def test_an_unanswered_command_fails_at_its_limit_and_holds_up_no_other_turtle(
    control_server: ControlServer, turtle: FakeTurtle
):
    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    turtle.answers = lambda command: None

    began = monotonic()
    stuck = asyncio.create_task(control_server.turtles("send", 7, "detect", "--limit", 2))
    await asyncio.sleep(0.5)
    assert (await control_server.turtles("send", 8, "detect")).exit_code == 0
    assert not stuck.done()

    failed = await stuck
    assert (failed.text, failed.exit_code) == ("no answer within 2 seconds", 1)
    assert 2 <= monotonic() - began < 4
    await other.leave()


async def test_a_turtle_that_leaves_a_command_unanswered_starts_over(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: None
    await control_server.turtles("send", 7, "detect", "--limit", 0.5)
    await control_server.wait_for("turtle 7, offline")
    while not turtle.hung_up_on:
        await asyncio.sleep(0.01)

    await turtle.leave()
    turtle.answers = turtle.obey
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0


async def test_a_command_fails_at_once_when_the_connection_closes(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: None
    stuck = asyncio.create_task(control_server.turtles("send", 7, "detect"))
    while not any(command["action"] == "detect" for command in turtle.seen):
        await asyncio.sleep(0.01)
    await turtle.leave()
    failed = await asyncio.wait_for(stuck, 5)
    assert (failed.text, failed.exit_code) == ("the connection closed before the turtle answered", 1)


async def test_a_stopped_turtle_takes_no_commands_until_it_is_resumed(
    control_server: ControlServer, turtle: FakeTurtle
):
    assert "stopped" in (await control_server.turtles("stop", 7)).text
    refused = await control_server.turtles("send", 7, "detect")
    assert (refused.text, refused.exit_code) == ("turtle 7 is stopped", 1)
    assert "detect" not in [command["action"] for command in turtle.seen]

    await control_server.turtles("resume", 7)
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0


async def test_commands_waiting_in_line_are_refused_after_a_stop(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: None
    stuck = asyncio.create_task(control_server.turtles("send", 7, "detect", "--limit", 2))
    await asyncio.sleep(0.5)
    waiting = asyncio.create_task(control_server.turtles("send", 7, "detectUp"))
    await asyncio.sleep(0.5)
    await control_server.turtles("stop")
    await stuck
    assert (await waiting).text == "turtle 7 is stopped"
    assert "detectUp" not in [command["action"] for command in turtle.seen]


async def test_everything_known_survives_a_restart_of_the_control_server(
    control_server: ControlServer, turtle: FakeTurtle
):
    await control_server.turtles("position", 7, 120, 63, -40, "north")
    await control_server.turtles("stop", 7)
    await control_server.stop()
    await control_server.start()

    known = (await control_server.turtles("show", 7)).text
    assert "offline" in known
    assert "stopped, 120 63 -40 north, fuel 1000" in known
    assert 'setPosition 120 63 -40 "north": done' in known


async def test_a_wrong_token_is_refused(control_server: ControlServer):
    stranger = FakeTurtle(control_server, 9)
    with pytest.raises(aiohttp.WSServerHandshakeError, match="401"):
        await stranger.connect(token="wrong")
    assert "turtle 9" not in (await control_server.turtles("list")).text


async def test_a_second_turtle_with_the_same_id_is_refused(control_server: ControlServer, turtle: FakeTurtle):
    copy = FakeTurtle(control_server, 7)
    with pytest.raises(aiohttp.WSServerHandshakeError, match="409"):
        await copy.connect()
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0


async def test_a_turtle_whose_old_connection_is_dead_is_let_back_in(control_server: ControlServer, turtle: FakeTurtle):
    turtle.answers = lambda command: None
    returned = FakeTurtle(control_server, 7)
    await asyncio.wait_for(returned.connect(), 20)
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0
    await returned.leave()


async def test_the_installer_holds_the_address_it_came_from(control_server: ControlServer):
    line = (await control_server.turtles("install")).text
    assert line == f"wget run {control_server.address}/install {control_server.token}"
    async with aiohttp.ClientSession() as client, client.get(f"{control_server.address}/install") as response:
        assert f'ADDRESS = "{control_server.address}"' in await response.text()


async def test_a_turtle_that_never_connected_is_unknown(control_server: ControlServer):
    shown = await control_server.turtles("show", 12)
    assert (shown.text, shown.exit_code) == ("no turtle with the ID 12 has ever connected", 1)
