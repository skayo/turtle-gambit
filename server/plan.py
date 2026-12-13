"""A plan says which block goes where. It is the structure file that the game and the mod Create save, which ends in .nbt."""

import gzip
import struct
from pathlib import Path
from typing import Any

from msgspec import MsgspecError, Struct, convert, to_builtins

from server import config
from server.messages import Block, Place
from server.script import ScriptFailed

type Plan = dict[Place, Block]
"""The block at each place, counted from the corner with the lowest x, y, and z. Air is left out."""

NOTHING = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:structure_void"}
MINECRAFT_1_21_1 = 3955

# What a block is called as an item, where that is not its own name.
ITEMS = {"minecraft:redstone_wire": "minecraft:redstone", "minecraft:tripwire": "minecraft:string"}
ON_A_WALL = ("torch", "sign", "banner", "skull", "head", "fan")

# The kinds of values in the game's NBT format. Each number has a size of its own.
NUMBERS = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
ARRAYS = {7: 1, 11: 3, 12: 4}
END, INT, TEXT, LIST, COMPOUND = 0, 3, 8, 9, 10

type Value = int | str | list[Value] | tuple[Value, ...] | dict[str, Value]


class _Kind(Struct):
    Name: str
    Properties: dict[str, str] = {}


class _Placed(Struct):
    pos: Place
    state: int
    """Which of the palette it is."""


# With an empty `palettes` in a file, the game finds no blocks.
class _Structure(Struct, omit_defaults=True):
    """What a structure file holds, with the game's own names for it."""

    size: Place
    blocks: list[_Placed]
    palette: list[_Kind] = []
    palettes: list[list[_Kind]] = []
    """Several sets that the game picks from, such as for a shipwreck, in place of the one above."""
    DataVersion: int = 0


def folder() -> Path:
    return config.home() / "plans"


def read_plan(name: str) -> Plan:
    """Reads the plan with this name from the folder `plans` beside the config file."""
    path = folder() / f"{name}.nbt"
    if not path.is_file():
        names = ", ".join(sorted(path.stem for path in folder().glob("*.nbt"))) or "none"
        raise ScriptFailed(f"there is no plan called {name} in {folder()}, which has {names}")
    try:
        saved = convert(_Reader(gzip.decompress(path.read_bytes())).read(), _Structure)
        kinds = [
            Block(kind.Name, {key: _value(text) for key, text in kind.Properties.items()})
            for kind in saved.palette or saved.palettes[0]
        ]
        plan = {placed.pos: kinds[placed.state] for placed in saved.blocks}
    except (OSError, EOFError, struct.error, ValueError, IndexError, MsgspecError) as problem:
        raise ScriptFailed(f"{path} is not a structure file: {problem}") from problem
    return {place: block for place, block in plan.items() if block.name not in NOTHING}


def write_plan(path: Path, plan: Plan) -> None:
    kinds: list[_Kind] = []
    blocks: list[_Placed] = []
    for place, block in plan.items():
        kind = _Kind(block.name, {key: str(value).lower() for key, value in block.state.items()})
        if kind not in kinds:
            kinds.append(kind)
        blocks.append(_Placed(place, kinds.index(kind)))
    x, y, z = (max((place[axis] for place in plan), default=-1) + 1 for axis in range(3))
    data = _written(to_builtins(_Structure((x, y, z), blocks, kinds, DataVersion=MINECRAFT_1_21_1)))[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(bytes([COMPOUND]) + _text("") + data))


def items_for(block: Block) -> list[str]:
    """The items that make a block, which are two for a double slab and none for the second half of a door or a bed."""
    if block.state.get("half") == "upper" or block.state.get("part") == "head":
        return []
    name = ITEMS.get(block.name, block.name)
    if name.endswith(ON_A_WALL):
        name = name.replace("wall_", "")
    return [unstripped(name)] * (2 if block.state.get("type") == "double" else 1)


def is_stripped(block: Block) -> bool:
    return unstripped(block.name) != block.name


def unstripped(name: str) -> str:
    """The log that a turtle places for a stripped one, which it then strips with an axe."""
    return name.replace("stripped_", "")


def _value(text: str) -> bool | int | str:
    """A state as `turtle.inspect()` gives it, since the file keeps each one as text."""
    if text in ("true", "false"):
        return text == "true"
    return int(text) if text.isdigit() else text


class _Reader:
    def __init__(self, data: bytes):
        self._data = data
        self._at = 0

    def read(self) -> dict[str, Any]:
        kind = self._number(">b")
        if kind != COMPOUND:
            raise ValueError("it starts with something else")
        self._text()
        return self._value(kind)

    def _value(self, kind: int) -> Any:
        if kind in NUMBERS:
            return self._number(NUMBERS[kind])
        if kind == TEXT:
            return self._text()
        if kind == LIST:
            inside = self._number(">b")
            return [self._value(inside) for _ in range(self._number(">i"))]
        if kind in ARRAYS:
            return [self._value(ARRAYS[kind]) for _ in range(self._number(">i"))]
        if kind != COMPOUND:
            raise ValueError(f"it has a value of the unknown kind {kind}")
        values: dict[str, Any] = {}
        while (inside := self._number(">b")) != END:
            name = self._text()
            values[name] = self._value(inside)
        return values

    def _number(self, size: str) -> Any:
        [number] = struct.unpack_from(size, self._data, self._at)
        self._at += struct.calcsize(size)
        return number

    def _text(self) -> str:
        length = self._number(">H")
        self._at += length
        return self._data[self._at - length : self._at].decode()


def _written(value: Value) -> tuple[int, bytes]:
    """The kind of a value, and its bytes."""
    match value:
        case int():
            return INT, struct.pack(">i", value)
        case str():
            return TEXT, _text(value)
        case list() | tuple():
            inside = [_written(one) for one in value]
            kind = inside[0][0] if inside else END
            return LIST, struct.pack(">bi", kind, len(inside)) + b"".join(data for _, data in inside)
        case dict():
            named = [(name, *_written(one)) for name, one in value.items()]
            return COMPOUND, b"".join(bytes([kind]) + _text(name) + data for name, kind, data in named) + bytes([END])


def _text(text: str) -> bytes:
    return struct.pack(">H", len(text.encode())) + text.encode()
