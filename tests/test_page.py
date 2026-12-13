import asyncio
import json
import sqlite3

import aiohttp
import pytest

from tests.conftest import ControlServer, FakeTurtle

STONE = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
LOG = {"name": "minecraft:oak_log", "state": {"axis": "x"}, "tags": {}}


async def test_a_page_hears_everything_when_it_opens(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[0, 64, -1] = STONE
    turtle.blocks[1, 64, 0] = STONE
    turtle.blocks[0, 63, 0] = LOG
    await control_server.turtles("position", 7, 0, 64, 0, "west")
    await control_server.turtles("send", 7, "turnRight")
    await control_server.turtles("send", 7, "dig")
    await control_server.turtles("send", 7, "turnRight")
    await control_server.turtles("send", 7, "forward")
    await control_server.turtles("send", 7, "inspectDown")

    async with control_server.open_page() as page:
        [known] = page.everything["turtles"]
        assert known["position"] == {"x": 0, "y": 64, "z": 0, "facing": "east"}
        assert known["home"] == {"x": 0, "y": 64, "z": 0, "facing": "west"}
        assert (known["id"], known["fuel"], known["online"], known["stopped"]) == (7, 1000, True, False)
        assert known["job"] is None
        assert known["slots"] == [{"name": "minecraft:stone", "count": 1}, *[None] * 15]
        assert known["equipment"] == {"left": "minecraft:diamond_pickaxe", "right": None, "advanced": False}
        assert known["totals"] == {"moves": 0, "dug": 1, "placed": 0}
        assert [command["action"] for command in known["commands"]] == [
            "setPosition",
            "turnRight",
            "dig",
            "turnRight",
            "forward",
            "inspectDown",
        ]
        assert known["commands"][4]["result"]["returned"] == [False, "Movement obstructed"]

        places = {(block["name"], json.dumps(block["state"])): block["places"] for block in page.everything["blocks"]}
        assert places == {
            ("minecraft:air", "{}"): [[0, 64, -1], [0, 64, 0], [0, 65, 0]],
            ("minecraft:stone", "{}"): [[1, 64, 0]],
            ("minecraft:oak_log", '{"axis": "x"}'): [[0, 63, 0]],
        }


async def test_a_page_hears_of_a_move_in_one_piece(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[0, 65, -1] = STONE
    await control_server.turtles("position", 7, 0, 64, 0, "north")

    async with control_server.open_page() as page:
        await control_server.turtles("send", 7, "up")
        news = await page.read()

        [known] = news["turtles"]
        assert (known["position"]["y"], known["fuel"], known["totals"]["moves"]) == (65, 999, 1)
        assert [(command["action"], command["result"]["returned"]) for command in known["commands"]] == [("up", [True])]
        assert {(block["name"], *place) for block in news["blocks"] for place in block["places"]} == {
            ("minecraft:air", 0, 65, 0),
            ("minecraft:stone", 0, 65, -1),
            ("minecraft:air", 0, 66, 0),
            ("minecraft:air", 0, 64, 0),
        }


async def test_a_page_hears_why_a_command_failed(control_server: ControlServer, turtle: FakeTurtle):
    async with control_server.open_page() as page:
        turtle.answers = lambda command: None
        await control_server.turtles("send", 7, "detect", "--limit", 0.5)

        [known] = (await page.wait_for(online=False))["turtles"]
        assert [command["failure"] for command in known["commands"]] == ["no answer within 0.5 seconds"]


async def test_a_page_hears_when_a_turtle_comes_goes_and_is_stopped(control_server: ControlServer, turtle: FakeTurtle):
    async with control_server.open_page() as page:
        await control_server.turtles("stop", 7)
        await page.wait_for(stopped=True)
        await control_server.turtles("resume", 7)
        await page.wait_for(stopped=False)
        await turtle.leave()
        await page.wait_for(online=False)
        await turtle.connect()
        await page.wait_for(online=True)


async def test_a_page_hears_how_a_job_goes(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    control_server.write_script("rise", "def rise(turtle):\n    turtle.up()\n    raise ValueError('no way')\n")

    async with control_server.open_page() as page:
        await control_server.turtles("run", 7, "rise", "--wait")
        async with asyncio.timeout(10):
            states: list[str] = []
            while "failed" not in states:
                news = await page.read()
                states += [turtle["job"]["state"] for turtle in news["turtles"]]
        assert states[0] == "running"


async def test_the_control_server_stops_with_a_page_open(control_server: ControlServer, turtle: FakeTurtle):
    async with control_server.open_page():
        await control_server.stop()
        await control_server.start()


async def test_another_website_cannot_read_where_the_turtles_are(control_server: ControlServer):
    async with aiohttp.ClientSession() as client:
        for path in ("/live", "/"):
            async with client.get(control_server.page + path, headers={"Host": "evil.example:8879"}) as refused:
                assert refused.status == 403
        with pytest.raises(aiohttp.WSServerHandshakeError, match="403"):
            await client.ws_connect(f"{control_server.page}/live", origin="https://evil.example")


async def test_the_page_stops_a_turtle_and_lets_it_go_on(control_server: ControlServer, turtle: FakeTurtle):
    own = {"Origin": control_server.page}
    async with control_server.open_page() as page:
        assert await page_posts(control_server, "/turtles/7/stop", own) == 204
        await page.wait_for(stopped=True)
        assert (await control_server.turtles("send", 7, "detect")).text == "turtle 7 is stopped"

        assert await page_posts(control_server, "/turtles/7/resume", own) == 204
        await page.wait_for(stopped=False)
        assert (await control_server.turtles("send", 7, "detect")).exit_code == 0

    for control in ("stop", "resume"):
        assert await page_posts(control_server, f"/turtles/8/{control}", own) == 404


@pytest.mark.parametrize("control", ["stop", "resume"])
async def test_another_website_cannot_stop_or_resume_a_turtle(
    control_server: ControlServer, turtle: FakeTurtle, control: str
):
    if control == "resume":
        await control_server.turtles("stop", 7)
    before = (await control_server.turtles("list")).text
    for headers in (
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:3000"},
        {"Origin": "null"},
        {"Origin": "http://evil.example:8879", "Host": "evil.example:8879"},
    ):
        assert await page_posts(control_server, f"/turtles/7/{control}", headers) == 403, headers
    assert (await control_server.turtles("list")).text == before


async def page_posts(control_server: ControlServer, path: str, headers: dict[str, str]) -> int:
    async with aiohttp.ClientSession() as client, client.post(control_server.page + path, headers=headers) as answer:
        return answer.status


async def test_turtles_from_an_earlier_version_are_still_known(control_server: ControlServer):
    await control_server.stop()
    database = sqlite3.connect(control_server.home / "turtles.db", autocommit=True)
    database.executescript(
        """
        DROP TABLE turtles;
        CREATE TABLE turtles (id INTEGER PRIMARY KEY, position TEXT, fuel INTEGER, stopped INTEGER, last_seen REAL);
        INSERT INTO turtles VALUES (5, '{"x": 1, "y": 2, "z": 3, "facing": "west"}', 900, 0, 1000.0);
        """
    )
    database.close()
    await control_server.start()

    async with control_server.open_page() as page:
        [known] = page.everything["turtles"]
        assert known["position"] == {"x": 1, "y": 2, "z": 3, "facing": "west"}
        assert known["slots"] == []
        assert known["totals"] == {"moves": 0, "dug": 0, "placed": 0}
