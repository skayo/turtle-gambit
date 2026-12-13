"""How a turtle that another one puts down joins the fleet, on pretend turtles."""

from typing import Any

from tests.conftest import ControlServer, FakeTurtle
from tests.test_digging import block


def turtle_block(id: int, facing: str) -> dict[str, Any]:
    seen = block("computercraft:turtle_normal", "computercraft:turtle", "turtle-gambit:peripheral")
    return seen | {"state": {"facing": facing, "id": id}}


async def sees(control_server: ControlServer, turtle: FakeTurtle, id: int, facing: str) -> None:
    """Turtle 7, which faces north at 0 64 0, has one with this ID ahead."""
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    turtle.blocks[0, 64, -1] = turtle_block(id, facing)
    await control_server.turtles("send", 7, "inspect")


async def test_a_new_turtle_learns_its_place_from_the_one_that_saw_it_and_burns_its_coal(
    control_server: ControlServer, turtle: FakeTurtle
):
    await sees(control_server, turtle, 12, "east")
    new = FakeTurtle(control_server, 12)
    new.slots[:3] = [
        {"name": name, "count": 1} for name in ("minecraft:oak_sapling", "minecraft:coal", "minecraft:lava_bucket")
    ]
    await new.connect()
    await control_server.wait_for("turtle 12, online, 0 64 -1 east")
    assert "home 0 64 -1 east" in (await control_server.turtles("show", 12)).text
    # Its position is also its label, which tells the turtle that put it down that it is ready.
    assert [(command["action"], *command["arguments"]) for command in new.seen] == [
        ("status",),
        ("select", 2),
        ("refuel",),
        ("select", 3),
        ("refuel",),
        ("setPosition", 0, 64, -1, "east"),
    ]
    await new.leave()


async def test_a_new_turtle_that_no_other_one_saw_has_to_be_told_its_place(
    control_server: ControlServer, turtle: FakeTurtle
):
    await sees(control_server, turtle, 12, "east")
    stranger = FakeTurtle(control_server, 13)
    await stranger.connect()
    await control_server.wait_for("turtle 13, online, no position yet")
    assert [command["action"] for command in stranger.seen] == ["status"]
    await stranger.leave()


async def test_a_turtle_that_had_a_place_once_does_not_take_one_where_it_was_seen(
    control_server: ControlServer, turtle: FakeTurtle
):
    """It can have moved on since."""
    old = FakeTurtle(control_server, 12)
    await old.connect()
    await control_server.wait_for("turtle 12, online")
    await control_server.turtles("position", 12, 5, 70, 5, "south")
    await old.leave()
    await sees(control_server, turtle, 12, "east")

    old.position = None
    await old.connect()
    await control_server.wait_for("turtle 12, online, no position yet")
    assert old.position is None
    await old.leave()


async def test_only_the_drive_that_a_turtle_brought_may_be_dug_among_peripherals(
    control_server: ControlServer, turtle: FakeTurtle
):
    drive = block("computercraft:disk_drive", "turtle-gambit:peripheral")
    await control_server.turtles("position", 7, 0, 64, 0, "north")
    turtle.blocks[0, 64, -1] = drive
    dug = await control_server.turtles("send", 7, "dig")
    assert dug.exit_code == 0, dug.text

    await turtle.leave()
    await control_server.stop()
    with (control_server.home / "config.toml").open("a") as config:
        config.write('never_dig = ["computercraft:disk_drive"]\n')
    await control_server.start()
    await turtle.connect()
    await control_server.wait_for("turtle 7, online")
    turtle.blocks[0, 64, -1] = drive
    refused = await control_server.turtles("send", 7, "dig")
    assert refused.text == "no turtle digs computercraft:disk_drive, and there is one at 0 64 -1"
