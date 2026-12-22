"""What a person asks for at a block of the page's map, and what an agent hears of it and of the place."""

import asyncio
import os
import re
import signal
from asyncio.subprocess import Process
from typing import Any

import aiohttp
import pytest

from tests.conftest import SCANNER, ControlServer, FakeTurtle
from tests.test_previews import RENOVATE

LAMP = "minecraft:glowstone"
NONE = "there is no new request"
WISH = "one of the lamps is too low"

# Puts a lamp in front of the turtle at a height, and turns it to where the next one goes.
POST = """
from scripts.go_to import go_to

def post(turtle, y: int):
    go_to(turtle, 0, y, 0)
    turtle.place()
    turtle.inspect()
    turtle.turnRight()
"""


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_script("post", POST)
    control_server.write_script("renovate", RENOVATE)
    turtle.slots[0] = {"name": LAMP, "count": 64}
    await control_server.turtles("position", 7, 0, 64, 0, "north")


async def ask(
    control_server: ControlServer,
    text: object = WISH,
    place: object = (0, 66, -1),
    headers: dict[str, str] | None = None,
) -> int:
    """Asks as the page does, and returns the status that comes back."""
    given = {"place": place, "text": text}
    own = headers or {"Origin": control_server.page}
    async with (
        aiohttp.ClientSession() as client,
        client.post(f"{control_server.page}/requests", json=given, headers=own) as told,
    ):
        return told.status


async def read(control_server: ControlServer, *arguments: object) -> str:
    told = await control_server.turtles("requests", *arguments)
    assert told.exit_code == 0, told.text
    return told.text


def wishes(output: str) -> list[str]:
    """What the person wrote in each request that was printed."""
    return re.findall(r"the person wrote (.*)", output)


class Following:
    """An agent that leaves `turtles requests --follow` running, and reads what comes out of its pipe."""

    def __init__(self, process: Process):
        self.process = process
        self.output = ""

    async def hears(self, count: int) -> list[str]:
        assert self.process.stdout
        async with asyncio.timeout(15):
            while len(wishes(self.output)) < count or not self.output.endswith("by then\n"):
                self.output += (await self.process.stdout.read(65536)).decode()
        return wishes(self.output)

    async def end(self) -> str:
        self.process.kill()
        rest, _ = await self.process.communicate()
        return self.output + rest.decode()


async def follow(control_server: ControlServer) -> Following:
    return Following(await control_server.begin_turtles("requests", "--follow"))


async def is_read(control_server: ControlServer) -> None:
    """Waits until every request on the page says that an agent has read it."""
    async with asyncio.timeout(10), control_server.open_page() as page:
        while not all(request["heard"] for request in page.requests):
            await page.read()


async def test_a_request_is_printed_once_and_again_by_its_number(control_server: ControlServer):
    assert await read(control_server) == NONE
    assert await ask(control_server) == 204
    first = await read(control_server)
    assert wishes(first) == [f'"{WISH}"']
    assert "request 1, about a place where no turtle had looked at 0 66 -1" in first
    assert await read(control_server) == NONE
    assert wishes(await read(control_server, 1)) == [f'"{WISH}"']
    assert (await control_server.turtles("requests", 2)).text == "there is no request 2"


async def test_an_agent_that_follows_hears_each_request_once_through_a_stop_and_a_crash(control_server: ControlServer):
    await ask(control_server, "sent while no command runs")
    agent = await follow(control_server)
    assert await agent.hears(1) == ['"sent while no command runs"']
    await ask(control_server, "sent while one runs")
    await agent.hears(2)
    await is_read(control_server)
    await ask(control_server, "sent right before a stop")
    await control_server.stop()
    await control_server.start()
    await agent.hears(3)
    await ask(control_server, "sent right before a crash")
    await control_server.crash()
    await control_server.start()
    await agent.hears(4)
    await is_read(control_server)
    await asyncio.sleep(1.5)  # it looks once a second
    assert wishes(await agent.end()) == [
        '"sent while no command runs"',
        '"sent while one runs"',
        '"sent right before a stop"',
        '"sent right before a crash"',
    ]
    assert await read(control_server) == NONE


async def test_an_agent_that_dies_loses_no_request(control_server: ControlServer):
    agent = await follow(control_server)
    os.kill(agent.process.pid, signal.SIGSTOP)  # it can no longer print, as if it had died right then
    await ask(control_server)
    await agent.end()
    assert wishes(await read(control_server)) == [f'"{WISH}"']


async def test_of_two_agents_that_follow_only_one_hears_each_request(control_server: ControlServer):
    texts = [f"wish {number}" for number in range(12)]
    for text in texts[:6]:
        await ask(control_server, text)
    agents = await asyncio.gather(follow(control_server), follow(control_server))
    for text in texts[6:]:
        await asyncio.gather(ask(control_server, text), asyncio.sleep(0.3))
    await is_read(control_server)
    told = [wish for agent in agents for wish in wishes(await agent.end())]
    assert sorted(told) == sorted(f'"{text}"' for text in texts)


async def test_a_request_that_another_command_reads_right_now_is_not_printed(control_server: ControlServer):
    await ask(control_server)
    to_server = aiohttp.UnixConnector(path=str(control_server.home / "control.sock"))
    async with aiohttp.ClientSession(connector=to_server) as client, client.post("http://local/requests/take") as taken:
        assert (await taken.json())["request"]["text"] == WISH
    assert await read(control_server) == "another command is reading one right now"
    await asyncio.sleep(5)  # the one that took it never says that it printed it
    assert wishes(await read(control_server)) == [f'"{WISH}"']


async def test_an_agent_can_start_to_follow_before_the_control_server_runs(control_server: ControlServer):
    await control_server.stop()
    agent = await follow(control_server)
    await asyncio.sleep(1)
    await control_server.start()
    await ask(control_server)
    assert await agent.hears(1) == [f'"{WISH}"']
    await agent.end()


async def test_blocks_of_one_kind_can_be_told_apart_by_height_and_by_who_placed_them(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks[-1, 65, 0] = {"name": LAMP}
    for _ in range(3):
        await control_server.turtles("run", 7, "post", 66, "--wait")
    await control_server.turtles("send", 7, "down")
    await control_server.turtles("send", 7, "inspect")
    await ask(control_server)
    output = await read(control_server)
    assert f"request 1, about {LAMP} at 0 66 -1: " in output
    assert re.search(rf"there now: {LAMP}, last seen [\d-]+ [\d:]+, placed by job 1\n", output)
    assert (
        f"  4 {LAMP}\n"
        "    at height 66: x 0 z -1 (job 1, the selected one), x 1 z 0 (job 2), x 0 z 1 (job 3)\n"
        "    at height 65: x -1 z 0 (no turtle)\n"
    ) in output
    assert re.search(r"job 1 on turtle 7, post y=66: placed 1, dug 0", output)
    assert "only the layer at x 0, seen from the west\n" in output
    assert re.search(r"\n66  \S{16}\*\S{16}\n", output)
    assert "`turtles map -16 58 -17 16 74 15`" in output


async def test_only_a_place_command_that_put_a_block_there_counts(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("send", 7, "place")
    turtle.answers = lambda command: {"returned": [True]}  # such as a bucket that the lamp takes
    await control_server.turtles("run", 7, "post", 64, "--wait")
    await ask(control_server, place=(0, 64, -1))
    assert "placed by turtle 7, with a single command\n" in await read(control_server)


async def test_a_block_that_changed_since_says_so(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("run", 7, "post", 66, "--wait")
    await ask(control_server)
    await control_server.turtles("send", 7, "turnLeft")
    await control_server.turtles("send", 7, "dig")
    output = await read(control_server)
    assert f"about {LAMP} at 0 66 -1" in output
    assert "there now: minecraft:air" in output
    assert "which is not what the page showed when they wrote, placed by no turtle" in output


async def test_a_person_can_ask_about_a_block_that_is_only_planned(control_server: ControlServer):
    await control_server.turtles("run", 7, "renovate", 4, "--preview")
    await ask(control_server, place=(1, 2, 3))
    output = await read(control_server)
    assert "about minecraft:lantern at 1 2 3, which was only planned there: " in output
    assert (
        "the page shows work there, not started: turtle 7, renovate x=4, "
        'and places minecraft:lantern {"hanging": true} right there'
    ) in output


async def test_the_places_that_the_base_file_names_are_told(control_server: ControlServer):
    control_server.write_base(
        "homes = [[0, 64, 0], [3, 64, 0], [90, 64, 0]]\n[mines.hill]\ncorners = [[-5, -5], [5, 5]]\ntop = 60\nshafts = [[0, 0]]\n"
    )
    await ask(control_server)
    output = await read(control_server)
    assert "it is above the mine hill, which goes up to height 60\n" in output
    assert "the nearest homes of turtles: 0 64 0 (turtle 7), 3 64 0 (free)\n" in output

    control_server.write_base("homes = 3")
    await ask(control_server)
    output = await read(control_server)
    assert wishes(output) == [f'"{WISH}"']
    assert "base.toml" in output


async def test_a_request_gives_the_command_that_looks_again_only_if_the_map_around_it_is_old(
    control_server: ControlServer, turtle: FakeTurtle
):
    async def told() -> str:
        """What the request says about the age of the map, and the command that it gives."""
        lines = (await read(control_server, 1)).splitlines()
        return "\n".join(lines[1 : next(number for number, line in enumerate(lines) if "there now" in line)])

    async def look_again() -> None:
        found = re.search(r"  `turtles (run 7 scan_around .* --wait)` does that", await told())
        assert found
        done = await control_server.turtles(*found[1].split())
        assert done.exit_code == 0, done.text

    await control_server.turtles("run", 7, "post", 66, "--wait")
    turtle.blocks[0, 67, -1] = {"name": "minecraft:stone", "state": {}, "tags": {}}
    turtle.blocks[0, 66, -1] = {"name": LAMP, "state": {}, "tags": {}}
    await ask(control_server)
    never = "the map around it can be out of date, since no turtle has looked at all of it yet"
    assert await told() == f"{never}, and no turtle with a Geo Scanner can look again now"

    turtle.other_tool = SCANNER
    await turtle.leave()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    assert (await told()).startswith(f"{never}, so before anything else, have a turtle look again:\n")
    commands = len(turtle.seen)
    await look_again()
    assert "scan" in [command["action"] for command in turtle.seen[commands:]]
    assert await told() == ""

    control_server.let_minutes_pass(4)
    assert await told() == ""
    control_server.let_minutes_pass(3)
    assert (await told()).startswith("the map around it can be out of date, since it is 7 minutes old, so before")
    await look_again()
    assert await told() == ""


async def test_a_turtle_looks_from_beside_a_block_with_something_high_above_it(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.blocks[0, 66, -1] = turtle.blocks[0, 72, -1] = {"name": LAMP, "state": {}, "tags": {}}
    turtle.other_tool = SCANNER
    await turtle.leave()
    await turtle.connect()
    await control_server.turtles("run", 7, "scan_around", 0, 65, 0, "--wait")
    control_server.let_minutes_pass(9)
    await ask(control_server)
    assert "`turtles run 7 scan_around 0 66 -1 --wait`" in await read(control_server)
    done = await control_server.turtles("run", 7, "scan_around", 0, 66, -1, "--wait")
    assert done.exit_code == 0, done.text
    assert "out of date" not in await read(control_server, 1)


async def test_a_request_names_the_nearest_idle_turtle_with_a_scanner(
    control_server: ControlServer, turtle: FakeTurtle
):
    others = {id: FakeTurtle(control_server, id) for id in (8, 9, 10)}
    for id, other in others.items():
        other.other_tool = SCANNER
        await other.connect()
        await control_server.wait_for(f"turtle {id}, online")
        await control_server.turtles("position", id, 10 * (id - 7), 64, 0, "north")
    await ask(control_server)
    assert "`turtles run 8 scan_around" in await read(control_server)
    others[8].seconds_per_command = 0.5
    await control_server.turtles("run", 8, "go_to", 10, 90, 0)
    assert "`turtles run 9 scan_around" in await read(control_server, 1)
    await control_server.turtles("stop", 9)
    assert "`turtles run 10 scan_around" in await read(control_server, 1)
    await others[10].leave()
    await control_server.wait_for("turtle 10, offline")
    assert "`turtles run 8 scan_around" in await read(control_server, 1)
    for id in (8, 9):
        await others[id].leave()


async def test_a_wish_cannot_pass_for_something_else(control_server: ControlServer):
    # An escape, one in a single character, a turned direction, and a line separator.
    await ask(control_server, 'x"\n12:00:00  request 2\x1b[2J \x9b2J \x7f \u202egnp \u2028 ü 🐢')
    [wish] = wishes(await read(control_server))
    assert wish == (r'"x\"\n12:00:00  request 2\u001b[2J \u009b2J \u007f \u202egnp \u2028 ü 🐢"')


async def test_the_page_hears_whether_a_request_was_read(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("run", 7, "post", 66, "--wait")
    commands = len(turtle.seen)

    async def heard(*states: bool) -> list[dict[str, Any]]:
        async with asyncio.timeout(10):
            while [request["heard"] for request in page.requests] != list(states):
                await page.read()
        return page.requests

    async with control_server.open_page() as page:
        await ask(control_server, " fix\nit ")
        told = {"id": 1, "place": [0, 66, -1], "block": LAMP, "text": "fix\nit", "heard": False}
        assert await heard(False) == [told]
        await read(control_server)
        await ask(control_server, place=(0, 90, 0))
        [first, second] = await heard(True, False)
        assert (first, second["block"]) == (told | {"heard": True}, None)
        async with control_server.open_page() as later:
            assert later.requests == page.requests
    assert len(turtle.seen) == commands  # asking starts nothing


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("", (0, 0, 0)),
        (" \n", (0, 0, 0)),
        ("x" * 2001, (0, 0, 0)),
        (None, (0, 0, 0)),
        ("x", (0, 0)),
        ("x", (0, 0.5, 0)),
        ("x", (0, 0, 10**12)),
    ],
)
async def test_the_control_server_refuses_what_the_page_never_sends(
    control_server: ControlServer, text: object, place: object
):
    assert await ask(control_server, text, place) == 400
    assert await read(control_server) == NONE


async def test_another_website_cannot_ask(control_server: ControlServer):
    for headers in (
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:3000"},
        {"Origin": "null"},
        {"Origin": "http://evil.example:8879", "Host": "evil.example:8879"},
    ):
        assert await ask(control_server, headers=headers) == 403, headers
    assert await read(control_server) == NONE
