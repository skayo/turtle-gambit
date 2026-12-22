"""The map, when something goes wrong while it writes."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from server import map as server_map
from server.feed import Feed
from server.map import Map
from server.messages import Block, Place

STONE = Block("minecraft:stone", {}, {})


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "turtles.db"


@pytest.fixture
def map(path: Path, monkeypatch: pytest.MonkeyPatch) -> Map:
    monkeypatch.setattr(server_map, "LONGEST_WAIT", 0.01)
    return Map(path, Feed())


def test_the_map_takes_blocks_in_again_after_the_database_was_locked(path: Path, map: Map):
    map.see_all({(0, 0, 0): STONE})
    with closing(sqlite3.connect(path, autocommit=True)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            map.see_all({(1, 0, 0): STONE})
        other.execute("ROLLBACK")
    map.see_all({(2, 0, 0): STONE})
    assert map.at((1, 0, 0)) is None
    assert map.at((2, 0, 0)) == STONE


def test_a_write_that_fails_halfway_leaves_nothing_behind(map: Map):
    class Unwritable(dict[Place, Block]):
        def items(self) -> Iterator[tuple[Place, Block]]:  # pyright: ignore[reportIncompatibleMethodOverride]
            yield (0, 0, 0), STONE
            yield (1, 0, object()), STONE  # pyright: ignore[reportReturnType]

    with pytest.raises(sqlite3.Error):
        map.see_all(Unwritable({(0, 0, 0): STONE}))
    assert map.at((0, 0, 0)) is None
    map.see_all({(2, 0, 0): STONE})
    assert map.at((2, 0, 0)) == STONE
