import asyncio
import concurrent.futures
import logging
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

import msgspec

from server.connection import CommandFailed, ConnectionLost
from server.feed import Feed
from server.fleet import Turtle, TurtleStopped
from server.map import Map
from server.script import JobRefused, Preview, Script, ScriptFailed, arguments_for, load, preview_of, where_it_broke
from server.script import Turtle as ScriptTurtle
from server.store import Job, JobState, Store
from server.threads import Interrupted, interrupt

log = logging.getLogger(__name__)

CUT_OFF = "the control server stopped while this job was running"


class Jobs:
    """Runs scripts on turtles, one at a time on each, while the turtle's other jobs wait in line."""

    def __init__(self, store: Store, map: Map, feed: Feed):
        self._store = store
        self._map = map
        self._feed = feed
        self._lines: defaultdict[int, deque[_Run]] = defaultdict(deque)
        """Each turtle's jobs, where the first one is running."""
        self._previews: dict[int, tuple[int, Preview]] = {}
        """The ID of the last job on each turtle whose script told what it is going to do, and what that is."""
        for job in store.unfinished_jobs():
            if job.state == "running":
                job.state, job.problem = "cut off", CUT_OFF
            else:
                job.state = "cancelled"
            job.ended = time.time()
            store.save_job(job)

    async def start(self, turtle: Turtle, name: str, values: list[Any], options: dict[str, Any]) -> Job:
        script = await asyncio.to_thread(load, "scripts", name)
        return self.add(turtle, name, script, arguments_for(script, values, options))

    def add(
        self,
        turtle: Turtle,
        name: str,
        script: Script,
        arguments: dict[str, Any],
        goal: int | None = None,
        second_try_of: int | None = None,
    ) -> Job:
        """Starts a script that is loaded, or puts it in line."""
        job = self._store.add_job(turtle.state.id, name, arguments, goal, second_try_of)
        run = _Run(job, script, turtle, self._map, self._store, self._keep_preview, self._move_up)
        line = self._lines[turtle.state.id]
        line.append(run)
        if line[0] is run:
            run.begin()
        return job

    def cancel(self, turtle: Turtle) -> Job:
        """Ends the turtle's job for good, and drops the jobs behind it."""
        line = self._lines[turtle.state.id]
        if not line:
            raise JobRefused(f"turtle {turtle.state.id} has no job")
        run = line[0]
        run.interrupt("cancelled")
        return run.job

    def close(self) -> None:
        """Ends every job, since none outlives the control server."""
        for line in self._lines.values():
            if line:
                line[0].interrupt("cut off", CUT_OFF)

    def get(self, id: int) -> Job | None:
        return self._store.job(id)

    def last(self, count: int) -> list[Job]:
        return self._store.last_jobs(count)

    def running(self, turtle: Turtle) -> Job | None:
        line = self._lines[turtle.state.id]
        return line[0].job if line else None

    def unfinished(self) -> list[Job]:
        """The jobs of every turtle that are running or waiting in line."""
        return [run.job for line in self._lines.values() for run in line]

    def described(self, turtle: Turtle) -> dict[str, Any]:
        """All that is known about a turtle, for the programs outside the control server."""
        return msgspec.structs.asdict(turtle.state) | {"online": turtle.online, "job": self._job_of(turtle)}

    def preview(self, turtle: Turtle) -> tuple[Job, Preview] | None:
        """The job that `described` tells of, and what it is going to do, if its script told that."""
        job, kept = self._job_of(turtle), self._previews.get(turtle.state.id)
        return (job, kept[1]) if job is not None and kept is not None and kept[0] == job.id else None

    def _job_of(self, turtle: Turtle) -> Job | None:
        """The job a turtle is busy with, the one that failed and left it parked, or the one that was cut off."""
        job = self._store.last_started_job(turtle.state.id)
        if job is None or (job.state == "failed" and not turtle.state.parked):
            return None
        return job if job.state in ("running", "failed", "cut off") else None

    def _keep_preview(self, job: Job, preview: Preview) -> None:
        self._previews[job.turtle] = job.id, preview
        self._feed.previews_changed()

    def _move_up(self, ended: Job) -> None:
        line = self._lines[ended.turtle]
        line.popleft()
        if ended.state != "done":
            # The jobs behind it were counting on it.
            for waiting in line:
                waiting.drop()
            line.clear()
        elif line:
            line[0].begin()


class _Run:
    """A script at work in a thread of its own, where one that never returns holds up nothing else."""

    def __init__(
        self,
        job: Job,
        script: Script,
        turtle: Turtle,
        map: Map,
        store: Store,
        when_previewed: Callable[[Job, Preview], None],
        when_ended: Callable[[Job], None],
    ):
        self.job = job
        self._script = script
        self._turtle = turtle
        self._map = map
        self._store = store
        self._when_previewed = when_previewed
        self._when_ended = when_ended
        self._loop = asyncio.get_running_loop()
        self._thread = threading.Thread(target=self._work, name=f"job {job.id}", daemon=True)
        self._pause: asyncio.Future[None] | None = None

    def begin(self) -> None:
        self.job.state, self.job.started = "running", time.time()
        log.info("job %d on turtle %d started: %s", self.job.id, self.job.turtle, self.job.script)
        self._store.save_job(self.job)
        self._thread.start()

    def drop(self) -> None:
        """Ends a job that is still waiting."""
        self.job.state, self.job.ended = "cancelled", time.time()
        self._store.save_job(self.job)

    def interrupt(self, state: JobState, problem: str | None = None) -> None:
        self._end(state, problem)
        if self._pause is not None:
            self._pause.cancel()
        # A script that is busy with something other than a command has to be interrupted.
        interrupt(self._thread)

    def _end(self, state: JobState, problem: str | None = None, report: str | None = None) -> None:
        if self.job.state != "running":
            return
        self.job.state, self.job.problem, self.job.report, self.job.ended = state, problem, report, time.time()
        log.info("job %d on turtle %d %s%s", self.job.id, self.job.turtle, state, f": {problem}" if problem else "")
        self._store.save_job(self.job)
        gets_second_try = self.job.gets_second_try and self._store.is_active(self.job.goal)
        if state in ("failed", "cancelled") and not gets_second_try:
            self._turtle.park()
        self._when_ended(self.job)

    def _work(self) -> None:
        """Runs in the script's thread."""
        report = None
        try:
            # The last command of a cancelled job still runs to its end, and can move the turtle.
            asyncio.run_coroutine_threadsafe(self._turtle.until_free(), self._loop).result()
            self._preview()
            report = self._script(ScriptTurtle(self._turtle, self._map, self._command), **self.job.arguments)
        except Interrupted:
            return
        except ConnectionLost as loss:
            outcome: tuple[JobState, str | None] = "cut off", str(loss)
        except (CommandFailed, ScriptFailed) as failure:
            outcome = "failed", str(failure)
        except BaseException as bug:
            log.exception("job %d ran into a bug in its script", self.job.id)
            outcome = "failed", where_it_broke(bug)
        else:
            outcome = "done", None
        # A script that others call can return something else to them.
        told = report if isinstance(report, str) else None
        self._loop.call_soon_threadsafe(self._end, *outcome, told)

    def _preview(self) -> None:
        """Runs before the script takes a step, since what it does can depend on where the turtle stands."""
        try:
            preview = preview_of(self._script, self._turtle, self._map, self.job.arguments)
        except (CommandFailed, ScriptFailed) as failure:
            log.info("job %d has no preview: %s", self.job.id, failure)
        except Exception:
            log.exception("job %d ran into a bug in its preview", self.job.id)
        else:
            if preview is not None:
                self._loop.call_soon_threadsafe(self._when_previewed, self.job, preview)

    def _command(self, action: str, arguments: list[Any], look: bool) -> list[Any]:
        """Runs in the script's thread, and returns what the turtle's function returned."""
        try:
            return asyncio.run_coroutine_threadsafe(self._send(action, arguments, look), self._loop).result()
        except concurrent.futures.CancelledError:
            raise Interrupted from None

    async def _send(self, action: str, arguments: list[Any], look: bool) -> list[Any]:
        while True:
            # An interruption cuts this pause short. A command under way still runs to its end, since giving up on one
            # hangs up on the turtle.
            self._pause = asyncio.ensure_future(self._turtle.until_resumed())
            await self._pause
            if self.job.state != "running":
                raise asyncio.CancelledError
            try:
                return await self._turtle.command(action, arguments, look=look)
            except TurtleStopped:
                continue
