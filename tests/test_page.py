import asyncio
import contextlib
import json
import sqlite3
import time
from collections import Counter
from itertools import pairwise
from typing import Any

import aiohttp
import pytest

from tests.conftest import Command, ControlServer, FakeTurtle, News
from tests.test_storage import Network

STONE = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
LOG = {"name": "minecraft:oak_log", "state": {"axis": "x"}, "tags": {}}

TRY_IT = """
from scripts.gives_up import gives_up
from server.goals import job

def try_it(turtle):
    yield job(gives_up)
"""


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


async def test_a_page_hears_of_the_jobs_and_goals_that_are_news(control_server: ControlServer, turtle: FakeTurtle):
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    control_server.write_script("tells", "def tells(turtle, text: str, places: list[int]):\n    return text\n")
    control_server.write_script("gives_up", "def gives_up(turtle):\n    turtle.up()\n    raise ValueError('no')\n")
    control_server.write_goal("try_it", TRY_IT)

    def told(news: News) -> list[tuple[str, str]]:
        jobs = [(job["script"], job["state"]) for job in news["ended"]["jobs"]]
        return jobs + [(goal["name"], goal["state"]) for goal in news["ended"]["goals"]]

    async with control_server.open_page() as page:
        assert told(page.everything) == []
        await control_server.turtles("run", 7, "tells", "one\ntwo", "[1,2]", "--wait")
        await control_server.turtles("run", 7, "tells", "two of them:\none\ntwo", "[]", "--wait")
        await control_server.turtles("goal", "try_it")
        heard: list[tuple[str, str]] = []
        async with asyncio.timeout(10):
            while ("gives_up", "failed") not in heard:
                heard += told(await page.read())
        # The goal gave the job a second try, and only that one is news.
        assert heard == [("gives_up", "failed")]
        await control_server.turtles("resume", 7)
        control_server.write_goal("try_it", "def try_it(turtle):\n    return iter(())\n")
        async with asyncio.timeout(10):
            while ("try_it", "done") not in heard:
                heard += told(await page.read())

    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        db.execute("UPDATE jobs SET started = started - 60 WHERE script = 'tells'")
    async with control_server.open_page() as page:
        assert sorted(told(page.everything)) == [("gives_up", "failed"), *[("tells", "done")] * 2, ("try_it", "done")]
        [last, first] = [job for job in page.everything["ended"]["jobs"] if job["state"] == "done"]
        assert (first["arguments"], first["report"]) == ({"text": "one\ntwo"}, "one")
        assert last["report"] == "two of them: one, two"


async def test_a_page_asks_what_the_base_stays_between(control_server: ControlServer):
    async def asked() -> tuple[int, str]:
        async with aiohttp.ClientSession() as client, client.get(f"{control_server.page}/base") as got:
            return got.status, await got.text()

    assert await asked() == (200, '{"area": null}')
    control_server.write_base("corners = [[23, -16], [-40, 47]]")
    assert await asked() == (200, '{"area": [-40, -16, 23, 47]}')
    control_server.write_base("corners = 3")
    status, problem = await asked()
    assert status == 500
    assert "base.toml is wrong" in problem


async def test_a_page_asks_what_the_storage_holds_and_held(control_server: ControlServer, turtle: FakeTurtle):
    async def asked(since: float) -> list[Any]:
        async with aiohttp.ClientSession() as client, client.get(f"{control_server.page}/storage?since={since}") as got:
            told = await got.json()
            return [*(told[when] and told[when]["counts"] for when in ("now", "before")), told["builds"]]

    assert await asked(0) == [None, None, []]
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    turtle.answers = network = Network(turtle, {}, system={"minecraft:coal": 7})
    await control_server.turtles("run", 7, "storage", "--wait")
    control_server.let_minutes_pass(30)
    network.system = Counter({"minecraft:coal": 2})
    await control_server.turtles("run", 7, "storage", "--wait")
    half_an_hour = time.time() - 600
    assert await asked(half_an_hour) == [{"minecraft:coal": 2}, {"minecraft:coal": 7}, []]

    # Of 20 stones, one is there already, and the two pieces of coal smelt only 16 of the others.
    turtle.blocks[0, 64, -1] = STONE
    await control_server.turtles("send", 7, "inspect")
    draft = await control_server.turtles("run", 7, "fill", "stone", 0, 64, -1, 0, 64, -20, "--preview")
    assert draft.exit_code == 0, draft.text
    [*_, [build]] = await asked(half_an_hour)
    assert (build["name"], build["arguments"]["block"]) == ("fill", "stone")
    assert build["needed"] == {"minecraft:stone": 19}
    assert build["to_gather"] == {"minecraft:cobblestone": 19, "minecraft:coal": 1}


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


BUSY = """
def busy(turtle):
    while True:
        sum(range(1000))
"""
CLIMB = """
def climb(turtle):
    while True:
        turtle.up()
        turtle.down()
"""


def add_turtle_with_commands(db: sqlite3.Connection, id: int, count: int) -> None:
    db.execute("INSERT INTO turtles (id, stopped) VALUES (?, 0)", (id,))
    rows = [(id, "up", "[]", number, '{"id": 1, "fuel": 9, "returned": [true]}') for number in range(count)]
    db.executemany("INSERT INTO commands (turtle, action, arguments, sent, result) VALUES (?, ?, ?, ?, ?)", rows)


async def test_a_page_that_opens_holds_up_no_turtle(control_server: ControlServer, turtle: FakeTurtle):
    many = 5000
    await turtle.leave()
    await control_server.stop()
    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        db.execute("BEGIN")
        for id in range(100, 110):
            add_turtle_with_commands(db, id, many)
        db.execute("INSERT INTO commands (turtle, action, arguments, sent) VALUES (100, 'down', '[]', 1)")
        db.execute("COMMIT")
    await control_server.start()
    control_server.write_script("busy", BUSY)
    control_server.write_script("climb", CLIMB)
    other = FakeTurtle(control_server, 8)
    for id, one in ((7, turtle), (8, other)):
        await one.connect()
        await control_server.wait_for(f"turtle {id}, online")
        await control_server.turtles("position", id, id, 64, 0, "north")
    came: list[float] = []

    def obey(command: Command) -> dict[str, Any] | None:
        came.append(time.monotonic())
        return turtle.obey(command)

    turtle.answers = obey
    await control_server.turtles("run", 8, "busy")
    await control_server.turtles("run", 7, "climb")
    opens = time.monotonic()
    async with control_server.open_page() as page:
        took = time.monotonic() - opens
        told_of = {known["id"]: known["commands"] for known in page.everything["turtles"]}
    await control_server.turtles("cancel", 8)
    await control_server.turtles("cancel", 7)
    await other.leave()
    # The one that never ended is left out, and the oldest comes first.
    assert [command["sent"] for command in told_of[100]] == list(range(1, many))
    assert [command["sent"] for command in told_of[109]] == list(range(many))
    assert max(after - before for before, after in pairwise(came)) < 1
    # Read one by one, each of the 50,000 commands would wait for the busy turtle, for half a minute in all.
    assert took < 5


async def test_a_page_hears_commands_as_they_are_in_the_log(control_server: ControlServer, turtle: FakeTurtle):
    odd: list[tuple[str, list[Any], dict[str, Any] | None, str | None]] = [
        (
            "callPeripheral",
            ["left", 'say "hi"', "Tür\\\n\t'", None, 1.5, {"ä": [None, ""]}],
            {"returned": [None, 'a "b"']},
            None,
        ),
        ("inspect", [], {"returned": [True, {"name": "a:b", "state": {"grün": "☃ 🐢", "text": "\u0000"}}]}, None),
        ("dig", [None], {"error": 'it\'s "broken"\\'}, None),
        ("up", [], None, 'no "answer" für 5 s'),
        ("down", [2**53 + 1, 0.1, 1e300, -0.0], {"returned": []}, None),
        ("forward", [], None, None),
    ]
    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        for number, (action, arguments, result, failure) in enumerate(odd):
            answer = result and json.dumps({"id": 1, "fuel": 9} | result, ensure_ascii=number % 2 == 0)
            db.execute(
                "INSERT INTO commands (turtle, action, arguments, sent, result, failure) VALUES (7, ?, ?, ?, ?, ?)",
                (
                    action,
                    json.dumps(arguments, ensure_ascii=number % 2 == 0),
                    1797916471.966123 + number,
                    answer,
                    failure,
                ),
            )
        logged = db.execute(
            "SELECT id, action, arguments, sent, result, failure FROM commands "
            "WHERE turtle = 7 AND (result IS NOT NULL OR failure IS NOT NULL) ORDER BY id"
        ).fetchall()

    async with control_server.open_page() as page:
        [known] = page.everything["turtles"]
    heard: list[tuple[Any, ...]] = [
        (one["id"], one["action"], one["arguments"], one["sent"], *(one["result"] or {}).items(), one["failure"])
        for one in known["commands"]
    ]
    assert heard == [
        (id, action, json.loads(arguments), sent, *json.loads(result or "{}").items(), failure)
        for id, action, arguments, sent, result, failure in logged
    ]
    assert len(heard) >= len(odd) - 1


async def test_a_page_misses_nothing_that_happens_while_it_opens(control_server: ControlServer, turtle: FakeTurtle):
    """The map says that there is stone everywhere, and the turtle finds open space wherever it goes."""
    await turtle.leave()
    await control_server.stop()
    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        db.execute("BEGIN")
        for id in range(1, 7):  # theirs are read first, and in the meantime turtle 7 goes on
            add_turtle_with_commands(db, id, 5000)
        db.execute("INSERT INTO blocks (name, tags) VALUES ('minecraft:stone', '{}')")
        db.execute(
            "WITH RECURSIVE n (i) AS (SELECT 0 UNION ALL SELECT i + 1 FROM n WHERE i < 499999) INSERT INTO map "
            "SELECT i % 100 - 50, 40 + i / 100 % 50, 50 - i / 5000, 'minecraft:stone', '{}', 0 FROM n"
        )
        db.execute("COMMIT")
    await control_server.start()
    turtle.fuel = 100_000
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    await control_server.turtles("position", 7, 0, 64, 40, "north")
    control_server.write_script("walk", "def walk(turtle):\n    while True:\n        turtle.forward()\n")
    held: dict[tuple[int, ...], tuple[str, Any]] = {}
    commands: list[int] = []

    def hear(news: News) -> None:
        for block in news["blocks"]:
            held.update({tuple(place): (block["name"], block["state"]) for place in block["places"]})
        commands.extend(command["id"] for known in news["turtles"] if known["id"] == 7 for command in known["commands"])

    await control_server.turtles("run", 7, "walk")
    async with control_server.open_page() as page:
        hear(page.everything)
        at_first = len(commands)
        await control_server.turtles("cancel", 7)
        await control_server.turtles("send", 7, "turnRight")
        actions: list[str] = []
        async with asyncio.timeout(10):
            while "turnRight" not in actions:
                news = await page.read()
                hear(news)
                actions += [command["action"] for known in news["turtles"] for command in known["commands"]]

    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db")) as db:
        rows = db.execute("SELECT x, y, z, block, state FROM map")
        known = {(x, y, z): (name, json.loads(state)) for x, y, z, name, state in rows}
        logged = [id for (id,) in db.execute("SELECT id FROM commands WHERE turtle = 7 ORDER BY id")]
    assert held == known
    assert commands == logged
    assert 0 < at_first < len(commands)
