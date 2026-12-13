"""What the command line tool reaches, through a socket file that only this computer's user can open."""

from typing import Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler
from msgspec import Struct

from server.connection import CommandFailed
from server.fleet import DEFAULT_LIMIT, Fleet, Turtle
from server.messages import Position


class CommandRequest(Struct):
    action: str
    arguments: list[Any] = []
    limit: float = DEFAULT_LIMIT


def local_app(fleet: Fleet) -> web.Application:
    def named(request: web.Request) -> Turtle:
        id = int(request.match_info["id"])
        turtle = fleet.get(id)
        if turtle is None:
            raise CommandFailed(f"no turtle with the ID {id} has ever connected")
        return turtle

    def chosen(request: web.Request) -> list[Turtle]:
        return [named(request)] if "id" in request.match_info else list(fleet)

    async def turtles(request: web.Request) -> web.Response:
        return _json([_described(turtle) for turtle in fleet])

    async def turtle(request: web.Request) -> web.Response:
        turtle = named(request)
        return _json(_described(turtle) | {"last_commands": turtle.last_commands(10)})

    async def command(request: web.Request) -> web.Response:
        turtle = named(request)
        asked = msgspec.json.decode(await request.read(), type=CommandRequest)
        returned = await turtle.command(asked.action, asked.arguments, asked.limit)
        return _json(_described(turtle) | {"returned": returned})

    async def position(request: web.Request) -> web.Response:
        turtle = named(request)
        await turtle.set_position(msgspec.json.decode(await request.read(), type=Position))
        return _json(_described(turtle))

    async def home(request: web.Request) -> web.Response:
        turtle = named(request)
        turtle.set_home()
        return _json(_described(turtle))

    async def stop(request: web.Request) -> web.Response:
        for turtle in chosen(request):
            turtle.stop()
        return _json([_described(turtle) for turtle in chosen(request)])

    async def resume(request: web.Request) -> web.Response:
        for turtle in chosen(request):
            turtle.resume()
        return _json([_described(turtle) for turtle in chosen(request)])

    async def block(request: web.Request) -> web.Response:
        x, y, z = (int(request.match_info[axis]) for axis in ("x", "y", "z"))
        return _json(fleet.map.at((x, y, z)))

    app = web.Application(middlewares=[_report_failures])
    app.add_routes(
        [
            web.get("/turtles", turtles),
            web.get(r"/turtles/{id:-?\d+}", turtle),
            web.post(r"/turtles/{id:-?\d+}/commands", command),
            web.put(r"/turtles/{id:-?\d+}/position", position),
            web.put(r"/turtles/{id:-?\d+}/home", home),
            web.post(r"/turtles/{id:-?\d+}/stop", stop),
            web.post(r"/turtles/{id:-?\d+}/resume", resume),
            web.post("/stop", stop),
            web.post("/resume", resume),
            web.get(r"/map/{x:-?\d+}/{y:-?\d+}/{z:-?\d+}", block),
        ]
    )
    return app


@web.middleware
async def _report_failures(request: web.Request, handler: Handler) -> web.StreamResponse:
    try:
        return await handler(request)
    except CommandFailed as failure:
        return _json({"error": str(failure)}, status=409)
    except msgspec.DecodeError as problem:
        return _json({"error": str(problem)}, status=400)


def _described(turtle: Turtle) -> dict[str, Any]:
    return msgspec.structs.asdict(turtle.state) | {"online": turtle.online}


def _json(value: Any, status: int = 200) -> web.Response:
    return web.Response(body=msgspec.json.encode(value), status=status, content_type="application/json")
