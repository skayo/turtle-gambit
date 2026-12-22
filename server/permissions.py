from collections.abc import Mapping
from typing import Literal

from server.messages import Block, Place
from server.store import Job, Named, Store


class Permissions:
    """The protected blocks that people have named for jobs to dig, each for one time.

    Only `Jobs.take_down` starts a job with any, and only the command line tool reaches that.
    """

    def __init__(self, store: Store):
        self._store = store
        self._jobs: tuple[Job, ...] = ()

    def add(self, job: Job) -> None:
        """Takes in a job, whose permissions hold only while it runs."""
        # A new tuple each time, since scripts ask about a dig from threads of their own.
        self._jobs = (*self._unfinished(), job)

    def covers(self, turtle: int, place: Place, block: Block) -> bool:
        """Whether the job that the turtle is on may dig this block at this place."""
        named = self._named(turtle, place)
        return named is not None and named.state == "standing" and named.name == block.name

    def use(self, turtle: int, place: Place) -> None:
        """Ends the permission as the dig is sent, since the turtle's answer can get lost."""
        for job in self._jobs:
            if job.turtle == turtle and job.state == "running":
                self._end(job, [named for named in job.may_take_down if named.place == place], "dug")

    def has_used(self, turtle: int, place: Place) -> bool:
        named = self._named(turtle, place)
        return named is not None and named.state == "dug"

    def see(self, blocks: Mapping[Place, Block]) -> None:
        """Ends the permission for each place where a turtle now sees something else."""
        for job in self._unfinished():
            seen = [(named, blocks.get(named.place)) for named in job.may_take_down]
            self._end(job, [named for named, block in seen if block and block.name != named.name], "gone")

    def _end(self, job: Job, ended: list[Named], state: Literal["dug", "gone"]) -> None:
        standing = [named for named in ended if named.state == "standing"]
        for named in standing:
            named.state = state
        if standing:
            self._store.save_job(job)

    def _unfinished(self) -> list[Job]:
        return [job for job in self._jobs if job.state in ("waiting", "running")]

    def _named(self, turtle: int, place: Place) -> Named | None:
        running = (job for job in self._jobs if job.turtle == turtle and job.state == "running")
        return next((named for job in running for named in job.may_take_down if named.place == place), None)
