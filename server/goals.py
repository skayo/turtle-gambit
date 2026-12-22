"""Hands the jobs that goals name to idle turtles. `docs/goals.md` says how to write a goal."""

import asyncio
import logging
import math
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from functools import partial
from typing import Any, Literal

import msgspec
from msgspec import Struct

from server.connection import CommandFailed
from server.fleet import Fleet, Turtle
from server.jobs import Jobs
from server.script import JobRefused, NoTool, Script, ScriptFailed, arguments_for, load, where_it_broke
from server.script import Turtle as ScriptTurtle
from server.store import Goal, Job, Store
from server.threads import Interrupted, in_a_thread

log = logging.getLogger(__name__)

# All in seconds.
BETWEEN_ROUNDS = 1.0
LONGEST_THOUGHT = 20.0
REST_AFTER_THAT = 60.0  # so that one slow goal leaves time for the others
BETWEEN_REPEATS = 300.0


class Waiting(Exception):
    """What a goal raises that has no job right now and is not done either. Its text goes on from "waiting".

    A goal that takes long to find that out can say after how many seconds to ask it again.
    """

    def __init__(self, what_for: str, seconds: float = 0.0):
        super().__init__(what_for)
        self.seconds = seconds


class NextJob(Struct, frozen=True):
    """A job that a goal names: a script, and what to run it with."""

    script: str
    arguments: dict[str, Any]


def job(script: Script, *values: Any, **options: Any) -> NextJob:
    """Names a job, with the values for the script's parameters after the turtle."""
    return NextJob(script.__name__, _as_stored(arguments_for(script, list(values), options)))


class Goals:
    """Asks each goal for its next jobs, gives them to idle turtles, and ends a goal that has none left."""

    def __init__(self, store: Store, fleet: Fleet, jobs: Jobs):
        self._store = store
        self._fleet = fleet
        self._jobs = jobs
        self._active = store.active_goals()
        self._problems: dict[int, str] = {}
        """Why a goal can name no job right now."""
        self._waiting: dict[int, str | None] = {}
        """What a goal waits for, unless that is any idle turtle."""
        self._resting_until: dict[int, float] = {}
        self._may_repeat: dict[int, int] = {}
        """By turtle, the last job that its goal did not name again once it was done, so that it did change something."""

    async def set(
        self,
        name: str,
        values: list[Any],
        options: dict[str, Any],
        chosen: list[int] | None = None,
        spare: bool = False,
    ) -> Goal:
        """Starts a goal, for all turtles or only for the chosen ones."""
        function = await asyncio.to_thread(load, "goals", name)
        goal = self._store.add_goal(name, arguments_for(function, values, options), chosen, spare)
        self._active.append(goal)
        await self._look_for_a_problem(goal)
        return goal

    def problem_of(self, goal: Goal) -> str | None:
        """Why the goal can name no job right now."""
        return self._problems.get(goal.id)

    def drop(self, id: int) -> Goal:
        """Ends a goal. A job that it gave runs on to its end."""
        for goal in self._active:
            if goal.id == id:
                self._end(goal, "dropped")
                return goal
        raise JobRefused(f"no goal {id} is under way")

    def last(self, count: int) -> list[dict[str, Any]]:
        return [
            msgspec.structs.asdict(goal)
            | {
                "problem": self.problem_of(goal),
                "waiting": self._waiting.get(goal.id),
                "jobs_done": self._store.count_done(goal.id),
                "failures": self._store.failures(goal.id),
                "turtles": [job.turtle for job in self.jobs_of(goal)],
            }
            for goal in self._store.last_goals(count)
        ]

    @property
    def active(self) -> Sequence[Goal]:
        return self._active

    def jobs_of(self, goal: Goal) -> list[Job]:
        """The goal's jobs that are under way."""
        return [job for job in self._jobs.unfinished() if job.goal == goal.id]

    def jobs_left(self, function: Callable[..., Any], arguments: dict[str, Any], turtle: Turtle) -> Iterator[NextJob]:
        """Runs a goal's function, which names the jobs that are left for a turtle. Takes a thread, since it can be slow.

        A function that is loaded once and asked for several turtles can keep what it finds out for the next one.
        """
        try:
            for job in function(
                ScriptTurtle(turtle, self._fleet.map, _refuse), **arguments_for(function, [], arguments)
            ):
                if not isinstance(job, NextJob):
                    raise ScriptFailed(f"it yields {job!r}, and a goal yields only what `job` returns")
                yield job
        except CommandFailed, ScriptFailed, JobRefused, Waiting, Interrupted, GeneratorExit:
            raise
        except BaseException as bug:
            raise ScriptFailed(where_it_broke(bug)) from bug

    def hold_back(self, turtle: Turtle) -> bool:
        """Whether the goals give this turtle no job until a person resumes it."""
        return turtle.state.parked and any(goal.is_for(turtle.state.id) for goal in self._active)

    async def hand_out_jobs(self) -> None:
        """Goes on until it is cancelled."""
        while True:
            began, idle = time.time(), [turtle for turtle in self._fleet if self._is_idle(turtle)]
            for goal in sorted(self._active, key=lambda goal: goal.spare):
                if time.time() >= self._resting_until.get(goal.id, 0):
                    try:
                        await self._hand_out(goal, self._passed_over(idle, began) if goal.spare else self._fleet)
                    except Exception:
                        log.exception("handing out the jobs of goal %d ran into a bug", goal.id)
            await asyncio.sleep(BETWEEN_ROUNDS)

    async def _hand_out(self, goal: Goal, turtles: Iterable[Turtle]) -> None:
        idle = [turtle for turtle in turtles if goal.is_for(turtle.state.id) and self._is_idle(turtle)]
        # A job that ends during this round can leave its turtle with more to do, which the next round asks about.
        has_more, problem, waiting, rest = bool(self.jobs_of(goal)), None, None, 0.0
        for turtle in list(idle):
            try:
                has_more |= await self._give_a_job(goal, turtle)
            except NoTool as lack:
                idle.remove(turtle)
                waiting = waiting or f"for an idle turtle, since {lack}"
            except Waiting as reason:
                has_more, waiting, rest = True, str(reason), max(rest, reason.seconds)
            except TimeoutError:
                problem = f"it took longer than {LONGEST_THOUGHT:g} seconds to name a job"
                self._resting_until[goal.id] = time.time() + REST_AFTER_THAT
                break
            except (CommandFailed, ScriptFailed, JobRefused) as failure:
                problem = str(failure)
        self._waiting[goal.id] = waiting
        if rest:
            self._resting_until[goal.id] = time.time() + rest
        if not idle:
            return
        self._note(goal, problem)
        has_more = has_more or any(self._left_off(goal, turtle) for turtle in self._fleet if turtle not in idle)
        if not has_more and problem is None and goal in self._active:
            self._end(goal, "done")

    async def _look_for_a_problem(self, goal: Goal) -> None:
        """Asks a new goal for a job at once, busy as its turtles may be, so that whoever sets it hears what is wrong."""
        for turtle in self._fleet:
            if goal.is_for(turtle.state.id) and turtle.state.position is not None:
                try:
                    await in_a_thread(partial(self._name_next, goal, turtle, []), LONGEST_THOUGHT)
                except NoTool, Waiting, TimeoutError:
                    continue
                except (CommandFailed, ScriptFailed, JobRefused) as failure:
                    self._note(goal, str(failure))
                return

    async def _give_a_job(self, goal: Goal, turtle: Turtle) -> bool:
        """Starts the goal's next job on the turtle, and returns whether the goal has any left for it."""
        taken = self._taken(turtle)
        left_off = self._left_off(goal, turtle)
        second_try_of = None
        if left_off is not None and _goes_on(left_off) and next_job_of(left_off) not in taken:
            next_job = next_job_of(left_off)
            second_try_of = left_off.id if left_off.gets_second_try else left_off.second_try_of
        else:
            last = self._last_done(goal, turtle)
            next_job, has_more = await in_a_thread(lambda: self._name_next(goal, turtle, taken, last), LONGEST_THOUGHT)
            if next_job is None:
                return has_more
            self._refuse_to_repeat(last, next_job)
        script = await asyncio.to_thread(load, "scripts", next_job.script)
        arguments = arguments_for(script, [], next_job.arguments)
        # A person can have dropped the goal in the meantime, or given the turtle something else to do.
        if goal in self._active and self._is_idle(turtle):
            self._jobs.add(turtle, next_job.script, script, arguments, goal.id, second_try_of)
        return True

    def _name_next(
        self, goal: Goal, turtle: Turtle, taken: list[NextJob], last: Job | None = None
    ) -> tuple[NextJob | None, bool]:
        """Runs the goal's function until it names a job that is not taken. Returns that job, and whether it named any.

        `last` is the job that the turtle has just done for the goal.
        """
        named: list[NextJob] = []
        try:
            for job in self.jobs_left(load("goals", goal.name), goal.arguments, turtle):
                if job not in taken:
                    return job, True
                named.append(job)
        except Waiting:
            self._note_what_changed(last, named)
            raise
        self._note_what_changed(last, named)
        return None, bool(named)

    def _taken(self, turtle: Turtle) -> list[NextJob]:
        """The jobs that some turtle is on, those that failed on another one that tries again or waits for a person, and
        those that are too far from the player.

        Without the failed ones, a job that cannot be done would park one turtle after another.
        """
        failed = [
            job
            for goal in self._active
            for other in self._fleet
            if other is not turtle
            and (job := self._left_off(goal, other))
            and (other.state.parked or job.gets_second_try)
        ]
        return [next_job_of(job) for job in self._jobs.unfinished() + failed + self._jobs.out_of_reach()]

    def _left_off(self, goal: Goal, turtle: Turtle) -> Job | None:
        """The last job that the goal gave the turtle, if it ended before it was done."""
        job = self._store.last_started_for(goal.id, turtle.state.id)
        return job if job is not None and job.state in ("failed", "cut off", "cancelled") else None

    def _last_done(self, goal: Goal, turtle: Turtle) -> Job | None:
        """The last job of the turtle, if the goal gave it and it is done."""
        last = self._store.last_started_job(turtle.state.id)
        return last if last is not None and last.goal == goal.id and last.state == "done" else None

    def _note_what_changed(self, last: Job | None, named: list[NextJob]) -> None:
        """Lets the goal name the turtle's last job again later, now that it named all it has left without that one."""
        if last is not None and next_job_of(last) not in named:
            self._may_repeat[last.turtle] = last.id

    def _refuse_to_repeat(self, last: Job | None, next_job: NextJob) -> None:
        """Holds up a goal that names a job which changed nothing for it, since it would go on like that forever."""
        if last is None or last.ended is None or self._may_repeat.get(last.turtle) == last.id:
            return
        if next_job_of(last) == next_job and time.time() - last.ended < BETWEEN_REPEATS:
            raise ScriptFailed(f"it names {next_job.script} again, which turtle {last.turtle} has just done")

    def _passed_over(self, idle: list[Turtle], began: float) -> list[Turtle]:
        """Which of the turtles that were idle when a round began have had no job since.

        One whose job ended during the round may have more to do for a goal that is not spare, which the next round asks.
        """
        last_jobs = {turtle: self._store.last_started_job(turtle.state.id) for turtle in idle}
        return [turtle for turtle, job in last_jobs.items() if job is None or (job.ended or math.inf) < began]

    def _is_idle(self, turtle: Turtle) -> bool:
        state = turtle.state
        is_ready = turtle.online and state.position is not None and not state.stopped and not state.parked
        return is_ready and self._jobs.current(turtle) is None

    def _note(self, goal: Goal, problem: str | None) -> None:
        if problem is None:
            self._problems.pop(goal.id, None)
        elif problem != self._problems.get(goal.id):
            self._problems[goal.id] = problem
            log.warning("goal %d, %s, cannot go on: %s", goal.id, goal.name, problem)

    def _end(self, goal: Goal, state: Literal["done", "dropped"]) -> None:
        goal.state, goal.ended = state, time.time()
        log.info("goal %d, %s, %s", goal.id, goal.name, state)
        self._store.save_goal(goal)
        self._active.remove(goal)
        self._problems.pop(goal.id, None)
        self._waiting.pop(goal.id, None)
        self._resting_until.pop(goal.id, None)


def _goes_on(left_off: Job) -> bool:
    """Whether the turtle goes on with the job that it left off, without asking the goal again."""
    return left_off.state == "cut off" or left_off.gets_second_try


def next_job_of(job: Job) -> NextJob:
    """A job as the goal that gave it names it."""
    return NextJob(job.script, _as_stored(job.arguments))


def _as_stored(arguments: dict[str, Any]) -> dict[str, Any]:
    """A job comes back from the database with lists for its tuples, and has to equal the same one before that."""
    return msgspec.json.decode(msgspec.json.encode(arguments))


def _refuse(action: str, arguments: list[Any], look: bool) -> list[Any]:
    raise ScriptFailed(f"a goal only names jobs, so it cannot make a turtle {action}")
