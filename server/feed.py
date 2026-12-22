import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from server.messages import Block, Place


@dataclass
class News:
    turtles: dict[int, list[int]] = field(default_factory=dict[int, list[int]])
    """Each turtle that changed, with the IDs of its commands that ended."""
    blocks: dict[Place, Block] = field(default_factory=dict[Place, Block])
    jobs: list[int] = field(default_factory=list[int])
    """The IDs of those that ended."""
    goals: list[int] = field(default_factory=list[int])
    """The IDs of those that ended."""


class Follower:
    """Gathers what changes until it is read, so that a slow reader gets only the latest."""

    def __init__(self) -> None:
        self.news = News()
        self.has_news = asyncio.Event()
        self.is_over = False

    async def read(self) -> News | None:
        """Waits for something to change, and returns None once nothing will anymore."""
        await self.has_news.wait()
        self.has_news.clear()
        if self.is_over:
            return None
        news, self.news = self.news, News()
        return news

    def leave_out(self, commands: set[int]) -> None:
        """Forgets that these commands ended, since the reader knows them already."""
        for turtle, ended in self.news.turtles.items():
            self.news.turtles[turtle] = [command for command in ended if command not in commands]


class Feed:
    """Hears of every change from the store, the map, and the fleet, and passes it on to whoever follows."""

    def __init__(self) -> None:
        self._followers: set[Follower] = set()

    @contextmanager
    def follow(self) -> Generator[Follower]:
        follower = Follower()
        self._followers.add(follower)
        try:
            yield follower
        finally:
            self._followers.remove(follower)

    def turtle_changed(self, id: int) -> None:
        for follower in self._followers:
            follower.news.turtles.setdefault(id, [])
            follower.has_news.set()

    def command_ended(self, turtle: int, command: int) -> None:
        for follower in self._followers:
            follower.news.turtles.setdefault(turtle, []).append(command)
            follower.has_news.set()

    def block_seen(self, place: Place, block: Block) -> None:
        for follower in self._followers:
            follower.news.blocks[place] = block
            follower.has_news.set()

    def job_ended(self, job: int) -> None:
        for follower in self._followers:
            follower.news.jobs.append(job)
            follower.has_news.set()

    def goal_ended(self, goal: int) -> None:
        for follower in self._followers:
            follower.news.goals.append(goal)
            follower.has_news.set()

    def previews_changed(self) -> None:
        for follower in self._followers:
            follower.has_news.set()

    def requests_changed(self) -> None:
        for follower in self._followers:
            follower.has_news.set()

    def close(self) -> None:
        for follower in self._followers:
            follower.is_over = True
            follower.has_news.set()
