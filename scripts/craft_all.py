from scripts.craft import make
from scripts.recipes import named_in_a_recipe
from server.script import Turtle, carries_on


@carries_on
def craft_all(turtle: Turtle, items: dict[str, int]) -> str:
    """Makes what the storage at home lacks of each of these items, such as {"chest": 2, "barrel": 4}. If anything is
    missing for that, it names all of it and makes nothing.
    """
    return make(turtle, {named_in_a_recipe(item): count for item, count in items.items()})
