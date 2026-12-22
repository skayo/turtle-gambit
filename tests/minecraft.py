import asyncio
import os
import shutil
import signal
import socket
import struct
from pathlib import Path

from tests.conftest import free_port

INSTALL = Path(os.environ.get("MINECRAFT_SERVER", "~/.cache/turtle-gambit/minecraft-server")).expanduser()

PROPERTIES = """\
server-ip=127.0.0.1
server-port={port}
online-mode=false
white-list=true
level-type=minecraft\\:flat
generate-structures=false
spawn-animals=false
spawn-monsters=false
spawn-protection=0
max-tick-time=-1
enable-rcon=true
rcon.port={rcon_port}
rcon.password=tests
"""

# The mod denies private addresses unless an earlier rule allows them.
MOD_CONFIG = """\
[http]
[[http.rules]]
host = "127.0.0.1"
action = "allow"
"""

FIELD = "0 0 47 47"


class Minecraft:
    """A private Minecraft server on this computer, with CC: Tweaked as its only mod and nobody in it."""

    def __init__(self, folder: Path):
        self.folder = folder
        self._rcon_port = free_port()
        (folder / "config").mkdir()
        (folder / "config/computercraft-server.toml").write_text(MOD_CONFIG)
        (folder / "server.properties").write_text(PROPERTIES.format(port=free_port(), rcon_port=self._rcon_port))
        for name in ("libraries", "mods", "eula.txt"):
            (folder / name).symlink_to(INSTALL / name)

    async def start(self) -> None:
        java = shutil.which("java")
        assert java is not None
        [arguments] = INSTALL.glob("libraries/net/neoforged/neoforge/*/unix_args.txt")
        with (self.folder / "console.log").open("ab") as log:
            self._process = await asyncio.create_subprocess_exec(
                java, "-Xmx2G", f"@{arguments}", "nogui", cwd=self.folder, stdout=log, stderr=log
            )
        while True:
            assert self._process.returncode is None, (self.folder / "console.log").read_text()[-2000:]
            try:
                self._console = _Console(self._rcon_port)
                return
            except ConnectionError:
                await asyncio.sleep(0.1)

    async def stop(self) -> None:
        self.run("stop")
        await self._process.wait()

    async def crash(self) -> None:
        self._process.send_signal(signal.SIGKILL)
        await self._process.wait()

    def run(self, command: str) -> str:
        return self._console.run(command).strip()

    def place_turtle(
        self,
        id: int,
        x: int,
        y: int,
        z: int,
        types: str,
        tool: str = "diamond_pickaxe",
        scans: bool = False,
        fuel: int = 1000,
    ) -> None:
        """Puts down a turtle that is on and has a tool, with a line already typed into it."""
        files = self.folder / f"world/computercraft/computer/{id}"
        files.mkdir(parents=True)
        (files / "startup.lua").write_text(f'shell.run("{types}")')
        scanner = 'LeftUpgrade:{id:"advancedperipherals:geoscanner_turtle"},' if scans else ""
        kept = f'{{ComputerId:{id},Fuel:{fuel},On:1b,{scanner}RightUpgrade:{{id:"minecraft:{tool}"}}}}'
        self.run(f"setblock {x} {y} {z} computercraft:turtle_normal[facing=north]{kept}")

    def fill_turtle(self, x: int, y: int, z: int, **slots: str) -> None:
        """Puts these items into a turtle, as in `slot5="minecraft:coal 37"`, counted from 0. The others stay as is.

        What an item carries comes last, as in `slot0="computercraft:turtle_normal 1 {...}"`.
        After `item replace`, the turtle's program hears of the items only once something else happens to the turtle.
        """

        def written(slot: str, name: str, count: str, components: str = "{}") -> str:
            return f'{{Slot:{slot.removeprefix("slot")}b,id:"{name}",count:{count},components:{components}}}'

        items = ",".join(written(slot, *item.split(maxsplit=2)) for slot, item in slots.items())
        self.run(f"data merge block {x} {y} {z} {{Items:[{items}]}}")

    def turtle_is_at(self, id: int, x: int, y: int, z: int, facing: str) -> bool:
        return self.is_block(f"computercraft:turtle_normal[facing={facing}]{{ComputerId:{id}}}", x, y, z)

    def is_block(self, block: str, x: int, y: int, z: int) -> bool:
        return self.run(f"execute if block {x} {y} {z} {block}") == "Test passed"


class _Console:
    """Minecraft's remote console: a length, an ID, a kind, and the text, each way."""

    LOGIN, COMMAND = 3, 2

    def __init__(self, port: int):
        self._socket = socket.create_connection(("127.0.0.1", port), timeout=30)
        self._file = self._socket.makefile("rb")
        self._exchange(self.LOGIN, "tests")

    def run(self, command: str) -> str:
        return self._exchange(self.COMMAND, command)

    def _exchange(self, kind: int, text: str) -> str:
        body = struct.pack("<ii", 0, kind) + text.encode() + b"\0\0"
        self._socket.sendall(struct.pack("<i", len(body)) + body)
        [length] = struct.unpack("<i", self._file.read(4))
        return self._file.read(length)[8:-2].decode()
