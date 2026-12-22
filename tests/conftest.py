import asyncio
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import sys
import tempfile
from collections import defaultdict
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Any

import aiohttp
import msgspec
import pytest

from server.fleet import DIGS, INSPECTIONS, MOVES, PLACINGS
from server.messages import Place, Position

PROGRAMS = Path(sys.executable).parent


@dataclass
class Answer:
    text: str
    exit_code: int


type News = dict[str, Any]


class Page:
    """Follows the control server as the GUI does, without drawing any of it."""

    everything: News
    """What it heard when it opened."""

    def __init__(self, socket: aiohttp.ClientWebSocketResponse):
        self.previews: list[dict[str, Any]] = []
        """What the map shows of the work ahead."""
        self.answers: list[dict[str, Any]] = []
        """What a person has said about it."""
        self.requests: list[dict[str, Any]] = []
        """What a person has asked for."""
        self._socket = socket

    async def read(self) -> News:
        news = await self._socket.receive_json()
        self.previews = news.get("previews", self.previews)
        self.answers = news.get("answers", self.answers)
        self.requests = news.get("requests", self.requests)
        return news

    async def read_everything(self) -> News:
        """Reads the three parts that come when a page opens, as one."""
        first, beyond, last = [await self.read() for _ in range(3)]
        places: defaultdict[str, list[Any]] = defaultdict(list)
        for block in first["blocks"] + beyond["blocks"]:
            places[json.dumps([block["name"], block["state"]])] += block["places"]
        blocks = [dict(zip(("name", "state"), json.loads(kind))) | {"places": held} for kind, held in places.items()]
        return first | {"blocks": blocks, "turtles": last["turtles"]}

    async def wait_for(self, **state: Any) -> News:
        """Returns the first news of a turtle in this state."""
        async with asyncio.timeout(10):
            while True:
                news = await self.read()
                for turtle in news["turtles"]:
                    if all(turtle[name] == value for name, value in state.items()):
                        return news

    async def wait_for_previews(self, *stages: str) -> list[dict[str, Any]]:
        """Reads on until the map shows previews at just these stages, and returns them."""
        async with asyncio.timeout(10):
            while [preview["stage"] for preview in self.previews] != list(stages):
                await self.read()
        return self.previews


class ControlServer:
    """The control server and the command line tool, run as the programs a person would run."""

    token = "test-token"

    def __init__(self, home: Path):
        self.port = free_port()
        self.address = f"http://127.0.0.1:{self.port}"
        self._page_port = free_port()
        self.page = f"http://127.0.0.1:{self._page_port}"
        self._environment = os.environ | {"TURTLE_GAMBIT_HOME": str(home)}
        self._log = home / "control-server.log"
        self.program: list[str | Path] = [PROGRAMS / "control-server"]
        self.home = home
        (home / "scripts").mkdir()
        (home / "goals").mkdir()
        self.write_rules("")

    async def start(self) -> None:
        with self._log.open("ab") as log:
            self._process = await asyncio.create_subprocess_exec(
                *self.program, env=self._environment, stdout=log, stderr=log
            )
        while (await self.turtles("list")).exit_code != 0:
            assert self._process.returncode is None, self._log.read_text()
            await asyncio.sleep(0.05)

    async def stop(self) -> None:
        self._process.send_signal(signal.SIGTERM)
        await asyncio.wait_for(self._process.wait(), 10)

    async def crash(self) -> None:
        self._process.kill()
        await self._process.wait()

    async def begin_turtles(self, *arguments: object) -> asyncio.subprocess.Process:
        return await asyncio.create_subprocess_exec(
            PROGRAMS / "turtles",
            *map(str, arguments),
            env=self._environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

    async def turtles(self, *arguments: object) -> Answer:
        return await self.end_of(await self.begin_turtles(*arguments))

    async def end_of(self, process: asyncio.subprocess.Process) -> Answer:
        output, _ = await process.communicate()
        assert process.returncode is not None
        return Answer(output.decode().strip(), process.returncode)

    @contextlib.asynccontextmanager
    async def open_page(self) -> AsyncGenerator[Page]:
        async with aiohttp.ClientSession() as client, client.ws_connect(f"{self.page}/live", max_msg_size=0) as live:
            page = Page(live)
            page.everything = await page.read_everything()
            yield page

    async def restart_minutes_later(self, minutes: int) -> None:
        """Turtles have to connect again after this."""
        await self.stop()
        self.let_minutes_pass(minutes)
        await self.start()

    def let_minutes_pass(self, minutes: int) -> None:
        """Makes what the database holds of the map, the jobs, and the storage that much older.

        What a running server has in memory of the map stays as old as it was.
        """
        with contextlib.closing(sqlite3.connect(self.home / "turtles.db", autocommit=True)) as db:
            db.execute("UPDATE map SET seen = seen - ?", (60 * minutes,))
            db.execute("UPDATE jobs SET started = started - ?1, ended = ended - ?1", (60 * minutes,))
            db.execute("UPDATE stocks SET counted = counted - ?1, span = span - ?1", (60 * minutes,))

    def write_script(self, name: str, text: str) -> None:
        (self.home / f"scripts/{name}.py").write_text(text)

    def write_goal(self, name: str, text: str) -> None:
        (self.home / f"goals/{name}.py").write_text(text)

    def write_rules(self, text: str) -> None:
        """Puts the rules into the config file, after the lines that it cannot do without."""
        (self.home / "config.toml").write_text(
            f'address = "{self.address}"\ntoken = "{self.token}"\nport = {self.port}\npage_port = {self._page_port}\n'
            + text
        )

    def write_base(self, text: str) -> None:
        (self.home / "base.toml").write_text(text)

    async def wait_for(self, pattern: str, seconds: float = 10) -> str:
        """Returns the first line of `turtles list` that matches."""
        async with asyncio.timeout(seconds):
            while True:
                if found := re.search(f"^.*{pattern}.*$", (await self.turtles("list")).text, re.MULTILINE):
                    return found[0]
                await asyncio.sleep(0.05)


@pytest.fixture
async def control_server() -> AsyncIterator[ControlServer]:
    # The path of a socket file may hold about 100 characters, and pytest's own temporary folders are longer.
    home = Path(tempfile.mkdtemp(prefix="turtles-", dir="/tmp"))
    server = ControlServer(home)
    await server.start()
    yield server
    await server.stop()
    shutil.rmtree(home)


def free_port() -> int:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return free.getsockname()[1]


type Command = dict[str, Any]

SCANNER = "advancedperipherals:geo_scanner"
SCAN_RADIUS = 8
ITSELF: dict[str, Any] = {"name": "computercraft:turtle_normal", "state": {}, "tags": {"computercraft:turtle": True}}
NOTHING: dict[str, Any] = {"name": "minecraft:air", "state": {}, "tags": {}}
WATER: dict[str, Any] = {"name": "minecraft:water", "state": {"level": 0}, "tags": {"minecraft:replaceable": True}}


class FakeTurtle:
    """Speaks for a turtle program, in a world that is empty apart from `blocks`."""

    def __init__(self, server: ControlServer, id: int):
        self._server = server
        self._id = id
        self.blocks: dict[Place, dict[str, Any]] = {}
        self.position: Position | None = None
        self.fuel = 1000
        self.slots: list[dict[str, Any] | None] = [None] * 16
        self.selected = 0
        self.tool = "minecraft:diamond_pickaxe"
        self.other_tool: str | None = None
        self.seconds_per_command = 0.0
        self.seen: list[Command] = []
        self.answers: Callable[[Command], dict[str, Any] | None] = self.obey

    def obey(self, command: Command) -> dict[str, Any] | None:
        action = command["action"]
        if action == "setPosition":
            self.position = Position(*command["arguments"])
        elif action in MOVES:
            assert self.position
            after = self.position.after(action)
            there = self.blocks.get(after.place)
            if there and "minecraft:replaceable" not in there.get("tags", {}):
                return {"returned": [False, "Movement obstructed"]}
            if there and there["name"] != WATER["name"]:
                del self.blocks[after.place]
            self.fuel -= after.place != self.position.place
            self.position = after
            return {"returned": [True]}
        elif action in DIGS:
            assert self.position
            block = self.blocks.pop(self.position.beside(DIGS[action]), None)
            if block is None:
                return {"returned": [False, "Nothing to dig here"]}
            self._store(block["name"])
            return {"returned": [True]}
        elif action in INSPECTIONS:
            assert self.position
            block = self.blocks.get(self.position.beside(INSPECTIONS[action]))
            return {"returned": [True, block] if block else [False, "No block to inspect"]}
        elif action == "select":
            self.selected = command["arguments"][0] - 1
            return {"returned": [True]}
        elif action in PLACINGS:
            assert self.position
            place, stack = self.position.beside(PLACINGS[action]), self.slots[self.selected]
            if stack is None or place in self.blocks:
                return {"returned": [False, "Cannot place block here"]}
            self.blocks[place] = {"name": stack["name"]}
            self.slots[self.selected] = stack | {"count": stack["count"] - 1} if stack["count"] > 1 else None
            return {"returned": [True]}
        elif action == "scan":
            if self.other_tool != SCANNER:
                return {"returned": [False, "No Geo Scanner to scan with"]}
            return {"returned": [True], "scan": self._scan()}
        elif action == "tagsOf":
            named = command["arguments"]
            tags = {block["name"]: block["tags"] for block in self._around() if block["name"] in named}
            return {"returned": [tags]}
        elif action == "callPeripheral":
            return {"returned": [False, "No peripheral to call"]}
        elif action == "status":
            return {"returned": [], "equipment": {"left": self.tool, "right": self.other_tool}}
        return {"returned": []}

    def _around(self) -> list[dict[str, Any]]:
        """Every block in the cube of a scan, with air and the turtle itself, in the order of `Scan.runs`."""
        assert self.position
        x, y, z = self.position.place
        offsets = range(-SCAN_RADIUS, SCAN_RADIUS + 1)
        places = [(x + east, y + up, z + south) for up in offsets for south in offsets for east in offsets]
        return [ITSELF if place == (x, y, z) else self.blocks.get(place, NOTHING) for place in places]

    def _scan(self) -> dict[str, Any]:
        kinds: list[dict[str, Any]] = []
        runs: list[tuple[int, int]] = []
        for block, alike in groupby({"name": block["name"], "state": block["state"]} for block in self._around()):
            if block["name"] != NOTHING["name"] and block not in kinds:
                kinds.append(block)
            runs.append((kinds.index(block) + 1 if block in kinds else 0, len(list(alike))))
        return {"radius": SCAN_RADIUS, "kinds": kinds, "runs": runs}

    def _store(self, name: str) -> None:
        for slot, stack in enumerate(self.slots):
            if stack is None or (stack["name"] == name and stack["count"] < 64):
                self.slots[slot] = {"name": name, "count": 1 if stack is None else stack["count"] + 1}
                return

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
            await asyncio.sleep(self.seconds_per_command)
            answer = self.answers(command)
            if answer is not None:
                state = {"position": msgspec.to_builtins(self.position), "fuel": self.fuel, "slots": self.slots}
                with contextlib.suppress(ConnectionResetError):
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
