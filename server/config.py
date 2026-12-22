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

EXAMPLE = """\
address = "https://turtles.example.com"
token = "a long random string"
"""


class ConfigWrong(SystemExit):
    """Ends a program that cannot do without the config file. Its text says what is wrong with the file."""


class Rules(Struct, frozen=True, kw_only=True, forbid_unknown_fields=True):
    """What turtles may touch. A change to these takes no restart."""

    never_dig: tuple[Annotated[str, Meta(pattern=r"^#?[a-z0-9_.-]+:[a-z0-9_./-]+$")], ...] = ()
    """More blocks that no turtle digs, by name or by tag, such as "minecraft:bookshelf" or "#minecraft:logs"."""
    dig_in_chunks: tuple[Area, ...] = ()
    """The only chunks that turtles dig in. Without any here, they dig everywhere."""
    leave_alone: tuple[Box, ...] = ()
    """Where no turtle goes, and none digs, places, or takes anything."""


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
        return self._rules

    def leaves_alone(self, place: Place) -> bool:
        """Whether a place is one that no turtle touches anything at."""
        self.now()
        return any(is_in(place, box) for box in self._left_alone(chunk_of(place)))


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
