import re
import time

from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.messages import AHEAD, Facing, Place, written
from server.script import NoPeripheral, NoWay, ScriptFailed, Turtle
from server.way import distance

TURTLES = {"computercraft:turtle_normal", "computercraft:turtle_advanced"}
DRIVE = "computercraft:disk_drive"
FLOPPY_DISK = "computercraft:disk"
COAL = "minecraft:coal"

COAL_FOR_EACH = 16
LONGEST_SETUP = 60.0  # seconds
POSITION_LABEL = re.compile(r"-?\d+ -?\d+ -?\d+ [NESW]")


def add_turtle(turtle: Turtle, x: int, y: int, z: int) -> None:
    """Puts down a turtle that this one carries, brings it into the fleet, and goes home.

    The place becomes the new turtle's home. It takes 16 coal, and a disk drive and a floppy disk for the time being.
    Started again, it carries on where it stopped.
    """
    place = x, y, z
    below, facing = _go_beside(turtle, place)
    above = below[0], below[1] + 1, below[2]
    block = turtle.inspect()
    if block.is_turtle:
        _refuse_if_used(turtle.callPeripheral("front", "getLabel"), place)
    elif block.is_open:
        _refuse_if_used(_name_in(turtle, _slot_with(turtle, TURTLES)), place)
        _slot_with(turtle, {COAL}, COAL_FOR_EACH)
    else:
        raise ScriptFailed(f"no turtle can stand at {written(place)}, where there is {block.name}")

    # The drive goes on top of the new turtle.
    _stand(turtle, above, facing)
    _set_up_drive(turtle)

    _stand(turtle, below, facing)
    if not block.is_turtle:
        turtle.select(_slot_with(turtle, TURTLES))
        turtle.place()
        turtle.inspect()  # tells the control server where the new turtle is
    if not _has_joined(turtle):
        # Without any left, an earlier try gave the new turtle its coal.
        if coal := _find(turtle, {COAL}, COAL_FOR_EACH):
            turtle.select(coal)
            turtle.drop(COAL_FOR_EACH)
        turtle.callPeripheral("front", "turnOn")
        _wait_until_it_joins(turtle)

    _stand(turtle, above, facing)
    turtle.dig()  # the floppy disk comes with the drive
    go_home(turtle)


def _go_beside(turtle: Turtle, place: Place) -> tuple[Place, Facing]:
    """Goes next to a place and faces it, where there is room to go up. Returns where that is."""
    x, y, z = place
    sides: list[tuple[Place, Facing]] = [((x - ahead[0], y, z - ahead[2]), facing) for facing, ahead in AHEAD.items()]
    for beside, facing in sorted(sides, key=lambda side: distance(side[0], turtle.position.place)):
        try:
            _stand(turtle, beside, facing)
        except NoWay:
            continue
        if not turtle.detectUp():
            return beside, facing
    raise NoWay(f"no way leads beside {written(place)} to where there is room to go up")


def _stand(turtle: Turtle, place: Place, facing: Facing) -> None:
    go_to(turtle, *place)
    turn_to(turtle, facing)


def _set_up_drive(turtle: Turtle) -> None:
    """Puts a disk drive ahead, with a floppy disk that installs the turtle program."""
    has_drive = turtle.inspect().name == DRIVE
    has_disk = has_drive and turtle.callPeripheral("front", "isDiskPresent")
    drive = None if has_drive else _slot_with(turtle, {DRIVE})
    disk = None if has_disk else _slot_with(turtle, {FLOPPY_DISK})
    if drive is not None:
        turtle.select(drive)
        turtle.place()
        turtle.inspect()  # the drive is no peripheral until a tick after it is placed
    if disk is not None:
        turtle.select(disk)
        turtle.drop()
    turtle.writeInstaller("front")


def _wait_until_it_joins(turtle: Turtle) -> None:
    started = time.monotonic()
    while not _has_joined(turtle):
        if time.monotonic() - started > LONGEST_SETUP:
            raise ScriptFailed(f"the new turtle did not join the fleet within {LONGEST_SETUP:g} seconds")
        time.sleep(0.5)


def _has_joined(turtle: Turtle) -> bool:
    """Whether the new turtle knows its position, which is then its label."""
    try:
        return _is_label_of(turtle.callPeripheral("front", "getLabel"), turtle.position.beside("front"))
    except NoPeripheral:
        return True  # a goal has sent it to work already


def _refuse_if_used(label: str | None, place: Place) -> None:
    """Refuses a turtle that was in the fleet before, since it would go by the position in its label."""
    if label and POSITION_LABEL.match(label) and not _is_label_of(label, place):
        raise ScriptFailed(
            f"the turtle for {written(place)} was in the fleet before and believes it is at {label}, "
            "so it has to be put down by hand and told its position"
        )


def _is_label_of(label: str | None, place: Place) -> bool:
    return label is not None and label.startswith(f"{written(place)} ")


def _name_in(turtle: Turtle, slot: int) -> str | None:
    detail = turtle.getItemDetail(slot, detailed=True)
    return detail["displayName"] if detail else None


def _slot_with(turtle: Turtle, names: set[str], count: int = 1) -> int:
    slot = _find(turtle, names, count)
    if slot is None:
        raise ScriptFailed(f"the turtle has to carry {count} {' or '.join(sorted(names))}")
    return slot


def _find(turtle: Turtle, names: set[str], count: int) -> int | None:
    stacks = enumerate(turtle.slots, 1)
    return next((slot for slot, stack in stacks if stack and stack.name in names and stack.count >= count), None)
