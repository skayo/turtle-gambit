"""Scripts run as jobs, on a pretend turtle that answers as fast as it is asked."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

import aiohttp
import pytest

from server.messages import Position
from tests.conftest import ControlServer, FakeTurtle

STONE: dict[str, Any] = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}

CLIMB = """
def climb(turtle, height: int) -> None:
    for _ in range(height):
        turtle.up()
"""

# Finds out by itself how far it has to go, so it can start over anywhere.
RISE = """
from server.script import carries_on

@carries_on
def rise(turtle, to: int) -> None:
    while turtle.position.y < to:
        turtle.up()
"""

STUCK = """
from pathlib import Path

def stuck(turtle, file: str) -> None:
    try:
        while True:
            try:
                sum(range(50))
            except Exception:
                pass
    finally:
        Path(file).write_text("ended")
"""


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_script("climb", CLIMB)
    control_server.write_script("rise", RISE)
    await control_server.turtles("position", 7, 0, 64, 0, "north")


async def test_jobs_wait_in_line_until_the_one_before_is_done(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    first = await control_server.turtles("run", 7, "climb", 5)
    second = await control_server.turtles("run", 7, "climb", 2)
    assert re.search(r"climb height=5, running since \S+$", first.text)
    assert second.text.endswith("climb height=2, waiting")
    await control_server.wait_for(r"fuel 993, idle since \S+$")
    assert turtle.position == Position(0, 71, 0, "north")


async def test_jobs_behind_one_that_fails_are_dropped(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    turtle.blocks[0, 67, 0] = STONE
    await control_server.turtles("run", 7, "climb", 5)
    behind = await control_server.turtles("run", 7, "climb", 1, "--wait")
    assert behind.exit_code == 1
    assert "cancelled" in behind.text
    assert "up failed: Movement obstructed" in (await control_server.turtles("list")).text
    assert turtle.position == Position(0, 66, 0, "north")


async def test_a_stopped_job_carries_on_once_resumed(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "climb", 12)
    await asyncio.sleep(0.5)
    await control_server.turtles("stop", 7)
    await asyncio.sleep(0.2)
    stopped_at = turtle.position
    assert stopped_at is not None
    assert 64 < stopped_at.y < 76
    paused = (await control_server.turtles("list")).text
    assert f"stopped, 0 {stopped_at.y} 0 north" in paused
    assert "paused in climb height=12" in paused
    await asyncio.sleep(0.5)
    assert turtle.position == stopped_at

    await control_server.turtles("resume", 7)
    await control_server.wait_for("0 76 0 north, fuel 988, idle since")


@pytest.mark.parametrize("paused", [False, True])
async def test_a_cancelled_job_ends_and_leaves_the_turtle_free(
    control_server: ControlServer, turtle: FakeTurtle, paused: bool
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "climb", 100)
    waiting = await control_server.turtles("run", 7, "climb", 1)
    if paused:
        await control_server.turtles("stop", 7)
    cancelled = await control_server.turtles("cancel", 7)
    assert "climb height=100, cancelled" in cancelled.text
    await control_server.turtles("resume", 7)

    await asyncio.sleep(0.3)
    ended_at = turtle.position
    await asyncio.sleep(0.5)
    assert turtle.position == ended_at
    assert (await control_server.turtles("cancel", 7)).text == "turtle 7 has no job"
    [waiting_job] = re.findall(r"job \d+", waiting.text)
    assert re.search(f"{waiting_job} .*cancelled", (await control_server.turtles("jobs")).text)

    turtle.seconds_per_command = 0
    assert (await control_server.turtles("run", 7, "climb", 1, "--wait")).exit_code == 0
    assert not turtle.hung_up_on


async def test_waiting_for_jobs_tells_how_each_one_ended(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    control_server.write_script("tells", "def tells(turtle):\n    turtle.up()\n    return 'up\\nand away'\n")
    for script in (("tells",), ("climb", 3), ("climb", 1)):
        await control_server.turtles("run", 7, *script)
    waited = await control_server.turtles("wait", 3, 1)
    assert waited.exit_code == 0
    assert re.fullmatch(
        "job 1 on turtle 7, tells, done after .* seconds\nup\nand away\n"
        "job 3 on turtle 7, climb height=1, done after .* seconds",
        waited.text,
    )

    turtle.blocks[0, 79, 0] = STONE
    await control_server.turtles("run", 7, "climb", 20)
    await control_server.turtles("run", 7, "climb", 1)
    waited = await control_server.turtles("wait")
    assert waited.exit_code == 1
    assert re.search("^job 4 .* failed after .*: up failed: Movement obstructed$", waited.text, re.MULTILINE)
    assert re.search("^job 5 .* cancelled$", waited.text, re.MULTILINE)
    assert (await control_server.turtles("wait", "--turtles", 7)).text == ""
    assert (await control_server.turtles("wait", 9)).text == "there is no such job 9"


async def test_jobs_are_picked_by_number_turtle_script_state_and_time(
    control_server: ControlServer, turtle: FakeTurtle
):
    long = "x" * 200
    control_server.write_script("tells", "def tells(turtle, text: str):\n    return text + '\\nand more'\n")
    turtle.blocks[0, 66, 0] = STONE
    for script in (("tells", long), ("climb", 1), ("climb", 1)):
        await control_server.turtles("run", 7, *script, "--wait")

    async def shown(*choice: object) -> list[int]:
        jobs = (await control_server.turtles("jobs", *choice)).text
        return [int(number) for number in re.findall(r"^\S+ +job (\d+) on turtle", jobs, re.MULTILINE)]

    assert await shown() == [3, 2, 1]
    assert await shown("--last", 2) == [3, 2]
    assert await shown("--scripts", "climb") == [3, 2]
    assert await shown("--failed") == [3]
    assert await shown("--running") == await shown("--turtles", 8) == []
    assert await shown(1, 3) == [3, 1]
    control_server.let_minutes_pass(10)
    await control_server.turtles("run", 7, "climb", 0, "--wait")
    five_minutes_ago = f"{datetime.now() - timedelta(minutes=5):%H:%M}"
    assert await shown("--since", five_minutes_ago) == [4]

    in_the_list = (await control_server.turtles("jobs", "--scripts", "tells")).text
    assert in_the_list.count("x" * 100) == 1
    assert "\n" not in in_the_list
    by_number = (await control_server.turtles("jobs", 1)).text
    assert by_number.count(long) == 2
    assert by_number.endswith("\nand more")


async def test_a_turtles_last_commands_are_shown_as_far_back_as_asked(
    control_server: ControlServer, turtle: FakeTurtle
):
    await control_server.turtles("run", 7, "climb", 30, "--wait")
    assert (await control_server.turtles("show", 7)).text.count("  up: true") == 10
    assert (await control_server.turtles("show", 7, "--last", 25)).text.count("  up: true") == 25


async def test_an_older_command_line_tool_gets_along_with_the_control_server(control_server: ControlServer):
    """Another checkout can have one that does not say how many commands or jobs it wants to see."""
    await control_server.turtles("run", 7, "climb", 12, "--wait")
    to_server = aiohttp.UnixConnector(path=str(control_server.home / "control.sock"))
    async with aiohttp.ClientSession("http://control-server", connector=to_server) as older:
        for _ in range(20):
            async with older.post("/turtles/7/jobs", json={"script": "rise", "arguments": [0]}) as started:
                assert started.status == 200
        async with older.get("/turtles/7") as shown:
            assert len((await shown.json())["last_commands"]) == 10
        async with older.get("/jobs") as listed:
            assert len(await listed.json()) == 20


async def test_the_job_after_a_cancelled_one_knows_where_its_last_move_took_the_turtle(
    control_server: ControlServer, turtle: FakeTurtle
):
    stands_still = "def stands_still(turtle):\n    before = turtle.position\n    turtle.inspect()\n"
    control_server.write_script("stands_still", stands_still + "    return str(before == turtle.position)\n")
    turtle.seconds_per_command = 1
    await control_server.turtles("run", 7, "climb", 100)
    # It has just set out for the next place.
    await control_server.wait_for("0 65 0 .*running climb")
    await control_server.turtles("cancel", 7)
    told = await control_server.turtles("run", 7, "stands_still", "--wait")
    assert turtle.position == Position(0, 66, 0, "north")
    assert told.text.endswith("\nTrue")


async def test_a_script_that_never_returns_holds_up_nothing_and_can_be_cancelled(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script("stuck", STUCK)
    ended = control_server.home / "ended"
    await control_server.turtles("run", 7, "stuck", ended)

    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    assert (await control_server.turtles("send", 8, "detect")).exit_code == 0
    await other.leave()

    assert not ended.exists()
    await control_server.turtles("cancel", 7)
    async with asyncio.timeout(5):
        while not ended.exists():
            await asyncio.sleep(0.05)


async def test_a_job_is_cut_off_when_its_turtle_goes_offline(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "climb", 100)
    await asyncio.sleep(0.5)
    await turtle.leave()
    # The connection closes during a command or between two.
    await control_server.wait_for("offline, .* was cut off: (the connection closed before|turtle 7 is offline)")


async def test_a_turtle_with_a_job_takes_no_other_commands(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "climb", 10)
    for refused in (
        await control_server.turtles("send", 7, "detect"),
        await control_server.turtles("position", 7, 1, 2, 3, "north"),
    ):
        assert refused.text == "turtle 7 is busy with climb, and `turtles cancel 7` ends that"


async def test_a_bug_in_a_script_is_reported_with_its_line(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("broken", "def broken(turtle):\n    turtle.up()\n    turtle.fly()\n")
    failed = await control_server.turtles("run", 7, "broken", "--wait")
    assert "AttributeError in broken.py, line 3: 'Turtle' object has no attribute 'fly'" in failed.text


async def test_a_script_that_exits_fails_its_job(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("leaves", "import sys\n\ndef leaves(turtle):\n    sys.exit('done here')\n")
    failed = await control_server.turtles("run", 7, "leaves", "--wait")
    assert failed.exit_code == 1
    assert "done here" in failed.text


async def test_a_script_that_exits_while_it_loads_is_refused(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("quits", "raise SystemExit('bye')\n")
    refused = await control_server.turtles("run", 7, "quits")
    assert refused.text == "quits.py cannot be loaded: SystemExit: bye"
    assert (await control_server.turtles("send", 7, "detect")).exit_code == 0


async def test_a_script_without_a_turtle_fails_its_job(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("alone", "def alone():\n    pass\n")
    failed = await control_server.turtles("run", 7, "alone", "--wait")
    assert "alone() takes 0 positional arguments but 1 was given" in failed.text


@pytest.mark.parametrize(
    ("imported", "called"), [("from scripts.climb import climb", "climb"), ("from scripts import climb", "climb.climb")]
)
async def test_a_changed_script_takes_no_restart(
    control_server: ControlServer, turtle: FakeTurtle, imported: str, called: str
):
    control_server.write_script("calls", f"{imported}\n\ndef calls(turtle):\n    {called}(turtle, 1)\n")
    await control_server.turtles("run", 7, "calls", "--wait")
    control_server.write_script("climb", CLIMB.replace("turtle.up()", "turtle.turnLeft()"))
    await control_server.turtles("run", 7, "calls", "--wait")
    assert turtle.position == Position(0, 65, 0, "west")


async def test_a_script_tells_whoever_waits_for_it_what_it_returns(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("tells", "def tells(turtle):\n    return 'two lines\\nof text'\n")
    told = await control_server.turtles("run", 7, "tells", "--wait")
    assert told.text.splitlines()[2:] == ["two lines", "of text"]

    # A script that others call can return anything to them.
    control_server.write_script("counts", "def counts(turtle):\n    return [1, 2]\n")
    counted = await control_server.turtles("run", 7, "counts", "--wait")
    assert counted.exit_code == 0
    assert len(counted.text.splitlines()) == 2


async def test_a_job_that_cannot_start_is_refused(control_server: ControlServer, turtle: FakeTurtle):
    async def refusal(*arguments: object) -> str:
        refused = await control_server.turtles("run", 7, *arguments)
        assert refused.exit_code == 1
        return refused.text

    assert re.fullmatch("there is no script called dance, only add_turtle, .*climb, .*", await refusal("dance"))
    assert await refusal("climb") == "climb takes (height: int): missing a required argument: 'height'"
    assert await refusal("climb", "high") == "climb takes (height: int): height: Expected `int`, got `str`"
    assert await refusal("climb", 1, "dig=true") == (
        "climb takes (height: int): got an unexpected keyword argument 'dig'"
    )
    control_server.write_script("unreadable", "def unreadable(turtle:\n")
    assert await refusal("unreadable") == (
        "unreadable.py cannot be loaded: SyntaxError: '(' was never closed (unreadable.py, line 1)"
    )
    assert "needs help" not in (await control_server.turtles("list")).text


@pytest.mark.parametrize("end", [ControlServer.stop, ControlServer.crash])
async def test_the_end_of_the_control_server_cuts_off_its_jobs(
    control_server: ControlServer, turtle: FakeTurtle, end: Callable[[ControlServer], Awaitable[None]]
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "climb", 100)
    await control_server.turtles("run", 7, "climb", 1)
    await end(control_server)
    await control_server.start()
    reason = "was cut off: the control server stopped while this job was running"
    assert reason in (await control_server.turtles("list")).text
    last, first = (await control_server.turtles("jobs")).text.splitlines()
    assert "cancelled" in last
    assert "cut off" in first


async def test_one_command_lists_what_every_goal_and_script_takes_and_does(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script("broken", "def broken(turtle):\n    return )")
    control_server.write_script("parts", "def helps_others(turtle):\n    pass")
    listed = (await control_server.turtles("scripts")).text
    goals, scripts = listed.split("Scripts, for one turtle\n")
    assert "  quarry(mine: str, heights: tuple[int, ...] = ())\n      Digs out all the rock of a mine, " in goals
    # It leaves out `digs`, which is a function, and so only another script can give it.
    assert "  go_beside(x: int, y: int, z: int, room_above: bool = False)\n      Goes next to a place, " in scripts
    # What `in_trips` is put around takes and does the same as before, while `in_trips` itself is no script.
    assert "  strip_mine(x1: int, z1: int, x2: int, z2: int, y: int)\n      Digs tunnels all over an area" in scripts
    assert "in_trips" not in listed
    assert "parts" not in scripts
    assert "  broken\n      broken.py cannot be loaded: SyntaxError: " in scripts


async def until_done(control_server: ControlServer, *jobs: int) -> None:
    async with asyncio.timeout(15):
        for id in jobs:
            while not re.search(f"job {id} .* done after", (await control_server.turtles("jobs")).text):
                await asyncio.sleep(0.1)


async def test_a_job_that_can_start_over_carries_on_once_its_turtle_is_back(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "rise", 72)
    await control_server.turtles("run", 7, "climb", 2)
    await control_server.wait_for("0 6[5-9] 0 .* running rise")
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline, .* carries on with rise to=72 once it is back")
    jobs = (await control_server.turtles("jobs")).text
    assert re.search("  job 2 .* climb height=2, waiting$", jobs, re.MULTILINE)
    assert re.search("  job 1 .* rise to=72, waiting to carry on: ", jobs, re.MULTILINE)

    await turtle.connect()
    await until_done(control_server, 1, 2)
    assert turtle.position == Position(0, 74, 0, "north")


@pytest.mark.parametrize("end", [ControlServer.stop, ControlServer.crash])
async def test_jobs_carry_on_after_the_control_server_restarts(
    control_server: ControlServer, turtle: FakeTurtle, end: Callable[[ControlServer], Awaitable[None]]
):
    turtle.seconds_per_command = 0.2
    await control_server.turtles("run", 7, "rise", 72)
    waiting = asyncio.create_task(control_server.turtles("run", 7, "climb", 2, "--wait"))
    async with asyncio.timeout(10):
        while "job 2" not in (await control_server.turtles("jobs")).text:
            await asyncio.sleep(0.05)
    await control_server.wait_for("0 6[5-9] 0 .* running rise")
    await end(control_server)
    await turtle.leave()
    await control_server.start()
    await turtle.connect()
    # Whoever waits for a job hears of its end, whatever happens in between.
    told = await asyncio.wait_for(waiting, 20)
    assert (told.exit_code, "job 2" in told.text, "done after" in told.text) == (0, True, True), told.text
    await until_done(control_server, 1, 2)
    assert turtle.position == Position(0, 74, 0, "north")


async def test_a_job_that_waits_for_its_turtle_can_be_cancelled(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "rise", 90)
    await control_server.turtles("run", 7, "climb", 2)
    await control_server.wait_for("running rise")
    await turtle.leave()
    await control_server.wait_for("carries on with rise")
    assert (await control_server.turtles("cancel", 7)).text.startswith("job 1 on turtle 7, rise to=90, cancelled")
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    before = turtle.position
    await asyncio.sleep(2)
    assert turtle.position == before
    assert "job 2 on turtle 7, climb height=2, cancelled" in (await control_server.turtles("jobs")).text


async def test_a_job_whose_script_changed_too_much_to_carry_on_says_so(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "rise", 90)
    await control_server.wait_for("running rise")
    await control_server.stop()
    await turtle.leave()
    control_server.write_script("rise", RISE.replace("to: int", "height: int").replace("< to", "< height"))
    await control_server.start()
    await turtle.connect()
    await control_server.wait_for("needs help: rise takes \\(height: int\\): missing a required argument: 'height'")


async def test_a_job_for_a_turtle_that_is_offline_starts_once_it_is_back(
    control_server: ControlServer, turtle: FakeTurtle
):
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    started = await control_server.turtles("run", 7, "climb", 3)
    assert started.text == (
        "job 1 on turtle 7, climb height=3, waiting\nturtle 7 is offline, and starts once it is back"
    )
    await turtle.connect()
    await until_done(control_server, 1)
    assert turtle.position == Position(0, 67, 0, "north")


async def test_a_block_placed_right_before_the_control_server_crashed_is_on_the_map(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.slots[0] = {"name": "minecraft:stone", "count": 1}

    def places_it_unheard(command: dict[str, Any]) -> dict[str, Any] | None:
        answer = turtle.obey(command)
        return None if command["action"] == "place" else answer

    turtle.answers = places_it_unheard
    placing = asyncio.create_task(control_server.turtles("send", 7, "place"))
    async with asyncio.timeout(10):
        while (0, 64, -1) not in turtle.blocks:
            await asyncio.sleep(0.05)
    await control_server.crash()
    await placing
    await turtle.leave()
    await control_server.start()
    # What the turtle saw there right before it placed the block.
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:air"
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    assert (await control_server.turtles("block", 0, 64, -1)).text == "minecraft:stone"
