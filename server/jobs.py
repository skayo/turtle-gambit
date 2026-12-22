import asyncio
import concurrent.futures
import logging
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Coroutine, Mapping
from typing import Any

import msgspec

from server.connection import CommandFailed, ConnectionLost
from server.feed import Feed
from server.fleet import Fleet, OutOfReach, Turtle, TurtleStopped
from server.map import Map
from server.messages import Place
from server.script import (
    JobRefused,
    Preview,
    Script,
    ScriptFailed,
    arguments_for,
    can_carry_on,
    load,
    preview_of,
    where_it_broke,
)
from server.script import Turtle as ScriptTurtle
from server.store import Choice, Job, JobState, Named, Stock, Store
from server.threads import Interrupted, interrupt

log = logging.getLogger(__name__)

# Both in seconds.
BETWEEN_LOOKS = 1.0
LONGEST_WAIT = 600.0  # for the player to come closer
CUT_OFF = "the control server stopped while this job was running"


class GaveUp(BaseException):
    """Ends a script that has waited too long for the player. An `except Exception` there does not catch it."""

    def __init__(self, reason: str, place: Place):
        super().__init__(reason)
        self.place = place


class Jobs:
    """Runs scripts on turtles, one at a time on each, while the turtle's other jobs wait in line."""

    def __init__(self, store: Store, map: Map, feed: Feed):
        self._store = store
        self._map = map
        self._feed = feed
        self._lines: defaultdict[int, deque[_Run]] = defaultdict(deque)
        """Each turtle's jobs, where the first one is running or waits for its turtle to come back."""
        self._previews: dict[int, tuple[int, Preview]] = {}
        """The ID of the last job on each turtle whose script told what it is going to do, and what that is."""
        self._given_up: list[tuple[Job, Turtle, Place]] = []
        """The jobs that gave up waiting for the player, each with its turtle and the place that was too far away."""

    def take_up_unfinished(self, fleet: Fleet) -> None:
        """Puts the jobs from before the control server stopped back in line. One that cannot carry on ends here."""
        for job in self._store.unfinished_jobs():
            try:
                script = load("scripts", job.script)
                job.arguments = arguments_for(script, [], job.arguments)
            except JobRefused as refusal:
                script = _one_that_fails(str(refusal))
            self._lines[job.turtle].append(self._run(job, script, fleet.admit(job.turtle)))
        for line in self._lines.values():
            if line[0].job.state == "running":
                line[0].interrupt("cut off", CUT_OFF)

    async def start(self, turtle: Turtle, name: str, values: list[Any], options: dict[str, Any]) -> Job:
        script = await asyncio.to_thread(load, "scripts", name)
        return self.add(turtle, name, script, arguments_for(script, values, options))

    async def take_down(self, turtle: Turtle, blocks: list[tuple[int, int, int, str]]) -> Job:
        """Starts the script of that name, and lets its job dig these blocks although they are protected."""
        named = {(x, y, z): name for x, y, z, name in blocks}
        if not named or len(named) < len(blocks):
            raise JobRefused("it takes at least one block, and each place only once")
        script = await asyncio.to_thread(load, "scripts", "take_down")
        permissions = [Named(place, name) for place, name in named.items()]
        return self.add(turtle, "take_down", script, arguments_for(script, [blocks], {}), may_take_down=permissions)

    def add(
        self,
        turtle: Turtle,
        name: str,
        script: Script,
        arguments: dict[str, Any],
        goal: int | None = None,
        second_try_of: int | None = None,
        may_take_down: list[Named] | None = None,
    ) -> Job:
        """Starts a script that is loaded, or puts it in line."""
        job = self._store.add_job(turtle.state.id, name, arguments, goal, second_try_of, may_take_down or [])
        line = self._lines[turtle.state.id]
        line.append(self._run(job, script, turtle))
        _begin_first(line)
        return job

    def cancel(self, turtle: Turtle) -> Job:
        """Ends the turtle's job for good, and drops the jobs behind it."""
        line = self._lines[turtle.state.id]
        if not line:
            raise JobRefused(f"turtle {turtle.state.id} has no job")
        run = line[0]
        run.interrupt("cancelled")
        return run.job

    async def wait_for_turtles(self) -> None:
        """Begins the first job in line of each turtle that has come back. Goes on until it is cancelled."""
        while True:
            for line in self._lines.values():
                _begin_first(line)
            await asyncio.sleep(BETWEEN_LOOKS)

    def close(self) -> None:
        """Interrupts every job, since none runs without the control server. The next one takes up those that can go on."""
        for line in self._lines.values():
            if line and line[0].job.state == "running":
                line[0].interrupt("cut off", CUT_OFF)

    def get(self, id: int) -> Job | None:
        return self._store.job(id)

    def chosen(self, choice: Choice) -> list[Job]:
        return self._store.jobs(choice)

    def current(self, turtle: Turtle) -> Job | None:
        """The job that the turtle is on, or carries on with once it is back."""
        line = self._lines[turtle.state.id]
        return line[0].job if line else None

    def unfinished(self) -> list[Job]:
        """The jobs of every turtle that are running or waiting in line."""
        return [run.job for line in self._lines.values() for run in line]

    def out_of_reach(self) -> list[Job]:
        """The jobs that gave up waiting for the player, and would have to wait again if they started now."""
        self._given_up = [(job, turtle, at) for job, turtle, at in self._given_up if not turtle.is_in_reach(at)]
        return [job for job, _, _ in self._given_up]

    def described(self, turtle: Turtle) -> dict[str, Any]:
        """All that is known about a turtle, for the programs outside the control server."""
        return msgspec.structs.asdict(turtle.state) | {
            "online": turtle.online,
            "job": self._job_of(turtle),
            "idle_since": self._idle_since(turtle),
        }

    def preview(self, turtle: Turtle) -> tuple[Job, Preview] | None:
        """The job that `described` tells of, and what it is going to do, if its script told that."""
        job, kept = self._job_of(turtle), self._previews.get(turtle.state.id)
        return (job, kept[1]) if job is not None and kept is not None and kept[0] == job.id else None

    def _idle_since(self, turtle: Turtle) -> float | None:
        """When the turtle's last job ended, unless it has another one or never had any."""
        last = self._store.last_started_job(turtle.state.id)
        return None if last is None or self.current(turtle) is not None else last.ended

    def _job_of(self, turtle: Turtle) -> Job | None:
        """The job a turtle is busy with or carries on with, the one that left it parked, or the one that was cut off."""
        job = self._store.last_started_job(turtle.state.id)
        if job is None or (job.state == "failed" and not turtle.state.parked):
            return None
        return job if job.state in ("running", "waiting", "failed", "cut off") else None

    def _keep_preview(self, job: Job, preview: Preview) -> None:
        self._previews[job.turtle] = job.id, preview
        self._feed.previews_changed()

    def _run(self, job: Job, script: Script, turtle: Turtle) -> _Run:
        if job.may_take_down:
            turtle.permissions.add(job)
        return _Run(job, script, turtle, self._map, self._store, self._keep_preview, self._move_up)

    def _move_up(self, ended: Job) -> None:
        line = self._lines[ended.turtle]
        run = line.popleft()
        if run.out_of_reach is not None:
            self._given_up.append((ended, run.turtle, run.out_of_reach))
        # A job behind one that a person started was counting on it, and one behind a goal's job was not.
        is_cancelled = ended.state == "cancelled" and run.out_of_reach is None
        if ended.state != "done" and (ended.goal is None or is_cancelled):
            for waiting in line:
                waiting.drop()
            line.clear()
        _begin_first(line)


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
        self.turtle = turtle
        self.out_of_reach: Place | None = None
        """The place that was too far from the player for so long that the job gave up."""
        self._longest_wait = LONGEST_WAIT
        self._script = script
        self._map = map
        self._store = store
        self._when_previewed = when_previewed
        self._when_ended = when_ended
        self._loop = asyncio.get_running_loop()
        self._thread: threading.Thread | None = None
        self._pause: asyncio.Future[None] | None = None

    def begin(self) -> None:
        """Runs the script from its start, also when it carries on."""
        self.job.state, self.job.problem, self.job.started = "running", None, self.job.started or time.time()
        log.info("job %d on turtle %d started: %s", self.job.id, self.job.turtle, self.job.script)
        self._store.save_job(self.job)
        self._thread = threading.Thread(target=self._work, name=f"job {self.job.id}", daemon=True)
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
        if self._thread is not None:
            interrupt(self._thread)

    def _end(self, state: JobState, problem: str | None = None, report: str | None = None) -> None:
        if self.job.state not in ("running", "waiting"):
            return
        log.info("job %d on turtle %d %s%s", self.job.id, self.job.turtle, state, f": {problem}" if problem else "")
        # A goal gives its job again by itself, and perhaps to another turtle.
        if state == "cut off" and self.job.goal is None and can_carry_on(self._script):
            self.job.state, self.job.problem = "waiting", problem
            self._store.save_job(self.job)
            return
        self.job.state, self.job.problem, self.job.report, self.job.ended = state, problem, report, time.time()
        self._store.save_job(self.job)
        gets_second_try = self.job.gets_second_try and self._store.is_active(self.job.goal)
        if state in ("failed", "cancelled") and not gets_second_try and self.out_of_reach is None:
            self.turtle.park()
        self._when_ended(self.job)

    def _work(self) -> None:
        """Runs in the script's thread."""
        report = None
        try:
            # The last command of a cancelled job still runs to its end, and can move the turtle.
            asyncio.run_coroutine_threadsafe(self.turtle.until_free(), self._loop).result()
            self._preview()
            turtle = ScriptTurtle(self.turtle, self._map, self._command, self._keep_stock, self._wait_to_reach)
            try:
                report = self._script(turtle, **self.job.arguments)
            except GaveUp:
                self._go_home(turtle)
                raise
        except Interrupted:
            return
        except GaveUp as reason:
            self.out_of_reach = reason.place
            outcome: tuple[JobState, str | None] = "cancelled", str(reason)
        except ConnectionLost as loss:
            outcome = "cut off", str(loss)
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

    def _go_home(self, turtle: ScriptTurtle) -> None:
        """Runs in the script's thread once the script gave up. Nothing in here waits for the player again."""
        try:
            load("scripts", "go_home")(turtle)
        except (CommandFailed, ScriptFailed, GaveUp) as reason:
            log.info("turtle %d stays where it is: %s", self.job.turtle, reason)
        except Exception:
            log.exception("turtle %d ran into a bug on its way home", self.job.turtle)

    def _preview(self) -> None:
        """Runs before the script takes a step, since what it does can depend on where the turtle stands."""
        try:
            preview = preview_of(self._script, self.turtle, self._map, self.job.arguments)
        except (CommandFailed, ScriptFailed) as failure:
            log.info("job %d has no preview: %s", self.job.id, failure)
        except Exception:
            log.exception("job %d ran into a bug in its preview", self.job.id)
        else:
            if preview is not None:
                self._loop.call_soon_threadsafe(self._when_previewed, self.job, preview)

    def _keep_stock(self, counts: Mapping[str, int], room: int | None) -> None:
        """Runs in the script's thread."""
        self._loop.call_soon_threadsafe(self._store.save_stock, Stock(dict(counts), room, self.job.turtle, time.time()))

    def _command(self, action: str, arguments: list[Any], look: bool) -> list[Any]:
        """Runs in the script's thread, and returns what the turtle's function returned."""
        return self._until_done(self._send(action, arguments, look))

    def _wait_to_reach(self, place: Place) -> None:
        """Runs in the script's thread."""
        self._until_done(self._until_in_reach(place))

    def _until_done[T](self, work: Coroutine[Any, Any, T]) -> T:
        """Runs in the script's thread, and has the event loop do the work."""
        try:
            return asyncio.run_coroutine_threadsafe(work, self._loop).result()
        except concurrent.futures.CancelledError:
            raise Interrupted from None
        except OutOfReach as refusal:
            raise GaveUp(str(refusal), refusal.place) from None

    async def _send(self, action: str, arguments: list[Any], look: bool) -> list[Any]:
        while True:
            # An interruption cuts this pause short. A command under way still runs to its end, since giving up on one
            # hangs up on the turtle.
            await self._pause_for(self.turtle.until_resumed())
            try:
                return await self.turtle.command(action, arguments, look=look)
            except TurtleStopped:
                continue
            except OutOfReach as refusal:
                await self._until_in_reach(refusal.place)

    async def _until_in_reach(self, place: Place) -> None:
        """Waits for the player to come closer to a place, and raises OutOfReach after too long."""
        waited = 0.0
        while not self.turtle.is_in_reach(place):
            if waited >= self._longest_wait:
                # Whatever the script still does on its way out, and the way home, must not wait once more.
                self._longest_wait = 0
                self._note(None)
                raise OutOfReach(place)
            self._note(f"waits, since {OutOfReach(place)}")
            await self._pause_for(asyncio.sleep(BETWEEN_LOOKS))
            waited += 0 if self.turtle.state.stopped else BETWEEN_LOOKS
        self._note(None)

    def _note(self, problem: str | None) -> None:
        """Says what a job that goes on waits for."""
        if self.job.problem != problem:
            self.job.problem = problem
            self._store.save_job(self.job)

    async def _pause_for(self, wait: Coroutine[Any, Any, None]) -> None:
        self._pause = asyncio.ensure_future(wait)
        await self._pause
        if self.job.state != "running":
            raise asyncio.CancelledError


def _begin_first(line: deque[_Run]) -> None:
    """Begins the job that is first in line, unless it runs already or its turtle is offline."""
    if line and line[0].job.state == "waiting" and line[0].turtle.online:
        line[0].begin()


def _one_that_fails(reason: str) -> Script:
    """Stands in for a script that is gone by now, or that no longer takes what its job was started with."""

    def fails(turtle: ScriptTurtle, **values: Any) -> None:
        raise ScriptFailed(reason)

    return fails
