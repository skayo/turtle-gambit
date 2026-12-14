from contextlib import suppress
from functools import wraps
from typing import Any

from scripts.burn_fuel import burn_fuel
from scripts.go_home import go_home
from scripts.put_away import put_away
from scripts.refuel import ENOUGH_FUEL, refuel
from server.connection import CommandFailed, ConnectionLost
from server.fleet import InventoryFull, TooLittleFuel
from server.script import Script, ScriptFailed, Turtle, carries_on


def in_trips(script: Script) -> Script:
    """Has the turtle go home whenever it is full or low on fuel, and start the script over, until the script is done.

    At home, the turtle puts all it carries into the storage and refuels. So the script only does its own work, and
    carries on where it stopped, which the map tells it. Whatever goes wrong, the turtle comes home first.
    """

    @wraps(script)
    def trips(turtle: Turtle, *values: Any, **options: Any) -> None:
        try:
            if _is_home(turtle):
                put_away(turtle)
            while not _is_done(turtle, script, values, options):
                put_away(turtle)
            put_away(turtle)
        except ConnectionLost:
            raise
        except Exception:
            with suppress(CommandFailed, ScriptFailed):
                go_home(turtle, look=False)
            raise

    return carries_on(trips)


def _is_done(turtle: Turtle, script: Script, values: tuple[Any, ...], options: dict[str, Any]) -> bool:
    """Runs the script, and returns whether it got to its end. If not, the turtle has to go home first."""
    while True:
        try:
            with turtle.keeping_a_way_out():
                script(turtle, *values, **options)
        except InventoryFull:
            return False
        except TooLittleFuel as lack:
            if burn_fuel(turtle):
                continue
            if not _is_home(turtle):
                return False
            if turtle.fuel >= ENOUGH_FUEL:
                raise
            # It has just taken all the fuel that was there, so it waits for more.
            try:
                refuel(turtle)
            except ScriptFailed as problem:
                raise ScriptFailed(f"{problem}, and {lack}") from None
        else:
            return True


def _is_home(turtle: Turtle) -> bool:
    return turtle.position.place == turtle.home.place
