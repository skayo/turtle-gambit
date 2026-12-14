from scripts.go_home import go_home
from scripts.go_to import go_to
from server.messages import Place
from server.script import Turtle, carries_on


@carries_on
def scan_from(turtle: Turtle, places: list[Place]) -> None:
    """Scans from each of these places of a mine, and comes home. Where the mine has doors, it digs nothing."""
    for place in places:
        go_to(turtle, *place, look=False, dig=True)
        turtle.scan()
    go_home(turtle)
