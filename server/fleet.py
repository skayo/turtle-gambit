import asyncio
import logging
import time
from collections.abc import Iterator
from typing import Any, TypeIs

import msgspec
from aiohttp.web import WebSocketResponse

from server.connection import CommandFailed, Connection
from server.map import Map
from server.messages import AIR, Block, Command, Move, Place, Position, Result, Side
from server.store import LoggedCommand, State, Store
from server.way import distance, fewest_moves

log = logging.getLogger(__name__)

# Each move, and the sides where it can bring a new block into view.
MOVES: dict[Move, tuple[Side, ...]] = {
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


class TurtleStopped(CommandFailed):
    """The command was never sent, because someone stopped the turtle."""


class TooLittleFuel(CommandFailed):
    """The move was never sent, because it would leave too little fuel to get home."""


class Turtle:
    def __init__(self, state: State, store: Store, map: Map):
        self.state = state
        self._store = store
        self._map = map
        self._connection: Connection | None = None
        self._line = asyncio.Lock()
        self._resumed = asyncio.Event()
        if not state.stopped:
            self._resumed.set()
        self._most_moves_home: int | None = None
        """The way home takes no more moves than this, or nobody has counted them yet."""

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
            await self._check(action)
            sides = MOVES[action] if look and _is_move(action) else ()
            return await self._send(action, arguments, limit, sides)

    async def set_position(self, position: Position) -> None:
        async with self._line:
            await self._send("setPosition", [position.x, position.y, position.z, position.facing], DEFAULT_LIMIT)

    def set_home(self) -> None:
        """Makes the place where the turtle stands its home."""
        if self.state.position is None:
            raise CommandFailed(f"turtle {self.state.id} has no position yet, so it cannot have a home")
        self.state.home = self.state.position
        self._most_moves_home = 0
        self._store.save(self.state)

    def stop(self) -> None:
        self.state.stopped = True
        self._resumed.clear()
        self._store.save(self.state)

    def resume(self) -> None:
        self.state.stopped = False
        self._resumed.set()
        self._store.save(self.state)

    async def until_resumed(self) -> None:
        await self._resumed.wait()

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

    async def _check(self, action: str) -> None:
        """Every command passes this before it is sent."""
        if _is_move(action):
            await self._check_move(action)
        # This comes last, since someone can stop the turtle while the map is searched.
        if self.state.stopped:
            raise TurtleStopped(f"turtle {self.state.id} is stopped")

    async def _check_move(self, move: Move) -> None:
        position, home, fuel = self.state.position, self.state.home, self.state.fuel
        if position is None or home is None or fuel is None:
            raise CommandFailed(f"turtle {self.state.id} has no position yet, so it could not keep track of a move")
        place = position.after(move).place
        # Without any fuel, the game refuses the move by itself and says why.
        if place == position.place or fuel == 0:
            return

        # One move makes the way home at most one longer, so the map is searched only when that might be too much.
        fuel_left = fuel - 1
        if self._most_moves_home is None or self._most_moves_home + 1 > fuel_left:
            self._most_moves_home = await self._moves_between(position.place, home.place)
        if self._most_moves_home + 1 <= fuel_left:
            return
        moves_home = await self._moves_between(place, home.place)
        if moves_home > fuel_left:
            raise TooLittleFuel(
                f"the move would leave turtle {self.state.id} with {fuel_left} fuel, "
                f"and it needs {moves_home} to get home from there"
            )

    async def _moves_between(self, start: Place, goal: Place) -> int:
        """Along places known to be open, or in a straight line if those don't connect the two."""
        known = await asyncio.to_thread(fewest_moves, start, goal, self._map.is_open)
        return distance(start, goal) if known is None else known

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
        self._now_at(result.position)
        self.state.fuel = result.fuel
        self.state.last_seen = time.time()
        self._store.save(self.state)
        self._add_to_map(command.action, result)
        return result

    def _now_at(self, position: Position | None) -> None:
        before = self.state.position
        moves = None if before is None or position is None else distance(before.place, position.place)
        if self._most_moves_home is not None:
            self._most_moves_home = self._most_moves_home + moves if moves in (0, 1) else None
        self.state.position = position
        if self.state.home is None:
            self.state.home = position

    def _add_to_map(self, action: str, result: Result) -> None:
        if result.position is None:
            return
        self._see(result.position.place, AIR)
        for side, block in result.seen.items():
            self._see(result.position.beside(side), block or AIR)
        if action in INSPECTIONS and result.returned is not None:
            found, block = result.returned
            self._see(result.position.beside(INSPECTIONS[action]), msgspec.convert(block, Block) if found else AIR)

    def _see(self, place: Place, block: Block) -> None:
        if self._map.is_open(place) and not block.is_open:
            self._most_moves_home = None  # the way home may have led through there
        self._map.see(place, block)

    async def _keep_asking_status(self) -> None:
        while await self.is_answering():
            await asyncio.sleep(STATUS_INTERVAL)


def _is_move(action: str) -> TypeIs[Move]:
    return action in MOVES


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
