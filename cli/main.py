import argparse
import json
import math
import re
import socket
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping
from datetime import datetime, timedelta
from http.client import HTTPConnection, HTTPException
from typing import Any
from urllib.parse import quote, urlencode

from cli.drawing import SELECTED, TURTLE, drawn, key, kinds_of
from server import config
from server.messages import Place, failure_in, is_in

# In seconds.
BETWEEN_LOOKS = 0.2
BETWEEN_LOOKS_FOR_GOOD = 1.0  # of a command that nobody ends
LONGEST_RESTART = 120.0  # of the control server, while something waits for a job

LAST_JOBS = 20
LONGEST_LINE = 160
LONGEST_CALL = 80  # since some jobs take a long list of places
LONGEST_CALL_NEARBY = 120  # with room for a place, a plan, and what it leaves out
MOST_DRAWN = 20_000  # places of the map
NEAREST = 20
A_STACK = 64
A_FEW_MINUTES = 300.0  # in seconds, and more than the goal `watch` takes with a place that it scans every 2 minutes
UNDER_WAY = ("waiting", "running")
SEEN_FROM_THE_SIDE = 16, 5  # how far a drawing goes from the middle, sideways and then up and down
SEEN_FROM_ABOVE = 8
SAID = {"accept": "accepted", "decline": "declined", "retry": "asked for another try"}
# What JSON leaves as it is, but a terminal may act on: control characters, line breaks, and what turns text around.
UNSAFE = re.compile(r"[\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]")


class NotRunning(Exception):
    """The control server does not answer."""


class Refused(Exception):
    """The control server says why it does not do what it was asked."""


def main() -> None:
    asked = _parser().parse_args()
    _warn_of_a_wrong_config()
    try:
        sys.exit(asked.run(asked))
    except NotRunning:
        sys.exit("The control server is not running.")
    except Refused as refusal:
        sys.exit(str(refusal))


def _warn_of_a_wrong_config() -> None:
    """Whoever changed the file last may count on a rule that does not hold yet."""
    try:
        config.load()
    except config.ConfigWrong as wrong:
        print(f"{wrong}\nUntil that is right, the control server goes by the rules from before.", file=sys.stderr)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="turtles", description="Commands the turtles and shows where they are.")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    command = commands.add_parser("list", help="show every turtle")
    command.set_defaults(run=_list)

    command = commands.add_parser("show", help="show one turtle and its last commands")
    command.add_argument("id", type=int, metavar="ID")
    command.add_argument(
        "--last", type=int, default=10, metavar="COUNT", help="how many commands to show, 10 if left out"
    )
    command.set_defaults(run=_show)

    command = commands.add_parser("scripts", help="show every goal and script, with what it takes and does")
    command.set_defaults(run=_scripts)

    command = commands.add_parser(
        "base",
        help="show which homes are free, where the mines are and what is dug there, and where turtles may not dig or go",
    )
    command.set_defaults(run=_base)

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
        "run",
        help="start a script on a turtle, as a job",
        description="SCRIPT is a file in scripts/. The job waits in line if the turtle has one already.",
    )
    command.add_argument("id", type=int, metavar="ID")
    command.add_argument("script", metavar="SCRIPT")
    command.add_argument("arguments", nargs="*", metavar="ARGUMENT", help="such as 120 63 -40 look=false")
    instead = command.add_mutually_exclusive_group()
    instead.add_argument(
        "--wait", action="store_true", help="wait until the job ends, print what it tells, and exit with 1 if it fails"
    )
    instead.add_argument("--preview", action="store_true", help="only show on the page's map what the job would do")
    command.set_defaults(run=_run)

    command = commands.add_parser(
        "take-down",
        help="have a turtle dig machines, containers, or other protected blocks that you name, and bring them home",
        description="It digs each block once, if that block is at its place, holds nothing that would be lost, and keeps "
        "no lava in. If one is refused, it digs none. The turtle needs a pickaxe and a Block Reader.",
    )
    command.add_argument("id", type=int, metavar="ID")
    command.add_argument(
        "blocks", type=_argument, metavar="BLOCKS", help="""such as '[[120,64,-40,"minecraft:chest"]]'"""
    )
    command.add_argument("--wait", action="store_true", help="wait as `turtles run --wait` does")
    command.set_defaults(run=_take_down)

    command = commands.add_parser("cancel", help="end a turtle's job for good, and drop the jobs behind it")
    command.add_argument("id", type=int, metavar="ID")
    command.set_defaults(run=_cancel)

    command = commands.add_parser(
        "jobs",
        help="show the last jobs, or the ones you pick",
        description="The newest comes first, with what it told or why it failed. A job that you name by its ID shows all "
        "that it told.",
    )
    _add_choice_of_jobs(command)
    state = command.add_mutually_exclusive_group()
    state.add_argument("--failed", action="store_true", help="only those that failed")
    state.add_argument("--running", action="store_true", help="only those that run or wait in line")
    command.add_argument("--since", type=_clock, metavar="HH:MM", help="only those that were not over by this time")
    command.add_argument("--last", type=int, metavar="COUNT", help=f"how many to show, {LAST_JOBS} if you pick nothing")
    command.set_defaults(run=_jobs)

    command = commands.add_parser(
        "wait",
        help="wait until jobs are over, and print what each told",
        description="Without an ID, it waits for all that run or wait in line right now. Exits with 1 if one does not get "
        "done.",
    )
    _add_choice_of_jobs(command)
    command.set_defaults(run=_wait)

    command = commands.add_parser(
        "storage",
        help="show what the storage held when a turtle last counted it, as each one does when it comes home",
        description="The script of the same name has a turtle go home and count right away.",
    )
    command.add_argument("word", nargs="?", default="", metavar="WORD", help="only items with this in their name")
    command.add_argument("--since", type=_clock, metavar="HH:MM", help="what came and what went since this time")
    command.set_defaults(run=_storage)

    command = commands.add_parser(
        "recipe",
        help="show how turtles would make an item, or what is left to gather for it",
        description="It goes by the last count of the storage, so it takes no turtle. The script `craft` makes the item.",
    )
    command.add_argument("item", metavar="ITEM", help="such as hopper, or the ID of a mod's item")
    command.add_argument("count", nargs="?", type=int, default=1, metavar="COUNT", help="how many more, 1 if left out")
    command.set_defaults(run=_recipe)

    command = commands.add_parser(
        "goal",
        help="set a goal, which gives idle turtles jobs until it is reached or dropped",
        description="GOAL is a file in goals/. A turtle whose job fails waits until `turtles resume`, and one that loses "
        "its connection carries on once it is back.",
    )
    command.add_argument("goal", metavar="GOAL")
    command.add_argument("arguments", nargs="*", metavar="ARGUMENT", help='such as hill "[26,22]"')
    command.add_argument(
        "--turtles", nargs="+", type=int, metavar="ID", help="give its jobs only to these, which share the work"
    )
    command.add_argument(
        "--spare", action="store_true", help="give a turtle its jobs only when no other goal has one for it"
    )
    command.add_argument("--preview", action="store_true", help="only show on the page's map what its jobs would do")
    command.set_defaults(run=_set_goal)

    command = commands.add_parser("hide", help="take what --preview shows off the page's map")
    command.add_argument("what", metavar="ID|GOAL", help="the turtle whose job it shows, or the name of the goal")
    command.set_defaults(run=_hide)

    command = commands.add_parser(
        "answers",
        help="print what a person answered on the page to what --preview shows",
        description="Each answer is printed once. If this ends before an answer is printed, the next one prints it. "
        "Exits with 1 if it waits for turtles or goals that you name, and the map no longer shows what they would do.",
    )
    command.add_argument(
        "about", nargs="*", metavar="ID|GOAL", help="only answers about these turtles' jobs, or goals with these names"
    )
    command.add_argument("--wait", action="store_true", help="wait until there is an answer")
    command.set_defaults(run=_answers)

    command = commands.add_parser(
        "requests",
        help="print what a person asked for at a block of the page's map, with what is known about that place",
        description="Each request is printed once, or whenever you name its number. If this ends before a request is "
        "printed, the next one prints it.",
    )
    command.add_argument("ids", nargs="*", type=int, metavar="ID", help="print these again, with what is known now")
    command.add_argument(
        "--follow", action="store_true", help="go on for good, also while the control server restarts, and print each"
    )
    command.set_defaults(run=_requests)

    command = commands.add_parser("goals", help="show the last goals, and how far they are")
    command.set_defaults(run=_goals)

    command = commands.add_parser("drop", help="end a goal, and let the jobs it has under way finish")
    command.add_argument("id", type=int, metavar="ID")
    command.set_defaults(run=_drop)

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
        "resume": "let a turtle that was stopped or whose job failed carry on, or every such turtle",
    }.items():
        command = commands.add_parser(switch, help=help)
        command.add_argument("id", type=int, metavar="ID", nargs="?")
        command.set_defaults(run=_switch, switch=switch)

    command = commands.add_parser("block", help="show the block a turtle last saw at a place")
    for axis in ("x", "y", "z"):
        command.add_argument(axis, type=int, metavar=axis.upper())
    command.set_defaults(run=_block)

    command = commands.add_parser(
        "map",
        help="draw what turtles have seen between two places, and count it",
        description="It draws one height after another, or one wall after another if that takes fewer drawings.",
    )
    for axis in ("x1", "y1", "z1", "x2", "y2", "z2"):
        command.add_argument(axis, type=int, metavar=axis.upper())
    command.add_argument(
        "--list", action="store_true", help="instead print each block on a line, with its place and its state"
    )
    command.set_defaults(run=_map)

    command = commands.add_parser(
        "check",
        help="show how far a plan is at its place, and what is left to gather for the rest",
        description="It goes by what turtles have seen and by the last count of the storage, so it takes no turtle.",
    )
    command.add_argument("plan", metavar="PLAN")
    for axis in ("x", "y", "z"):
        command.add_argument(axis, type=int, metavar=axis.upper())
    command.add_argument(
        "--without", nargs="+", default=(), metavar="BLOCK", help="leave these blocks out, as `build` can"
    )
    command.set_defaults(run=_check)

    command = commands.add_parser("find", help="find every block that turtles have seen with a word in its name")
    command.add_argument("word", metavar="WORD", help="such as lily_pad")
    command.add_argument(
        "--near", nargs=3, type=int, metavar=("X", "Y", "Z"), help="where to look first, a turtle's home if left out"
    )
    command.add_argument(
        "--last", type=int, default=NEAREST, metavar="COUNT", help=f"how many places to show, {NEAREST} if left out"
    )
    command.set_defaults(run=_find)

    command = commands.add_parser("install", help="print the line to type into a new turtle, at its > prompt")
    command.set_defaults(run=_install)

    return parser


def _add_choice_of_jobs(command: argparse.ArgumentParser) -> None:
    command.add_argument("ids", nargs="*", type=int, metavar="ID", help="the number of a job")
    command.add_argument("--turtles", nargs="+", type=int, metavar="ID", help="only the jobs of these turtles")
    command.add_argument("--scripts", nargs="+", metavar="SCRIPT", help="only jobs that run these")


def _clock(text: str) -> float:
    """The last time that a clock showed this."""
    now = datetime.now()
    then = datetime.combine(now, datetime.strptime(text, "%H:%M").time())
    return (then if then <= now else then - timedelta(days=1)).timestamp()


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
    turtle = _request("GET", f"/turtles/{asked.id}?last={asked.last}")
    print(f"{_described(turtle)}, {_home_of(turtle)}")
    if turtle["slots"]:
        print(_held(turtle["slots"]))
    if turtle["job"]:
        print(_job(turtle["job"]))
    for command in turtle["last_commands"]:
        sent = f"{command['action']} {_values(command['arguments'])}".strip()
        line = f"  {command['id']}  {_time(command['sent'])}  {sent}: {_outcome(command)}"
        print(_shortened(line, LONGEST_LINE))
    return 0


def _scripts(asked: argparse.Namespace) -> int:
    found = _request("GET", "/scripts")
    for title, kind in {"Goals, which turtles can share": "goals", "Scripts, for one turtle": "scripts"}.items():
        print(title)
        for one in found[kind]:
            print(f"  {one['name']}{one['takes']}\n      {one['does']}")
    return 0


def _base(asked: argparse.Namespace) -> int:
    base = _request("GET", "/base")
    if base["area"]:
        x1, z1, x2, z2 = base["area"]
        print(f"the whole base stays from {x1} {z1} to {x2} {z2}")
    print("homes")
    for home in base["homes"]:
        print(f"  {_written(home['place'])}  {'free' if home['turtle'] is None else f'turtle {home["turtle"]}'}")
    for mine in base["mines"]:
        x1, z1, x2, z2 = mine["area"]
        print(f"mine {mine['name']}, from {x1} {z1} to {x2} {z2}, up to height {mine['top']}")
        print(f"  shafts at {', '.join(map(_written, mine['shafts']))}")
        if mine["turtles"]:
            print(f"  in there now: turtle {', '.join(map(str, mine['turtles']))}")
        dug = [f"{height} {share:.0%}" for height, share in mine["open"].items() if share >= 0.01]
        print(f"  open at each height: {', '.join(dug) or 'nothing yet'}")
    if not base["mines"]:
        print(f"no mine is written down in {base['file']} yet")
    if base["dig_in_chunks"]:
        print(f"turtles dig only in the chunks {', '.join(map(_from_to, base['dig_in_chunks']))}")
    for box in base["leave_alone"]:
        print(f"no turtle touches anything from {_from_to(box)}")
    if base["stay_near"] is not None:
        unless = "" if base["knows_player"] else ", but nobody knows where that is right now, so they go anywhere"
        print(f"turtles stay within {base['stay_near']} chunks of the player{unless}")
    return 0


def _send(asked: argparse.Namespace) -> int:
    body = {"action": asked.action, "arguments": asked.arguments}
    if asked.limit is not None:
        body["limit"] = asked.limit
    turtle = _request("POST", f"/turtles/{asked.id}/commands", body)
    print(_values(turtle["returned"]))
    print(_described(turtle))
    return 0 if failure_in(turtle["returned"]) is None else 1


def _run(asked: argparse.Namespace) -> int:
    body = {"script": asked.script} | _given(asked.arguments)
    if asked.preview:
        shown = _request("PUT", f"/turtles/{asked.id}/preview", body)
        print(f"the map shows what {asked.script} would do on turtle {asked.id}, {_between(shown['bounds'])}")
        print(f"The same line without --preview starts it, and `turtles hide {asked.id}` takes it off the map.")
        print(f"`turtles answers {asked.id} --wait` waits until a person answers it on the page.")
        return 0
    return _tell_start_of(_request("POST", f"/turtles/{asked.id}/jobs", body), asked)


def _take_down(asked: argparse.Namespace) -> int:
    return _tell_start_of(_request("POST", f"/turtles/{asked.id}/take-down", {"blocks": asked.blocks}), asked)


def _tell_start_of(job: dict[str, Any], asked: argparse.Namespace) -> int:
    print(_job(job))
    if not job["online"]:
        print(f"turtle {asked.id} is offline, and starts once it is back")
    return _tell_end_of([job["id"]]) if asked.wait else 0


def _tell_end_of(ids: list[int]) -> int:
    """Waits until these jobs are over, and prints how each ended and what it told. One can carry on after a restart."""
    all_done = True
    for jobs in _again_and_again(lambda: _chosen_jobs(ids=ids) if ids else []):
        for job in sorted(jobs, key=lambda job: job["ended"] or 0):
            if job["state"] not in UNDER_WAY:
                _tell(job)
                ids.remove(job["id"])
                all_done &= job["state"] == "done"
        if not ids:
            break
    return 0 if all_done else 1


def _again_and_again[T](
    ask: Callable[[], T], between: float = BETWEEN_LOOKS, longest_restart: float = LONGEST_RESTART
) -> Iterator[T]:
    """Asks the control server until the caller has heard enough, also while it restarts."""
    last_answer = time.monotonic()
    while True:
        try:
            answer = ask()
        except NotRunning:
            if time.monotonic() - last_answer > longest_restart:
                raise
        else:
            last_answer = time.monotonic()
            yield answer
        time.sleep(between)


def _tell(job: dict[str, Any]) -> None:
    print(_job(job, whole=True), *filter(None, [job["report"]]), sep="\n", flush=True)


def _chosen_jobs(**choice: Any) -> list[dict[str, Any]]:
    """The newest first."""
    chosen = {name: value for name, value in choice.items() if value}
    jobs = _request("GET", f"/jobs?{urlencode(chosen, doseq=True)}")
    if unknown := set(choice.get("ids") or ()) - {job["id"] for job in jobs}:
        sys.exit(f"there is no such job {min(unknown)}")
    return jobs


def _cancel(asked: argparse.Namespace) -> int:
    print(_job(_request("POST", f"/turtles/{asked.id}/cancel")))
    return 0


def _jobs(asked: argparse.Namespace) -> int:
    states = ("failed",) if asked.failed else UNDER_WAY if asked.running else ()
    last = asked.last or (None if asked.ids or asked.since else LAST_JOBS)
    choice = {"turtles": asked.turtles, "scripts": asked.scripts, "states": states, "since": asked.since}
    for job in _chosen_jobs(ids=asked.ids, last=last, **choice):
        print(_time(job["ended"]) if job["ended"] else "now     ", end="  ")
        if asked.ids:
            _tell(job)
        else:
            told = _shortened(job["report"].splitlines()[0], LONGEST_LINE) if job["report"] else None
            print(_job(job) + (f": {told}" if told else ""))
    return 0


def _wait(asked: argparse.Namespace) -> int:
    states = () if asked.ids else UNDER_WAY
    jobs = _chosen_jobs(ids=asked.ids, turtles=asked.turtles, scripts=asked.scripts, states=states)
    return _tell_end_of([job["id"] for job in jobs])


def _storage(asked: argparse.Namespace) -> int:
    stock = _request("GET", "/stock" if asked.since is None else f"/stock?since={asked.since}")
    now, before = stock["now"], stock["before"]
    if now is None:
        print("no turtle has counted the storage yet")
        return 1
    room = "" if now["room"] is None else f", with room for {now['room']} more"
    print(f"turtle {now['turtle']} counted {sum(now['counts'].values())} items at {_time(now['counted'])}{room}")
    held = Counter({name: count for name, count in now["counts"].items() if asked.word in name})
    if before is None:
        for name, count in held.most_common():
            print(f"{count} {name}")
        return 0
    print(f"since {_time(before['counted'])}:")
    held.subtract({name: count for name, count in before["counts"].items() if asked.word in name})
    for name, change in sorted(held.items(), key=lambda item: -abs(item[1])):
        if change:
            print(f"{change:+} {name}, {now['counts'].get(name, 0)} now")
    return 0


def _recipe(asked: argparse.Namespace) -> int:
    answer = _request("GET", f"/making/{quote(asked.item, safe='')}?count={asked.count}")
    if answer["to_gather"]:
        return _print_left_to_gather(answer["to_gather"], answer["stock"])
    for step in answer["steps"]:
        parts = Counter(choice[0] for choice in step["way"]["parts"] if choice)
        taken = ", ".join(f"{count * step['times']} {part}" for part, count in parts.items())
        does, over = ("smelt", f" over {step['fuel']}") if step["way"]["is_smelted"] else ("craft", "")
        print(f"{does} {step['times'] * step['way']['makes']} {step['item']} out of {taken}{over}")
    print(f"`turtles run ID craft {answer['item']} {asked.count}` has a turtle do that")
    return 0


def _set_goal(asked: argparse.Namespace) -> int:
    body = {"goal": asked.goal, "turtles": asked.turtles, "spare": asked.spare} | _given(asked.arguments)
    if asked.preview:
        shown = _request("PUT", "/goals/preview", body)
        kind = "spare goal" if asked.spare else "goal"
        print(f"the map shows what the {kind} {asked.goal} would have the turtles do, {_between(shown['bounds'])}")
        print(f"The same line without --preview sets it, and `turtles hide {asked.goal}` takes it off the map.")
        print(f"`turtles answers {asked.goal} --wait` waits until a person answers it on the page.")
        return 0
    goal = _request("POST", "/goals", body)
    print(f"{_goal_itself(goal)}, is set")
    if goal["problem"]:
        print(f"it cannot go on: {goal['problem']}")
    for id in goal["held_back"]:
        print(f"turtle {id} waits for `turtles resume {id}`, since its last job ended early")
    return 1 if goal["problem"] else 0


def _hide(asked: argparse.Namespace) -> int:
    is_turtle = asked.what.isdecimal()
    _request(
        "DELETE", f"/turtles/{asked.what}/preview" if is_turtle else f"/goals/preview/{quote(asked.what, safe='')}"
    )
    print("the map no longer shows it")
    return 0


def _answers(asked: argparse.Namespace) -> int:
    def ask() -> dict[str, Any]:
        return _request("POST", f"/answers/take?{urlencode({'about': asked.about}, doseq=True)}")

    for news in _again_and_again(ask) if asked.wait else [ask()]:
        for answer in news["answers"]:
            print(_answer(answer), flush=True)
            # Only now, since whoever ends this command before then has not read the answer.
            _request("POST", f"/answers/{answer['id']}/heard")
        if news["answers"]:
            return 0
        if not asked.wait:
            print("another command is reading one right now" if news["others_read"] else "there is no new answer")
        elif asked.about and not news["others_read"] and not news["can_come"]:
            whose = ", ".join(f"turtle {one}" if one.isdecimal() else f"goal {one}" for one in asked.about)
            print(f"the map no longer shows what this waits for: {whose}")
            print("It was started or taken off, or the control server restarted. Show it again to ask again.")
            return 1
    return 0


def _requests(asked: argparse.Namespace) -> int:
    printed: set[int] = set()

    def tell(request: dict[str, Any]) -> None:
        if request["id"] not in printed:
            print(_person_request(request), flush=True)
            printed.add(request["id"])
        # Only now, since whoever ends this command before then has not read the request.
        _request("POST", f"/requests/{request['id']}/heard")

    def tell_new() -> bool:
        """Tells all that nobody has read, and returns whether another command is reading one right now."""
        while (next_one := _request("POST", "/requests/take"))["request"]:
            tell(next_one["request"])
        return next_one["others_read"]

    if asked.follow:
        for _ in _again_and_again(tell_new, BETWEEN_LOOKS_FOR_GOOD, math.inf):
            pass
    for id in asked.ids:
        tell(_request("GET", f"/requests/{id}"))
    if not asked.ids:
        others_read = tell_new()
        if not printed:
            print("another command is reading one right now" if others_read else "there is no new request")
    return 0


def _goals(asked: argparse.Namespace) -> int:
    for goal in _request("GET", "/goals"):
        print(_goal(goal))
        # Of a goal that ended, nobody has to do anything about those.
        for job in goal["failures"] if goal["state"] == "active" else ():
            print(f"  {_time(job['ended'])}  {_job(job)}")
    return 0


def _drop(asked: argparse.Namespace) -> int:
    goal = _request("POST", f"/goals/{asked.id}/drop")
    print(f"{_goal_itself(goal)}, is dropped")
    return 0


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
    print("no turtle has looked there" if block is None else _block_itself(block))
    return 0


def _map(asked: argparse.Namespace) -> int:
    corners = (asked.x1, asked.x2), (asked.y1, asked.y2), (asked.z1, asked.z2)
    (x1, x2), (y1, y2), (z1, z2) = (sorted(pair) for pair in corners)
    kinds = _request("GET", f"/map/{x1}/{y1}/{z1}/{x2}/{y2}/{z2}")
    if asked.list:
        blocks = [(place, kind) for kind in kinds for place in kind["places"] if not kind["name"].endswith(":air")]
        for (x, y, z), kind in sorted(blocks, key=lambda block: (-block[0][1], block[0][2], block[0][0])):
            print(f"{x} {y} {z}  {_block_itself(kind)}")
        return 0
    there = _names_at(kinds) | _turtles_between((x1, y1, z1), (x2, y2, z2))
    size = (x2 - x1 + 1) * (y2 - y1 + 1) * (z2 - z1 + 1)
    if size > MOST_DRAWN:
        print(f"a box of {size} places is too large to draw, and this is what is in there:")
    else:
        print(*drawn(there, (x1, y1, z1), (x2, y2, z2)), "", sep="\n")
    print(*key(there, size), sep="\n")
    return 0


def _names_at(kinds: list[dict[str, Any]]) -> dict[Place, str]:
    return {(x, y, z): kind["name"] for kind in kinds for x, y, z in kind["places"]}


def _turtles_between(low: Place, high: Place) -> dict[Place, str]:
    turtles = [(turtle["position"], turtle["id"]) for turtle in _request("GET", "/turtles") if turtle["position"]]
    places = {(at["x"], at["y"], at["z"]): f"{TURTLE}{id}" for at, id in turtles}
    return {place: name for place, name in places.items() if is_in(place, (low, high))}


def _check(asked: argparse.Namespace) -> int:
    where = {"x": asked.x, "y": asked.y, "z": asked.z, "without": asked.without}
    answer = _request("GET", f"/plans/{quote(asked.plan, safe='')}?{urlencode(where, doseq=True)}")
    check, stock, to_gather = answer["check"], answer["stock"], answer["to_gather"]
    missing = sum(map(len, check["missing"].values()))
    print(f"{check['blocks'] - missing} of {check['blocks']} blocks are in place")
    for what, blocks in {
        "still missing": check["missing"],
        "in the way": check["in_the_way"],
        "came out different": check["different"],
    }.items():
        for name, places in sorted(blocks.items(), key=lambda kind: -len(kind[1])):
            print(f"{what}: {len(places)} {name} (one at {_written(places[0])})")
    if not missing:
        return 0
    if stock is None:
        print("no turtle has counted the storage yet, so this takes:")
        return _print_stacks(check["needed"])
    if to_gather:
        return _print_left_to_gather(to_gather, stock)
    print(f"turtles have or make all that it takes, by what the storage held {_when_counted(stock)}")
    return 1


def _print_left_to_gather(items: Mapping[str, int], stock: dict[str, Any] | None) -> int:
    held = "no turtle has counted the storage yet" if stock is None else f"what the storage held {_when_counted(stock)}"
    print(f"left to gather, {'since' if stock is None else 'after'} {held}:")
    return _print_stacks(items)


def _when_counted(stock: dict[str, Any]) -> str:
    return f"when turtle {stock['turtle']} counted it at {_time(stock['counted'])}"


def _print_stacks(items: Mapping[str, int]) -> int:
    """Prints how many of each item, also in stacks, which is how a person carries them."""
    for name, count in sorted(items.items(), key=lambda item: -item[1]):
        stacks, rest = divmod(count, A_STACK)
        in_stacks = f" ({stacks} stack{'' if stacks == 1 else 's'}{f' and {rest}' if rest else ''})" if stacks else ""
        print(f"  {count} {name}{in_stacks}")
    return 1


def _find(asked: argparse.Namespace) -> int:
    near = dict(zip("xyz", asked.near, strict=True)) if asked.near else {}
    found = _request("GET", f"/find?{urlencode({'word': asked.word, 'most': asked.last} | near)}")
    if not found["kinds"]:
        print(f"no turtle has seen a block with {asked.word} in its name")
        return 1
    for kind in found["kinds"]:
        print(f"{kind['count']} {kind['name']}, {_between([kind['low'], kind['high']])}")
    print(f"nearest to {_written(found['near'])}:")
    for place, block in found["nearest"]:
        print(f"  {_written(place)}  {_block_itself(block)}")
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
    job = turtle["job"]
    if job and job["state"] == "running":
        waits = f", which {job['problem']}" if job["problem"] else ""
        does = "paused in" if turtle["stopped"] else "running"
        parts.append(f"{does} {_call(job['script'], job['arguments'])}{waits}")
    elif job and job["state"] == "waiting":
        parts.append(f"carries on with {_call(job['script'], job['arguments'])} once it is back")
    elif job:
        parts.append(f"{'needs help' if job['state'] == 'failed' else 'was cut off'}: {job['problem']}")
    elif turtle["idle_since"]:
        parts.append(f"idle since {_time(turtle['idle_since'])}")
    if turtle["held_back"] and not (job and job["state"] == "running"):
        parts.append(f"waits for `turtles resume {turtle['id']}`")
    if not turtle["online"] and turtle["last_seen"] is not None:
        parts.append(f"last seen {_time(turtle['last_seen'])}")
    return ", ".join(parts)


def _job(job: dict[str, Any], whole: bool = False) -> str:
    took = f" since {_time(job['started'])}" if job["state"] == "running" else ""
    if job["started"] and job["ended"]:
        took = f" after {job['ended'] - job['started']:.1f} seconds"
    problem = f": {job['problem']}" if job["problem"] else ""
    call = _call(job["script"], job["arguments"], whole)
    goal = f", for goal {job['goal']}" if job["goal"] else ""
    second_try = f", second try of job {job['second_try_of']}" if job["second_try_of"] else ""
    state = "waiting to carry on" if job["state"] == "waiting" and job["started"] else job["state"]
    return f"job {job['id']} on turtle {job['turtle']}{goal}{second_try}, {call}, {state}{took}{problem}"


def _goal(goal: dict[str, Any]) -> str:
    jobs_done = f"{goal['jobs_done']} job{'' if goal['jobs_done'] == 1 else 's'} done"
    parts = [_goal_itself(goal), jobs_done]
    if goal["failures"]:
        parts.append(f"{len(goal['failures'])} failed")
    if goal["state"] != "active":
        parts.append(f"{goal['state']} at {_time(goal['ended'])}")
    elif goal["problem"]:
        parts.append(f"cannot go on: {goal['problem']}")
    elif goal["turtles"]:
        parts.append(f"under way on turtle {', '.join(map(str, goal['turtles']))}")
    else:
        parts.append(f"waiting {goal['waiting'] or 'for an idle turtle'}")
    return ", ".join(parts)


def _answer(answer: dict[str, Any]) -> str:
    whose = "goal " if answer["turtle"] is None else f"turtle {answer['turtle']}, "
    note = f"the person's note {_quoted(answer['note'])}" if answer["note"] else ""
    said = " with ".join(filter(None, [SAID.get(answer["verdict"]), note]))
    # Someone could take it for an answer to whatever is there instead.
    is_gone = not answer["shown"] and answer["verdict"] != "decline"
    gone = ", but the map no longer shows it" if is_gone else ""
    return f"{_time(answer['given'])}  {whose}{_call(answer['name'], answer['arguments'], whole=True)}: {said}{gone}"


def _quoted(text: str) -> str:
    return UNSAFE.sub(lambda found: f"\\u{ord(found[0]):04x}", json.dumps(text, ensure_ascii=False))


def _person_request(request: dict[str, Any]) -> str:
    """What the person said, and all that an agent needs to know which place and which thing they mean."""
    place, block = request["place"], request["block"]
    what = "a place where no turtle had looked" if block is None else block["name"]
    planned = ", which was only planned there" if request["is_planned"] else ""
    said = f"{_day_and_time(request['given'])}  request {request['id']}, about {what} at {_written(place)}{planned}"
    lines = [f"{said}: the person wrote {_quoted(request['text'])}"]
    try:
        around = _request("GET", f"/surroundings/{'/'.join(map(str, place))}")
        lines += [*_how_old(around["look"], request), *_place_itself(place, around, request)]
    except Refused as refusal:
        lines.append(f"what is around it could not be told: {refusal}")
    return "\n".join([*lines, f"`turtles requests {request['id']}` prints this again, with what is known by then"])


def _how_old(look: dict[str, Any], request: dict[str, Any]) -> Iterator[str]:
    """Tells how to look at the place again, if what follows can be out of date."""
    age = None if look["last"] is None else time.time() - look["last"]
    if age is not None and age <= A_FEW_MINUTES:
        return
    since = "no turtle has looked at all of it yet" if age is None else f"it is {_long(age)} old"
    if look["turtle"] is None:
        yield f"the map around it can be out of date, since {since}, and no turtle with a Geo Scanner can look again now"
        return
    scan = f"turtles run {look['turtle']} scan_around {_written(look['scan_around'])} --wait"
    yield f"the map around it can be out of date, since {since}, so before anything else, have a turtle look again:"
    yield f"  `{scan}` does that, and then `turtles requests {request['id']}` prints this with what it saw"


def _place_itself(place: list[int], around: dict[str, Any], request: dict[str, Any]) -> Iterator[str]:
    sideways = around["reach"][1][0] - place[0]
    calls = {
        job["id"]: _shortened(_call(job["script"], job["arguments"], whole=True), LONGEST_CALL_NEARBY)
        for job in around["jobs"]
    }
    yield _now_there(around, request)
    yield from _homes_and_mines(place, around)
    for ahead in around["ahead"]:
        whose = "goal" if ahead["turtle"] is None else f"turtle {ahead['turtle']}"
        places = f", and places {_block_itself(ahead['block'])} right there" if ahead["block"] else ""
        yield f"the page shows work there, {ahead['stage']}: {whose}, {_call(ahead['name'], ahead['arguments'])}{places}"

    if around["alike"]:
        yield f"kinds of blocks close to it that also stand elsewhere within {sideways} blocks, and who placed each:"
        yield '("no turtle" means that no command on record placed it: a person did, or it was there before)'
    for kind in around["alike"]:
        yield f"  {kind['count']} {kind['name']}{'' if kind['standing'] else ', too many to list'}"
        by_height: defaultdict[int, list[str]] = defaultdict(list)
        for one in kind["standing"]:
            x, y, z = one["place"]
            this_one = ", the selected one" if one["place"] == place else ""
            by_height[y].append(f"x {x} z {z} ({_placed_by(one)}{this_one})")
        yield from (f"    at height {y}: {', '.join(by_height[y])}" for y in sorted(by_height, reverse=True))

    if around["work"]:
        yield "what turtles placed and dug right around it, the last first:"
    for work in around["work"]:
        yield f"  {_day_and_time(work['last'])}  {_whose_work(work, calls)}: placed {work['placed']}, dug {work['dug']}"
    if around["more_work"]:
        yield f"  and {around['more_work']} more before that"
    in_work = {id for work in around["work"] for id in work["jobs"]}
    if others := [job for job in around["jobs"] if job["id"] not in in_work]:
        yield "the other jobs named above:"
        for job in others:
            goal = f", for goal {job['goal']}" if job["goal"] else ""
            yield f"  {_day_and_time(job['started'])}  job {job['id']} on turtle {job['turtle']}{goal}, {calls[job['id']]}, {job['state']}"
    yield from _drawings(place)
    yield "to look up more:"
    yield f"  `turtles map {' '.join(map(_written, around['reach']))}` draws all of it, and `--list` names each block"
    if around["jobs"]:
        yield f"  `turtles jobs {around['jobs'][0]['id']}` shows all of a job, and `turtles goals` the last goals"


def _now_there(around: dict[str, Any], request: dict[str, Any]) -> str:
    now, then = around["block"], request["block"]
    if now is None:
        return "no turtle has looked there yet"
    is_same = request["is_planned"] or (then is not None and then["name"] == now["name"])
    changed = "" if is_same else ", which is not what the page showed when they wrote"
    seen = f"there now: {_block_itself(now)}, last seen {_day_and_time(around['seen'])}"
    return f"{seen}{changed}, placed by {_placed_by(around['placed_by'])}"


def _placed_by(standing: dict[str, Any]) -> str:
    if standing["turtle"] is None:
        return "no turtle"
    return f"job {standing['job']}" if standing["job"] else f"turtle {standing['turtle']}, with a single command"


def _homes_and_mines(place: list[int], around: dict[str, Any]) -> Iterator[str]:
    if around["base_problem"]:
        yield around["base_problem"]
    for mine in around["mines"]:
        yield f"it is {'in' if place[1] <= mine['top'] else 'above'} the mine {mine['name']}, which goes up to height {mine['top']}"
    homes = [
        f"{_written(home['place'])} ({'free' if home['turtle'] is None else f'turtle {home["turtle"]}'})"
        for home in around["homes"]
    ]
    if homes:
        yield f"the nearest homes of turtles: {', '.join(homes)}"


def _whose_work(work: dict[str, Any], calls: dict[int, str]) -> str:
    turtles = f"turtle {', '.join(map(str, work['turtles']))}"
    if not work["jobs"]:
        return f"single commands to {turtles}"
    last, *others = work["jobs"]
    if work["goal"] is None:
        return f"job {last} on {turtles}, {calls[last]}"
    more = f" and {len(others)} more" if others else ""
    return f"{_goal_itself(work['goal'])}, job {last}{more} on {turtles}"


def _drawings(place: list[int]) -> Iterator[str]:
    """A cut through the place from the south, one from the west, and one from above."""
    x, y, z = place
    far, up = SEEN_FROM_THE_SIDE
    boxes: list[tuple[Place, Place]] = [
        ((x - far, y - up, z), (x + far, y + up, z)),
        ((x, y - up, z - far), (x, y + up, z + far)),
        ((x - SEEN_FROM_ABOVE, y, z - SEEN_FROM_ABOVE), (x + SEEN_FROM_ABOVE, y, z + SEEN_FROM_ABOVE)),
    ]
    there: dict[Place, str] = {}
    for low, high in boxes:
        kinds = _request("GET", f"/map/{'/'.join(map(str, (*low, *high)))}")
        there |= _names_at(kinds) | _turtles_between(low, high)
    there[x, y, z] = SELECTED
    for low, high in boxes:
        title, *rows = drawn(there, low, high)
        yield f"only the layer at {title}"
        yield from rows
    yield ", ".join(kinds_of(there))


def _goal_itself(goal: dict[str, Any]) -> str:
    chosen = f", for turtle {', '.join(map(str, goal['chosen']))}" if goal["chosen"] else ""
    kind = "spare goal" if goal["spare"] else "goal"
    return f"{kind} {goal['id']}, {_call(goal['name'], goal['arguments'])}{chosen}"


def _block_itself(block: dict[str, Any]) -> str:
    return " ".join([block["name"], *([json.dumps(block["state"], sort_keys=True)] if block["state"] else [])])


def _given(arguments: list[str]) -> dict[str, Any]:
    """Splits what comes after the name of a script or a goal into values in order and values by name."""
    options = dict(argument.split("=", 1) for argument in arguments if "=" in argument)
    return {
        "arguments": [_argument(argument) for argument in arguments if "=" not in argument],
        "options": {name: _argument(value) for name, value in options.items()},
    }


def _call(name: str, arguments: dict[str, Any], whole: bool = False) -> str:
    call = " ".join([name, *(f"{name}={json.dumps(value)}" for name, value in arguments.items())])
    return call if whole else _shortened(call, LONGEST_CALL)


def _home_of(turtle: dict[str, Any]) -> str:
    return f"home {_spot(turtle['home'])}" if turtle["home"] else "no home yet"


def _held(slots: list[dict[str, Any] | None]) -> str:
    counts: Counter[str] = Counter()
    for stack in slots:
        if stack is not None:
            counts[stack["name"]] += stack["count"]
    items = ", ".join(f"{count} {name}" for name, count in counts.most_common()) or "nothing"
    return f"holds {items}, {slots.count(None)} slots empty"


def _written(place: list[int]) -> str:
    return " ".join(map(str, place))


def _from_to(corners: list[list[int]]) -> str:
    return " to ".join(map(_written, corners))


def _spot(position: dict[str, Any]) -> str:
    return "{x} {y} {z} {facing}".format(**position)


def _between(bounds: list[list[int]]) -> str:
    low, high = (" ".join(map(str, corner)) for corner in bounds)
    return f"between {low} and {high}"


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


def _shortened(text: str, longest: int) -> str:
    return text if len(text) <= longest else f"{text[:longest]}..."


def _long(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 120:
        return f"{minutes} minutes"
    return f"{minutes // 60} hours" if minutes < 48 * 60 else f"{minutes // (24 * 60)} days"


def _time(seconds: float) -> str:
    then = datetime.fromtimestamp(seconds)
    return f"{then:%H:%M:%S}" if datetime.now() - then < timedelta(days=1) else _day_and_time(seconds)


def _day_and_time(seconds: float) -> str:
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
    except FileNotFoundError, ConnectionError, HTTPException:
        raise NotRunning from None
    if response.status == 404:
        raise Refused("The control server is older than this command, and knows it once it has restarted.")
    if response.status == 500:
        raise Refused("The control server ran into a bug. Its output says which.")
    answer = json.loads(text)
    if response.status != 200:
        raise Refused(answer["error"])
    return answer
