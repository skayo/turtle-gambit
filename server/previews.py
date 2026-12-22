"""What is going to be dug and placed, for the page to show before it is done."""

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from itertools import count, islice
from typing import Any, Literal
from uuid import uuid4

import msgspec
from msgspec import Struct

from server.connection import CommandFailed
from server.feed import Feed
from server.fleet import Fleet, Turtle
from server.goals import LONGEST_THOUGHT, Goals, NextJob, Waiting, next_job_of
from server.jobs import Jobs
from server.messages import Block, Place
from server.plan import Plan
from server.script import (
    Box,
    JobRefused,
    Preview,
    Script,
    ScriptFailed,
    arguments_for,
    load,
    preview_of,
    where_it_broke,
)
from server.store import Answer, Goal, Store, Verdict
from server.threads import in_a_thread

log = logging.getLogger(__name__)

# A goal can go on naming jobs forever.
MOST_JOBS_AHEAD = 1000


class Shown(Struct, frozen=True):
    """What a job or a goal is going to do, as the page shows it."""

    id: str
    """Never the same for two that differ in anything."""
    name: str
    """The script or the goal."""
    arguments: dict[str, Any]
    turtle: int | None
    """The one that does the job, or None for a goal."""
    stage: Literal["under way", "later", "not started"]
    previews: Sequence[Preview]
    """One for each job."""

    @property
    def plan(self) -> Plan:
        """Every block that it places, with the place in the world."""
        return {place: block for preview in self.previews for place, block in preview.places.items()}

    @property
    def bounds(self) -> Box | None:
        return _around([*self._areas, *self._sites])

    def told(self) -> dict[str, Any]:
        """What the page gets, which is only the bounds of each job for those that come later."""
        is_later = self.stage == "later"
        return {
            "id": self.id,
            "name": self.name,
            "arguments": without_lists(self.arguments),
            "turtle": self.turtle,
            "stage": self.stage,
            "areas": self._areas,
            "sites": self._sites,
            "digs": [] if is_later else [_around([box]) for preview in self.previews for box in preview.digs],
            "blocks": [] if is_later else self._blocks,
        }

    @property
    def _blocks(self) -> list[dict[str, Any]]:
        """Each block that goes somewhere, with all the places that get the same one."""
        places: defaultdict[tuple[str, bytes], list[Place]] = defaultdict(list)
        for preview in self.previews:
            for place, block in preview.places.items():
                places[block.name, msgspec.json.encode(block.state, order="sorted")].append(place)
        return [{"name": name, "state": msgspec.Raw(state), "places": same} for (name, state), same in places.items()]

    @property
    def _areas(self) -> list[Box]:
        """The bounds of what each job digs."""
        return [box for preview in self.previews if (box := _around(preview.digs))]

    @property
    def _sites(self) -> list[Box]:
        """The bounds of what each job builds."""
        return [box for preview in self.previews if (box := _around((place, place) for place in preview.places))]


class Previews:
    """Knows what the jobs under way are going to do, what their goals have left, and what a person asked to see.

    It also takes the answers to that last kind, which wait in the store for an agent.
    """

    def __init__(self, fleet: Fleet, jobs: Jobs, goals: Goals, store: Store, feed: Feed):
        self._fleet = fleet
        self._jobs = jobs
        self._goals = goals
        self._store = store
        self._feed = feed
        self._numbers = count(1)
        self._later: dict[int, tuple[list[int], Shown | None]] = {}
        """What each goal has left besides its jobs under way, whose IDs come first."""
        self._not_started: dict[int | str, Shown] = {}
        """What a person asked to see, by the ID of the turtle or the name of the goal."""

    def all(self) -> list[Shown]:
        under_way = [
            Shown(f"job {job.id}", job.script, job.arguments, job.turtle, "under way", [preview])
            for job, preview in filter(None, map(self._jobs.preview, self._fleet))
        ]
        later = [shown for goal in self._goals.active if (shown := self._later.get(goal.id, ([], None))[1])]
        return [*under_way, *later, *self._not_started.values()]

    async def keep_up(self) -> None:
        """Asks every goal what it has left whenever its jobs change. Goes on until it is cancelled."""
        with self._feed.follow() as follower:
            while await follower.read() is not None:
                active = list(self._goals.active)
                for ended in self._later.keys() - {goal.id for goal in active}:
                    del self._later[ended]
                for goal in active:
                    try:
                        await self._look_ahead(goal)
                    except (CommandFailed, ScriptFailed, JobRefused, TimeoutError) as failure:
                        log.info("what goal %d, %s, has left is not shown: %r", goal.id, goal.name, failure)
                    except Exception:
                        log.exception("looking ahead in goal %d ran into a bug", goal.id)

    async def show_job(self, turtle: Turtle, name: str, values: list[Any], options: dict[str, Any]) -> Shown:
        """Shows what a job would do, until a person starts one with the same script on the turtle, or hides it."""
        script = await asyncio.to_thread(load, "scripts", name)
        arguments = arguments_for(script, values, options)
        preview = await _asked(lambda: preview_of(script, turtle, self._fleet.map, arguments))
        if preview is None:
            raise JobRefused(f"{name}.py has no function called preview, so nothing tells what it is going to do")
        return self._show(turtle.state.id, name, arguments, turtle.state.id, [preview])

    async def show_goal(
        self, name: str, values: list[Any], options: dict[str, Any], turtles: Iterable[Turtle]
    ) -> Shown:
        """Shows what a goal would have these turtles do, until a person sets it, or hides it."""
        function = await asyncio.to_thread(load, "goals", name)
        arguments = arguments_for(function, values, options)
        placed = [turtle for turtle in turtles if turtle.state.position is not None]
        previews = await _asked(lambda: self._jobs_ahead(name, arguments, placed, []))
        return self._show(name, name, arguments, None, previews)

    def hide(self, what: int | str) -> None:
        """Takes the job that was shown for a turtle off the map, or the goal with this name."""
        if self._not_started.pop(what, None) is None:
            whose = f"job for turtle {what}" if isinstance(what, int) else f"goal called {what}"
            raise JobRefused(f"the map shows no {whose} that has not started")
        self._feed.previews_changed()

    def answer(self, id: str, verdict: Verdict | None, note: str) -> None:
        """Keeps what a person says about just this preview. One takes a single verdict, and any number of notes."""
        what = next((what for what, shown in self._not_started.items() if shown.id == id), None)
        if what is None:
            raise JobRefused("the map no longer shows what this answer is for, so it did not count")
        if verdict is None and not note:
            raise JobRefused("an answer takes a verdict or a note")
        if verdict is not None and any(answer.verdict for answer in self._store.answers_to([id])):
            raise JobRefused("it has an answer already")
        shown = self._not_started[what]
        self._store.add_answer(Answer(0, id, shown.name, shown.arguments, shown.turtle, verdict, note, time.time()))
        if verdict == "decline":
            self.hide(what)

    def answers(self) -> list[Answer]:
        """Those to what the map shows now."""
        return self._store.answers_to([shown.id for shown in self._not_started.values()])

    def shown_at(self, place: Place) -> tuple[Block | None, bool]:
        """The block that the page shows at a place, and whether that one is only going to be placed."""
        seen = self._fleet.map.at(place)
        if seen is None or seen.is_open:
            plans = [shown.plan for shown in self.all() if shown.stage != "later"]
            if planned := next((plan[place] for plan in plans if place in plan), None):
                return planned, True
        return seen, False

    def started(self, what: int | str, name: str) -> None:
        """Takes what was shown off the map once a person has started it."""
        shown = self._not_started.get(what)
        if shown is not None and shown.name == name:
            self.hide(what)

    def _show(
        self, what: int | str, name: str, arguments: dict[str, Any], turtle: int | None, previews: list[Preview]
    ) -> Shown:
        # A number would start over with the control server, and an open page could then answer what it never showed.
        shown = Shown(f"not started {uuid4()}", name, arguments, turtle, "not started", previews)
        if shown.bounds is None:
            raise JobRefused(f"{name} tells of nothing that it would dig or place, so there is nothing to show")
        self._not_started[what] = shown
        self._feed.previews_changed()
        return shown

    async def _look_ahead(self, goal: Goal) -> None:
        """Asks a goal what it has left, unless its jobs under way are still the ones from the last time."""
        jobs = self._goals.jobs_of(goal)
        ids = [job.id for job in jobs]
        if not ids or ids == self._later.get(goal.id, ([], None))[0]:
            return
        turtles = [turtle for job in jobs if (turtle := self._fleet.get(job.turtle))]
        under_way = list(map(next_job_of, self._jobs.unfinished()))
        shown = None
        try:
            previews = await in_a_thread(
                lambda: self._jobs_ahead(goal.name, goal.arguments, turtles, under_way), LONGEST_THOUGHT
            )
            if previews:
                id = f"goal {goal.id}, {next(self._numbers)}"
                shown = Shown(id, goal.name, goal.arguments, None, "later", previews)
        finally:
            self._later[goal.id] = ids, shown
            self._feed.previews_changed()

    def _jobs_ahead(
        self, name: str, arguments: dict[str, Any], turtles: Iterable[Turtle], besides: list[NextJob]
    ) -> list[Preview]:
        """What each job does that a goal names for any of these turtles, besides some. It can take long."""
        function = load("goals", name)
        seen = list(besides)
        scripts: dict[str, Script] = {}
        previews: list[Preview] = []
        problem = None
        for turtle in turtles:
            try:
                for job in islice(self._goals.jobs_left(function, arguments, turtle), MOST_JOBS_AHEAD):
                    if job in seen:
                        continue
                    seen.append(job)
                    script = scripts.get(job.script) or load("scripts", job.script)
                    scripts[job.script] = script
                    preview = preview_of(script, turtle, self._fleet.map, arguments_for(script, [], job.arguments))
                    if preview is not None:
                        previews.append(preview)
            except Waiting:
                continue
            except (CommandFailed, ScriptFailed, JobRefused) as failure:
                problem = failure  # the goal can have jobs for another turtle, such as one with the right tool
        if problem is not None and not previews:
            raise problem
        return previews


def without_lists(arguments: dict[str, Any]) -> dict[str, Any]:
    """What a job was started with that says what it is about. A list of places can hold thousands."""
    return {name: value for name, value in arguments.items() if not isinstance(value, (list, tuple, dict))}


async def _asked[T](work: Callable[[], T]) -> T:
    """Looks ahead for a person, who then hears what went wrong."""
    try:
        return await in_a_thread(work, LONGEST_THOUGHT)
    except TimeoutError:
        raise JobRefused(f"it took longer than {LONGEST_THOUGHT:g} seconds to tell what it is going to do") from None
    except CommandFailed, JobRefused:
        raise
    except ScriptFailed as failure:
        raise JobRefused(str(failure)) from failure
    except Exception as bug:
        raise JobRefused(where_it_broke(bug)) from bug


def _around(boxes: Iterable[Box]) -> Box | None:
    """The smallest box that holds all of these, with its lowest corner first."""
    places = [place for box in boxes for place in box]
    if not places:
        return None
    (x1, y1, z1), (x2, y2, z2) = (
        tuple(end(place[axis] for place in places) for axis in range(3)) for end in (min, max)
    )
    return (x1, y1, z1), (x2, y2, z2)
