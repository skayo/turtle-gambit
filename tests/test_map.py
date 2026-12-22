"""The map in the database and in memory, above all when something goes wrong while it writes."""

import random
import re
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import closing
from itertools import count
from pathlib import Path

import msgspec
import pytest

from server import map as server_map
from server.feed import Feed
from server.map import Map
from server.messages import Block, Place
from server.threads import Interrupted, interrupt
from tests.conftest import SCANNER, ControlServer, FakeTurtle

STONE = Block("minecraft:stone", {}, {})
DIRT = Block("minecraft:dirt", {}, {})
COAL = Block("minecraft:coal_ore", {}, {"c:ores/coal": True})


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
    map.see_all({(x, 0, 0): COAL for x in range(9)})

    def interrupted(_places: str, type: object) -> None:
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr("server.map.msgspec.json.decode", interrupted)
        with pytest.raises(InterruptedError) as stopped:
            map.ores((0, 0, 0), (8, 0, 0))
    # Another connection writes, as the store does, while the failure is still around.
    with closing(sqlite3.connect(path, autocommit=True)) as other:
        other.execute("CREATE TABLE another (id INTEGER)")
    map.see_all({(1, 0, 0): DIRT})
    assert map.at((1, 0, 0)) == DIRT
    assert stopped.traceback


def test_whoever_reads_the_map_cannot_change_it(map: Map):
    furnace = Block("minecraft:furnace", {"lit": False}, {"c:furnaces": True})
    map.see(
        (0, 0, 0), msgspec.structs.replace(furnace, state=furnace.state.copy(), tags=(given := furnace.tags.copy()))
    )
    given["c:ores"] = True
    for read in (map.at((0, 0, 0)), map.between((0, 0, 0), (1, 1, 1))[0, 0, 0]):
        assert read is not None and read == furnace
        read.state["lit"] = read.tags["minecraft:replaceable"] = True
    tags = map.tags_of("minecraft:furnace")
    assert tags is not None and tags == furnace.tags
    tags.clear()
    assert map.at((0, 0, 0)) == furnace
    assert map.is_open((0, 0, 0)) is False


def test_places_that_hold_the_same_share_one_block_when_read_together(map: Map):
    stones = {(x, 0, 0): STONE for x in range(3)}
    map.see_all({**stones, (3, 0, 0): DIRT})
    read = map.between((0, 0, 0), (4, 0, 0))
    assert read == {**stones, (3, 0, 0): DIRT}
    assert len({id(block) for block in read.values()}) == 2


def test_new_tags_hold_for_blocks_seen_before(map: Map, path: Path):
    map.see((0, 0, 0), STONE)
    map.learn_tags({STONE.name: {"minecraft:replaceable": True}})
    assert map.is_open((0, 0, 0)) is True
    assert_is_as_in_the_file(map, path)


def test_the_map_is_read_while_another_thread_makes_it_larger(map: Map, path: Path):
    layers = 150
    written = 0

    def grow() -> None:
        nonlocal written
        for x in range(layers):
            map.see_all({(x, y, z): COAL for y in range(17) for z in range(17)})
            written += 1

    writer = threading.Thread(target=grow)
    writer.start()
    corners = (0, 0, 0), (149, 16, 16)
    while writer.is_alive():
        before = written
        # What is written in the meantime can be in it in part.
        assert sum(x < before for x, _, _ in map.between(*corners)) == before * 17**2
        assert len(map.ores(*corners)) % 17**2 == 0
        assert map.find("coal", (0, 0, 0), most=5).kinds[:1] == [] or map.at((0, 0, 0)) == COAL
        map.everything()
    writer.join()
    assert len(map.between(*corners)) == len(map.ores(*corners)) == layers * 17**2
    assert_is_as_in_the_file(map, path)


def test_a_job_that_is_interrupted_as_it_writes_leaves_memory_and_file_the_same(map: Map, path: Path):
    ended: list[bool] = []

    def write(number: int) -> None:
        try:
            for turn in count():
                block = Block(f"mod:block_{number}", {"turn": turn}, {f"mod:tag_{turn % 3}": True})
                map.see_all({(x, number % 5, 0): block for x in range(20)})
        except Interrupted:
            ended.append(True)

    for number in range(100):
        thread = threading.Thread(target=write, args=(number,))
        thread.start()
        time.sleep(random.Random(number).uniform(0.001, 0.01))
        interrupt(thread)
        thread.join()
    map.see((0, 9, 0), STONE)  # waits for the last write
    assert len(ended) == 100
    assert_is_as_in_the_file(map, path)


def test_a_write_that_the_file_refuses_changes_no_memory(map: Map, path: Path):
    map.see((0, 0, 0), STONE)
    with closing(sqlite3.connect(path, autocommit=True)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            map.see_all({(0, 0, 0): DIRT, (1, 0, 0): DIRT})
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            map.learn_tags({STONE.name: {"c:stones": True}})
        other.execute("ROLLBACK")
    assert map.at((0, 0, 0)) == STONE
    assert map.at((1, 0, 0)) is None
    assert_is_as_in_the_file(map, path)


COMPARE = """
import json, sqlite3
from server import config

def compare(turtle) -> str:
    file = sqlite3.connect(config.home() / "turtles.db")
    tags = {name: json.loads(tags) for name, tags in file.execute("SELECT name, tags FROM blocks")}
    rows = file.execute("SELECT x, y, z, block, state, seen FROM map").fetchall()
    for x, y, z, name, state, seen in rows:
        block, when = turtle.map.sight((x, y, z))
        assert (block.name, block.state, block.tags, when) == (name, json.loads(state), tags[name], seen), (x, y, z)
    assert len(rows) == len(turtle.map._seen), f"{len(turtle.map._seen)} in memory"
    return f"the same {len(rows)} places"
"""
WRITE = """
from itertools import count
from server.messages import Block

def write(turtle):
    for turn in count():
        turtle.map.see_all({(x, 200, 0): Block("mod:block", {"turn": turn}) for x in range(30)})
"""


async def test_memory_and_file_are_the_same_after_all_that_turtles_do(
    control_server: ControlServer, turtle: FakeTurtle
):
    async def compared() -> str:
        text = (await control_server.turtles("run", 7, "compare", "--wait")).text
        found = re.search(r"the same \d+ places", text)
        assert found, text
        return found[0]

    control_server.write_script("compare", COMPARE)
    control_server.write_script("write", WRITE)
    turtle.other_tool = SCANNER
    turtle.blocks[0, 64, -1] = {"name": "minecraft:stone", "state": {}, "tags": {"minecraft:mineable/pickaxe": True}}
    await turtle.leave()
    await turtle.connect()
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    assert (await control_server.turtles("run", 7, "scan_around", 0, 66, 0, "--wait")).exit_code == 0
    assert await compared() == f"the same {17**3} places"
    await control_server.turtles("send", 7, "dig")
    assert (0, 64, -1) not in turtle.blocks
    await compared()
    for _ in range(3):
        await control_server.turtles("run", 7, "write")
        await control_server.turtles("cancel", 7)
        assert await compared() == f"the same {17**3 + 30} places"
    await turtle.leave()
    await control_server.stop()
    await control_server.start()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    assert await compared() == f"the same {17**3 + 30} places"


def assert_is_as_in_the_file(map: Map, path: Path) -> None:
    with closing(sqlite3.connect(path)) as file:
        places: list[Place] = file.execute("SELECT x, y, z FROM map").fetchall()
        tags = dict[str, str](file.execute("SELECT name, tags FROM blocks").fetchall())
    read_anew = Map(path, Feed())
    assert places
    assert {place: map.sight(place) for place in places} == {place: read_anew.sight(place) for place in places}
    low, high = (
        (min(axis) - 1 for axis in zip(*places, strict=True)),
        (max(axis) + 1 for axis in zip(*places, strict=True)),
    )
    (x1, y1, z1), (x2, y2, z2) = low, high
    assert map.between((x1, y1, z1), (x2, y2, z2)).keys() == set(places)
    assert {name: map.tags_of(name) for name in tags} == {name: msgspec.json.decode(tags[name]) for name in tags}
