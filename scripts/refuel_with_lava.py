import time
from contextlib import suppress

from scripts.go_home import go_home
from scripts.go_to import go_to
from server.connection import CommandFailed
from server.messages import AHEAD, Place, written
from server.script import NoWay, ScriptFailed, Turtle, carries_on
from server.way import distance

BUCKET = "minecraft:bucket"
LAVA_BUCKET = "minecraft:lava_bucket"
CAULDRON = "minecraft:cauldron"
LAVA_CAULDRON = "minecraft:lava_cauldron"

# Both in seconds. An extractor takes 100 to fill a cauldron, and longer while the Minecraft server is slow.
BETWEEN_LOOKS = 5.0
LONGEST_WAIT = 600.0


@carries_on
def refuel_with_lava(turtle: Turtle, x: int, y: int, z: int, at_least: int = 0) -> None:
    """Burns the lava in a cauldron, with an empty bucket that the turtle carries, and comes home.

    It waits until it has got at least one bucket of lava, and at least that much fuel or a full tank.
    """
    cauldron = x, y, z
    # This comes first, since its answer also tells what the turtle holds by now, such as a bucket it has just been given.
    limit = turtle.getFuelLimit()
    enough = max(at_least, turtle.fuel + 1)
    _burn_lava(turtle)  # which a job that was cut off can have left in its bucket
    _slot_with_empty_bucket(turtle)  # so that a turtle without one fails before the trip
    _go_beside(turtle, cauldron)
    waited = 0.0
    while turtle.fuel < limit:
        ahead = turtle.inspect()
        if ahead.name not in (CAULDRON, LAVA_CAULDRON):
            raise ScriptFailed(f"there is no cauldron at {written(cauldron)}, where there is {ahead.name}")
        if ahead.name == LAVA_CAULDRON and _fill_bucket(turtle):
            _burn_lava(turtle)
            waited = 0.0
        elif turtle.fuel >= enough:
            break
        elif waited >= LONGEST_WAIT:
            raise ScriptFailed(
                f"the turtle got no lava out of the cauldron at {written(cauldron)} in {waited:g} seconds"
            )
        else:
            time.sleep(BETWEEN_LOOKS)
            waited += BETWEEN_LOOKS
    go_home(turtle)


def _go_beside(turtle: Turtle, place: Place) -> None:
    """Goes to a side of a place that a way leads to, and faces the place. Sides known to be open come first."""
    x, y, z = place
    sides: list[Place] = [(x + ahead_x, y, z + ahead_z) for ahead_x, _, ahead_z in AHEAD.values()]
    here = turtle.position.place
    for side in sorted(sides, key=lambda side: (turtle.map.is_open(side) is not True, distance(side, here))):
        with suppress(NoWay):
            go_to(turtle, *side)
            while turtle.position.beside("front") != place:
                turtle.turnRight()
            return
    raise NoWay(f"no way leads beside {written(place)}")


def _fill_bucket(turtle: Turtle) -> bool:
    """Returns whether there was still lava for it, since another turtle can have been faster."""
    turtle.select(_slot_with_empty_bucket(turtle))
    try:
        turtle.place()
    except CommandFailed as failure:
        if "Cannot place item here" not in str(failure):
            raise
        return False
    return True


def _slot_with_empty_bucket(turtle: Turtle) -> int:
    for slot, stack in enumerate(turtle.slots, 1):
        # Of several buckets in a slot, the one that gets filled needs a slot of its own, or it falls on the ground.
        if stack and stack.name == BUCKET and (stack.count == 1 or None in turtle.slots):
            return slot
    raise ScriptFailed("the turtle has to carry an empty bucket, and have an empty slot if it carries several")


def _burn_lava(turtle: Turtle) -> None:
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name == LAVA_BUCKET:
            turtle.select(slot)
            turtle.refuel()
