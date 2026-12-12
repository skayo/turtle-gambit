# Turtle Gambit

A control server outside Minecraft drives a fleet of CC: Tweaked turtles on an All the Mods 10 server.
Each turtle reaches it over a WebSocket opened by the turtle program, the Lua program that runs on the turtle.
Nothing is built yet.

Work is organized in four layers: a goal produces jobs, a job is one script running on one turtle, a script is a function an agent writes for one turtle, and a command is one turtle action.
The control server, scripts, goals, and command line are Python, the GUI is TypeScript, and the turtle program is Lua.

Read the doc for the moment you are in, before you act:

- Before you write Lua for a turtle, read `docs/turtle.md`.
- Before you touch the connection between a turtle and the control server, read `docs/connection.md`.
- Before you work on a turtle making another turtle, read `docs/replication.md`.
- Before you rely on chunk loading, claims, an Advanced Peripherals upgrade, or any other mod, read `docs/pack.md`.
- Before you suggest, plan, or revisit a design choice, read `docs/decisions.md`.
- When a fact in `docs/` is in doubt, find its source line in `research/`, which holds dated snapshots that otherwise stay out of context.

The facts in `docs/` were read from source code and config on 2026-12-12, and none has run in the game.
A fact marked **untested** is one a design leans on, so try it in the game before you build on it.
