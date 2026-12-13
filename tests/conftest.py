import asyncio
import os
import re
import shutil
import signal
import socket
import sys
import tempfile
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import pytest

PROGRAMS = Path(sys.executable).parent


@dataclass
class Answer:
    text: str
    exit_code: int


class ControlServer:
    """The control server and the command line tool, run as the programs a person would run."""

    token = "test-token"

    def __init__(self, home: Path):
        self.port = free_port()
        self.address = f"http://127.0.0.1:{self.port}"
        self._environment = os.environ | {"TURTLE_GAMBIT_HOME": str(home)}
        self._log = home / "control-server.log"
        (home / "config.toml").write_text(
            f'address = "{self.address}"\ntoken = "{self.token}"\nport = {self.port}\n',
        )

    async def start(self) -> None:
        with self._log.open("ab") as log:
            self._process = await asyncio.create_subprocess_exec(
                PROGRAMS / "control-server", env=self._environment, stdout=log, stderr=log
            )
        while (await self.turtles("list")).exit_code != 0:
            assert self._process.returncode is None, self._log.read_text()
            await asyncio.sleep(0.05)

    async def stop(self) -> None:
        self._process.send_signal(signal.SIGTERM)
        await asyncio.wait_for(self._process.wait(), 10)

    async def turtles(self, *arguments: object) -> Answer:
        process = await asyncio.create_subprocess_exec(
            PROGRAMS / "turtles",
            *map(str, arguments),
            env=self._environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        assert process.returncode is not None
        return Answer(output.decode().strip(), process.returncode)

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
