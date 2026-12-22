import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Iterator
from itertools import batched
from math import floor, hypot
from typing import Any, Literal, TypeIs

import msgspec
from aiohttp.web import WebSocketResponse

from server.config import CurrentRules
from server.connection import CommandFailed, Connection, ConnectionLost
from server.contents import lost_with
from server.feed import Feed
from server.map import Map
from server.messages import (
    AIR,
    WATER,
    Block,
    Command,
    Move,
    Place,
    Position,
    Result,
    Scan,
    Side,
    chunk_of,
    failure_in,
    written,
)
from server.permissions import Permissions
from server.store import LoggedCommand, State, Store
from server.way import around, distance, fewest_moves, what_could_run_in

log = logging.getLogger(__name__)

# Each move, and the sides where it can bring a new block into view.
MOVES: dict[Move, tuple[Side, ...]] = {
    "forward": ("front", "up", "down"),
    "back": ("front", "up", "down"),
    "up": ("front", "up", "down"),
    "down": ("front", "up", "down"),
    "turnLeft": ("front",),
    "turnRight": ("front",),
}
DIGS: dict[str, Side] = {"dig": "front", "digUp": "up", "digDown": "down"}
# Only the control server knows this one. It fails as a dig ahead would by the dig rules, and digs nothing.
CHECK_DIG = "checkDig"
PLACINGS: dict[str, Side] = {"place": "front", "placeUp": "up", "placeDown": "down"}
INSPECTIONS: dict[str, Side] = {"inspect": "front", "inspectUp": "up", "inspectDown": "down"}
# What else a turtle does to whatever is beside it.
TOUCHES: dict[str, Side] = {
    **PLACINGS,
    "attack": "front",
    "attackUp": "up",
    "attackDown": "down",
    "drop": "front",
    "dropUp": "up",
    "dropDown": "down",
    "suck": "front",
    "suckUp": "up",
    "suckDown": "down",
}

# The blocks no turtle digs, by name or by tag, and `never_dig` in the config file adds more.
NEVER_DIG = {
    "#turtle-gambit:peripheral",  # turtles, computers, and whatever holds items, fluids, or energy
    "#c:chests",  # some are no peripheral, such as an ender chest
    "#minecraft:cauldrons",  # no peripheral either
    "xycraft_machines:extractor",  # no peripheral to a turtle at its side
    "#minecraft:incorrect_for_diamond_tool",  # a diamond pickaxe breaks these and gets nothing
    "minecraft:bedrock",  # nothing breaks it
}
# Of those, a person cannot let a turtle dig these either.
NEVER_TAKE_DOWN = {
    "#computercraft:turtle",
    "#computercraft:computer",
    "#minecraft:incorrect_for_diamond_tool",
    "minecraft:bedrock",
}
# These may be dug although a tag above covers them, unless the config file names them.
MAY_DIG = {"computercraft:disk_drive"}  # a turtle that set up another one takes its drive along

# What a bucket can hold that does no harm where it runs, besides an animal in water. Everything else counts as lava.
HARMLESS_BUCKETS = {
    "minecraft:water_bucket",
    "minecraft:milk_bucket",
    "minecraft:powder_snow_bucket",
    "minecraft:axolotl_bucket",
    "minecraft:cod_bucket",
    "minecraft:pufferfish_bucket",
    "minecraft:salmon_bucket",
    "minecraft:tadpole_bucket",
    "minecraft:tropical_fish_bucket",
}
# Lava stays behind these, unless they are one of the thin things below, which it washes away.
HOLDS_LAVA = {"#minecraft:mineable/pickaxe", "#minecraft:trapdoors", "#c:glass_blocks"}
WASHED_AWAY = {"#minecraft:rails", "#minecraft:buttons", "#minecraft:pressure_plates", "#minecraft:wall_post_override"}

BLOCK_READER = "advancedperipherals:block_reader"
"""What a turtle wears to read all that the game saves about the block ahead."""
PLAYER_DETECTOR = "advancedperipherals:player_detector"
"""What a turtle wears to tell where a player is."""
# In blocks, and more than any world is wide, so that only a player in another dimension is out of this range.
ANY_DISTANCE = 100_000_000

# What an automata core of Advanced Peripherals may do besides `digBlock` and `useOnBlock`, which the rules cover. None of
# these change anything in the world, and any other method is refused, such as `placeBlock` or `warpToPoint`.
CORE_MAY = {
    "chargeTurtle",
    "distanceToPoint",
    "estimateWarpCost",
    "getCapturedAnimal",
    "getConfiguration",
    "getFuelConsumptionRate",
    "getFuelLevel",
    "getMaxFuelLevel",
    "getName",
    "inspectAnimal",
    "listPoints",
    "lookAtBlock",
    "lookAtEntity",
    "scanItems",
    "searchAnimals",
}
# A core reaches 4.5 blocks from the middle of the turtle, and the block beside the turtle ends after 1.5. The thinnest
# plate at its far side still starts before this.
BESIDE_ENDS = 1.45
# A click can open these. Those of some mods have no such tag, but all have `open` in their state.
GATES = {"#minecraft:trapdoors", "#minecraft:doors", "#minecraft:fence_gates"}

# How many blocks lava runs sideways from its source, outside the Nether.
LAVA_RUNS = 3

# What a new turtle burns of the things that it was given.
FUEL = {"minecraft:coal", "minecraft:lava_bucket"}

# A block has up to 4 kilobytes of tags in the pack, and one message holds 128.
NAMES_PER_MESSAGE = 20

# All in seconds.
DEFAULT_LIMIT = 30.0  # outlasts most stalls of a Minecraft server
STATUS_INTERVAL = 30.0  # Cloudflare drops a connection after 125 of silence, and a turtle hangs up after 90
STATUS_LIMIT = 10.0
LOOK_LASTS = 1.0  # a dig or a placing looks again if the turtle last looked longer ago than this
WALLS_LAST = 60.0  # lava goes only where all that closes the place was seen this lately, and a slow server needs 24


class TurtleStopped(CommandFailed):
    """The command was never sent, because someone stopped the turtle."""


class TooLittleFuel(CommandFailed):
    """The move or the trip never began, because it would leave too little fuel to get home."""


class LeftAlone(CommandFailed):
    """The command was never sent, because it would touch a place that the config file says to leave alone."""


class OutOfReach(CommandFailed):
    """The command was never sent, because it would touch a place that is too far from the player for now."""

    def __init__(self, place: Place):
        super().__init__(f"{written(place)} is in a chunk that may not run right now")
        self.place = place


class CannotDig(CommandFailed):
    """The block is one that no turtle digs, one where no turtle digs, or one that nothing can break, such as bedrock."""


class WouldRunOut(CommandFailed):
    """The bucket was never emptied, because the lava in it would not stay where the turtle pours it."""


class CoreRefused(CommandFailed):
    """The call was never sent, because of what the turtle's automata core would do."""


class NothingToDig(CommandFailed):
    """There is no block to dig."""


class InventoryFull(CommandFailed):
    """The dig was never sent, because what it drops could fall on the ground."""


class Turtle:
    def __init__(
        self,
        state: State,
        store: Store,
        map: Map,
        feed: Feed,
        rules: CurrentRules,
        permissions: Permissions,
        with_id: Callable[[int], Turtle | None],
    ):
        self.state = state
        self._store = store
        self._map = map
        self._feed = feed
        self._rules = rules
        self.permissions = permissions
        self._with_id = with_id
        self._connection: Connection | None = None
        self._line = asyncio.Lock()
        self._resumed = asyncio.Event()
        if not state.stopped:
            self._resumed.set()
        self._most_moves_home: int | None = None
        """The way home takes no more moves than this, or nobody has counted them yet."""
        self._counted_under = rules.now()
        self._last_seen: dict[Side, Block | None] = {}
        self._last_looked = 0.0

    @property
    def online(self) -> bool:
        # Until the turtle has answered, the state is from before it connected, and a crash may have moved it since.
        return self._connection is not None and self._connection.has_answered

    def carries(self, tool: str) -> bool:
        """Whether one of its sides holds such a tool, such as an "axe", of whatever material."""
        sides = self.state.equipment.left, self.state.equipment.right
        return any(item is not None and item.endswith(f"_{tool}") for item in sides)

    async def command(
        self, action: str, arguments: list[Any], limit: float = DEFAULT_LIMIT, *, look: bool = True
    ) -> list[Any]:
        """Returns what the turtle's function returned. Commands wait in line, and the limit starts when this one is sent.

        After moving, digging, or placing, the turtle looks at what that brought into view, unless `look` is off.
        """
        async with self._line:
            sides = _brought_into_view(action) if look else ()
            if (aimed_at := await self._check(action, arguments, limit)) is not None:
                # Nothing else tells what a core did, and the rules for lava go by the map.
                sides = (aimed_at,)
            if action == CHECK_DIG:
                return []
            digs_at = aimed_at if "digBlock" in arguments else DIGS.get(action)
            if digs_at is not None and self.state.position is not None:
                self.permissions.use(self.state.id, self.state.position.beside(digs_at))
            return await self._send(action, arguments, limit, sides)

    async def set_position(self, position: Position) -> None:
        async with self._line:
            await self._send("setPosition", [position.x, position.y, position.z, position.facing], DEFAULT_LIMIT)

    def set_home(self) -> None:
        """Makes the place where the turtle stands its home."""
        if self.state.position is None:
            raise CommandFailed(f"turtle {self.state.id} has no position yet, so it cannot have a home")
        self.state.home = self.state.position
        self._most_moves_home = 0
        self._store.save(self.state)

    def stop(self) -> None:
        self.state.stopped = True
        self._resumed.clear()
        self._store.save(self.state)

    def resume(self) -> None:
        self.state.stopped = self.state.parked = False
        self._resumed.set()
        self._store.save(self.state)

    def park(self) -> None:
        """Keeps the turtle from getting jobs from goals until a person has looked at it."""
        self.state.parked = True
        self._store.save(self.state)

    async def until_resumed(self) -> None:
        await self._resumed.wait()

    async def until_free(self) -> None:
        """Waits until no command is under way."""
        async with self._line:
            pass

    def last_commands(self, count: int) -> list[LoggedCommand]:
        return self._store.last_commands(self.state.id, count)

    async def serve(self, socket: WebSocketResponse) -> None:
        """Keeps the turtle online until the connection closes."""
        if self._connection is not None:
            return
        connection = self._connection = Connection(socket)
        log.info("turtle %d connected", self.state.id)
        status = asyncio.create_task(self._keep_asking_status())
        try:
            await connection.listen()
        finally:
            status.cancel()
            if self._connection is connection:
                self._connection = None
            self._feed.turtle_changed(self.state.id)
            log.info("turtle %d disconnected", self.state.id)

    async def is_answering(self) -> bool:
        async with self._line:
            try:
                await self._ask(Command(0, "status", []), STATUS_LIMIT)
            except CommandFailed:
                return False
            return True

    def hang_up(self) -> None:
        if self._connection is not None:
            self._connection.hang_up()

    async def _check(self, action: str, arguments: list[Any], limit: float) -> Side | None:
        """Every command passes this before it is sent. Returns the side where a core is about to dig or click."""
        aimed_at: Side | None = None
        self._refuse_if_stopped()
        if _is_move(action):
            await self._check_move(action)
        elif action in DIGS:
            await self._check_dig(DIGS[action], limit)
        elif action == CHECK_DIG:
            await self._check_dig("front", limit)
        elif action in TOUCHES:
            self._check_touch(TOUCHES[action])
            if action in PLACINGS:
                await self._check_pour(PLACINGS[action], limit)
                self._check_reach(PLACINGS[action])
        elif action == "callPeripheral":
            aimed_at = await self._check_call(arguments, limit)
        # Someone can stop the turtle while the map is searched or the turtle looks.
        self._refuse_if_stopped()
        return aimed_at

    def _refuse_if_stopped(self) -> None:
        if self.state.stopped:
            raise TurtleStopped(f"turtle {self.state.id} is stopped")

    async def _check_move(self, move: Move) -> None:
        position, home, fuel = self.state.position, self.state.home, self.state.fuel
        if position is None or home is None or fuel is None:
            raise CommandFailed(f"turtle {self.state.id} has no position yet, so it could not keep track of a move")
        place = position.after(move).place
        # Without any fuel, the game refuses the move by itself and says why.
        if place == position.place or fuel == 0:
            return
        if not self.may_enter(place):
            raise LeftAlone(why_left_alone(place))
        await self._check_fuel("move", position.place, place, home.place, fuel - 1)
        if not self.is_in_reach(place):
            raise OutOfReach(place)

    def _check_reach(self, side: Side) -> None:
        """Comes after every other check, since a job waits for this one, and what else is wrong would stay so."""
        position = self.state.position
        if position is not None and not self.is_in_reach(position.beside(side)):
            raise OutOfReach(position.beside(side))

    async def _check_fuel(self, action: str, here: Place, place: Place, home: Place, fuel_left: int) -> None:
        """Refuses what would leave the turtle at a place with too little fuel to get home."""
        # One move makes the way home at most one longer, so the map is searched only when that might be too much.
        if (rules := self._rules.now()) is not self._counted_under:
            # The way home may have led through a place that turtles leave alone by now.
            self._counted_under, self._most_moves_home = rules, None
        if self._most_moves_home is None or self._most_moves_home + 1 > fuel_left:
            self._most_moves_home = await self._moves_between(here, home)
        if self._most_moves_home + 1 <= fuel_left:
            return
        moves_home = await self._moves_between(place, home)
        if moves_home > fuel_left:
            raise TooLittleFuel(
                f"the {action} would leave turtle {self.state.id} with {fuel_left} fuel, "
                f"and it needs {moves_home} to get home from there"
            )

    async def _look_first(self, side: Side, limit: float) -> None:
        """Has the turtle tell what is on a side and what it holds, unless it just did."""
        if side not in self._last_seen or time.monotonic() - self._last_looked > LOOK_LASTS:
            await self._ask(Command(0, "status", [], (side,)), limit)

    async def _check_dig(self, side: Side, limit: float) -> None:
        await self._look_first(side, limit)
        block = self._last_seen.get(side)
        place = None if self.state.position is None else self.state.position.beside(side)
        if block is None:
            raise NothingToDig(f"there is nothing to dig{_at(place)}")
        reason = self.why_not_dig(block, place)
        if reason is None and place is not None and self.permissions.covers(self.state.id, place, block):
            # The permission ends if someone cancels the job while the turtle reads what the block holds.
            reason = await self._why_not_empty(side, block, place, limit) or self.why_not_dig(block, place)
        if reason is not None:
            raise CannotDig(reason)
        if None not in self.state.slots:
            raise InventoryFull(f"turtle {self.state.id} has no empty slot left for what it would dig")
        self._check_reach(side)

    async def _why_not_empty(self, side: Side, block: Block, place: Place, limit: float) -> str | None:
        """What would be lost with a block that a person named, or why nobody can tell, or None if nothing would."""
        reader = self._side_wearing(BLOCK_READER)
        unknown = f"nobody knows what {block.name}{_at(place)} still holds, since"
        if reader is None:
            return f"{unknown} turtle {self.state.id} wears no {BLOCK_READER}"
        if side != "front":
            return f"{unknown} a Block Reader reads only what is right ahead of the turtle"
        result = await self._ask(Command(0, "callPeripheral", [reader, "getBlockData"]), limit)
        failure = result.error or failure_in(result.returned or [])
        if failure is not None:
            return f"{unknown} the Block Reader failed: {failure}"
        # The game saves nothing about most blocks but their state, and the reader then returns nil.
        saved = result.returned[0] if result.returned else None
        lost = lost_with(block, saved or {})
        return f"{block.name}{_at(place)} still holds {', '.join(lost)}, which would be lost" if lost else None

    def _side_wearing(self, item: str) -> Literal["left", "right"] | None:
        worn = self.state.equipment
        return "left" if worn.left == item else "right" if worn.right == item else None

    def _check_touch(self, side: Side) -> None:
        position = self.state.position
        if position is not None and self.leaves_alone(position.beside(side)):
            raise LeftAlone(why_left_alone(position.beside(side)))

    async def _check_pour(self, side: Side, limit: float) -> None:
        """Lets a turtle empty a bucket of lava only into an empty place that was just seen to be closed all around."""
        await self._look_first(side, limit)
        stack = self.state.slots[self.state.selected - 1]
        if stack is None or not stack.name.endswith("_bucket") or stack.name in HARMLESS_BUCKETS:
            return
        if self.state.position is None:
            raise WouldRunOut(f"turtle {self.state.id} has no position yet, so nobody knows where its lava would run")
        place = self.state.position.beside(side)
        if (reason := self._why_not_pour(place)) is not None:
            raise WouldRunOut(f"no turtle empties {stack.name} at {written(place)}, since {reason}")

    async def _check_call(self, arguments: list[Any], limit: float) -> Side | None:
        """Holds an automata core to the rules for the turtle itself. Any other peripheral may be called."""
        match arguments:
            case [str(worn), "digBlock" | "useOnBlock" as method, *options]:
                return await self._check_core(worn, method, options[:1], limit)
            case ["left" | "right" as worn, method, *_] if self._is_core(worn) and method not in CORE_MAY:
                raise CoreRefused(f"no turtle calls {method} of its core, since no rule covers what that does")
            case _:
                return None

    def _is_core(self, worn: Literal["left", "right"]) -> bool:
        item = self.state.equipment.left if worn == "left" else self.state.equipment.right
        return item is not None and item.endswith("_automata_core")

    async def _check_core(self, worn: str, method: str, options: list[Any], limit: float) -> Side:
        """Returns the side where the core would dig or click, if it may."""
        position, home, fuel = self.state.position, self.state.home, self.state.fuel
        if position is None or home is None or fuel is None:
            raise CoreRefused(f"turtle {self.state.id} has no position yet, so nobody knows what its core would reach")
        side = await self._aim_of_core(position, worn, options, limit)
        if method == "digBlock":
            await self._check_dig(side, limit)
        else:
            self._check_touch(side)
            await self._check_pour(side, limit)
            self._check_click(side, position.beside(side))
            self._check_reach(side)
        # Without any fuel, the core refuses by itself and says why.
        if fuel > 0:
            await self._check_fuel(
                "dig" if method == "digBlock" else "click", position.place, position.place, home.place, fuel - 1
            )
        return side

    async def _aim_of_core(self, position: Position, worn: str, options: list[Any], limit: float) -> Side:
        """Has the core tell what it points at, and refuses anything but the block right ahead, above, or below.

        It goes through open space and past a block with a gap, such as an open trapdoor, and would dig or click what is
        behind. A turtle can't look there first.
        """
        result = await self._ask(Command(0, "callPeripheral", [worn, "lookAtBlock", *options]), limit)
        match result.returned:
            case [{"name": str(name), "x": int() | float() as x, "y": int() | float() as y, "z": int() | float() as z}]:
                for side in ("front", "up", "down"):
                    ahead = [there - here for there, here in zip(position.beside(side), position.place, strict=True)]
                    reach = sum(way * offset for way, offset in zip(ahead, (x, y, z), strict=True))
                    if BESIDE_ENDS > reach > 0.99 * hypot(x, y, z):
                        return side
                reason = f"it points at {name}, which is not right ahead of the turtle, above it, or below it"
            case _:
                reason = result.error or "it points at nothing"
        raise CoreRefused(f"the core of turtle {self.state.id} did nothing, since {reason}")

    def _check_click(self, side: Side, place: Place) -> None:
        """Keeps a core from opening what holds lava in."""
        block = self._last_seen.get(side)
        if block is None or not ("open" in block.state or block.is_listed(GATES)):
            return
        x, y, z = place
        # Both halves of a door open together.
        other_half = {"lower": [(x, y + 1, z)], "upper": [(x, y - 1, z)]}.get(block.state.get("half", ""), [])
        for opened in [place, *other_half]:
            if (reason := self._what_would_run_out(opened)) is not None:
                raise CoreRefused(f"no core clicks {block.name}{_at(place)}, since {reason}")

    def _why_not_pour(self, place: Place) -> str | None:
        """What speaks against lava at a place, going only by what turtles saw lately, or None if it would stay there."""
        lately = time.time() - WALLS_LAST
        there = self._map.at(place, lately)
        if there is not None and (there.is_fluid or not there.is_open):
            return f"there is {there.name}"
        x, y, z = place
        closing = {beside: self._map.at(beside, lately) for beside in around(place) if beside != (x, y + 1, z)}
        gaps = [beside for beside, block in closing.items() if block is not None and not _holds_lava(block)]
        if gaps:
            return f"it would run out at {', '.join(map(written, gaps))}"
        unseen = [beside for beside, block in ({place: there} | closing).items() if block is None]
        if unseen:
            return (
                f"none has looked at {', '.join(map(written, unseen))} in the last {WALLS_LAST:g} seconds, "
                "so go into the place, turn around once, look down, and then pour from right above"
            )
        return None

    def leaves_alone(self, place: Place) -> bool:
        """Whether the config file says that no turtle touches anything there."""
        return self._rules.leaves_alone(place)

    def may_enter(self, place: Place) -> bool:
        """Whether the turtle leaves no such place alone by going there, or stands in one already and has to get out."""
        if not self._rules.leaves_alone(place):
            return True
        here = self.state.position
        return here is not None and self._rules.leaves_alone(here.place)

    def is_in_reach(self, place: Place) -> bool:
        """Whether the place is close enough to the player for the turtle to go there now, or on its way back there.

        This changes as the player moves, so whatever tells what is left to do goes without it.
        """
        here = self.state.position
        return here is None or self._rules.is_in_reach(place, here.place)

    def is_near_player(self, place: Place) -> bool:
        """The same without the way back, so it is no answer to whether a turtle that is farther out may go there."""
        return self._rules.is_near_player(place)

    def why_not_dig(self, block: Block, place: Place | None) -> str | None:
        """What the dig rules have against digging such a block, or digging at a place, or None if they allow it."""
        rules = self._rules.now()
        is_protected = block.is_listed(rules.never_dig) or (block.is_listed(NEVER_DIG) and block.name not in MAY_DIG)
        if is_protected and not self._may_take_down(block, place):
            return f"no turtle digs {block.name}, and there is one{_at(place)}"
        if "minecraft:mineable/pickaxe" in block.tags and not self.carries("pickaxe"):
            return f"turtle {self.state.id} has no pickaxe, and would break {block.name}{_at(place)} for nothing"
        if place is None:
            return None
        x, z = chunk_of(place)
        if rules.dig_in_chunks and not any(
            west <= x <= east and north <= z <= south for (west, north), (east, south) in rules.dig_in_chunks
        ):
            return f"no turtle digs{_at(place)}, since `dig_in_chunks` in the config file leaves that chunk out"
        if self.leaves_alone(place):
            return why_left_alone(place)
        if (reason := self._what_would_run_out(place)) is not None:
            return f"no turtle digs{_at(place)}, since {reason}"
        return None

    def _may_take_down(self, block: Block, place: Place | None) -> bool:
        """Whether a person has named this block for the job that the turtle is on."""
        if place is None or block.is_listed(NEVER_TAKE_DOWN):
            return False
        return self.permissions.covers(self.state.id, place, block)

    def _what_would_run_out(self, place: Place) -> str | None:
        """The lava that would run out if a block were gone, by the map, or None if none would."""
        gone = place
        while True:
            # Lava higher up than one block has a way down already, and has run where it could.
            for source in what_could_run_in(gone, self._map.at, sideways=LAVA_RUNS, up=1):
                block = self._map.at(source)
                if block is not None and block.is_harmful_fluid:
                    return f"{block.name}{_at(source)} would run out"
            # Gravel on top comes down and leaves its own place open.
            x, y, z = gone
            above = x, y + 1, z
            on_top = self._map.at(above)
            if on_top is None or not on_top.falls:
                return None
            gone = above

    async def _moves_between(self, start: Place, goal: Place) -> int:
        """Along places known to be open, or in a straight line if those don't connect the two."""

        def is_open(place: Place) -> bool | None:
            return self.may_enter(place) and self._map.is_open(place)

        known = await asyncio.to_thread(fewest_moves, start, goal, is_open)
        return distance(start, goal) if known is None else known

    async def _send(self, action: str, arguments: list[Any], limit: float, look: tuple[Side, ...] = ()) -> list[Any]:
        if self._connection is None:
            raise ConnectionLost(f"turtle {self.state.id} is offline")
        id = self._store.log_command(self.state.id, action, arguments)
        try:
            result = await self._ask(Command(id, action, arguments, look), limit)
            if result.scan is not None and result.position is not None:
                await self._add_scan_to_map(result.scan, result.position.place, limit)
        except CommandFailed as failure:
            self._store.log_failure(id, str(failure))
            raise
        self._store.log_result(
            id, msgspec.structs.replace(result, seen={}, slots=[], selected=1, equipment=None, scan=None)
        )
        if result.error is not None:
            raise CommandFailed(result.error)
        return result.returned or []

    async def _ask(self, command: Command, limit: float) -> Result:
        if self._connection is None:
            raise ConnectionLost(f"turtle {self.state.id} is offline")
        sent, before = time.time(), self.state.position
        try:
            result = await self._connection.ask(command, limit)
        except CommandFailed:
            self._connection = None
            raise
        self._now_at(result.position)
        self.state.fuel = result.fuel
        self.state.slots, self.state.selected = result.slots, result.selected
        self.state.equipment = result.equipment or self.state.equipment
        if result.returned and result.returned[0] is True:
            self.state.totals.add(command.action)
        self.state.last_seen = time.time()
        self._store.save(self.state)
        self._last_seen, self._last_looked = result.seen, time.monotonic()
        self._add_to_map(command.action, result, before, sent)
        return result

    def _now_at(self, position: Position | None) -> None:
        before = self.state.position
        moves = None if before is None or position is None else distance(before.place, position.place)
        if self._most_moves_home is not None:
            self._most_moves_home = self._most_moves_home + moves if moves in (0, 1) else None
        self.state.position = position
        if self.state.home is None:
            self.state.home = position

    def _add_to_map(self, action: str, result: Result, before: Position | None, sent: float) -> None:
        if result.position is None:
            return
        here = result.position.place
        blocks = {here: self._left_by(self._map.at(here))}
        # Another turtle can have put this one on the map where it was until now.
        if before is not None and (left := self._map.at(before.place)) is not None and self._is_me(left):
            blocks[before.place] = self._left_by(left)
        if action in DIGS and result.returned == [True]:
            dug = result.position.beside(DIGS[action])
            blocks[dug] = self._left_by(self._map.at(dug))
        seen = {result.position.beside(side): block or AIR for side, block in result.seen.items()}
        if action in INSPECTIONS and result.returned is not None:
            found, block = result.returned
            seen[result.position.beside(INSPECTIONS[action])] = msgspec.convert(block, Block) if found else AIR
        for place, block in seen.items():
            blocks[place] = self._left_by(block) if self._has_moved_on(block, place, sent) else block
        if any(self._map.is_open(place) and not block.is_open for place, block in blocks.items()):
            self._most_moves_home = None  # the way home may have led through there
        self._see(blocks)

    def _is_me(self, block: Block) -> bool:
        return block.is_turtle and block.state.get("id") == self.state.id

    def _has_moved_on(self, block: Block, place: Place, seen_after: float) -> bool:
        """Whether this is a turtle that has told since it was seen at a place that it is somewhere else."""
        id = block.state.get("id") if block.is_turtle else None
        other = None if id is None else self._with_id(id)
        if other is None or other.state.position is None or other.state.last_seen is None:
            return False
        return other.state.last_seen > seen_after and other.state.position.place != place

    async def _add_scan_to_map(self, scan: Scan, center: Place, limit: float) -> None:
        # A scan comes without tags, since those of all its blocks together could be too long for one message.
        new = sorted({kind.name for kind in scan.kinds if self._map.tags_of(kind.name) is None})
        for names in batched(new, NAMES_PER_MESSAGE):
            result = await self._ask(Command(0, "tagsOf", [*names]), limit)
            [tags] = msgspec.convert(result.returned, list[dict[str, dict[str, bool]]])
            self._map.learn_tags(tags)

        kinds = [Block(kind.name, kind.state, self._map.tags_of(kind.name) or {}) for kind in scan.kinds]
        # A turtle moves on, and a scan does not tell which one it is. Each of the fleet says by itself where it stands.
        kinds = [self._left_by(kind) if kind.is_turtle else kind for kind in kinds]
        self._see(dict(msgspec.structs.replace(scan, kinds=kinds).blocks(center)))
        self._most_moves_home = None  # something that the scan found may be in the way

    def _see(self, blocks: dict[Place, Block]) -> None:
        self._map.see_all(blocks)
        self.permissions.see(blocks)

    def _left_by(self, block: Block | None) -> Block:
        """What is at a block's place once the block is dug, or once a turtle has gone through it."""
        if block is not None and block.name == WATER.name:
            return block
        if block is not None and block.is_in_water:
            return msgspec.structs.replace(WATER, tags=self._map.tags_of(WATER.name) or WATER.tags)
        return AIR

    async def _keep_asking_status(self) -> None:
        # A new turtle has no position yet, so nothing that it sees could go on the map.
        if self.state.position is not None:
            await self._look_around()
        while await self.is_answering():
            if self.state.home is None:
                with contextlib.suppress(CommandFailed):
                    await self._take_in()
            await self._look_for_player()
            await asyncio.sleep(STATUS_INTERVAL)

    async def _look_around(self) -> None:
        """Puts on the map what the last command before the connection closed did, since its answer can be lost.

        This comes first on every connection, so a turtle that is online has done it.
        """
        async with self._line:
            with contextlib.suppress(CommandFailed):
                await self._ask(Command(0, "status", [], ("front", "up", "down")), STATUS_LIMIT)

    async def _look_for_player(self) -> None:
        """Asks a turtle that wears a Player Detector where the player is.

        Like a status, this is not in the log, since the page shows all of that.
        """
        near, side = self._rules.now().stay_near, self._side_wearing(PLAYER_DETECTOR)
        if near is None or side is None:
            return

        async def told(method: str, *arguments: Any) -> list[Any]:
            result = await self._ask(Command(0, "callPeripheral", [side, method, *arguments]), STATUS_LIMIT)
            return result.returned or []

        async with self._line:
            with contextlib.suppress(CommandFailed):
                found = await told("getPlayer", near.player)
                # The place doesn't say which dimension it is in, and this is true only in the turtle's own.
                is_here = await told("isPlayerInRange", ANY_DISTANCE, near.player)
                match found, is_here:
                    case [{"x": int() | float() as x, "z": int() | float() as z}], [True]:
                        self._rules.player_is_in(chunk_of((floor(x), 0, floor(z))))
                    case [{}], [False]:
                        self._rules.player_is_in(None)
                    case _:
                        pass

    async def _take_in(self) -> None:
        """Gets a new turtle ready for its first job, once the turtle that put it down has seen it there."""
        position = self._map.turtle(self.state.id)
        if position is None:
            return
        for slot, stack in enumerate(self.state.slots, 1):
            if stack is not None and stack.name in FUEL:
                await self.command("select", [slot])
                await self.command("refuel", [])
        await self.set_position(position)


def _at(place: Place | None) -> str:
    return "" if place is None else f" at {written(place)}"


def why_left_alone(place: Place) -> str:
    return f"no turtle touches anything at {written(place)}, since `leave_alone` in the config file covers that place"


def _holds_lava(block: Block) -> bool:
    """Whether lava stays behind it. A turtle does not count, since it goes away again."""
    if block.is_open or block.is_turtle:
        return False
    return block.is_listed(HOLDS_LAVA) and not block.is_listed(WASHED_AWAY)


def _is_move(action: str) -> TypeIs[Move]:
    return action in MOVES


def _brought_into_view(action: str) -> tuple[Side, ...]:
    if _is_move(action):
        return MOVES[action]
    side = DIGS.get(action) or PLACINGS.get(action)
    return (side,) if side else ()


class Fleet:
    def __init__(
        self,
        store: Store,
        map: Map,
        feed: Feed,
        rules: CurrentRules,
    ):
        self.map = map
        self.rules = rules
        self._store = store
        self._feed = feed
        self._permissions = Permissions(store)
        self._turtles = {state.id: self._turtle(state) for state in store.states()}

    def __iter__(self) -> Iterator[Turtle]:
        return iter(self._turtles.values())

    def get(self, id: int) -> Turtle | None:
        return self._turtles.get(id)

    def admit(self, id: int) -> Turtle:
        """Returns the turtle with this ID, which joins the fleet if it is new."""
        if id not in self._turtles:
            self._turtles[id] = self._turtle(State(id))
        return self._turtles[id]

    def _turtle(self, state: State) -> Turtle:
        return Turtle(state, self._store, self.map, self._feed, self.rules, self._permissions, self.get)
