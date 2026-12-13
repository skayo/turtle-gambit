"""What a browser on this computer reaches: the GUI, everything it shows as it changes, and its stop button."""

import asyncio
import contextlib
from collections import defaultdict
from pathlib import Path
from typing import Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler

from server.feed import Feed, Follower
from server.fleet import Fleet, Turtle
from server.jobs import Jobs
from server.messages import Block, Place
from server.previews import Previews
from server.store import LoggedCommand, Store

BUILT_PAGE = Path(__file__).parent.parent / "gui/dist"
NOT_BUILT = (
    "The page is not built yet. Run `npm install` and `npm run build` in gui/, and start the control server again."
)
COMMANDS_AT_FIRST = 5000  # what a mining turtle does in about 45 minutes


def page_app(fleet: Fleet, jobs: Jobs, store: Store, feed: Feed, previews: Previews) -> web.Application:
    def told(turtle: Turtle, commands: list[LoggedCommand]) -> dict[str, Any]:
        return jobs.described(turtle) | {"commands": commands}

    def last_ended(turtle: Turtle) -> list[LoggedCommand]:
        last = reversed(turtle.last_commands(COMMANDS_AT_FIRST))
        return [command for command in last if command.result or command.failure]

    async def index(request: web.Request) -> web.StreamResponse:
        page = BUILT_PAGE / "index.html"
        return web.FileResponse(page) if page.exists() else web.Response(text=NOT_BUILT, status=404)

    async def live(request: web.Request) -> web.WebSocketResponse:
        """Tells a page everything that is known, and then each change."""
        # Not an event stream, since a browser allows one address six requests at a time. Six open pages would use
        # them all up, and the stop button could not get through.
        socket = web.WebSocketResponse(compress=False)
        await socket.prepare(request)
        with feed.follow() as follower:
            async with asyncio.TaskGroup() as tasks:
                telling = tasks.create_task(tell(socket, follower))
                await socket.receive()  # a page sends nothing but its goodbye
                telling.cancel()
        return socket

    async def tell(socket: web.WebSocketResponse, follower: Follower) -> None:
        shown: list[str] | None = None

        async def send(turtles: list[dict[str, Any]], blocks: list[dict[str, Any]]) -> None:
            nonlocal shown
            news: dict[str, Any] = {"turtles": turtles, "blocks": blocks}
            to_show = previews.all()
            if (ids := [preview.id for preview in to_show]) != shown:
                shown = ids
                news["previews"] = [preview.told() for preview in to_show]
            await socket.send_str(msgspec.json.encode(news).decode())

        # The page is gone once sending fails.
        with contextlib.suppress(ConnectionResetError):
            blocks = await asyncio.to_thread(fleet.map.everything)
            await send([told(turtle, last_ended(turtle)) for turtle in fleet], blocks)

            while news := await follower.read():
                turtles = [
                    told(turtle, [store.command(id) for id in commands])
                    for id, commands in news.turtles.items()
                    if (turtle := fleet.get(id))
                ]
                await send(turtles, _told_once(news.blocks))
            await socket.close()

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


def _told_once(blocks: dict[Place, Block]) -> list[dict[str, Any]]:
    """Each block with all its places, since a scan finds the same few kinds in thousands of places."""
    places: defaultdict[int, list[Place]] = defaultdict(list)
    for place, block in blocks.items():
        places[id(block)].append(place)
    kinds = {id(block): block for block in blocks.values()}
    return [{"name": kinds[id].name, "state": kinds[id].state, "places": held} for id, held in places.items()]


@web.middleware
async def _refuse_other_websites(request: web.Request, handler: Handler) -> web.StreamResponse:
    # A website can make its own address lead here, and would then read where the turtles are.
    if request.host.partition(":")[0] not in ("localhost", "127.0.0.1"):
        raise web.HTTPForbidden
    # It can also stop a turtle or open a WebSocket here from its own page, and the browser then says whose page it is.
    own = f"http://{request.host}"
    if request.headers.get("Origin", own) != own:
        raise web.HTTPForbidden
    response = await handler(request)
    # After a new build, a page from before it would ask for files that are gone.
    response.headers.setdefault("Cache-Control", "no-cache")
    return response
