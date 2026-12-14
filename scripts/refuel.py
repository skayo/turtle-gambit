import time
from math import ceil

from scripts.burn_fuel import burn_fuel
from scripts.go_home import go_home
from scripts.storage import LAVA_BUCKET, Storage
from server.script import ScriptFailed, Turtle, carries_on

COAL = ("minecraft:charcoal", "minecraft:coal")
FUEL_IN_COAL = 80
# Enough for a few loads from deep down, so that the fuel goes around when several turtles live on it.
ENOUGH_FUEL = 3000

# Both in seconds. An Extractor takes 100 for a bucket, and other turtles can be waiting for one too.
BETWEEN_TRIES = 5.0
LONGEST_WAIT = 600.0


@carries_on
def refuel(turtle: Turtle, at_least: int = ENOUGH_FUEL) -> None:
    """Goes home, and burns lava from the tanks there, or coal if there are none, until it has at least this much fuel.

    It waits for more lava as long as some keeps coming. A full tank is enough in any case.
    """
    go_home(turtle)
    storage = Storage(turtle)
    enough = min(at_least, turtle.getFuelLimit())
    fuel, waited = turtle.fuel, 0.0
    while not take_fuel(turtle, storage, enough):
        if not storage.has_lava_tank:
            raise ScriptFailed("the storage has no coal left")
        if turtle.fuel > fuel:
            fuel, waited = turtle.fuel, 0.0
        if waited >= LONGEST_WAIT:
            raise ScriptFailed(f"no lava came into the tanks at home for {LONGEST_WAIT:g} seconds")
        time.sleep(BETWEEN_TRIES)
        waited += BETWEEN_TRIES


def take_fuel(turtle: Turtle, storage: Storage, enough: int = ENOUGH_FUEL) -> bool:
    """Burns what the storage has for it until the turtle has enough fuel, and returns whether it has.

    With a lava tank on the network, that is lava only, so that the coal is left for the furnaces.
    """
    if storage.has_lava_tank:
        while turtle.fuel < enough and _burn_a_bucket(turtle, storage):
            pass
    else:
        for coal in COAL:
            missing = ceil((enough - turtle.fuel) / FUEL_IN_COAL)
            if missing > 0 and storage.take(coal, missing):
                burn_fuel(turtle)
    return turtle.fuel >= enough


def _burn_a_bucket(turtle: Turtle, storage: Storage) -> bool:
    """Burns one bucket of lava, and gives the empty bucket back. Returns whether there was one, and a slot for it."""
    if None not in turtle.slots or not storage.fill_bucket():
        return False
    slot = turtle.slots.index(None) + 1
    if not storage.take(LAVA_BUCKET, 1, into=slot):
        return False  # another turtle was faster
    turtle.select(slot)
    turtle.refuel()
    storage.put(slot)
    return True
