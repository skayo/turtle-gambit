import asyncio

import msgspec
from aiohttp.web import WebSocketResponse

from server.messages import Command, Result


class CommandFailed(Exception):
    """A command that was refused, went unanswered, or raised an error on the turtle. Its text says which."""


class ConnectionLost(CommandFailed):
    """The turtle is offline, or went offline before it answered."""


class Connection:
    """A turtle's open socket, which carries one command at a time.

    A turtle misses any message that arrives while it acts, so a command that goes unanswered ends the connection,
    and the turtle starts over on a new one.
    """

    def __init__(self, socket: WebSocketResponse):
        self.has_answered = False
        self._socket = socket
        self._waiting: tuple[int, asyncio.Future[Result]] | None = None
        self._hanging_up: asyncio.Task[bool] | None = None

    async def ask(self, command: Command, limit: float) -> Result:
        assert self._waiting is None
        answer = asyncio.get_running_loop().create_future()
        self._waiting = command.id, answer
        result = None
        try:
            async with asyncio.timeout(limit):
                await self._socket.send_str(msgspec.json.encode(command).decode())
                result = await answer
                self.has_answered = True
                return result
        except TimeoutError:
            raise ConnectionLost(f"no answer within {limit:g} seconds") from None
        except ConnectionError:
            raise ConnectionLost("the connection closed before the command was sent") from None
        finally:
            self._waiting = None
            if result is None:
                self.hang_up()

    async def listen(self) -> None:
        """Takes in the turtle's answers until the connection closes."""
        try:
            async for message in self._socket:
                result = msgspec.json.decode(message.data, type=Result)
                if self._waiting is not None:
                    id, answer = self._waiting
                    if result.id == id and not answer.done():
                        answer.set_result(result)
        finally:
            if self._waiting is not None:
                _, answer = self._waiting
                if not answer.done():
                    answer.set_exception(ConnectionLost("the connection closed before the turtle answered"))

    def hang_up(self) -> None:
        """Closes the connection without waiting for a turtle that may be gone."""
        if self._hanging_up is None:
            self._hanging_up = asyncio.create_task(self._socket.close())
