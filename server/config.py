import os
import tomllib
from pathlib import Path
from typing import Annotated

from msgspec import Meta, Struct, ValidationError, convert

from server.messages import Chunk

EXAMPLE = """\
address = "https://turtles.example.com"
token = "a long random string"
"""


class Config(Struct, frozen=True):
    address: str
    """What turtles connect to. A tunnel leads from here to `port`."""
    token: str
    port: int = 8878
    page_port: int = 8879
    """What a browser on this computer opens. Nothing outside may reach it."""
    never_dig: tuple[Annotated[str, Meta(pattern=r"^#?[a-z0-9_.-]+:[a-z0-9_./-]+$")], ...] = ()
    """More blocks that no turtle digs, by name or by tag, such as "minecraft:bookshelf" or "#minecraft:logs"."""
    dig_in_chunks: tuple[Chunk, Chunk] | None = None
    """The only chunks that turtles dig in: the northwest and the southeast corner of a rectangle."""


def home() -> Path:
    return Path(os.environ.get("TURTLE_GAMBIT_HOME", "~/.turtle-gambit")).expanduser()


def socket_path() -> Path:
    return home() / "control.sock"


def load() -> Config:
    path = home() / "config.toml"
    try:
        return convert(tomllib.loads(path.read_text()), Config)
    except FileNotFoundError:
        raise SystemExit(f"{path} is missing. Create it with these two lines:\n\n{EXAMPLE}") from None
    except (tomllib.TOMLDecodeError, ValidationError) as problem:
        raise SystemExit(f"{path} is wrong: {problem}") from None
