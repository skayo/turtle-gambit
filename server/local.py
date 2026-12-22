"""What the command line tool reaches, through a socket file that only this computer's user can open."""

import asyncio
import time
from collections.abc import Iterable
from typing import Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler
from msgspec import Struct

from server import base
from server.connection import CommandFailed
from server.fleet import DEFAULT_LIMIT, Fleet, Turtle
from server.goals import Goals
from server.jobs import Jobs
from server.messages import Position
from server.plan import checked, read_plan
from server.previews import Previews, Shown
from server.script import JobRefused, ScriptFailed, describe, full_name, lacking, steps_to_have
from server.store import Answer, Choice, Store
from server.surroundings import surroundings_of

# What an older `turtles`, such as one in another checkout, shows without saying how many it wants.
LAST_COMMANDS, LAST_JOBS = 10, 20

LONGEST_READ = 5.0  # in seconds, and far more than a command needs to print what it got


class CommandRequest(Struct):
    action: str
    arguments: list[Any] = []
    limit: float = DEFAULT_LIMIT


class JobRequest(Struct):
    script: str
    arguments: list[Any] = []
    options: dict[str, Any] = {}


class TakeDownRequest(Struct):
    blocks: list[tuple[int, int, int, str]]


class GoalRequest(Struct):
    goal: str
    arguments: list[Any] = []
    options: dict[str, Any] = {}
    turtles: list[int] | None = None
    spare: bool = False


class Holds:
    """Gives each thing to one command at a time, and to another one if the first ended before it was done with it."""

    def __init__(self) -> None:
        self._until: dict[int, float] = {}

    def take(self, ids: Iterable[int]) -> set[int]:
        """Those that no command has right now."""
        now = time.monotonic()
        self._until = {id: until for id, until in self._until.items() if until > now}
        free = set(ids) - self._until.keys()
        self._until |= dict.fromkeys(free, now + LONGEST_READ)
        return free


def local_app(fleet: Fleet, jobs: Jobs, goals: Goals, store: Store, previews: Previews) -> web.Application:
    def described(turtle: Turtle) -> dict[str, Any]:
        return jobs.described(turtle) | {"held_back": goals.hold_back(turtle)}

    def named(request: web.Request) -> Turtle:
        return with_id(int(request.match_info["id"]))

    def with_id(id: int) -> Turtle:
        turtle = fleet.get(id)
        if turtle is None:
            raise CommandFailed(f"no turtle with the ID {id} has ever connected")
        return turtle

    def idle(request: web.Request) -> Turtle:
        turtle = named(request)
        job = jobs.current(turtle)
        if job is not None:
            raise JobRefused(
                f"turtle {job.turtle} is busy with {job.script}, and `turtles cancel {job.turtle}` ends that"
            )
        return turtle

    def chosen(request: web.Request) -> list[Turtle]:
        return [named(request)] if "id" in request.match_info else list(fleet)

    def turtles_for(asked: GoalRequest) -> list[Turtle]:
        return list(fleet) if asked.turtles is None else [with_id(id) for id in asked.turtles]

    async def turtles(request: web.Request) -> web.Response:
        return _json([described(turtle) for turtle in fleet])

    async def turtle(request: web.Request) -> web.Response:
        turtle = named(request)
        last = int(request.query.get("last", LAST_COMMANDS))
        return _json(described(turtle) | {"last_commands": turtle.last_commands(last)})

    async def command(request: web.Request) -> web.Response:
        turtle = idle(request)
        asked = msgspec.json.decode(await request.read(), type=CommandRequest)
        returned = await turtle.command(asked.action, asked.arguments, asked.limit)
        return _json(described(turtle) | {"returned": returned})

    async def position(request: web.Request) -> web.Response:
        turtle = idle(request)
        await turtle.set_position(msgspec.json.decode(await request.read(), type=Position))
        return _json(described(turtle))

    async def home(request: web.Request) -> web.Response:
        turtle = named(request)
        turtle.set_home()
        return _json(described(turtle))

    async def start_job(request: web.Request) -> web.Response:
        turtle, asked = named(request), msgspec.json.decode(await request.read(), type=JobRequest)
        job = await jobs.start(turtle, asked.script, asked.arguments, asked.options)
        previews.started(turtle.state.id, asked.script)
        return _json(msgspec.structs.asdict(job) | {"online": turtle.online})

    async def take_down(request: web.Request) -> web.Response:
        """Nothing else starts a job that may dig protected blocks, so that no script and no goal can allow itself any."""
        turtle, asked = named(request), msgspec.json.decode(await request.read(), type=TakeDownRequest)
        job = await jobs.take_down(turtle, asked.blocks)
        previews.started(turtle.state.id, job.script)
        return _json(msgspec.structs.asdict(job) | {"online": turtle.online})

    async def preview_job(request: web.Request) -> web.Response:
        asked = msgspec.json.decode(await request.read(), type=JobRequest)
        return _shown(await previews.show_job(named(request), asked.script, asked.arguments, asked.options))

    async def hide_job(request: web.Request) -> web.Response:
        previews.hide(named(request).state.id)
        return _json(None)

    async def cancel(request: web.Request) -> web.Response:
        return _json(jobs.cancel(named(request)))

    async def chosen_jobs(request: web.Request) -> web.Response:
        lists = {name: request.query.getall(name, []) for name in ("ids", "turtles", "scripts", "states")}
        asked = {**request.query, **lists} if request.query else {"last": LAST_JOBS}
        return _json(jobs.chosen(msgspec.convert(asked, Choice, strict=False)))

    async def job(request: web.Request) -> web.Response:
        id = int(request.match_info["id"])
        found = jobs.get(id)
        if found is None:
            raise JobRefused(f"there is no job {id}")
        return _json(found)

    being_read = Holds()
    requests_being_read = Holds()

    async def answers(request: web.Request) -> web.Response:
        """Gives those that nobody has read yet to one command, which says so with `heard`, or they go to another."""
        about = request.query.getall("about", [])

        def is_about(one: Answer | Shown) -> bool:
            return not about or str(one.name if one.turtle is None else one.turtle) in about

        shown = {preview.id: preview for preview in previews.all() if preview.stage == "not started"}
        unheard = list(filter(is_about, store.unheard_answers()))
        free = being_read.take(answer.id for answer in unheard)
        return _json(
            {
                "answers": [
                    msgspec.structs.asdict(answer) | {"shown": answer.preview in shown}
                    for answer in unheard
                    if answer.id in free
                ],
                "others_read": len(free) < len(unheard),
                "can_come": any(map(is_about, shown.values())),
            }
        )

    async def heard(request: web.Request) -> web.Response:
        store.mark_heard(int(request.match_info["id"]))
        return _json(None)

    async def next_request(request: web.Request) -> web.Response:
        """Gives the first one that nobody has read yet to one command, in the way that `answers` does.

        It gives one at a time, since telling what is around each takes a while, and a command has only so long for it.
        """
        unread = store.open_requests()
        given = next((one for one in unread if requests_being_read.take([one.id])), None)
        return _json({"request": given, "others_read": given is None and bool(unread)})

    async def person_request(request: web.Request) -> web.Response:
        id = int(request.match_info["id"])
        found = store.request(id)
        if found is None:
            raise JobRefused(f"there is no request {id}")
        return _json(found)

    async def request_heard(request: web.Request) -> web.Response:
        store.mark_request_heard(int(request.match_info["id"]))
        return _json(None)

    async def surroundings(request: web.Request) -> web.Response:
        x, y, z = (int(request.match_info[axis]) for axis in ("x", "y", "z"))
        return _json(await surroundings_of((x, y, z), fleet, jobs, store, previews))

    async def stock(request: web.Request) -> web.Response:
        before = store.stock_at(float(request.query["since"])) if "since" in request.query else None
        return _json({"now": store.stock(), "before": before})

    async def making(request: web.Request) -> web.Response:
        """How turtles make that many more of an item, or what is left to gather for it."""
        item, count, stock = full_name(request.match_info["item"]), int(request.query["count"]), store.stock()
        there = stock.counts if stock else {}
        wanted = {item: there.get(item, 0) + count}
        steps, to_gather = await asyncio.to_thread(steps_to_have, wanted, there)
        return _json({"item": item, "steps": steps, "to_gather": to_gather, "stock": stock})

    async def set_goal(request: web.Request) -> web.Response:
        asked = msgspec.json.decode(await request.read(), type=GoalRequest)
        its_turtles = turtles_for(asked)
        goal = await goals.set(asked.goal, asked.arguments, asked.options, asked.turtles, asked.spare)
        previews.started(goal.name, goal.name)
        held_back = [turtle.state.id for turtle in its_turtles if goals.hold_back(turtle)]
        return _json(msgspec.structs.asdict(goal) | {"held_back": held_back, "problem": goals.problem_of(goal)})

    async def preview_goal(request: web.Request) -> web.Response:
        asked = msgspec.json.decode(await request.read(), type=GoalRequest)
        return _shown(await previews.show_goal(asked.goal, asked.arguments, asked.options, turtles_for(asked)))

    async def hide_goal(request: web.Request) -> web.Response:
        previews.hide(request.match_info["goal"])
        return _json(None)

    async def last_goals(request: web.Request) -> web.Response:
        return _json(goals.last(20))

    async def drop_goal(request: web.Request) -> web.Response:
        return _json(goals.drop(int(request.match_info["id"])))

    async def stop(request: web.Request) -> web.Response:
        for turtle in chosen(request):
            turtle.stop()
        return _json([described(turtle) for turtle in chosen(request)])

    async def resume(request: web.Request) -> web.Response:
        for turtle in chosen(request):
            turtle.resume()
        return _json([described(turtle) for turtle in chosen(request)])

    async def block(request: web.Request) -> web.Response:
        x, y, z = (int(request.match_info[axis]) for axis in ("x", "y", "z"))
        return _json(fleet.map.at((x, y, z)))

    async def blocks_between(request: web.Request) -> web.Response:
        x1, y1, z1, x2, y2, z2 = (int(request.match_info[axis]) for axis in ("x1", "y1", "z1", "x2", "y2", "z2"))
        low, high = (min(x1, x2), min(y1, y2), min(z1, z2)), (max(x1, x2), max(y1, y2), max(z1, z2))
        return _json(await asyncio.to_thread(fleet.map.everything, low, high))

    async def check_plan(request: web.Request) -> web.Response:
        x, y, z = (int(request.query[axis]) for axis in ("x", "y", "z"))
        without = request.query.getall("without", [])
        blocks = read_plan(request.match_info["plan"]).items()
        plan = {(x + a, y + b, z + c): block for (a, b, c), block in blocks if block.name not in without}
        check, stock = await asyncio.to_thread(checked, plan, fleet.map), store.stock()
        to_gather = await asyncio.to_thread(lacking, check.needed, stock.counts if stock else {})
        return _json({"check": check, "stock": stock, "to_gather": to_gather})

    async def find(request: web.Request) -> web.Response:
        homes = [turtle.state.home.place for turtle in fleet if turtle.state.home is not None]
        asked = [int(request.query[axis]) for axis in ("x", "y", "z") if axis in request.query]
        x, y, z = asked or next(iter(homes), (0, 64, 0))
        most = int(request.query["most"])
        return _json(await asyncio.to_thread(fleet.map.find, request.query["word"], (x, y, z), most))

    async def scripts(request: web.Request) -> web.Response:
        return _json({kind: await asyncio.to_thread(describe, kind) for kind in ("goals", "scripts")})

    async def whole_base(request: web.Request) -> web.Response:
        known = base.load()
        lives_at = {turtle.state.home.place: turtle.state.id for turtle in fleet if turtle.state.home is not None}
        homes = [*known.homes, *(home for home in lives_at if home not in known.homes)]
        rules = fleet.rules.now()
        return _json(
            {
                "file": str(base.path()),
                "area": known.area,
                "dig_in_chunks": rules.dig_in_chunks,
                "leave_alone": rules.leave_alone,
                "stay_near": rules.stay_near and rules.stay_near.chunks,
                "knows_player": fleet.rules.knows_player,
                "homes": [{"place": home, "turtle": lives_at.get(home)} for home in homes],
                "mines": [described_mine(name, mine) for name, mine in known.mines.items()],
            }
        )

    def is_in(mine: base.Mine, turtle: Turtle) -> bool:
        position, home = turtle.state.position, turtle.state.home
        return position is not None and home is not None and mine.holds(position.place, home.place)

    def described_mine(name: str, mine: base.Mine) -> dict[str, Any]:
        x1, z1, x2, z2 = mine.area
        places = (x2 - x1 + 1) * (z2 - z1 + 1)
        open_places = fleet.map.open_by_height(*mine.area)
        return msgspec.structs.asdict(mine) | {
            "name": name,
            "area": mine.area,
            "turtles": [turtle.state.id for turtle in fleet if is_in(mine, turtle)],
            "open": {y: count / places for y, count in open_places.items() if y <= mine.top},
        }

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
            web.post(r"/turtles/{id:-?\d+}/jobs", start_job),
            web.post(r"/turtles/{id:-?\d+}/take-down", take_down),
            web.post(r"/turtles/{id:-?\d+}/cancel", cancel),
            web.put(r"/turtles/{id:-?\d+}/preview", preview_job),
            web.delete(r"/turtles/{id:-?\d+}/preview", hide_job),
            web.get("/scripts", scripts),
            web.get("/base", whole_base),
            web.get("/jobs", chosen_jobs),
            web.get(r"/jobs/{id:\d+}", job),
            web.post("/answers/take", answers),
            web.post(r"/answers/{id:\d+}/heard", heard),
            web.post("/requests/take", next_request),
            web.get(r"/requests/{id:\d+}", person_request),
            web.post(r"/requests/{id:\d+}/heard", request_heard),
            web.get(r"/surroundings/{x:-?\d+}/{y:-?\d+}/{z:-?\d+}", surroundings),
            web.get("/stock", stock),
            web.get("/making/{item}", making),
            web.get("/goals", last_goals),
            web.post("/goals", set_goal),
            web.post(r"/goals/{id:\d+}/drop", drop_goal),
            web.put("/goals/preview", preview_goal),
            web.delete("/goals/preview/{goal}", hide_goal),
            web.post("/stop", stop),
            web.post("/resume", resume),
            web.get(r"/map/{x:-?\d+}/{y:-?\d+}/{z:-?\d+}", block),
            web.get(r"/map/{x1:-?\d+}/{y1:-?\d+}/{z1:-?\d+}/{x2:-?\d+}/{y2:-?\d+}/{z2:-?\d+}", blocks_between),
            web.get("/find", find),
            web.get("/plans/{plan}", check_plan),
        ]
    )
    return app


@web.middleware
async def _report_failures(request: web.Request, handler: Handler) -> web.StreamResponse:
    try:
        return await handler(request)
    except (CommandFailed, JobRefused, ScriptFailed) as failure:
        return _json({"error": str(failure)}, status=409)
    except msgspec.DecodeError as problem:
        return _json({"error": str(problem)}, status=400)


def _shown(preview: Shown) -> web.Response:
    return _json({"bounds": preview.bounds})


def _json(value: Any, status: int = 200) -> web.Response:
    return web.Response(body=msgspec.json.encode(value), status=status, content_type="application/json")
