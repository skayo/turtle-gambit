import logging
import os
import tomllib
from pathlib import Path
from typing import Annotated

from msgspec import Meta, Struct, ValidationError, convert

from server.messages import Area, Box

log = logging.getLogger(__name__)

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
        self._read: int | None = None
        """When the file had last been changed as it was read."""

    def now(self) -> Rules:
        # A look at the time costs less than a microsecond, and a search for a way asks thousands of times.
        changed = _last_change()
        if changed != self._read:
            self._read = changed
            try:
                self._rules = load()
            except ConfigWrong as wrong:
                log.warning("%s", wrong)
        return self._rules


def _last_change() -> int:
    try:
        return path().stat().st_mtime_ns
    except FileNotFoundError:
        return 0
