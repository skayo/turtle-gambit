# Turtle Gambit

A control server outside Minecraft drives a fleet of CC: Tweaked turtles on an All the Mods 10 server.
Each turtle runs the turtle program, written in Lua, which opens a WebSocket to the control server.
`docs/design.md` says what is built so far.

Read the doc for the moment you are in, before you act:

- Before you have turtles do something in the game, read `docs/jobs.md`, which is enough unless a step is missing.
- When work in the game takes more than one job, run it as a loop whose subagents command the turtles, and read `docs/orchestrate.md` before you start, hand turtles to a subagent, or take a turtle that another project has.
- Before you write or move code, read `docs/design.md`, which names the modules and the four layers of work: command, script, job, and goal.
- Before you write or change a script for a turtle, read `docs/scripts.md`.
- Before you write or change a goal, read `docs/goals.md`.
- Before you write Lua for a turtle, read `docs/turtle.md`.
- Before you work on the connection between a turtle and the control server, read `docs/connection.md`.
- Before you call a change to the turtle program or the control server done, read `docs/testing.md`, which says how to try it on real turtles without anyone in the game.
- Before you work on where turtles keep items or get them from, read `docs/storage.md`.
- Before you work on a turtle making another turtle, read `docs/replication.md`.
- Before you pick where to mine, or rely on chunk loading, claims, an Advanced Peripherals upgrade, or any other mod, read `docs/pack.md`.
- Before you suggest, plan, or revisit a design choice, read `docs/decisions.md`.
- When you doubt a fact in `docs/`, or a doc points there, read its source in `research/`.
  Those notes are dated and never updated.

The facts in `docs/` were read from source code and config on 2026-12-12 and 2026-12-13, and only those that say so have been tested in the game.
The design depends on each fact marked **untested**, so test it in the game before you build on it.

This repo is public, so write every file and commit message for a stranger to read.
Keep a doc to facts about the system: what it does, what limits it, and the reason for each choice.
Leave out who on the project decided or asked for something, private addresses and tokens, paths on one computer, and notes on how the work was done.
Describe other people's projects fairly, and paraphrase a quote that holds a typo.
