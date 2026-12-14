from scripts.go_home import go_home
from scripts.recipes import named
from scripts.storage import Storage
from server.script import ScriptFailed, Turtle


def fetch(turtle: Turtle, item: str, count: int = 1) -> None:
    """Goes home, and takes this many of an item out of the storage there, or none at all if there are fewer.

    An item of the game itself goes by its short name, such as `coal`, and one of a mod by its ID.
    """
    name = named(item)
    go_home(turtle)
    storage = Storage(turtle)
    there = storage.counts(name)[name]
    if there < count:
        raise ScriptFailed(f"the storage holds {there} {name}, and not {count}")
    missing = count - storage.take(name, count)
    if missing:
        raise ScriptFailed(f"{missing} of {count} {name} did not fit into the turtle, or were gone already")
