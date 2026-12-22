"""What a browser on this computer reaches: the GUI, everything it shows as it changes, and its buttons."""

import asyncio
import contextlib
import re
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from textwrap import shorten
from typing import Annotated, Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler
from msgspec import Meta, Struct

from server import base
from server.feed import Feed, Follower
from server.fleet import Fleet, Turtle
from server.jobs import Jobs
from server.messages import Block, Box, Place
from server.plan import checked
from server.previews import Previews, Shown, without_lists
from server.script import JobRefused, ScriptFailed, lacking
from server.store import Answer, Choice, Goal, Job, LoggedCommand, Request, Stock, Store, Verdict
from server.surroundings import box_around

BUILT_PAGE = Path(__file__).parent.parent / "gui/dist"
NOT_BUILT = (
    "The page is not built yet. Run `npm install` and `npm run build` in gui/, and start the control server again."
)
COMMANDS_AT_FIRST = 5000  # what a mining turtle does in about 45 minutes

# Both in seconds.
NEWS_GOES_BACK = 24 * 3600.0
SMALL_STEP = 60.0  # agents do most things in many jobs that take less than this
LONGEST_REPORT = 200
READ_REQUESTS_STAY = 3600.0  # seconds
SHOWS_FIRST = 24  # blocks from the turtle that the page looks at when it opens, in every direction
NOWHERE: Box = (1, 1, 1), (0, 0, 0)  # no place is between these

# The methods of a peripheral that take or return the name of a player, or tell where one is.
TELLS_OF_PLAYERS = re.compile("Player|Entit|Owner")

LONGEST_REQUEST = 2000
WORLD_REACHES = 30_000_000  # blocks from its middle, in every direction


class GivenAnswer(Struct):
    preview: str
    verdict: Verdict | None = None
    note: str = ""


type ToldBlocks = list[dict[str, Any]] | msgspec.Raw
type Send = Callable[[list[dict[str, Any]], ToldBlocks, dict[str, Any]], Awaitable[None]]
type Coordinate = Annotated[int, Meta(ge=-WORLD_REACHES, le=WORLD_REACHES)]


class GivenRequest(Struct):
    place: tuple[Coordinate, Coordinate, Coordinate]
    text: Annotated[str, Meta(max_length=LONGEST_REQUEST)]


def page_app(fleet: Fleet, jobs: Jobs, store: Store, feed: Feed, previews: Previews) -> web.Application:
    def told(turtle: Turtle, commands: list[LoggedCommand]) -> dict[str, Any]:
        return jobs.described(turtle) | {"commands": [one for one in commands if not _tells_of_a_player(one)]}

    def last_commands(turtles: list[int]) -> dict[int, list[LoggedCommand]]:
        """What each turtle did last, from the oldest on. These are tens of thousands of commands."""
        with store.for_a_thread() as its_own:
            commands = {turtle: its_own.last_commands(turtle, COMMANDS_AT_FIRST)[::-1] for turtle in turtles}
        return {id: [one for one in its_commands if one.result or one.failure] for id, its_commands in commands.items()}

    def ended_lately() -> dict[str, Any]:
        since = time.time() - NEWS_GOES_BACK
        with store.for_a_thread() as its_own:
            some_jobs = its_own.jobs(Choice(states=["done", "failed"], since=since))
            return ended(some_jobs, its_own.goals_ended_since(since))

    def ended(some_jobs: Iterable[Job], goals: Iterable[Goal]) -> dict[str, Any]:
        return {
            "jobs": [_told_job(job) for job in some_jobs if _is_news(job)],
            "goals": [goal for goal in goals if goal.state == "done"],
        }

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

    async def tell_everything(send: Send, follower: Follower) -> None:
        """Tells it in three parts, so that the map shows before all of it is there.

        First come the turtles with the blocks around the one that the page looks at, then the rest of the map, and last
        what the turtles did, which is more than all the others.
        """
        looked_at = next((turtle.state.position.place for turtle in fleet if turtle.state.position), None)
        near = box_around(looked_at, SHOWS_FIRST, SHOWS_FIRST) if looked_at else NOWHERE
        async with asyncio.TaskGroup() as reading:
            nearby = reading.create_task(asyncio.to_thread(fleet.map.everything, *near))
            lately = reading.create_task(asyncio.to_thread(ended_lately))
            beyond = reading.create_task(asyncio.to_thread(fleet.map.everything_beyond, *near))
            its_last = reading.create_task(asyncio.to_thread(last_commands, [turtle.state.id for turtle in fleet]))
            blocks, news = await nearby, await lately
            await send([told(turtle, []) for turtle in fleet], blocks, news)
            await send([], await beyond, ended([], []))
            commands = await its_last
            await send([told(turtle, commands.get(turtle.state.id, [])) for turtle in fleet], [], ended([], []))
        follower.leave_out({command.id for its_commands in commands.values() for command in its_commands})

    async def tell(socket: web.WebSocketResponse, follower: Follower) -> None:
        shown: list[str] | None = None
        answered: list[Answer] | None = None
        requested: list[Request] | None = None

        async def send(turtles: list[dict[str, Any]], blocks: ToldBlocks, ended: dict[str, Any]) -> None:
            nonlocal shown, answered, requested
            news: dict[str, Any] = {"turtles": turtles, "blocks": blocks, "ended": ended}
            to_show = previews.all()
            if (ids := [preview.id for preview in to_show]) != shown:
                shown = ids
                news["previews"] = [preview.told() for preview in to_show]
            if (answers := previews.answers()) != answered:
                answered = answers
                news["answers"] = [
                    {"preview": answer.preview, "verdict": answer.verdict, "note": answer.note, "heard": answer.heard}
                    for answer in answers
                ]
            if (requests := store.open_requests(heard_since=time.time() - READ_REQUESTS_STAY)) != requested:
                requested = requests
                news["requests"] = [_told_request(request) for request in requests]
            await socket.send_str(msgspec.json.encode(news).decode())

        # The page is gone once sending fails.
        with contextlib.suppress(ConnectionResetError):
            await tell_everything(send, follower)
            while news := await follower.read():
                turtles = [
                    told(turtle, [store.command(id) for id in commands])
                    for id, commands in news.turtles.items()
                    if (turtle := fleet.get(id))
                ]
                jobs_ended = [job for id in news.jobs if (job := store.job(id))]
                await send(turtles, _told_once(news.blocks), ended(jobs_ended, map(store.goal, news.goals)))
            await socket.close()

    async def storage(request: web.Request) -> web.Response:
        """The last count of the storage, the one from before a time, and what each build on the map takes of it."""
        now, before = store.stock(), store.stock_at(float(request.query["since"]))
        builds = [shown for shown in previews.all() if shown.plan]
        takes = await asyncio.to_thread(lambda: [takes_of(shown, now) for shown in builds])
        return web.json_response(body=msgspec.json.encode({"now": now, "before": before, "builds": takes}))

    async def whole_base(request: web.Request) -> web.Response:
        """What `base.toml` says the base is meant to stay between, if anything."""
        try:
            return web.json_response({"area": base.load().area})
        except ScriptFailed as problem:
            return web.Response(text=str(problem), status=500)

    def takes_of(shown: Shown, stock: Stock | None) -> dict[str, Any]:
        needed = checked(shown.plan, fleet.map).needed
        return {
            "id": shown.id,
            "name": shown.name,
            "arguments": without_lists(shown.arguments),
            "needed": needed,
            "to_gather": lacking(needed, stock.counts if stock else {}),
        }

    async def answer(request: web.Request) -> web.Response:
        try:
            given = msgspec.json.decode(await request.read(), type=GivenAnswer)
            previews.answer(given.preview, given.verdict, given.note.strip())
        except msgspec.DecodeError as problem:
            return web.Response(text=str(problem), status=400)
        except JobRefused as refusal:
            return web.Response(text=str(refusal), status=409)
        return web.Response(status=204)

    async def ask(request: web.Request) -> web.Response:
        """Keeps what a person asks for at a place until an agent reads it. That starts nothing."""
        try:
            given = msgspec.json.decode(await request.read(), type=GivenRequest)
        except msgspec.DecodeError as problem:
            return web.Response(text=str(problem), status=400)
        text = given.text.strip()
        if not text:
            return web.Response(text="a request takes some words", status=400)
        block, is_planned = previews.shown_at(given.place)
        store.add_request(Request(0, given.place, block, is_planned, text, time.time()))
        return web.Response(status=204)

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
            web.get("/storage", storage),
            web.get("/base", whole_base),
            web.post("/answers", answer),
            web.post("/requests", ask),
            web.post(r"/turtles/{id:-?\d+}/stop", stop),
            web.post(r"/turtles/{id:-?\d+}/resume", resume),
        ]
    )
    if BUILT_PAGE.exists():
        app.router.add_static("/", BUILT_PAGE)
    return app


def _tells_of_a_player(command: LoggedCommand) -> bool:
    """Whether the page leaves it out, since anyone who looks at the page would see who plays and where."""
    return command.action == "callPeripheral" and any(map(TELLS_OF_PLAYERS.search, map(str, command.arguments[1:2])))


def _is_news(job: Job) -> bool:
    """Whether a person wants to hear that a job is over. A goal's jobs are only steps on the way to its own end."""
    if job.state == "failed":
        return not job.gets_second_try
    took = (job.ended or 0) - (job.started or 0)
    return job.state == "done" and job.goal is None and took >= SMALL_STEP


def _told_job(job: Job) -> dict[str, Any]:
    """Without long lists, such as of places, and with what it told in one line."""
    report = job.report and _in_one_line(job.report)
    return msgspec.structs.asdict(job) | {"arguments": without_lists(job.arguments), "report": report}


def _told_request(request: Request) -> dict[str, Any]:
    return {
        "id": request.id,
        "place": request.place,
        "block": request.block and request.block.name,
        "text": request.text,
        "heard": request.heard is not None,
    }


def _in_one_line(report: str) -> str:
    """The first line, with what comes after it if that one ends in a colon."""
    first, *others = report.splitlines()
    line = f"{first} {', '.join(others)}" if first.endswith(":") else first
    return shorten(line, LONGEST_REPORT, placeholder="...")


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
    # It can also stop a turtle, answer a preview, ask for something, or open a WebSocket here from its own page, and
    # the browser then says whose page it is.
    own = f"http://{request.host}"
    if request.headers.get("Origin", own) != own:
        raise web.HTTPForbidden
    response = await handler(request)
    # After a new build, a page from before it would ask for files that are gone.
    response.headers.setdefault("Cache-Control", "no-cache")
    return response
