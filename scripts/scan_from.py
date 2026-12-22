from scripts.go_home import go_home
from scripts.go_to import go_to
from server import base
from server.messages import Place
from server.script import Turtle, carries_on


@carries_on
def scan_from(turtle: Turtle, places: list[Place]) -> None:
    """Scans from each of these places, and comes home. It digs only in a mine without doors, and fails if no open way
    leads to a place anywhere else.
    """
    for place in places:
        go_to_scan(turtle, place)
        turtle.scan()
    go_home(turtle)


def go_to_scan(turtle: Turtle, place: Place) -> None:
    # Into a mine and out of it, `go_to` digs only in there, but from one place outside to another, it digs through all.
    known, home = base.load(), turtle.home.place
    is_in_a_mine = any(known.mine_at(home, there) is not None for there in (turtle.position.place, place))
    go_to(turtle, *place, look=False, dig=is_in_a_mine)
