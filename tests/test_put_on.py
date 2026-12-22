"""Upgrades that a turtle puts on for a while, and what it wears afterwards."""

from typing import cast

import pytest

from scripts.put_on import wearing
from server.messages import Equipment, Stack
from server.script import Turtle

PICKAXE = "minecraft:diamond_pickaxe"
READER = "advancedperipherals:block_reader"


class Swapping:
    """A pretend turtle that only changes what it wears."""

    def __init__(self, right: str):
        self.equipment = Equipment(left=PICKAXE, right=right)
        self.slots: list[Stack | None] = [Stack("minecraft:dirt", 5), Stack(READER, 1)]
        self._selected = 1

    def getFuelLimit(self) -> int:
        return 20000

    def select(self, slot: int) -> None:
        self._selected = slot

    def equipRight(self) -> None:
        carried, worn = self.slots[self._selected - 1], self.equipment.right
        self.slots[self._selected - 1] = Stack(worn, 1) if worn else None
        self.equipment = Equipment(left=self.equipment.left, right=carried.name if carried else None)


@pytest.mark.parametrize(
    "worn",
    [
        "minecraft:crafting_table",
        "advancedperipherals:geo_scanner",
        "advancedperipherals:player_detector",
        "advancedperipherals:weak_automata_core",
    ],
)
def test_a_turtle_puts_back_on_what_it_took_off_for_another_upgrade(worn: str):
    turtle = Swapping(worn)
    with wearing(cast(Turtle, turtle), READER):
        assert turtle.equipment.right == READER
    assert turtle.equipment == Equipment(left=PICKAXE, right=worn)
    assert Stack(READER, 1) in turtle.slots
