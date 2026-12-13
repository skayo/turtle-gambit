"""What the command line tool reaches, through a socket file that only this computer's user can open."""

from typing import Any

import msgspec
from aiohttp import web
from aiohttp.typedefs import Handler
from msgspec import Struct

from server.connection import CommandFailed
from server.fleet import DEFAULT_LIMIT, Fleet, Turtle
from server.goals import Goals
from server.jobs import Jobs
from server.messages import Position
from server.previews import Previews, Shown
from server.script import JobRefused


class CommandRequest(Struct):
    action: str
    arguments: list[Any] = []
    limit: float = DEFAULT_LIMIT


class JobRequest(Struct):
    script: str
    arguments: list[Any] = []
    options: dict[str, Any] = {}


class GoalRequest(Struct):
    goal: str
    arguments: list[Any] = []
    options: dict[str, Any] = {}
    turtles: list[int] | None = None


def local_app(fleet: Fleet, jobs: Jobs, goals: Goals, previews: Previews) -> web.Application:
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
        job = jobs.running(turtle)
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
        return _json(described(turtle) | {"last_commands": turtle.last_commands(10)})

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
        return _json(job)

    async def preview_job(request: web.Request) -> web.Response:
        asked = msgspec.json.decode(await request.read(), type=JobRequest)
        return _shown(await previews.show_job(named(request), asked.script, asked.arguments, asked.options))

    async def hide_job(request: web.Request) -> web.Response:
        previews.hide(named(request).state.id)
        return _json(None)

    async def cancel(request: web.Request) -> web.Response:
        return _json(jobs.cancel(named(request)))

    async def last_jobs(request: web.Request) -> web.Response:
        return _json(jobs.last(20))

    async def job(request: web.Request) -> web.Response:
        id = int(request.match_info["id"])
        found = jobs.get(id)
        if found is None:
            raise JobRefused(f"there is no job {id}")
        return _json(found)

    async def set_goal(request: web.Request) -> web.Response:
        asked = msgspec.json.decode(await request.read(), type=GoalRequest)
        its_turtles = turtles_for(asked)
        goal = await goals.set(asked.goal, asked.arguments, asked.options, asked.turtles)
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
            web.post(r"/turtles/{id:-?\d+}/cancel", cancel),
            web.put(r"/turtles/{id:-?\d+}/preview", preview_job),
            web.delete(r"/turtles/{id:-?\d+}/preview", hide_job),
            web.get("/jobs", last_jobs),
            web.get(r"/jobs/{id:\d+}", job),
            web.get("/goals", last_goals),
            web.post("/goals", set_goal),
            web.post(r"/goals/{id:\d+}/drop", drop_goal),
            web.put("/goals/preview", preview_goal),
            web.delete("/goals/preview/{goal}", hide_goal),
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
    except (CommandFailed, JobRefused) as failure:
        return _json({"error": str(failure)}, status=409)
    except msgspec.DecodeError as problem:
        return _json({"error": str(problem)}, status=400)


def _shown(preview: Shown) -> web.Response:
    return _json({"bounds": preview.bounds})


def _json(value: Any, status: int = 200) -> web.Response:
    return web.Response(body=msgspec.json.encode(value), status=status, content_type="application/json")
