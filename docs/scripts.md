# Writing a script

A script is a Python function that works one turtle, in a file of the same name in `scripts/`.

```python
# scripts/climb.py
from scripts.go_home import go_home
from server.script import Turtle


def climb(turtle: Turtle, height: int) -> None:
    """Climbs straight up as far as it can, and comes home."""
    for _ in range(height):
        if turtle.detectUp():
            break
        turtle.up()
    go_home(turtle)
```

`turtles run 5 climb 20` starts it as a job on turtle 5, and `--wait` waits until the job ends.
The values on the command line go to the parameters after the turtle, in order or by name, as in `height=20`.
Give every parameter a type, so that a wrong value is refused before the job starts.

## What a call does

`Turtle` in `server/script.py` lists the calls.
Each is one command, and returns once the turtle is done.

- **A call that fails** raises `CommandFailed`.
  Unless the script catches it, the job ends there, the turtle parks, and its status shows the reason.
  Three kinds of it are worth catching: `Blocked` for a move into something, `CannotDig` for a block that no turtle digs or that the game keeps from breaking, and `InventoryFull` for a dig without an empty slot.
- **A script that cannot go on** raises `ScriptFailed`, with a reason that tells a person what is wrong.
- **While the turtle is stopped**, a call waits until someone resumes the turtle.
- **When the job is cancelled**, the script is interrupted where it is, and its `finally` blocks still run.

## Going places

Call `go_to` and `go_home` to get anywhere without digging.
They go around what is in the way, refuse a trip that takes too much fuel, and give up when no way leads to the place.
Before giving up, they go and see whether the blocks on the map are still there.

## Digging

- `dig_step(turtle, "up")` takes one step up, down, or forward, and digs what is in the way, even when gravel keeps falling into the gap.
- `go_to(turtle, x, y, z, dig=True)` goes straight through whatever it may dig, and around the rest.
  Use it underground only, since above ground it would cut through trees and buildings.
- `tunnel(turtle, length)` digs straight ahead and comes home.
- `vein(turtle)` digs the ore that touches the turtle and all ore that touches that, and comes back to where it started.
  It follows ore from face to face only.
  In a simulation with the pack's ore settings, that found 98% or more of a vein of 10 blocks and up, and 75% of the smallest ones.

## The map

- `turtle.map.at((x, y, z))` is the block last seen there, which is `minecraft:air` for open space, or `None` where no turtle has looked.
  Someone can have changed it since.
- After a move, the blocks in front, above, and below are already on the map, so read them there instead of calling `inspect`, which takes another command.
  The same goes for the block that is there after a dig, such as gravel that fell into the gap.
- `with turtle.not_looking():` skips that look.
  On the pack's server, a trip of 12 moves then took 4.9 seconds instead of 7.8, and the map learned only where the turtle went.

## Changing and testing one

- The control server reads a script anew for every job, together with the scripts it calls.
  A change to anything in `server/` takes a restart, which fails the jobs that are running.
- Run a new script on the private Minecraft server first, as `docs/testing.md` says.
- This repo is public, so keep a script that holds something private, such as where a base is, in `~/.turtle-gambit/scripts/`.
  It runs the same from there.
