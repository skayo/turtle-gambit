"""What a browser on this computer reaches: the GUI, everything it shows as it changes, and its stop button."""

import asyncio
import contextlib
from pathlib import Path
from typing import Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler

from server.feed import Feed
from server.fleet import Fleet, Turtle
from server.jobs import Jobs
from server.store import LoggedCommand, Store

BUILT_PAGE = Path(__file__).parent.parent / "gui/dist"
NOT_BUILT = (
    "The page is not built yet. Run `npm install` and `npm run build` in gui/, and start the control server again."
)
COMMANDS_AT_FIRST = 5000  # what a mining turtle does in about 45 minutes


def page_app(fleet: Fleet, jobs: Jobs, store: Store, feed: Feed) -> web.Application:
    def told(turtle: Turtle, commands: list[LoggedCommand]) -> dict[str, Any]:
        return jobs.described(turtle) | {"commands": commands}

    def last_ended(turtle: Turtle) -> list[LoggedCommand]:
        last = reversed(turtle.last_commands(COMMANDS_AT_FIRST))
        return [command for command in last if command.result or command.failure]

    async def index(request: web.Request) -> web.StreamResponse:
        page = BUILT_PAGE / "index.html"
        return web.FileResponse(page) if page.exists() else web.Response(text=NOT_BUILT, status=404)

    async def live(request: web.Request) -> web.StreamResponse:
        """Sends everything that is known, and then each change."""
        stream = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await stream.prepare(request)

        async def send(event: str, turtles: list[dict[str, Any]], blocks: list[dict[str, Any]]) -> None:
            data = msgspec.json.encode({"turtles": turtles, "blocks": blocks})
            await stream.write(f"event: {event}\ndata: ".encode() + data + b"\n\n")

        # The page is gone once a write fails.
        with feed.follow() as follower, contextlib.suppress(ConnectionResetError):
            blocks = await asyncio.to_thread(fleet.map.everything)
            await send("everything", [told(turtle, last_ended(turtle)) for turtle in fleet], blocks)

            while news := await follower.read():
                turtles = [
                    told(turtle, [store.command(id) for id in commands])
                    for id, commands in news.turtles.items()
                    if (turtle := fleet.get(id))
                ]
                blocks = [
                    {"name": block.name, "state": block.state, "places": [place]}
                    for place, block in news.blocks.items()
                ]
                await send("changes", turtles, blocks)
        return stream

    def named(request: web.Request) -> Turtle:
        turtle = fleet.get(int(request.match_info["id"]))
        if turtle is None:
            raise web.HTTPNotFound
        return turtle

    async def stop(request: web.Request) -> web.Response:
        named(request).stop()
        return web.Response(status=204)

    async def resume(request: web.Request) -> web.Response:
        named(request).resume()
        return web.Response(status=204)

    async def close(app: web.Application) -> None:
        feed.close()

    app = web.Application(middlewares=[_refuse_other_websites])
    app.on_shutdown.append(close)
    app.add_routes(
        [
            web.get("/", index),
            web.get("/live", live),
            web.post(r"/turtles/{id:-?\d+}/stop", stop),
            web.post(r"/turtles/{id:-?\d+}/resume", resume),
        ]
    )
    if BUILT_PAGE.exists():
        app.router.add_static("/", BUILT_PAGE)
    return app


@web.middleware
async def _refuse_other_websites(request: web.Request, handler: Handler) -> web.StreamResponse:
    # A website can make its own address lead here, and would then read where the turtles are.
    if request.host.partition(":")[0] not in ("localhost", "127.0.0.1"):
        raise web.HTTPForbidden
    # It can also post here from its own page. It can't read the answer, but by then the turtle has stopped.
    if request.method == "POST" and request.headers.get("Origin") != f"http://{request.host}":
        raise web.HTTPForbidden
    response = await handler(request)
    # After a new build, a page from before it would ask for files that are gone.
    response.headers.setdefault("Cache-Control", "no-cache")
    return response
