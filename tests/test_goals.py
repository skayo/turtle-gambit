"""Goals, which give idle turtles jobs, on pretend turtles."""

import asyncio
import contextlib
import re
import sqlite3
from collections.abc import AsyncIterator

import pytest

from server.messages import Position
from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import CHEST, IRON
from tests.test_storage import Network, chest, stack
from tests.test_strip_mine import BASE, GROUND, VEINS, dug, mine

# Sends turtles to look at places in a row, one job for each. They are far enough apart not to be seen from one another.
VISIT = """
from scripts.go_to import go_to
from server.goals import job

def visit(turtle, count: int):
    for x in range(1, count + 1):
        if turtle.map.at((4 * x, 70, 0)) is None:
            yield job(go_to, 4 * x, 70, 0)
"""

# Sends turtles up to places above one another, one job for each.
RISE = """
from scripts.go_to import go_to
from server.goals import job

def rise(turtle, count: int):
    for y in range(1, count + 1):
        if turtle.map.at((-9, 70 + 4 * y, 0)) is None:
            yield job(go_to, -9, 70 + 4 * y, 0)
"""

# Each try gets a turtle one block higher, and fails unless that is high enough.
CLIMB = """
from server.script import ScriptFailed

def climb(turtle, height: int):
    turtle.up()
    for _ in range(4):
        turtle.turnLeft()
    if turtle.position.y < height:
        raise ScriptFailed(f"only at {turtle.position.y}")
"""
REACH = """
from scripts.climb import climb
from server.goals import job

def reach(turtle, height: int):
    if turtle.position.y < height:
        yield job(climb, height)
"""


@pytest.fixture(autouse=True)
async def at_home(control_server: ControlServer, turtle: FakeTurtle) -> None:
    control_server.write_goal("visit", VISIT)
    await control_server.turtles("position", 7, 0, 64, 0, "north")


@pytest.fixture
def reach(control_server: ControlServer) -> None:
    control_server.write_script("climb", CLIMB)
    control_server.write_goal("reach", REACH)


@pytest.fixture
async def other(control_server: ControlServer) -> AsyncIterator[FakeTurtle]:
    other = FakeTurtle(control_server, 8)
    await other.connect()
    await control_server.wait_for("turtle 8, online")
    await control_server.turtles("position", 8, 0, 80, 0, "north")
    yield other
    await other.leave()


async def goal_says(control_server: ControlServer, pattern: str, seconds: float = 15) -> str:
    """Waits until the line of a goal matches."""
    async with asyncio.timeout(seconds):
        while True:
            if found := re.search(f"^.*{pattern}.*$", (await control_server.turtles("goals")).text, re.MULTILINE):
                return found[0]
            await asyncio.sleep(0.05)


async def test_a_goal_gives_a_turtle_one_job_after_another_until_none_is_left(
    control_server: ControlServer, turtle: FakeTurtle
):
    is_set = await control_server.turtles("goal", "visit", 3)
    assert is_set.text == "goal 1, visit count=3, is set"
    await goal_says(control_server, "goal 1, visit count=3, 3 jobs done, done at")
    assert turtle.position is not None
    assert turtle.position.place == (12, 70, 0)
    assert "on turtle 7, for goal 1, go_to x=12" in (await control_server.turtles("jobs")).text.partition("\n")[0]


@pytest.fixture
def network(control_server: ControlServer, turtle: FakeTurtle) -> Network:
    """Ground with a mine in it, and a storage at the turtle's home."""
    control_server.write_base(BASE)
    turtle.blocks = GROUND | dict.fromkeys(VEINS, IRON)
    turtle.answers = network = Network(turtle, {"minecraft:chest_0": chest(stack("coal", 64))})
    return network


@pytest.mark.usefixtures("network")
async def test_the_strip_mine_goal_digs_the_whole_mine_and_brings_the_turtle_home(
    control_server: ControlServer, turtle: FakeTurtle
):
    await control_server.turtles("goal", "strip_mine", "hill", "[52]")
    await goal_says(control_server, 'goal 1, strip_mine mine="hill" heights=\\[52\\], 1 job done, done at', seconds=30)
    assert dug(turtle) == mine()
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_goal_for_a_mine_that_nobody_wrote_down_says_which_there_are(
    control_server: ControlServer, turtle: FakeTurtle
):
    is_set = await control_server.turtles("goal", "strip_mine", "cave")
    assert re.search("is set\nit cannot go on: \\S+/base.toml has no mine called cave, only none at all$", is_set.text)
    assert is_set.exit_code == 1
    await goal_says(control_server, "cannot go on: \\S+/base.toml has no mine called cave, only none at all")
    control_server.write_base(BASE)
    await goal_says(control_server, "cannot go on: \\S+/base.toml has no mine called cave, only hill")
    control_server.write_base(BASE.replace("[3, -12]]", "[3, 12]]"))
    await goal_says(control_server, "base.toml is wrong: .*the shaft at 3 12 is outside the corners")


@pytest.mark.usefixtures("turtle")
async def test_a_goal_that_says_how_long_it_waits_is_not_asked_before(control_server: ControlServer):
    asked = control_server.home / "asked"
    control_server.write_goal(
        "patient",
        "from server.goals import Waiting\n\n"
        "def patient(turtle):\n"
        f"    with open({str(asked)!r}, 'a') as file:\n        file.write('.')\n"
        "    raise Waiting('for spring', seconds=60)\n    yield\n",
    )
    await control_server.turtles("position", 7, 100, 64, -100, "north")
    await control_server.turtles("goal", "patient")
    await goal_says(control_server, "0 jobs done, waiting for spring")
    before = asked.read_text()
    await asyncio.sleep(3)
    assert asked.read_text() == before


@pytest.mark.usefixtures("reach")
async def test_a_job_that_failed_gets_one_more_try_and_stays_on_record(
    control_server: ControlServer, turtle: FakeTurtle
):
    await control_server.turtles("goal", "reach", 66)
    await goal_says(control_server, "goal 1, reach height=66, 1 job done, 1 failed, done at")
    failure = (await control_server.turtles("jobs", "--failed")).text
    assert re.fullmatch(
        r"\S+  job 1 on turtle 7, for goal 1, climb height=66, failed after \d\.\d seconds: only at 65", failure
    )
    second_try = (await control_server.turtles("jobs")).text.partition("\n")[0]
    assert "  job 2 on turtle 7, for goal 1, second try of job 1, climb height=66, done after" in second_try
    assert "needs help" not in (await control_server.turtles("list")).text


@pytest.mark.usefixtures("reach")
async def test_a_turtle_waits_for_a_person_when_the_second_try_fails_too(
    control_server: ControlServer, turtle: FakeTurtle
):
    await control_server.turtles("goal", "reach", 69)
    await control_server.wait_for("needs help: only at 66, waits for `turtles resume 7`")
    await goal_says(control_server, "0 jobs done, 2 failed, waiting for an idle turtle")

    # Once a person has looked at it, the job has two tries again.
    await control_server.turtles("resume", 7)
    await control_server.wait_for("needs help: only at 68")
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "1 job done, 4 failed, done at")


@pytest.mark.usefixtures("reach")
async def test_a_second_try_that_is_cut_off_does_not_give_a_third(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "reach", 70)
    await control_server.wait_for("0 66 0 .* running climb")
    await turtle.leave()
    await control_server.wait_for("offline, .* was cut off")
    await turtle.connect()
    await control_server.wait_for("needs help: only at 67")
    jobs = (await control_server.turtles("jobs")).text.splitlines()
    assert [line.count("second try of job 1") for line in jobs] == [1, 1, 0]


@pytest.mark.usefixtures("reach")
async def test_a_job_whose_goal_was_dropped_gets_no_second_try(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "reach", 70)
    await control_server.wait_for("running climb")
    await control_server.turtles("drop", 1)
    await control_server.wait_for("needs help: only at 65")


async def test_a_turtle_whose_job_failed_waits_for_a_person(
    control_server: ControlServer, turtle: FakeTurtle, network: Network
):
    network.containers["minecraft:chest_0"] = chest(stack("coal", 64), size=1)
    await control_server.turtles("goal", "strip_mine", "hill", "[52]")
    await control_server.wait_for("needs help: the storage has no room left for minecraft:")
    await goal_says(control_server, "waiting for an idle turtle")

    # A person can use it in the meantime, and the goal still waits, and so would another.
    home = await control_server.turtles("run", 7, "go_home", "--wait")
    assert home.exit_code == 0, home.text
    also_set = await control_server.turtles("goal", "visit", 1)
    assert also_set.text.endswith("is set\nturtle 7 waits for `turtles resume 7`, since its last job ended early")
    await control_server.turtles("drop", 2)
    await asyncio.sleep(2)
    assert "0 64 0 north" in await control_server.wait_for("waits for `turtles resume 7`")

    network.containers["minecraft:chest_1"] = chest()
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "done at", seconds=30)
    assert dug(turtle) == mine()


async def test_a_turtle_whose_job_was_cancelled_waits_too(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "visit", 2)
    await control_server.wait_for("running go_to")
    await control_server.turtles("cancel", 7)
    await asyncio.sleep(2)
    await control_server.wait_for("waits for `turtles resume 7`")
    await control_server.turtles("resume", 7)
    await control_server.wait_for("running go_to")


async def test_a_turtle_that_lost_its_connection_carries_on(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "visit", 2)
    await control_server.wait_for("running go_to")
    await turtle.leave()
    await control_server.wait_for("offline, .* was cut off")
    await turtle.connect()
    await goal_says(control_server, "2 jobs done, done at")


async def test_a_turtle_that_was_cut_off_goes_on_with_the_job_it_was_on(
    control_server: ControlServer, turtle: FakeTurtle
):
    # The goal itself would not name the job again, since the place has been looked at by then.
    turtle.seconds_per_command = 0.1
    control_server.write_script(
        "spin",
        "def spin(turtle, turns: int):\n    turtle.up()\n    for _ in range(turns):\n        turtle.turnLeft()\n",
    )
    control_server.write_goal(
        "once",
        "from scripts.spin import spin\nfrom server.goals import job\n\n"
        "def once(turtle):\n    if turtle.map.at((0, 65, 0)) is None:\n        yield job(spin, 20)\n",
    )
    await control_server.turtles("goal", "once")
    await control_server.wait_for("0 65 0 (west|south|east)")
    await turtle.leave()
    await control_server.wait_for("offline, .* was cut off")
    await turtle.connect()
    await control_server.wait_for("running spin")
    await goal_says(control_server, "1 job done, done at")


async def test_a_goal_waits_for_the_turtle_that_was_cut_off(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("stop", 8)
    await control_server.turtles("goal", "visit", 1)
    await control_server.wait_for("turtle 7, .* running go_to")
    await turtle.leave()
    await control_server.wait_for("turtle 7, offline")
    # The other one does the job in the meantime, and then finds nothing more to do.
    await control_server.turtles("resume", 8)
    await goal_says(control_server, "1 job done, waiting")
    await asyncio.sleep(2)
    await goal_says(control_server, "1 job done, waiting")
    await turtle.connect()
    await goal_says(control_server, "2 jobs done, done at")


async def test_a_job_that_failed_is_not_handed_to_the_next_turtle(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    control_server.write_script(
        "dig_claim",
        "from server.script import ScriptFailed\n\ndef dig_claim(turtle):\n    raise ScriptFailed('not yours')\n",
    )
    both = "from scripts.dig_claim import dig_claim" + VISIT.replace("int):\n", "int):\n    yield job(dig_claim)\n")
    control_server.write_goal("visit", both)
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "1 job done, 2 failed, waiting")
    await asyncio.sleep(2)
    assert (await control_server.turtles("list")).text.count("needs help: not yours") == 1
    tries = re.findall(r"on turtle (\d), .*dig_claim", (await control_server.turtles("jobs")).text)
    assert len(tries) == 2
    assert len(set(tries)) == 1


async def test_a_job_that_a_person_started_is_not_given_to_another_turtle(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    turtle.seconds_per_command = 0.2
    await control_server.turtles("run", 7, "go_to", 4, 70, 0)
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "0 jobs done, done at")
    assert (await control_server.turtles("jobs")).text.count("go_to") == 1
    assert turtle.position is not None
    assert turtle.position.place == (4, 70, 0)


async def test_a_goal_gets_its_arguments_back_as_it_was_given_them(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_goal(
        "reach",
        "from scripts.go_to import go_to\nfrom server.goals import job\n\n"
        "def reach(turtle, place: tuple[int, int, int]):\n"
        "    if turtle.position.place != place:\n        yield job(go_to, *place)\n",
    )
    await control_server.turtles("stop", 7)
    await control_server.turtles("goal", "reach", "[2,66,0]")
    await control_server.stop()
    await turtle.leave()
    await control_server.start()
    await turtle.connect()
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "1 job done, done at")


async def test_a_goal_that_names_something_else_than_a_job_says_so(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_goal("back", "from scripts.go_home import go_home\n\ndef back(turtle):\n    yield go_home\n")
    await control_server.turtles("goal", "back")
    await goal_says(
        control_server, "cannot go on: it yields <function go_home .*, and a goal yields only what `job` returns"
    )


async def test_a_goal_carries_on_after_the_control_server_crashes(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "visit", 2)
    await control_server.wait_for("running go_to")
    await control_server.crash()
    await turtle.leave()
    await control_server.start()
    await turtle.connect()
    await goal_says(control_server, "2 jobs done, done at")


async def test_turtles_share_a_goal_without_doing_a_job_twice(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    turtle.seconds_per_command = other.seconds_per_command = 0.05
    await control_server.turtles("goal", "visit", 6)
    await goal_says(control_server, "under way on turtle (7, 8|8, 7)")
    await goal_says(control_server, "6 jobs done, done at", seconds=30)
    jobs = (await control_server.turtles("jobs")).text
    assert sorted(map(int, re.findall(r"go_to x=(\d+)", jobs))) == [4, 8, 12, 16, 20, 24]
    assert len(set(re.findall(r"on turtle (\d)", jobs))) == 2


async def test_a_goal_with_a_problem_says_so_and_goes_on_once_it_is_fixed(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_goal("visit", VISIT.replace("turtle.map.at(", "turtle.map.look("))
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "cannot go on: AttributeError in visit.py, line 7: 'Map' object has no attribute")
    control_server.write_goal("visit", "def visit(turtle, count: int:\n")
    await goal_says(control_server, "cannot go on: visit.py cannot be loaded: SyntaxError")
    control_server.write_goal("visit", VISIT)
    await goal_says(control_server, "1 job done, done at")


async def test_a_goal_that_names_the_job_just_done_does_not_go_around_in_circles(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_goal("visit", VISIT.replace("is None", "is not 5"))
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "1 job done, cannot go on: it names go_to again, which turtle 7 has just done")
    await asyncio.sleep(2)
    assert "1 job done" in (await control_server.turtles("goals")).text


async def test_two_turtles_do_not_go_around_in_circles_with_a_job_that_changes_nothing(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    # While one is on the job, the goal names only that one for the other.
    turtle.seconds_per_command = other.seconds_per_command = 0.1
    control_server.write_goal("visit", VISIT.replace("is None", "is not 5"))
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "2 jobs done, cannot go on: it names go_to again, which turtle . has just done")
    await asyncio.sleep(3)
    assert "2 jobs done" in (await control_server.turtles("goals")).text


async def test_a_job_with_places_still_counts_as_the_same_one_after_it_was_stored(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_script(
        "tour",
        "from scripts.go_to import go_to\n\n"
        "def tour(turtle, places: list[tuple[int, int, int]]):\n"
        "    for place in places:\n        go_to(turtle, *place)\n",
    )
    control_server.write_goal(
        "again",
        "from scripts.tour import tour\nfrom server.goals import job\n\n"
        "def again(turtle):\n    yield job(tour, [(0, 66, 0), (0, 64, 0)])\n",
    )
    await control_server.turtles("goal", "again")
    await goal_says(control_server, "1 job done, cannot go on: it names tour again, which turtle 7 has just done")


async def test_a_goal_that_waits_goes_on_as_soon_as_there_is_more_to_do(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_goal(
        "deliver",
        "from scripts.go_to import go_to\nfrom server.goals import Waiting, job\n\n"
        "def deliver(turtle):\n"
        "    if turtle.slots[0] is None:\n        raise Waiting('for the wheat to grow')\n"
        "    if turtle.position.x != 4:\n        yield job(go_to, 4, 64, 0)\n",
    )
    await control_server.turtles("goal", "deliver")
    await goal_says(control_server, "0 jobs done, waiting for the wheat to grow")
    await asyncio.sleep(2)
    await goal_says(control_server, "0 jobs done, waiting for the wheat to grow")
    await control_server.turtles("stop", 7)
    await goal_says(control_server, "0 jobs done, waiting for an idle turtle")
    await control_server.turtles("resume", 7)

    turtle.slots[0] = {"name": "minecraft:wheat", "count": 1}
    await control_server.turtles("send", 7, "detect")  # tells the control server what the turtle holds now
    await goal_says(control_server, "1 job done, done at")


async def test_a_goal_that_takes_a_tool_waits_for_a_turtle_with_one(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    await other.leave()
    control_server.write_goal("visit", VISIT.replace("    for x", "    turtle.must_carry('axe')\n    for x"))
    await control_server.turtles("goal", "visit", 2)
    await goal_says(control_server, "0 jobs done, waiting for an idle turtle, since turtle 7 carries no axe")
    await asyncio.sleep(2)
    await goal_says(control_server, "0 jobs done, waiting for an idle turtle, since turtle 7 carries no axe")

    other.tool = "minecraft:diamond_axe"
    await other.connect()
    await goal_says(control_server, "2 jobs done, done at")
    assert "on turtle 7" not in (await control_server.turtles("jobs")).text


async def test_a_goal_for_chosen_turtles_leaves_the_others_alone(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    is_set = await control_server.turtles("goal", "visit", 3, "--turtles", 8)
    assert is_set.text == "goal 1, visit count=3, for turtle 8, is set"
    # It holds up no goal that another turtle can work on, and is still theirs after a restart.
    await control_server.crash()
    await control_server.start()
    for one in (turtle, other):
        await one.leave()
        await one.connect()
    await goal_says(control_server, "goal 1, visit count=3, for turtle 8, 3 jobs done, done at")
    assert turtle.position == Position(0, 64, 0, "north")

    unknown = await control_server.turtles("goal", "visit", 3, "--turtles", 8, 9)
    assert unknown.text == "no turtle with the ID 9 has ever connected"


async def goals_of_jobs(control_server: ControlServer, turtle: int = 7) -> list[int]:
    """The goal of each job that the turtle got, the oldest first."""
    jobs = (await control_server.turtles("jobs", "--turtles", turtle)).text
    return [int(goal) for goal in reversed(re.findall(r"for goal (\d+)", jobs))]


async def test_a_spare_goal_gives_a_turtle_jobs_only_when_no_other_goal_has_one(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_goal("rise", RISE)
    await control_server.turtles("stop", 7)
    assert (await control_server.turtles("goal", "visit", 2, "--spare")).text == "spare goal 1, visit count=2, is set"
    assert (await control_server.turtles("goal", "rise", 2)).text == "goal 2, rise count=2, is set"
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "^spare goal 1, visit count=2, 2 jobs done, done at")
    await goal_says(control_server, "^goal 2, rise count=2, 2 jobs done, done at")
    assert await goals_of_jobs(control_server) == [2, 2, 1, 1]


async def test_a_turtle_leaves_a_spare_goal_once_its_job_is_done(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    control_server.write_goal("rise", RISE)
    await control_server.turtles("goal", "visit", 2, "--spare")
    await control_server.wait_for("running go_to")
    await control_server.turtles("goal", "rise", 1)
    await goal_says(control_server, "goal 1, visit count=2, 2 jobs done, done at", seconds=30)
    assert await goals_of_jobs(control_server) == [1, 2, 1]


@pytest.mark.usefixtures("reach")
async def test_the_second_try_of_a_spare_goal_comes_after_the_jobs_of_the_others(
    control_server: ControlServer, turtle: FakeTurtle
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "reach", 66, "--spare")
    await control_server.wait_for("running climb")
    await control_server.turtles("goal", "visit", 1)
    await goal_says(control_server, "goal 1, reach height=66, 1 job done, 1 failed, done at", seconds=30)
    assert await goals_of_jobs(control_server) == [1, 2, 1]


@pytest.mark.parametrize(
    ("gap", "says"),
    [
        ("raise Waiting('for the trees to grow')", "waiting for the trees to grow"),
        ("turtle.must_carry('axe')", "waiting for an idle turtle, since turtle 7 carries no axe"),
        ("time.sleep(60)", "cannot go on: it took longer than 20 seconds to name a job"),
        ("turtle.forward()", "cannot go on: a goal only names jobs"),
    ],
)
async def test_a_spare_goal_fills_the_gaps_of_one_that_cannot_name_a_job(
    control_server: ControlServer, turtle: FakeTurtle, gap: str, says: str
):
    control_server.write_goal("rise", RISE)
    await control_server.turtles("stop", 7)
    await control_server.turtles("goal", "visit", 1, "--spare")
    await control_server.turtles("goal", "rise", 1)
    with_a_gap = RISE.replace("import job", "import Waiting, job").replace("    for y", f"    {gap}\n    for y")
    control_server.write_goal("rise", f"import time\n{with_a_gap}")
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "spare goal 1, visit count=1, 1 job done, done at", seconds=40)
    await goal_says(control_server, f"goal 2, rise count=1, 0 jobs done, {says}")


async def test_a_spare_goal_leaves_a_turtle_whose_job_ends_while_another_goal_thinks_to_that_goal(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    # It takes long to find nothing for turtle 8, and turtle 7 is done with its job by then.
    slow = "import time\n" + RISE.replace(
        "    for y", "    if turtle.home.y == 80:\n        time.sleep(3)\n        return\n    for y"
    )
    control_server.write_goal("rise", slow)
    await control_server.turtles("stop")
    await control_server.turtles("goal", "visit", 9, "--spare")
    await control_server.turtles("goal", "rise", 3)
    await control_server.turtles("resume")
    await goal_says(control_server, "goal 2, rise count=3, 3 jobs done, done at", seconds=40)
    assert (await goals_of_jobs(control_server))[:3] == [2, 2, 2]
    assert set(await goals_of_jobs(control_server, 8)) == {1}


async def test_a_goal_is_still_spare_after_a_restart(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    control_server.write_goal("rise", RISE)
    await control_server.turtles("stop")
    is_set = await control_server.turtles("goal", "visit", 2, "--turtles", 7, "--spare")
    assert is_set.text == "spare goal 1, visit count=2, for turtle 7, is set"
    await control_server.turtles("goal", "rise", 2, "--turtles", 7)
    await control_server.crash()
    await control_server.start()
    for one in (turtle, other):
        await one.leave()
        await one.connect()
    await goal_says(control_server, "^spare goal 1, visit count=2, for turtle 7, 0 jobs done, waiting")
    await control_server.turtles("resume")
    await goal_says(control_server, "^spare goal 1, visit count=2, for turtle 7, 2 jobs done, done at")
    assert await goals_of_jobs(control_server) == [2, 2, 1, 1]
    assert await goals_of_jobs(control_server, 8) == []


async def test_a_goal_from_before_goals_could_be_spare_goes_on_as_a_normal_one(
    control_server: ControlServer, turtle: FakeTurtle
):
    control_server.write_goal("rise", RISE)
    await control_server.turtles("stop", 7)
    await control_server.turtles("goal", "rise", 2)
    await control_server.stop()
    with contextlib.closing(sqlite3.connect(control_server.home / "turtles.db", autocommit=True)) as db:
        db.execute("ALTER TABLE goals DROP COLUMN spare")
    await control_server.start()
    await turtle.leave()
    await turtle.connect()
    await control_server.turtles("goal", "visit", 1, "--spare")
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "^spare goal 2, visit count=1, 1 job done, done at")
    await goal_says(control_server, "^goal 1, rise count=2, 2 jobs done, done at")
    assert await goals_of_jobs(control_server) == [1, 1, 2]


async def test_a_turtle_that_waits_for_a_person_is_named_only_by_goals_that_chose_it(
    control_server: ControlServer, turtle: FakeTurtle, other: FakeTurtle
):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("run", 7, "go_to", 0, 90, 0)
    await control_server.wait_for("running go_to")
    await control_server.turtles("cancel", 7)
    assert "resume 7" not in (await control_server.turtles("goal", "visit", 9, "--turtles", 8)).text
    assert "resume 7" in (await control_server.turtles("goal", "visit", 9, "--turtles", 7, 8)).text


async def test_a_goal_cannot_command_a_turtle(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_goal("walk", "def walk(turtle):\n    turtle.forward()\n    yield\n")
    await control_server.turtles("goal", "walk")
    await goal_says(control_server, "cannot go on: a goal only names jobs, so it cannot make a turtle forward")
    assert turtle.position == Position(0, 64, 0, "north")


async def test_a_dropped_goal_gives_no_more_jobs(control_server: ControlServer, turtle: FakeTurtle):
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "visit", 9)
    await control_server.wait_for("running go_to")
    assert (await control_server.turtles("drop", 1)).text == "goal 1, visit count=9, is dropped"
    await control_server.wait_for("turtle 7, online, 4 70 0 [a-z]+, fuel [0-9]+, idle since")
    await asyncio.sleep(2)
    assert "1 job done, dropped at" in (await control_server.turtles("goals")).text
    assert turtle.position is not None
    assert turtle.position.place == (4, 70, 0)
    assert (await control_server.turtles("drop", 1)).text == "no goal 1 is under way"


async def test_a_goal_that_cannot_be_set_is_refused(control_server: ControlServer, turtle: FakeTurtle):
    unknown = (await control_server.turtles("goal", "dance")).text
    assert re.fullmatch("there is no goal called dance, only .*, visit, .*", unknown)
    assert (await control_server.turtles("goal", "visit", "far")).text == (
        "visit takes (count: int): count: Expected `int`, got `str`"
    )
    assert (await control_server.turtles("goals")).text == ""


async def test_a_turtle_that_is_stopped_gets_no_job(control_server: ControlServer, turtle: FakeTurtle):
    turtle.blocks[0, 64, -1] = CHEST
    await control_server.turtles("stop", 7)
    await control_server.turtles("goal", "visit", 1)
    await asyncio.sleep(2)
    assert "waiting for an idle turtle" in (await control_server.turtles("goals")).text
    await control_server.turtles("resume", 7)
    await goal_says(control_server, "1 job done, done at")


async def test_a_job_behind_one_of_a_goal_does_not_count_on_it(control_server: ControlServer, turtle: FakeTurtle):
    control_server.write_script("spin", "def spin(turtle):\n    for _ in range(4):\n        turtle.turnLeft()\n")
    turtle.seconds_per_command = 0.1
    await control_server.turtles("goal", "visit", 1)
    await control_server.wait_for("running go_to")
    await control_server.turtles("run", 7, "spin")
    await turtle.leave()
    await control_server.wait_for("offline")
    await turtle.connect()
    await goal_says(control_server, "1 job done, done at")
    jobs = [line.partition(", ")[2] for line in (await control_server.turtles("jobs")).text.splitlines()]
    assert [line.partition(" after ")[0] for line in jobs] == [
        "for goal 1, go_to x=4 y=70 z=0, done",
        "spin, done",
        "for goal 1, go_to x=4 y=70 z=0, cut off",
    ]
