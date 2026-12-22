import logging
import os
import time
import tomllib
from functools import cache, partial
from math import inf
from pathlib import Path
from typing import Annotated

from msgspec import Meta, Struct, ValidationError, convert

from server.messages import Area, Box, Chunk, Place, chunk_of, is_in

log = logging.getLogger(__name__)

# So soon does a change to the config file count, in seconds.
LOOK_LASTS = 0.01

# So long does the last known place of the player count, in seconds.
PLAYER_STAYS = 300.0

EXAMPLE = """\
address = "https://turtles.example.com"
token = "a long random string"
"""


class ConfigWrong(SystemExit):
    """Ends a program that cannot do without the config file. Its text says what is wrong with the file."""


class NearPlayer(Struct, frozen=True, kw_only=True, forbid_unknown_fields=True):
    """Keeps turtles where chunks run, which is around a player. In any other chunk, a turtle stands still."""

    player: Annotated[str, Meta(min_length=1)]
    """The name, which no answer to the page or the command line tool may hold, and neither may the place."""
    chunks: Annotated[int, Meta(ge=0)]
    """How far from the player's chunk turtles go. One less than how far chunks run leaves them room for the way home."""


class Rules(Struct, frozen=True, kw_only=True, forbid_unknown_fields=True):
    """What turtles may touch. A change to these takes no restart."""

    never_dig: tuple[Annotated[str, Meta(pattern=r"^#?[a-z0-9_.-]+:[a-z0-9_./-]+$")], ...] = ()
    """More blocks that no turtle digs, by name or by tag, such as "minecraft:bookshelf" or "#minecraft:logs"."""
    dig_in_chunks: tuple[Area, ...] = ()
    """The only chunks that turtles dig in. Without any here, they dig everywhere."""
    leave_alone: tuple[Box, ...] = ()
    """Where no turtle goes, and none digs, places, or takes anything."""
    stay_near: NearPlayer | None = None


class Config(Rules, frozen=True, kw_only=True):
    address: str
    """What turtles connect to. A tunnel leads from here to `port`."""
    token: str
    port: int = 8878
    page_port: int = 8879
    """What a browser on this computer opens. Nothing outside may reach it."""


def home() -> Path:
    return Path(os.environ.get("TURTLE_GAMBIT_HOME", "~/.turtle-gambit")).expanduser()


def socket_path() -> Path:
    return home() / "control.sock"


def path() -> Path:
    return home() / "config.toml"


def load() -> Config:
    try:
        return convert(tomllib.loads(path().read_text()), Config)
    except FileNotFoundError:
        raise ConfigWrong(f"{path()} is missing. Create it with these two lines:\n\n{EXAMPLE}") from None
    except (tomllib.TOMLDecodeError, ValidationError) as problem:
        raise ConfigWrong(f"{path()} is wrong: {problem}") from None


class CurrentRules:
    """The rules as the config file has them now. While the file is wrong, the ones from before hold."""

    def __init__(self, rules: Rules):
        self._rules = rules
        self._left_alone = cache(partial(_boxes_in, rules.leave_alone))
        """The places to leave alone that reach into a chunk."""
        self._read: int | None = None
        """When the file had last been changed as it was read."""
        self._looked = -inf
        self._player: tuple[Chunk, float] | None = None
        """The chunk that the player was last known to be in, and when that was."""
        self._near: tuple[Chunk, int] | None = None
        """The same chunk, and how far from it turtles go, for as long as they have to stay near the player."""

    def now(self) -> Rules:
        # A search for a way asks tens of thousands of times, and at every look Python lets the other threads run.
        if time.monotonic() - self._looked > LOOK_LASTS:
            self._looked = time.monotonic()
            changed = _last_change()
            if changed != self._read:
                self._read = changed
                try:
                    self._rules = load()
                except ConfigWrong as wrong:
                    log.warning("%s", wrong)
                self._left_alone = cache(partial(_boxes_in, self._rules.leave_alone))
            self._near = self._near_now()
        return self._rules

    def leaves_alone(self, place: Place) -> bool:
        """Whether a place is one that no turtle touches anything at."""
        self.now()
        boxes = self._left_alone(chunk_of(place))
        return bool(boxes) and any(is_in(place, box) for box in boxes)

    @property
    def knows_player(self) -> bool:
        """Whether turtles have to stay near the player right now. While nobody knows where that is, they don't."""
        self.now()
        return self._near is not None

    def player_is_in(self, chunk: Chunk | None) -> None:
        """Takes the chunk that the player is in now, or None for one in another dimension."""
        self._player = None if chunk is None else (chunk, time.monotonic())
        self._looked = -inf

    def is_in_reach(self, place: Place, here: Place) -> bool:
        """Whether a turtle that stands `here` may go to a place now, or dig or place something there.

        One that is too far from the player may still go anywhere that is no farther, so that it gets back.
        """
        if self.is_near_player(place) or (near := self._near) is None:
            return True
        return _apart(chunk_of(place), near[0]) <= _apart(chunk_of(here), near[0])

    def is_near_player(self, place: Place) -> bool:
        """Whether a place is in a chunk that turtles stay in, wherever a turtle stands."""
        self.now()
        if (near := self._near) is None:
            return True
        middle, chunks = near
        return _apart(chunk_of(place), middle) <= chunks

    def _near_now(self) -> tuple[Chunk, int] | None:
        if self._rules.stay_near is None or self._player is None:
            return None
        chunk, known = self._player
        return (chunk, self._rules.stay_near.chunks) if time.monotonic() - known <= PLAYER_STAYS else None


def _apart(a: Chunk, b: Chunk) -> int:
    """How many chunks lie between two, as the game counts them, which runs a square of chunks around a player."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _boxes_in(boxes: tuple[Box, ...], chunk: Chunk) -> list[Box]:
    west, north = 16 * chunk[0], 16 * chunk[1]
    return [
        ((x1, y1, z1), (x2, y2, z2))
        for (x1, y1, z1), (x2, y2, z2) in boxes
        if min(x1, x2) <= west + 15 and west <= max(x1, x2) and min(z1, z2) <= north + 15 and north <= max(z1, z2)
    ]


def _last_change() -> int:
    try:
        return path().stat().st_mtime_ns
    except FileNotFoundError:
        return 0
