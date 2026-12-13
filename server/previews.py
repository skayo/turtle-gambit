"""What is going to be dug and placed, for the page to show before it is done."""

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from itertools import count, islice
from typing import Any, Literal

import msgspec
from msgspec import Struct

from server.connection import CommandFailed
from server.feed import Feed
from server.fleet import Fleet, Turtle
from server.goals import LONGEST_THOUGHT, Goals, NextJob, Waiting, next_job_of
from server.jobs import Jobs
from server.messages import Place
from server.script import (
    Box,
    JobRefused,
    Preview,
    Script,
    ScriptFailed,
    arguments_for,
    load,
    preview_of,
)
from server.store import Goal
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
    turtle: int | None
    """The one that does the job, or None for a goal."""
    stage: Literal["under way", "later"]
    previews: Sequence[Preview]
    """One for each job."""

    def told(self) -> dict[str, Any]:
        """What the page gets, which is only the bounds of each job for those that come later."""
        is_later = self.stage == "later"
        return {
            "id": self.id,
            "name": self.name,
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
    """Knows what the jobs under way are going to do, and what their goals have left."""

    def __init__(self, fleet: Fleet, jobs: Jobs, goals: Goals, feed: Feed):
        self._fleet = fleet
        self._jobs = jobs
        self._goals = goals
        self._feed = feed
        self._numbers = count(1)
        self._later: dict[int, tuple[list[int], Shown | None]] = {}
        """What each goal has left besides its jobs under way, whose IDs come first."""

    def all(self) -> list[Shown]:
        under_way = [
            Shown(f"job {job.id}", job.script, job.turtle, "under way", [preview])
            for job, preview in filter(None, map(self._jobs.preview, self._fleet))
        ]
        later = [shown for goal in self._goals.active if (shown := self._later.get(goal.id, ([], None))[1])]
        return [*under_way, *later]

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
                shown = Shown(f"goal {goal.id}, {next(self._numbers)}", goal.name, None, "later", previews)
        finally:
            self._later[goal.id] = ids, shown
            self._feed.previews_changed()

    def _jobs_ahead(
        self, name: str, arguments: dict[str, Any], turtles: Iterable[Turtle], besides: list[NextJob]
    ) -> list[Preview]:
        """What each job does that a goal names for any of these turtles, besides some. It can take long."""
        seen = list(besides)
        scripts: dict[str, Script] = {}
        previews: list[Preview] = []
        problem = None
        for turtle in turtles:
            try:
                for job in islice(self._goals.jobs_left(name, arguments, turtle), MOST_JOBS_AHEAD):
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


def _around(boxes: Iterable[Box]) -> Box | None:
    """The smallest box that holds all of these, with its lowest corner first."""
    places = [place for box in boxes for place in box]
    if not places:
        return None
    (x1, y1, z1), (x2, y2, z2) = (
        tuple(end(place[axis] for place in places) for axis in range(3)) for end in (min, max)
    )
    return (x1, y1, z1), (x2, y2, z2)
