"""The map, when something goes wrong while it writes."""

import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from server import map as server_map
from server.feed import Feed
from server.map import Map
from server.messages import Block, Place

STONE = Block("minecraft:stone", {}, {})
DIRT = Block("minecraft:dirt", {}, {})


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
            yield (1, 0, None), STONE  # pyright: ignore[reportReturnType]

    with pytest.raises(sqlite3.Error):
        map.see_all(Unwritable({(0, 0, 0): STONE}))
    assert map.at((0, 0, 0)) is None
    map.see_all({(2, 0, 0): STONE})
    assert map.at((2, 0, 0)) == STONE


def test_a_whole_scan_is_written_quickly_while_other_threads_are_busy(map: Map):
    is_over = threading.Event()

    def keep_busy() -> None:
        while not is_over.is_set():
            sum(number * number for number in range(500))

    threads = [threading.Thread(target=keep_busy) for _ in range(4)]
    for thread in threads:
        thread.start()
    try:
        began = time.perf_counter()
        map.see_all({(x, y, z): STONE for x in range(17) for y in range(17) for z in range(17)})
        took = time.perf_counter() - began
    finally:
        is_over.set()
        for thread in threads:
            thread.join()
    assert took < 5
    assert map.at((16, 16, 16)) == STONE


def test_a_read_that_is_interrupted_keeps_no_one_from_writing(map: Map, path: Path, monkeypatch: pytest.MonkeyPatch):
    map.see_all({(x, 0, 0): STONE for x in range(9)})

    def interrupted(_state: str) -> None:
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr("server.map.msgspec.json.decode", interrupted)
        with pytest.raises(InterruptedError) as stopped:
            map.between((0, 0, 0), (8, 0, 0))
    # Another connection writes, as the store does, while the failure is still around.
    with closing(sqlite3.connect(path, autocommit=True)) as other:
        other.execute("UPDATE map SET seen = 0")
    map.see_all({(1, 0, 0): DIRT})
    assert map.at((1, 0, 0)) == DIRT
    assert stopped.traceback
