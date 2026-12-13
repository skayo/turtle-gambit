"""What turtles reach through the tunnel. Anyone on the internet can reach it too, so it serves nothing else."""

import hmac
from pathlib import Path

from aiohttp import web

from server.config import Config
from server.fleet import Fleet

TURTLE_FILES = Path(__file__).parent.parent / "turtle"


def public_app(fleet: Fleet, config: Config) -> web.Application:
    async def install(request: web.Request) -> web.Response:
        return web.Response(text=(TURTLE_FILES / "install.lua").read_text().replace("{address}", config.address))

    async def program(request: web.Request) -> web.Response:
        return web.Response(text=(TURTLE_FILES / "turtle.lua").read_text())

    async def connect(request: web.Request) -> web.WebSocketResponse:
        sent = request.headers.get("Authorization", "")
        if not hmac.compare_digest(sent.encode(), f"Bearer {config.token}".encode()):
            raise web.HTTPUnauthorized
        turtle = fleet.admit(int(request.match_info["id"]))
        # A crash can leave two copies of a turtle that was crossing into another chunk, and both have its ID.
        if await turtle.is_answering():
            raise web.HTTPConflict
        socket = web.WebSocketResponse(compress=False)
        await socket.prepare(request)
        await turtle.serve(socket)
        return socket

    app = web.Application()
    app.add_routes(
        [
            web.get("/install", install),
            web.get("/turtle.lua", program),
            web.get(r"/turtles/{id:\d+}", connect),
        ]
    )
    return app
