import argparse
import json
import socket
import sys
from datetime import datetime
from http.client import HTTPConnection
from typing import Any

from server import config


def main() -> None:
    asked = _parser().parse_args()
    sys.exit(asked.run(asked))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="turtles", description="Commands the turtles and shows where they are.")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    command = commands.add_parser("list", help="show every turtle")
    command.set_defaults(run=_list)

    command = commands.add_parser("show", help="show one turtle and its last commands")
    command.add_argument("id", type=int, metavar="ID")
    command.set_defaults(run=_show)

    command = commands.add_parser(
        "send",
        help="make a turtle do one thing, and wait for what comes of it",
        description="ACTION is a function of the turtle API, spelled as on https://tweaked.cc/module/turtle.html, "
        "such as forward, digUp, or select. Exits with 1 if it fails.",
    )
    command.add_argument("id", type=int, metavar="ID")
    command.add_argument("action", metavar="ACTION")
    command.add_argument("arguments", nargs="*", type=_argument, metavar="ARGUMENT")
    command.add_argument("--limit", type=float, metavar="SECONDS", help="how long to wait for the turtle's answer")
    command.set_defaults(run=_send)

    command = commands.add_parser(
        "position",
        help="tell a turtle where it is",
        description="Look at the turtle in the game with F3 open. The lines under Targeted Block show its coordinates "
        "and its facing.",
    )
    command.add_argument("id", type=int, metavar="ID")
    for axis in ("x", "y", "z"):
        command.add_argument(axis, type=int, metavar=axis.upper())
    command.add_argument("facing", choices=["north", "east", "south", "west"])
    command.set_defaults(run=_position)

    command = commands.add_parser(
        "home",
        help="make the place where a turtle stands its home",
        description="A turtle keeps enough fuel to get home. Until you pick one, its home is where its position was "
        "first set.",
    )
    command.add_argument("id", type=int, metavar="ID")
    command.set_defaults(run=_home)

    for switch, help in {
        "stop": "stop a turtle, or every turtle, until it is resumed",
        "resume": "let a stopped turtle, or every turtle, take commands again",
    }.items():
        command = commands.add_parser(switch, help=help)
        command.add_argument("id", type=int, metavar="ID", nargs="?")
        command.set_defaults(run=_switch, switch=switch)

    command = commands.add_parser("block", help="show the block a turtle last saw at a place")
    for axis in ("x", "y", "z"):
        command.add_argument(axis, type=int, metavar=axis.upper())
    command.set_defaults(run=_block)

    command = commands.add_parser("install", help="print the line to type into a new turtle, at its > prompt")
    command.set_defaults(run=_install)

    return parser


def _argument(text: str) -> Any:
    """Reads 3 as a number and true as a boolean, and anything else as text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _list(asked: argparse.Namespace) -> int:
    for turtle in _request("GET", "/turtles"):
        print(_described(turtle))
    return 0


def _show(asked: argparse.Namespace) -> int:
    turtle = _request("GET", f"/turtles/{asked.id}")
    print(f"{_described(turtle)}, {_home_of(turtle)}")
    for command in turtle["last_commands"]:
        sent = f"{command['action']} {_values(command['arguments'])}".strip()
        line = f"  {command['id']}  {_time(command['sent'])}  {sent}: {_outcome(command)}"
        print(line if len(line) <= 160 else f"{line[:160]}...")
    return 0


def _send(asked: argparse.Namespace) -> int:
    body = {"action": asked.action, "arguments": asked.arguments}
    if asked.limit is not None:
        body["limit"] = asked.limit
    turtle = _request("POST", f"/turtles/{asked.id}/commands", body)
    print(_values(turtle["returned"]))
    print(_described(turtle))
    return 1 if _is_failure(turtle["returned"]) else 0


def _position(asked: argparse.Namespace) -> int:
    body = {"x": asked.x, "y": asked.y, "z": asked.z, "facing": asked.facing}
    print(_described(_request("PUT", f"/turtles/{asked.id}/position", body)))
    return 0


def _home(asked: argparse.Namespace) -> int:
    turtle = _request("PUT", f"/turtles/{asked.id}/home")
    print(f"{_described(turtle)}, {_home_of(turtle)}")
    return 0


def _switch(asked: argparse.Namespace) -> int:
    path = f"/{asked.switch}" if asked.id is None else f"/turtles/{asked.id}/{asked.switch}"
    for turtle in _request("POST", path):
        print(_described(turtle))
    return 0


def _block(asked: argparse.Namespace) -> int:
    block = _request("GET", f"/map/{asked.x}/{asked.y}/{asked.z}")
    if block is None:
        print("no turtle has looked there")
    elif block["state"]:
        print(block["name"], json.dumps(block["state"], sort_keys=True))
    else:
        print(block["name"])
    return 0


def _install(asked: argparse.Namespace) -> int:
    settings = config.load()
    print(f"wget run {settings.address}/install {settings.token}")
    return 0


def _described(turtle: dict[str, Any]) -> str:
    position = turtle["position"]
    parts = [f"turtle {turtle['id']}", "online" if turtle["online"] else "offline"]
    if turtle["stopped"]:
        parts.append("stopped")
    parts.append(_spot(position) if position else "no position yet")
    if turtle["fuel"] is not None:
        parts.append(f"fuel {turtle['fuel']}")
    if not turtle["online"] and turtle["last_seen"] is not None:
        parts.append(f"last seen {_time(turtle['last_seen'])}")
    return ", ".join(parts)


def _home_of(turtle: dict[str, Any]) -> str:
    return f"home {_spot(turtle['home'])}" if turtle["home"] else "no home yet"


def _spot(position: dict[str, Any]) -> str:
    return "{x} {y} {z} {facing}".format(**position)


def _outcome(command: dict[str, Any]) -> str:
    result = command["result"]
    if command["failure"]:
        return command["failure"]
    if result is None:
        return "no answer yet"
    return result.get("error") or _values(result["returned"]) or "done"


def _values(values: list[Any]) -> str:
    """Keeps text in quotes, since some of it comes from the game, where other players can write it."""
    return " ".join(map(json.dumps, values))


def _is_failure(returned: list[Any]) -> bool:
    """A turtle function fails with false and a reason. A false alone answers a question, such as detect."""
    return len(returned) == 2 and returned[0] is False and isinstance(returned[1], str)


def _time(seconds: float) -> str:
    return f"{datetime.fromtimestamp(seconds):%Y-%m-%d %H:%M:%S}"


class _ControlServer(HTTPConnection):
    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(config.socket_path()))


def _request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    server = _ControlServer("control-server")
    try:
        server.request(method, path, None if body is None else json.dumps(body))
        response = server.getresponse()
        text = response.read()
    except FileNotFoundError, ConnectionError:
        sys.exit("The control server is not running.")
    if response.status == 500:
        sys.exit("The control server ran into a bug. Its output says which.")
    answer = json.loads(text)
    if response.status != 200:
        sys.exit(answer["error"])
    return answer
