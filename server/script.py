"""What a script works with, and how the control server finds it. `docs/scripts.md` says how to write one."""

import importlib
import inspect
import re
import sys
import threading
import traceback
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal, get_type_hints

import msgspec
import msgspec.inspect
from msgspec import Struct

import goals
import scripts
from server import config, fleet
from server.connection import CommandFailed
from server.fleet import CannotDig, InventoryFull, NothingToDig
from server.making import Step
from server.map import Map
from server.messages import AIR, Block, Box, Equipment, Move, Place, Position, Stack, failure_in

# The second folder of each is for what holds something private, since the repo is public.
FOLDERS = {kind: [Path(__file__).parent.parent / kind, config.home() / kind] for kind in ("scripts", "goals")}

SCAN_REACH = 8
"""How far a Geo Scanner sees in each direction."""

SURE_REACH = 6
"""How far around a place `scan_around` shows everything, since it may have to scan from up to 2 blocks beside it."""

GRAVEL_DROPS = ("minecraft:gravel", "minecraft:flint")
HALF_A_STACK = 32

# Stands for what is at a place where no turtle has looked.
UNSEEN = Block("unseen")

type Script = Callable[..., object]
type Kind = Literal["scripts", "goals"]

CARRIES_ON = "carries_on"
"""The attribute of a script that `carries_on` marks."""


def carries_on[S: Script](script: S) -> S:
    """Marks a script that finds out by itself what is left to do, so that it can start over wherever it was cut off.

    The control server then does that as soon as the turtle is back, also after it was restarted itself.
    """
    setattr(script, CARRIES_ON, True)
    return script


def can_carry_on(script: Script) -> bool:
    return getattr(script, CARRIES_ON, False)


class Preview(Struct, frozen=True):
    """What a script is going to do, so that a person sees it on the map before it is done."""

    digs: Sequence[Box] = ()
    """Where it digs out everything."""
    places: Mapping[Place, Block] = {}
    """Which block it puts where."""


class JobRefused(Exception):
    """A job that cannot start. Its text says why."""


class ScriptFailed(Exception):
    """What a script raises when it cannot go on. Its text tells a person why."""


class NoWay(ScriptFailed):
    """What `go_to` raises when no way leads to the place."""


class PlaceTaken(NoWay):
    """What `go_to` raises when something is right at the place that the turtle does not dig, such as a chest."""


class NoTool(ScriptFailed):
    """What `must_carry` raises for a turtle without the tool."""


class Blocked(CommandFailed):
    """A move that failed because something is in the way."""


class ContainerFull(CommandFailed):
    """A drop that failed because the container has no space for any of it."""


class CannotPlace(CommandFailed):
    """A block that could not be placed, because something is in the way or it has nothing to hold on to."""


class NoPeripheral(CommandFailed):
    """A call to a peripheral on a side where there is none."""


class Turtle:
    """The turtle a script works with.

    Each call is one command, spelled as on https://tweaked.cc/module/turtle.html, and returns once the turtle is done.
    A call that fails raises CommandFailed, which ends the script unless it catches that.
    """

    def __init__(
        self,
        turtle: fleet.Turtle,
        map: Map,
        command: Callable[[str, list[Any], bool], list[Any]],
        keep_stock: Callable[[Mapping[str, int], int | None], None] = lambda counts, room: None,
        wait_to_reach: Callable[[Place], None] = lambda place: None,
    ):
        self.map = map
        self.keep_stock = keep_stock
        """Takes how many of each item the storage holds, and how many more fit, for whoever asks the control server."""
        self.wait_to_reach = wait_to_reach
        """Waits until a place is in reach. After 10 minutes, the job ends and the turtle goes home."""
        self._turtle = turtle
        self._command = command
        self._looks_around = True
        self._keeps_a_way_out = False

    @property
    def position(self) -> Position:
        return self._known(self._turtle.state.position)

    @property
    def home(self) -> Position:
        return self._known(self._turtle.state.home)

    @property
    def fuel(self) -> int:
        return self._turtle.state.fuel or 0

    @property
    def slots(self) -> list[Stack | None]:
        """What each of its 16 slots holds. The mod counts them from 1, so the first one here is `select(1)`."""
        return self._turtle.state.slots

    @property
    def equipment(self) -> Equipment:
        return self._turtle.state.equipment

    def count(self, item: str) -> int:
        """How many of an item it holds."""
        return sum(stack.count for stack in self.slots if stack and stack.name == item)

    def may_dig(self, block: Block) -> bool:
        """Whether the dig rules let this turtle dig such a block."""
        return self._turtle.why_not_dig(block, None) is None

    def has_to_dig(self, place: Place) -> bool:
        """Whether something is left to dig at a place, as far as the map knows. The dig rules can rule that out."""
        block = self.map.at(place) or UNSEEN
        return not block.is_open and self._turtle.why_not_dig(block, place) is None

    def check_dig(self) -> None:
        """Raises what `dig` would raise by the dig rules, such as CannotDig, and digs nothing."""
        self._command(fleet.CHECK_DIG, [], False)

    def has_taken_down(self, place: Place) -> bool:
        """Whether this job has dug the block that a person named there with `turtles take-down`."""
        return self._turtle.permissions.has_used(self._turtle.state.id, place)

    def leaves_alone(self, place: Place) -> bool:
        """Whether no turtle touches anything at a place, since `leave_alone` in the config file covers it."""
        return self._turtle.leaves_alone(place)

    def may_enter(self, place: Place) -> bool:
        """Whether the turtle may go to a place. Once it stands in one that turtles leave alone, it may go on there."""
        return self._turtle.may_enter(place)

    def is_in_reach(self, place: Place) -> bool:
        """Whether the turtle may go to a place now, by where the player is. A call that needs one that isn't waits."""
        return self._turtle.is_in_reach(place)

    def is_near_player(self, place: Place) -> bool:
        """Whether a place is close enough to the player to work there. A turtle that is farther out may come closer, but
        not go back, so a script asks this about its home too."""
        return self._turtle.is_near_player(place)

    def must_carry(self, tool: str) -> None:
        """Raises NoTool unless it carries such a tool, such as a "pickaxe". A goal that does gives it no job then."""
        if not self._turtle.carries(tool):
            raise NoTool(f"turtle {self._turtle.state.id} carries no {tool}")

    def forward(self) -> None:
        self.move("forward")

    def back(self) -> None:
        self.move("back")

    def up(self) -> None:
        self.move("up")

    def down(self) -> None:
        self.move("down")

    def turnLeft(self) -> None:
        self.move("turnLeft")

    def turnRight(self) -> None:
        self.move("turnRight")

    def move(self, move: Move) -> None:
        """Does the named move, for a script that follows a list of them. Raises Blocked if something is in the way."""
        reason = failure_in(self._command(move, [], self._looks_around))
        if reason is not None:
            kind = Blocked if reason == "Movement obstructed" else CommandFailed
            raise kind(f"{move} failed: {reason}")

    def dig(self) -> None:
        self._dig("dig")

    def digUp(self) -> None:
        self._dig("digUp")

    def digDown(self) -> None:
        self._dig("digDown")

    def detect(self) -> bool:
        return self._command("detect", [], False)[0]

    def detectUp(self) -> bool:
        return self._command("detectUp", [], False)[0]

    def detectDown(self) -> bool:
        return self._command("detectDown", [], False)[0]

    def inspect(self) -> Block:
        return self._inspect("inspect")

    def inspectUp(self) -> Block:
        return self._inspect("inspectUp")

    def inspectDown(self) -> Block:
        return self._inspect("inspectDown")

    def scan(self) -> None:
        """Puts every block up to SCAN_REACH away in each direction on the map. It takes a Geo Scanner on one side.

        The scanner rests for 2 seconds after each scan, and this waits until it is ready.
        """
        self._use("scan")

    def getFuelLimit(self) -> int:
        return self._command("getFuelLimit", [], False)[0]

    def select(self, slot: int) -> None:
        self._use("select", slot)

    def getItemDetail(self, slot: int, detailed: bool = False) -> dict[str, Any] | None:
        """More about what a slot holds than `slots` tells, such as the name that an item shows in the game."""
        return self._command("getItemDetail", [slot, detailed], False)[0]

    def equipLeft(self) -> None:
        """Swaps what the turtle has on its left with the item in the selected slot."""
        self._use("equipLeft")

    def equipRight(self) -> None:
        self._use("equipRight")

    def refuel(self, count: int = 64) -> None:
        self._use("refuel", count)

    def place(self) -> None:
        self._place("place")

    def placeUp(self) -> None:
        self._place("placeUp")

    def placeDown(self) -> None:
        self._place("placeDown")

    def craft(self, times: int = 64) -> None:
        """Crafts what lies in the slots this many times, or until something runs out.

        It takes a crafting table on one side. What does not fit into the slots falls on the ground.
        """
        self._use("craft", times)

    def drop(self, count: int = 64) -> None:
        """Raises ContainerFull if nothing fits. Without a container ahead, it all falls on the ground."""
        self._use("drop", count)

    def dropDown(self, count: int = 64) -> None:
        """Raises ContainerFull if nothing fits. Without a container below, it all falls on the ground."""
        self._use("dropDown", count)

    def callPeripheral(self, side: str, method: str, *arguments: Any) -> Any:
        """Calls a method of the block on a side, such as "front" or "top", and returns the first value it returns."""
        returned = self._command("callPeripheral", [side, method, *arguments], False)
        reason = failure_in(returned)
        if reason is not None:
            kind = NoPeripheral if reason == "No peripheral to call" else CommandFailed
            raise kind(f"{method} failed: {reason}")
        return returned[0] if returned else None

    def countItems(self, bridge: str, *names: str) -> dict[str, int]:
        """How many a storage system has of each of these items, or of every item if none is named.

        `bridge` is the RS Bridge that leads to the system, by its name on the wired network.
        """
        [counts] = self._command("countItems", [bridge, [{"name": name} for name in names] or [{}]], False)
        return counts

    def writeInstaller(self, side: str) -> None:
        """Makes the floppy disk in the drive on a side install the turtle program on a turtle that boots beside it."""
        self._use("writeInstaller", side)

    @contextmanager
    def not_looking(self) -> Generator[None]:
        """Within this, the turtle does not look after a move or a dig, which is faster and teaches the map less."""
        before, self._looks_around = self._looks_around, False
        try:
            yield
        finally:
            self._looks_around = before

    @contextmanager
    def keeping_a_way_out(self, keeps: bool = True) -> Generator[None]:
        """Within this, a dig raises InventoryFull while there is still room to dig through gravel that fell behind it.

        On the way out itself, `keeps=False` lets the turtle use that room.
        """
        before, self._keeps_a_way_out = self._keeps_a_way_out, keeps
        try:
            yield
        finally:
            self._keeps_a_way_out = before

    def _dig(self, action: str) -> None:
        # Without an empty slot every dig is refused, even one whose drop would fit a stack that is there already.
        if self._keeps_a_way_out and self.slots.count(None) <= 1 + sum(map(self._lacks_room_for, GRAVEL_DROPS)):
            raise InventoryFull(f"turtle {self._turtle.state.id} has only the slots left that it needs for the way out")
        reason = failure_in(self._command(action, [], self._looks_around))
        match reason:
            case None:
                return
            case "Nothing to dig here":
                kind = NothingToDig
            case "Cannot break unbreakable block":
                kind = CannotDig
            case _:
                # Such as a block in someone's claim, where a script should stop instead of trying the one beside it.
                kind = CommandFailed
        raise kind(f"{action} failed: {reason}")

    def _place(self, action: str) -> None:
        # It always looks at what it placed, since a turtle that goes by the map has to know that this is in the way.
        reason = failure_in(self._command(action, [], True))
        if reason is not None:
            kind = CannotPlace if reason.startswith("Cannot place") else CommandFailed
            raise kind(f"{action} failed: {reason}")

    def _inspect(self, action: str) -> Block:
        found, block = self._command(action, [], False)
        return msgspec.convert(block, Block) if found else AIR

    def _use(self, action: str, *arguments: int | str) -> None:
        reason = failure_in(self._command(action, list(arguments), False))
        if reason is not None:
            kind = ContainerFull if reason == "No space for items" else CommandFailed
            raise kind(f"{action} failed: {reason}")

    def _lacks_room_for(self, item: str) -> bool:
        return not any(stack and stack.name == item and stack.count <= HALF_A_STACK for stack in self.slots)

    def _known(self, position: Position | None) -> Position:
        if position is None:
            raise CommandFailed(f"turtle {self._turtle.state.id} has no position yet")
        return position


_loading = threading.Lock()


def load(kind: Kind, name: str) -> Callable[..., Any]:
    """Reads a script or a goal and every script it calls anew, so that a change to one takes no restart."""
    names = _names(kind)
    if name not in names:
        raise JobRefused(f"there is no {kind[:-1]} called {name}, only {', '.join(names)}")
    with _loading:
        _forget_all()
        return _import(kind, name)


def lacking(wanted: Mapping[str, int], stock: Mapping[str, int]) -> dict[str, int]:
    """What has to be gathered before turtles can make these items out of a stock, by the recipes that they know."""
    return steps_to_have(wanted, stock)[1]


def steps_to_have(wanted: Mapping[str, int], stock: Mapping[str, int]) -> tuple[list[Step], dict[str, int]]:
    """What turtles craft and smelt for a stock to have these items, or else what has to be gathered first."""
    with _loading:
        crafting = importlib.import_module("scripts.craft")
    try:
        return crafting.steps_to_have(wanted, stock), {}
    except crafting.Lacking as lack:
        return [], lack.missing


def full_name(item: str) -> str:
    """The ID of an item to make that a person calls by its short name."""
    with _loading:
        return importlib.import_module("scripts.recipes").named_in_a_recipe(item)


def describe(kind: Kind) -> list[dict[str, str]]:
    """What each script or goal takes and does. A file that only holds parts for others is left out."""
    descriptions: list[dict[str, str]] = []
    with _loading:
        _forget_all()
        for name in _names(kind):
            try:
                function = _import(kind, name)
                if get_type_hints(function).get(next(iter(inspect.signature(function).parameters))) is not Turtle:
                    continue
            except JobRefused as problem:
                if not isinstance(problem.__cause__, AttributeError):
                    descriptions.append({"name": name, "takes": "", "does": str(problem)})
            except StopIteration, TypeError, ValueError:
                continue
            else:
                summary = (inspect.getdoc(function) or "").partition("\n\n")[0].replace("\n", " ")
                descriptions.append({"name": name, "takes": _takes(function), "does": summary})
    return descriptions


def _names(kind: Kind) -> list[str]:
    return sorted(path.stem for folder in FOLDERS[kind] for path in folder.glob("*.py") if path.stem != "__init__")


def _forget_all() -> None:
    for package in (scripts, goals):
        package.__path__ = [str(folder) for folder in FOLDERS[package.__name__]]
        for module in [module for module in sys.modules if module.startswith(f"{package.__name__}.")]:
            del sys.modules[module]
            # `from scripts import quarry` takes what is here, which would be the one from before.
            vars(package).pop(module.rpartition(".")[2], None)
    importlib.invalidate_caches()


def _import(kind: Kind, name: str) -> Callable[..., Any]:
    try:
        return getattr(importlib.import_module(f"{kind}.{name}"), name)
    # One that exits here would otherwise take the control server with it.
    except BaseException as problem:
        raise JobRefused(f"{name}.py cannot be loaded: {type(problem).__name__}: {problem}") from problem


def preview_of(script: Script, turtle: fleet.Turtle, map: Map, arguments: dict[str, Any]) -> Preview | None:
    """What a script is going to do, which the function called `preview` in its file tells, if there is one."""
    # What wraps a script can come from another file.
    tell = inspect.unwrap(script).__globals__.get("preview")
    if tell is None:
        return None
    # Checked here, since one that the page cannot be told would keep everything else from it too.
    return msgspec.convert(msgspec.to_builtins(tell(Turtle(turtle, map, _refuse), **arguments)), Preview)


def _refuse(action: str, arguments: list[Any], look: bool) -> list[Any]:
    raise ScriptFailed(f"a preview only tells what a job is going to do, so it cannot make a turtle {action}")


def where_it_broke(bug: BaseException) -> str:
    """Names the line of the script or the goal that a bug is in."""
    frames = traceback.extract_tb(bug.__traceback__)
    folders = [folder for folders in FOLDERS.values() for folder in folders]
    frame = ([frame for frame in frames if Path(frame.filename).parent in folders] or frames)[-1]
    return f"{type(bug).__name__} in {Path(frame.filename).name}, line {frame.lineno}: {bug}"


def _takes(script: Script) -> str:
    """The parameters that a person can give, without any that only another script can, such as a function."""
    types = get_type_hints(script)
    _, *parameters = inspect.signature(script).parameters.values()
    given = [one for one in parameters if _can_be_written(types.get(one.name, Any))]
    # `server.messages.Place` is a `Place` to whoever reads this.
    return re.sub(r"\b(?:\w+\.)+(?=[A-Z])", "", str(inspect.Signature(given)))


def _can_be_written(type: Any) -> bool:
    try:
        kind = msgspec.inspect.type_info(type)
    except TypeError:
        return False
    kinds = kind.types if isinstance(kind, msgspec.inspect.UnionType) else (kind,)
    return not any(isinstance(kind, msgspec.inspect.CustomType) for kind in kinds)


def arguments_for(script: Script, values: list[Any], options: dict[str, Any]) -> dict[str, Any]:
    """Gives each value the name of its parameter, and refuses one of the wrong type."""
    signature = inspect.Signature(list(inspect.signature(script).parameters.values())[1:])
    types = get_type_hints(script)
    try:
        arguments = signature.bind(*values, **options).arguments
        return {name: _converted(name, value, types.get(name, Any)) for name, value in arguments.items()}
    except TypeError as problem:
        raise JobRefused(f"{script.__name__} takes {_takes(script)}: {problem}") from None


def _converted(name: str, value: Any, type: Any) -> Any:
    try:
        return msgspec.convert(value, type)
    except msgspec.ValidationError as problem:
        raise TypeError(f"{name}: {problem}") from None
