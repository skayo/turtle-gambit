# Turtle Gambit

Turtle Gambit is a control server that runs outside Minecraft and drives a fleet of turtles on an All the Mods 10 server.
A turtle is a robot block from the CC: Tweaked mod that moves, digs, places blocks, and crafts.
Each turtle opens a WebSocket to the control server, which sends it commands.
The aim is a fleet that mines, builds, and grows itself from one turtle, by running scripts that AI agents write.

Nothing is built yet.

- `docs/design.md` says how the system is organized.
- `docs/decisions.md` holds the requirements, the reason for each choice, and the choices still open.
- The rest of `docs/` holds what is known about turtles, the connection, replication, and the pack.
- `research/` holds the dated notes behind those docs, with their sources.
