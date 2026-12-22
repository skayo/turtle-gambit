"""Turtles that stay near a player, around whom chunks run, on pretend turtles. One of them wears a Player Detector."""

import asyncio
import json
import re
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from server.config import CurrentRules, NearPlayer, Rules
from server.fleet import PLAYER_DETECTOR
from server.messages import Place, Position
from tests.conftest import SCANNER, Command, ControlServer, FakeTurtle
from tests.test_goals import goal_says
from tests.test_mine_from_door import BEHIND_THE_OTHER_DOOR, DOOR, IN_THE_WALL, live_above_the_mine, see_the_rock
from tests.test_mine_ore import DIAMOND, left
from tests.test_storage import HOME

STONE: dict[str, Any] = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
PLAYER = "some_player"
# With the player in the chunk 0 0, turtles go as far as x 31, and x 32 to 47 is only for the way home.
STAY_NEAR = f'stay_near = {{ player = "{PLAYER}", chunks = 1 }}'
MAY_NOT_RUN = "is in a chunk that may not run right now"

# The control server with a minute in a tenth of a second or so.
IN_A_HURRY = """
import server.config, server.fleet, server.jobs, server.main
server.config.PLAYER_STAYS = 1.5
server.fleet.STATUS_INTERVAL = 0.1
server.jobs.BETWEEN_LOOKS = 0.1
server.jobs.LONGEST_WAIT = {longest_wait}
server.main.main()
"""

# Names a job at each of these places, until a turtle has been there.
SEE = """
from scripts.go_to import go_to
from server.goals import job

def see(turtle, xs: tuple[int, ...]):
    for x in xs:
        if turtle.map.at((x, 70, 0)) is None:
            yield job(go_to, x, 70, 0)
"""


class Detector(FakeTurtle):
    """Wears a Player Detector, and tells the place of a player as the mod does."""

    player: tuple[float, float] | None = 7.77123, 8.88456
    """The player's x and z, or None once they have logged out."""
    is_in_its_dimension = True
    asked = 0
    """How often the control server has asked for the place."""

    async def move_player(self, x: float, z: float) -> None:
        """Has the player go there, and returns once the control server knows, since it asks again only after that."""
        self.player, asked = (x, z), self.asked
        async with asyncio.timeout(10):
            while self.asked < asked + 2:
                await asyncio.sleep(0.01)

    def obey(self, command: Command) -> dict[str, Any] | None:
        match command["arguments"]:
            case ["right", "getPlayer", name]:
                assert name == PLAYER
                self.asked += 1
                return {"returned": [{"x": self.player[0], "y": 64.0, "z": self.player[1]}] if self.player else []}
            case ["right", "isPlayerInRange", _, name]:
                assert name == PLAYER
                return {"returned": [self.player is not None and self.is_in_its_dimension]}
            case _:
                return super().obey(command)


@pytest.fixture
def longest_wait() -> float:
    return 30.0


@pytest.fixture
async def turtle(control_server: ControlServer, longest_wait: float) -> AsyncIterator[FakeTurtle]:
    """Lives at 0 64 0."""
    await control_server.stop()
    control_server.program = [sys.executable, "-c", IN_A_HURRY.format(longest_wait=longest_wait)]
    control_server.write_goal("see", SEE)
    await control_server.start()
    turtle = FakeTurtle(control_server, 7)
    turtle.other_tool = SCANNER
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    await put(control_server, 0, 64, 0)
    yield turtle
    await turtle.leave()


@pytest.fixture
async def detector(control_server: ControlServer, turtle: FakeTurtle) -> AsyncIterator[Detector]:
    control_server.write_rules(STAY_NEAR)
    detector = Detector(control_server, 9)
    detector.position = Position(5, 64, 9, "north")
    detector.other_tool = PLAYER_DETECTOR
    await detector.connect()
    await until(lambda: knows_player(control_server, True))
    yield detector
    if not detector.hung_up_on:
        await detector.leave()


@pytest.fixture
def no_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TURTLE_GAMBIT_HOME", str(tmp_path))


async def put(control_server: ControlServer, x: int, y: int, z: int, facing: str = "east") -> None:
    assert (await control_server.turtles("position", 7, x, y, z, facing)).exit_code == 0


async def until(is_so: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(10):
        while not await is_so():
            await asyncio.sleep(0.05)


async def knows_player(control_server: ControlServer, knows: bool) -> bool:
    told = (await control_server.turtles("base")).text
    return ("turtles stay within 1 chunks" in told) and ("nobody knows" not in told) is knows


def rock_around(turtle: FakeTurtle, middle: Place, open_places: set[Place]) -> None:
    """Fills all that a scan shows with stone, except for these places."""
    x, y, z = middle
    for a, b, c in product(range(-9, 10), repeat=3):
        if (place := (x + a, y + b, z + c)) not in open_places:
            turtle.blocks[place] = STONE


@pytest.mark.parametrize(
    ("here", "there", "may_go"),
    [
        ((31, 64, 0), (32, 64, 0), False),
        ((-16, 64, 0), (-17, 64, 0), False),
        ((0, 64, 31), (0, 64, 32), False),
        ((0, 64, -16), (0, 64, -17), False),
        ((31, 64, 31), (31, 64, 32), False),
        ((15, 64, 0), (16, 64, 0), True),
        # One that is farther out goes only where it is no farther.
        ((32, 64, 0), (47, 64, 0), True),
        ((32, 64, 0), (33, 64, 40), True),
        ((47, 64, 0), (48, 64, 0), False),
        ((60, 64, 0), (31, 64, 0), True),
    ],
)
def test_the_chunks_that_a_turtle_may_go_to_are_a_square(here: Place, there: Place, may_go: bool, no_config_file: None):
    rules = CurrentRules(Rules(stay_near=NearPlayer(player=PLAYER, chunks=1)))
    assert rules.is_in_reach(there, here)
    rules.player_is_in((0, 0))
    assert rules.is_in_reach(there, here) is may_go


async def test_moves_digs_and_placings_across_the_edge_are_refused(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    await put(control_server, 31, 64, 0)
    turtle.slots[0] = {"name": "minecraft:stone", "count": 64}
    turtle.blocks[32, 64, 0] = STONE
    for action in ("forward", "place", "dig"):
        assert (await control_server.turtles("send", 7, action)).text == f"32 64 0 {MAY_NOT_RUN}"
        assert not any(command["action"] == action for command in turtle.seen)
    for action in ("up", "placeDown", "digDown", "back"):
        assert (await control_server.turtles("send", 7, action)).exit_code == 0

    # The area moves along with the player, here from the chunk 0 0 to -1 0.
    detector.player = -0.5, 3
    await put(control_server, 15, 64, 0)
    turtle.blocks[16, 64, 0] = STONE
    await until(lambda: is_refused(control_server, "dig"))
    assert (await control_server.turtles("send", 7, "forward")).text == f"16 64 0 {MAY_NOT_RUN}"


async def test_a_job_whose_goal_is_too_far_waits_and_goes_on_as_the_player_moves(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    await control_server.turtles("run", 7, "go_to", 40, 64, 0)
    await control_server.wait_for(r"turtle 7.*running go_to x=40 y=64 z=0")
    waits = f"waits, since 32 64 0 {MAY_NOT_RUN}"
    await until(lambda: shows_job(control_server, f"running since .*: {waits}"))
    assert f"running go_to x=40 y=64 z=0, which {waits}" in (await control_server.turtles("list")).text
    assert turtle.position == Position(0, 64, 0, "east")

    detector.player = 17, 0
    assert (await control_server.turtles("wait")).exit_code == 0
    assert turtle.position == Position(40, 64, 0, "east")


async def test_a_script_that_moves_by_itself_waits_at_the_edge(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    control_server.write_script(
        "march", "def march(turtle, steps: int):\n    for _ in range(steps):\n        turtle.forward()\n"
    )
    await control_server.turtles("run", 7, "march", 40)
    await until(lambda: shows_job(control_server, "running since .*: waits"))
    assert turtle.position == Position(31, 64, 0, "east")
    detector.player = 17, 0
    assert (await control_server.turtles("wait")).exit_code == 0
    assert turtle.position == Position(40, 64, 0, "east")


async def test_a_turtle_past_the_edge_comes_home(control_server: ControlServer, turtle: FakeTurtle, detector: Detector):
    await put(control_server, 47, 64, 0)
    assert (await control_server.turtles("send", 7, "forward")).text == f"48 64 0 {MAY_NOT_RUN}"
    assert (await control_server.turtles("run", 7, "go_home", "--wait")).exit_code == 0
    assert turtle.position == Position(0, 64, 0, "east")


# Each has a row to start in, a gap to a second row, and one from there to the row with the goal at 28 64 4.
ROOMS = {
    "beyond the edge": (
        30,
        [(x, 0) for x in range(28, 35)] + [(34, 1)] + [(x, 2) for x in range(28, 35)] + [(28, 3), (28, 4)],
    ),
    # It begins out there itself, comes back in, and would have to go out once more.
    "out again": (
        33,
        [(x, 0) for x in range(30, 34)]
        + [(30, 1)]
        + [(x, 2) for x in range(30, 36)]
        + [(35, 3)]
        + [(x, 4) for x in range(28, 36)],
    ),
}


@pytest.mark.parametrize("room", ROOMS)
async def test_a_turtle_waits_if_the_only_way_leads_past_the_edge(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector, room: str
):
    start, columns = ROOMS[room]
    rock_around(turtle, (31, 64, 2), {(x, 64, z) for x, z in columns})
    await put(control_server, start, 64, 0)
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    await control_server.turtles("run", 7, "go_to", 28, 64, 4)
    await until(lambda: shows_job(control_server, f"waits, since 3[25] 64 . {MAY_NOT_RUN}"))
    assert turtle.position and turtle.position.x < 32 or start > 31

    detector.player = 17, 0
    assert (await control_server.turtles("wait")).exit_code == 0
    assert turtle.position and turtle.position.place == (28, 64, 4)


@pytest.mark.parametrize("goal", [(28, 64, 4), (34, 64, 4)])
async def test_a_turtle_without_any_way_fails_at_once(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector, goal: Place
):
    """Whether the goal is near enough or not, no way leads out of the first row, which ends past the edge."""
    rock_around(turtle, (31, 64, 2), {(x, 64, 0) for x in range(28, 35)} | {goal})
    await put(control_server, 30, 64, 0)
    assert (await control_server.turtles("send", 7, "scan")).exit_code == 0
    async with asyncio.timeout(15):
        failed = await control_server.turtles("run", 7, "go_to", *goal, "--wait")
    assert failed.text.endswith(f"no way leads to {' '.join(map(str, goal))} without digging")
    assert "needs help" in await control_server.wait_for("turtle 7")


@pytest.mark.parametrize("longest_wait", [1.0])
async def test_a_job_that_waited_too_long_ends_and_frees_its_turtle(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    control_server.write_script(
        "march", "def march(turtle, steps: int):\n    for _ in range(steps):\n        turtle.forward()\n"
    )
    await control_server.turtles("run", 7, "march", 40)
    behind = await control_server.turtles("run", 7, "march", 1, "--wait")
    assert "cancelled" in behind.text
    [_, ended] = (await control_server.turtles("jobs")).text.splitlines()
    assert "march steps=40, cancelled after" in ended
    assert ended.endswith(f"seconds: 32 64 0 {MAY_NOT_RUN}")
    assert turtle.position == Position(0, 64, 0, "east")
    assert "idle since" in await control_server.wait_for("turtle 7")
    assert (await control_server.turtles("run", 7, "march", 1, "--wait")).exit_code == 0


@pytest.mark.parametrize("longest_wait", [1.0])
async def test_a_goal_gives_such_a_job_again_only_once_the_player_is_closer(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    await control_server.turtles("goal", "see", "[40,20]", "--turtles", 7)
    await control_server.turtles("goal", "see", "[24]", "--turtles", 7)
    await until(lambda: shows_job(control_server, "for goal 2, go_to x=24 y=70 z=0, done"))
    jobs = (await control_server.turtles("jobs")).text
    assert jobs.count("go_to x=40 y=70 z=0, cancelled") == 1
    assert "for goal 1, go_to x=20 y=70 z=0, done" in jobs
    await asyncio.sleep(2)
    assert (await control_server.turtles("jobs")).text == jobs
    assert "goal 1" in (await control_server.turtles("goals")).text

    detector.player = 17, 0
    await until(lambda: shows_job(control_server, "for goal 1, go_to x=40 y=70 z=0, done"))


@pytest.mark.parametrize("what", ["the detector is gone", "the player logged out", "in another dimension"])
async def test_while_nobody_knows_where_the_player_is_turtles_go_anywhere(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector, what: str
):
    await control_server.turtles("run", 7, "go_to", 100, 64, 0)
    await until(lambda: shows_job(control_server, "waits"))
    if what == "the detector is gone":
        await detector.leave()
    elif what == "the player logged out":
        detector.player = None
    else:
        detector.is_in_its_dimension = False
    await until(lambda: knows_player(control_server, False))
    assert (await control_server.turtles("wait")).exit_code == 0
    assert turtle.position == Position(100, 64, 0, "east")


async def test_without_the_setting_nobody_asks_for_the_player(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    control_server.write_rules("")
    await asyncio.sleep(0.3)
    detector.seen.clear()
    assert (await control_server.turtles("run", 7, "go_to", 100, 64, 0, "--wait")).exit_code == 0
    assert {command["action"] for command in detector.seen} == {"status"}
    assert "of the player" not in (await control_server.turtles("base")).text


async def test_a_person_can_still_cancel_a_job_that_waits(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    await control_server.turtles("run", 7, "go_to", 40, 64, 0)
    await until(lambda: shows_job(control_server, "waits"))
    assert "cancelled" in (await control_server.turtles("cancel", 7)).text
    control_server.write_goal("see", SEE)
    held_back = await control_server.turtles("goal", "see", "[20]")
    assert "turtles resume 7" in held_back.text + await control_server.wait_for("turtle 7")


@pytest.mark.parametrize("longest_wait", [1.0])
async def test_the_page_never_hears_who_the_player_is_or_where(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector
):
    async with control_server.open_page() as page:
        heard = [page.everything]

        async def listen() -> None:
            while True:
                heard.append(await page.read())

        listening = asyncio.create_task(listen())
        for method in (["getPlayer", PLAYER], ["isPlayerInRange", 9, PLAYER]):
            assert (await control_server.turtles("send", 9, "callPeripheral", "right", *method)).exit_code == 0
        await control_server.turtles("send", 9, "callPeripheral", "right", "getName")
        await put(control_server, 31, 64, 0)
        await control_server.turtles("send", 7, "forward")
        await control_server.turtles("run", 7, "go_to", 40, 64, 0, "--wait")
        await asyncio.sleep(0.2)
        listening.cancel()
    async with control_server.open_page() as page:
        heard.append(page.everything)

    told = json.dumps(heard)
    assert "getName" in told
    assert "waits, since 32 64 0" in told
    log = (control_server.home / "control-server.log").read_text()
    # A time such as 1797917717.771492 has the same digits, but more in front of them.
    secret = re.compile(rf"{PLAYER}|(?<!\d)(7\.77|8\.88)")
    assert not any(map(secret.search, (told, log)))


# In the chunk to the west of the door, where turtles may not go while the player is in the chunk 1 0.
WEST: set[Place] = {(-7, 37, -5), (-10, 37, -5)}


@pytest.fixture
async def mine(control_server: ControlServer, turtle: FakeTurtle, detector: Detector) -> None:
    """The mine of `tests/test_mine_from_door.py`, all of it on the map."""
    await live_above_the_mine(control_server, turtle)
    await control_server.turtles("home", 7)
    turtle.blocks |= dict.fromkeys(WEST, DIAMOND)
    await see_the_rock(control_server, turtle)


async def test_a_turtle_leaves_the_ore_past_the_edge_and_takes_the_rest(
    control_server: ControlServer, turtle: FakeTurtle, detector: Detector, mine: None
):
    await detector.move_player(24, 8)
    before = set(turtle.blocks)
    done = await control_server.turtles("run", 7, "mine_from_door", *DOOR, '["diamond"]', "--wait")
    assert done.exit_code == 0, done.text
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR | WEST
    assert min(x for x, _, _ in before - set(turtle.blocks)) == 0
    assert turtle.position == HOME

    await detector.move_player(8, 8)
    done = await control_server.turtles("run", 7, "mine_from_door", *DOOR, '["diamond"]', "--wait")
    assert done.exit_code == 0, done.text
    assert left(turtle, DIAMOND) == IN_THE_WALL | BEHIND_THE_OTHER_DOOR


@pytest.mark.parametrize("player", [(24, 8), (56, 8)], ids=["near the door", "far from all of it"])
async def test_a_turtle_comes_home_by_itself_once_the_player_has_left_its_tunnel_behind(
    control_server: ControlServer,
    turtle: FakeTurtle,
    detector: Detector,
    mine: None,
    player: tuple[float, float],
):
    turtle.seconds_per_command = 0.03
    await control_server.turtles("goal", "mine_from_doors", "hill", '["diamond"]', "--turtles", 7)
    async with asyncio.timeout(30):
        while turtle.position is None or turtle.position.x > -2 or turtle.position.z > -3:
            await asyncio.sleep(0.01)
    detector.player = player
    await goal_says(control_server, "waiting for the player to come closer to more ore", seconds=30)
    await control_server.wait_for("turtle 7.*idle", seconds=30)
    assert (-10, 37, -5) in left(turtle, DIAMOND)
    assert turtle.position == HOME
    jobs = (await control_server.turtles("jobs")).text
    assert "cancelled" not in jobs
    assert "failed" not in jobs

    turtle.seconds_per_command = 0
    detector.player = 8, 8
    await goal_says(control_server, "done at", seconds=40)
    assert left(turtle, DIAMOND) == IN_THE_WALL


async def is_refused(control_server: ControlServer, action: str) -> bool:
    return MAY_NOT_RUN in (await control_server.turtles("send", 7, action)).text


async def shows_job(control_server: ControlServer, pattern: str) -> bool:
    return re.search(pattern, (await control_server.turtles("jobs")).text) is not None
