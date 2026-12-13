import asyncio
import logging
import time
from collections.abc import Iterator
from typing import Any

import msgspec
from aiohttp.web import WebSocketResponse

from server.connection import CommandFailed, Connection
from server.map import Map
from server.messages import AIR, Block, Command, Position, Result, Side
from server.store import LoggedCommand, State, Store

log = logging.getLogger(__name__)

# Each move, and the sides where it can bring a new block into view.
MOVES: dict[str, tuple[Side, ...]] = {
    "forward": ("front", "up", "down"),
    "back": ("front", "up", "down"),
    "up": ("front", "up", "down"),
    "down": ("front", "up", "down"),
    "turnLeft": ("front",),
    "turnRight": ("front",),
}
INSPECTIONS: dict[str, Side] = {"inspect": "front", "inspectUp": "up", "inspectDown": "down"}

# All in seconds.
DEFAULT_LIMIT = 30.0  # outlasts most stalls of a Minecraft server
STATUS_INTERVAL = 30.0  # Cloudflare drops a connection after 125 of silence, and a turtle hangs up after 90
STATUS_LIMIT = 10.0


class Turtle:
    def __init__(self, state: State, store: Store, map: Map):
        self.state = state
        self._store = store
        self._map = map
        self._connection: Connection | None = None
        self._line = asyncio.Lock()

    @property
    def online(self) -> bool:
        # Until the turtle has answered, the state is from before it connected, and a crash may have moved it since.
        return self._connection is not None and self._connection.has_answered

    async def command(
        self, action: str, arguments: list[Any], limit: float = DEFAULT_LIMIT, *, look: bool = True
    ) -> list[Any]:
        """Returns what the turtle's function returned. Commands wait in line, and the limit starts when this one is sent.

        After a move, the turtle looks around for the map unless `look` is off.
        """
        async with self._line:
            self._check(action)
            return await self._send(action, arguments, limit, MOVES.get(action, ()) if look else ())

    async def set_position(self, position: Position) -> None:
        async with self._line:
            await self._send("setPosition", [position.x, position.y, position.z, position.facing], DEFAULT_LIMIT)

    def stop(self) -> None:
        self.state.stopped = True
        self._store.save(self.state)

    def resume(self) -> None:
        self.state.stopped = False
        self._store.save(self.state)

    def last_commands(self, count: int) -> list[LoggedCommand]:
        return self._store.last_commands(self.state.id, count)

    async def serve(self, socket: WebSocketResponse) -> None:
        """Keeps the turtle online until the connection closes."""
        if self._connection is not None:
            return
        connection = self._connection = Connection(socket)
        log.info("turtle %d connected", self.state.id)
        status = asyncio.create_task(self._keep_asking_status())
        try:
            await connection.listen()
        finally:
            status.cancel()
            if self._connection is connection:
                self._connection = None
            log.info("turtle %d disconnected", self.state.id)

    async def is_answering(self) -> bool:
        async with self._line:
            try:
                await self._ask(Command(0, "status", []), STATUS_LIMIT)
            except CommandFailed:
                return False
            return True

    def hang_up(self) -> None:
        if self._connection is not None:
            self._connection.hang_up()

    def _check(self, action: str) -> None:
        """Every command passes this before it is sent."""
        if self.state.stopped:
            raise CommandFailed(f"turtle {self.state.id} is stopped")
        if action in MOVES and self.state.position is None:
            raise CommandFailed(f"turtle {self.state.id} has no position yet, so it could not keep track of a move")

    async def _send(self, action: str, arguments: list[Any], limit: float, look: tuple[Side, ...] = ()) -> list[Any]:
        if self._connection is None:
            raise CommandFailed(f"turtle {self.state.id} is offline")
        id = self._store.log_command(self.state.id, action, arguments)
        try:
            result = await self._ask(Command(id, action, arguments, look), limit)
        except CommandFailed as failure:
            self._store.log_failure(id, str(failure))
            raise
        self._store.log_result(id, msgspec.structs.replace(result, seen={}))
        if result.error is not None:
            raise CommandFailed(result.error)
        return result.returned or []

    async def _ask(self, command: Command, limit: float) -> Result:
        if self._connection is None:
            raise CommandFailed(f"turtle {self.state.id} is offline")
        try:
            result = await self._connection.ask(command, limit)
        except CommandFailed:
            self._connection = None
            raise
        self.state.position = result.position
        self.state.fuel = result.fuel
        self.state.last_seen = time.time()
        self._store.save(self.state)
        self._add_to_map(command.action, result)
        return result

    def _add_to_map(self, action: str, result: Result) -> None:
        if result.position is None:
            return
        self._map.see(result.position.place, AIR)
        for side, block in result.seen.items():
            self._map.see(result.position.beside(side), block or AIR)
        if action in INSPECTIONS and result.returned is not None:
            found, block = result.returned
            self._map.see(result.position.beside(INSPECTIONS[action]), msgspec.convert(block, Block) if found else AIR)

    async def _keep_asking_status(self) -> None:
        while await self.is_answering():
            await asyncio.sleep(STATUS_INTERVAL)


class Fleet:
    def __init__(self, store: Store, map: Map):
        self.map = map
        self._store = store
        self._turtles = {state.id: Turtle(state, store, map) for state in store.states()}

    def __iter__(self) -> Iterator[Turtle]:
        return iter(self._turtles.values())

    def get(self, id: int) -> Turtle | None:
        return self._turtles.get(id)

    def admit(self, id: int) -> Turtle:
        """Returns the turtle with this ID, which joins the fleet if it is new."""
        if id not in self._turtles:
            self._turtles[id] = Turtle(State(id), self._store, self.map)
        return self._turtles[id]
