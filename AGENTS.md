# Turtle Gambit

A control server outside Minecraft drives a fleet of CC: Tweaked turtles on an All the Mods 10 server.
Each turtle reaches it over a WebSocket opened by the turtle program, the Lua program that runs on the turtle.
Nothing is built yet.

Read the doc for the moment you are in, before you act:

- Before you write or move code, read `docs/design.md`, which names the modules and the four layers of work: command, script, job, and goal.
- Before you write Lua for a turtle, read `docs/turtle.md`.
- Before you touch the connection between a turtle and the control server, read `docs/connection.md`.
- Before you work on a turtle making another turtle, read `docs/replication.md`.
- Before you rely on chunk loading, claims, an Advanced Peripherals upgrade, or any other mod, read `docs/pack.md`.
- Before you suggest, plan, or revisit a design choice, read `docs/decisions.md`.
- When a fact in `docs/` is in doubt, find its source line in `research/`, whose dated notes are never updated and otherwise stay out of context.

The facts in `docs/` were read from source code and config on 2026-12-12, and none has run in the game.
A fact marked **untested** is one a design leans on, so try it in the game before you build on it.
