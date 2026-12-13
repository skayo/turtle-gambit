from typing import Any, Literal

from msgspec import Struct


class Position(Struct, frozen=True):
    x: int
    y: int
    z: int
    facing: Literal["north", "east", "south", "west"]


class Command(Struct):
    """What the control server sends to a turtle."""

    id: int
    action: str
    arguments: list[Any]


class Result(Struct, omit_defaults=True):
    """What a turtle answers: the values the action returned, or the error it raised."""

    id: int
    fuel: int
    position: Position | None = None
    returned: list[Any] | None = None
    error: str | None = None
