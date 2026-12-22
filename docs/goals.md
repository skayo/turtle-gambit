# Writing a goal

A goal is a Python function that names the jobs that are still left, in a file of the same name in `goals/`.
Read `docs/scripts.md` first, since a goal hands out scripts.

```python
# goals/look_around.py
from collections.abc import Iterator

from scripts.go_home import go_home
from scripts.go_to import go_to
from server.goals import NextJob, job
from server.script import Turtle


def look_around(turtle: Turtle, y: int) -> Iterator[NextJob]:
    """Looks at four places around home from a height, and brings the turtle back."""
    x, _, z = turtle.home.place
    for place in [(x + 20, y, z), (x, y, z + 20), (x - 20, y, z), (x, y, z - 20)]:
        if turtle.map.at(place) is None:
            yield job(go_to, *place)
    if turtle.position != turtle.home:
        yield job(go_home)
```

`turtles goal look_around 90` sets it, `turtles goals` shows how far each goal is, and `turtles drop 3` ends goal 3.
With `--turtles 7 8` at the end, only those two get its jobs, and with `--spare`, turtles do them only when no other goal has any.
`job` takes the script, and then the values for its parameters after the turtle.

`turtles goal look_around 90 --preview` only shows on the GUI's map what its jobs would do, as far as their scripts tell that.
The same line without `--preview` sets it, and `turtles hide look_around` takes it off the map.

## What happens to it

- Whenever a turtle is idle, the control server runs the function for that turtle and starts the first job it names that no turtle is on.
  So several turtles can share a goal.
- The goal is done once it names no job for any idle turtle, none of its jobs is running, and no turtle left one of its jobs unfinished.
- The function runs anew each time, and nothing tells it which jobs are done.
  It has to find out what is left from what it can see, such as `turtle.map`, `turtle.position`, `turtle.fuel`, and `turtle.slots`.
  So name a job only while its work is not visible there yet.
  A goal that names the job its turtle has just done would go on forever, so the control server waits 5 minutes before it gives that job again, and `turtles goals` says so.
  It doesn't wait once the goal has named all that is left without that job, as `goals/watch.py` does until a place is due again.
- A goal that has no job right now and is not done either raises `Waiting`, as in `raise Waiting("for the trees to grow")`.
  The control server then asks it again every second, and `turtles goals` says what it waits for.
  If the goal takes long to find that out, have it say when to ask again, as in `raise Waiting("for new ore on the map", seconds=60)`.
  One that always ends that way, such as `goals/tree_farm.py` or `goals/watch.py`, goes on until `turtles drop`.
- `turtle.must_carry("pickaxe")` at its start keeps a goal to the turtles with such a tool.
  Without that, a mine would also send the turtle that cuts trees, which is refused to dig stone and then waits for a person.
- It only names jobs, so a call that commands the turtle, such as `turtle.forward()`, fails.
- It has 20 seconds to name a job, and after a longer one it rests for a minute.
  All jobs and goals share one processor core, so it takes several times as long while others compute too.
  So first ask the map one question that rules out most of the work, as `mine_from_doors` does with the ores of the whole mine, and then read only around what is left.
- Of several goals, the one that was set first gives out its jobs first.
  A spare goal, which is one set with `--spare`, comes after all that are not, however old it is.
  So a turtle gets one of its jobs, or a second try of one, only when every other goal has just been asked and gave it none.
  A goal that waits, that takes a tool the turtle lacks, or that took too long to name a job gives none.
  Once a turtle is on a spare goal's job, it finishes that before it goes to another goal.
- While it is under way, the GUI outlines on its map what it has left.
  To find that out, the control server runs the function to its end whenever one of its jobs starts or ends.
  It does so for each turtle in turn and loads the goal once for all of them, so a slow answer that is the same for several turtles can be kept in a variable of the file, as `doors_with_ore` in `scripts/mine_from_door.py` does.
  Such an answer may only decide which job is named: the job reads the map itself before it digs.

## Dividing work between turtles

- Name one job for each part of the work, and every idle turtle takes the next part that no other one is on.
  `goals/quarry.py` does that with a mine, whose `parts()` are areas side by side.
- Make each part worth several loads, since a script with `@in_trips` goes home at its end.
- Let a job's arguments say where it works, such as the corners and the height of what it digs, so that `turtles list` and the GUI can show that.

## When something goes wrong

- **A job that fails** goes to the same turtle once more.
  If it fails again, it parks the turtle, and no goal gives that turtle a job until `turtles resume`, not even one that is set later.
  A person can still run jobs on it.
  The job stays with that turtle until then, so that a job nobody can do does not park one turtle after another.
  `turtles goals` lists the failures of each goal that is under way, even when the second try worked, and `turtles jobs --failed` those of all.
- **A job that a person cancels** parks its turtle right away.
- **A job that is cut off**, because its turtle lost its connection or the control server stopped, parks nothing.
  As soon as the turtle is back, it goes on with that job, unless another turtle took it over.
- **A job that waited 10 minutes for the player** to come closer ends as cancelled and parks nothing.
  No turtle gets it again until the player is close enough, as `docs/design.md` says.
- **A bug in the goal** shows in `turtles goals`.
  The control server keeps trying, so the goal carries on once its file is fixed.

## Testing one

`tests/test_in_minecraft.py` has a goal that a real turtle reaches on the private Minecraft server, and `docs/testing.md` says how to run it.
Keep a goal that holds something private, such as where a base is, in `~/.turtle-gambit/goals/`.
