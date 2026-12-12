# How the system is organized

This is the design Nathan settled on 2026-12-12, and none of it is built yet.
The reasons behind each choice are in `docs/decisions.md`.

## The modules

Each module has one folder at the top of the repo, and a small interface that is all its callers need to know.

- **The turtle program**, in `turtle/`, is Lua.
  It runs on a turtle: it takes a command from the control server, runs it, reports the result, and tracks the turtle's own position and facing.
  It decides nothing.
  An installer, a small Lua file, downloads it onto a turtle.
- **The control server**, in `server/`, is Python.
  It does all the thinking: it holds every turtle's connection, runs the jobs, hands idle turtles jobs from the goals, and checks every command before sending it.
- **Scripts**, in `scripts/`, and **goals**, in `goals/`, are Python.
  Agents write them, and the control server runs them.
- **The command line tool**, in `cli/`, is Python.
  Nathan and agents command through it: send one command, start a job, set a goal, read a turtle's state, stop.
- **The GUI**, in `gui/`, is TypeScript.
  It is a web page the control server serves, for watching and stopping.
  It shows a 3D map of every block seen, as plain colored cubes, and for the turtle Nathan clicks, where it is, what it has done, what it holds, its status, and what it sees around it.

## The four layers of work

- A **command** is one turtle action, such as forward, dig, or inspect.
- A **script** is a function an agent writes for one turtle, such as "dig a tunnel 20 long", and scripts call each other.
- A **job** is one script running on one turtle.
  A turtle runs one job at a time and queues the rest.
- A **goal** produces jobs, such as "strip mine this area", and the control server hands an idle turtle the next job from it.

Scripts and goals always run inside the control server, with no agent in the loop.

## What the control server keeps

- **State**: each turtle's position, facing, fuel, inventory, and job.
- **The map**: every block any turtle has seen.
- **The log**: every command and its result.

The GUI and the command line tool read all three.
A turtle looks at the blocks in front, above, and below after every move, which feeds the map, unless a script turns that off for speed.

## The check

Every command passes the check before the control server sends it.
The check sits between a script and the turtle, so no script can skip it, and it holds three things:

- **The dig rules** name the blocks no turtle breaks, such as chests and other turtles.
- **The fuel rule** keeps enough fuel in a turtle to get home.
- **The stop switch** halts a turtle at once, from the GUI or the command line tool.

## When a job fails

The script handles what it can.
Otherwise the turtle parks, its status says why, and the GUI shows that it needs help.
The control server never starts an agent.

## Position

Nathan types the first turtle's position and facing once.
The turtle program tracks them from there and saves them after every move and turn.
Every later turtle gets its position and facing from its parent.
