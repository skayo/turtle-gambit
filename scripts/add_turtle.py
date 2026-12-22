import re
import time

from scripts.go_beside import go_beside
from scripts.go_home import go_home
from scripts.go_to import go_to
from scripts.turn_to import turn_to
from server.messages import Facing, Place, written
from server.script import NoPeripheral, ScriptFailed, Turtle, carries_on

TURTLES = {"computercraft:turtle_normal", "computercraft:turtle_advanced"}
DRIVE = "computercraft:disk_drive"
FLOPPY_DISK = "computercraft:disk"

SOME_COAL = {"minecraft:coal": 16}
LONGEST_SETUP = 60.0  # seconds
POSITION_LABEL = re.compile(r"-?\d+ -?\d+ -?\d+ [NESW]")


@carries_on
def add_turtle(turtle: Turtle, x: int, y: int, z: int, gives: dict[str, int] = SOME_COAL) -> None:
    """Puts down a turtle that this one carries, hands it some items, brings it into the fleet, and goes home.

    The place becomes the new turtle's home. The new turtle burns the coal and the lava that it is given. This takes a
    disk drive and a floppy disk for the time being. Started again, it carries on where it stopped.
    """
    place = x, y, z
    go_beside(turtle, *place, room_above=True)
    below, facing = turtle.position.place, turtle.position.facing
    above = below[0], below[1] + 1, below[2]
    block = turtle.inspect()
    if block.is_turtle:
        _refuse_if_used(turtle.callPeripheral("front", "getLabel"), place)
    elif block.is_open:
        _refuse_if_used(_name_in(turtle, _slot_with(turtle, TURTLES)), place)
        for name, count in gives.items():
            if turtle.count(name) < count:
                raise ScriptFailed(f"the turtle has to carry {count} {name}")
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
        # One that is on got its items in an earlier try.
        if not turtle.callPeripheral("front", "isOn"):
            _hand_over(turtle, gives)
            turtle.callPeripheral("front", "turnOn")
        _wait_until_it_joins(turtle)

    _stand(turtle, above, facing)
    turtle.dig()  # the floppy disk comes with the drive
    go_home(turtle)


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


def _hand_over(turtle: Turtle, gives: dict[str, int]) -> None:
    """Drops these items into the turtle ahead, as far as an earlier try left any."""
    for name, count in gives.items():
        for slot, stack in enumerate(turtle.slots, 1):
            if count > 0 and stack and stack.name == name:
                turtle.select(slot)
                turtle.drop(count)
                count -= stack.count


def _wait_until_it_joins(turtle: Turtle) -> None:
    started = time.monotonic()
    while not _has_joined(turtle):
        if time.monotonic() - started > LONGEST_SETUP:
            raise ScriptFailed(f"the new turtle did not join the fleet within {LONGEST_SETUP:g} seconds")
        turtle.inspect()  # a brand new turtle has no ID until it is on, and the control server finds it by that
        time.sleep(0.5)


def _has_joined(turtle: Turtle) -> bool:
    """Whether the new turtle knows its position, which is then its label."""
    try:
        return _is_label_of(turtle.callPeripheral("front", "getLabel"), turtle.position.beside("front"))
    except NoPeripheral:
        return not turtle.inspect().is_turtle  # once it is gone, a goal has sent it to work already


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


def _slot_with(turtle: Turtle, names: set[str]) -> int:
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name in names:
            return slot
    raise ScriptFailed(f"the turtle has to carry a {' or a '.join(sorted(names))}")
