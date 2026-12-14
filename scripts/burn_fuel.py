from server.script import Turtle, carries_on

FUEL = {"minecraft:coal", "minecraft:charcoal", "minecraft:lava_bucket"}


@carries_on
def burn_fuel(turtle: Turtle) -> bool:
    """Burns the fuel that the turtle holds, as far as its tank has room, and returns whether there was any."""
    fuel = turtle.fuel
    for slot, stack in enumerate(turtle.slots, 1):
        if stack and stack.name in FUEL:
            turtle.select(slot)
            turtle.refuel()
    return turtle.fuel > fuel
