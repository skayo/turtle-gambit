# Decisions

Each entry under Decisions and Rejected is one line, added only after Nathan's yes.
An open choice moves there once he picks.

## Goals

Nathan's requirements, from 2026-12-12:

- Command and coordinate many turtles from a program outside the game, without being logged in to the server.
- Send groups of turtles on mining sessions.
- Have groups of turtles build structures.
- See and command the turtles through an interface.
- Let AI agents give turtles tasks, write programs for them, and command them directly.
- Start from one turtle and have the fleet grow itself: turtles gather resources, craft more turtles, program them, and keep themselves fueled.

The server is a shared club server that stays up for about a month from December 2026.

## Decisions

- The fleet plays as a guest: no cheats, no server settings changed, and only what the pack gives every player.
- Nathan hands the first turtle whatever gets it going fastest.
- The control server runs on this Mac while it is tested, and hosting is picked later, a Raspberry Pi or Cloudflare, whichever is easiest.
- The stack is picked after the system design is settled: how turtles are controlled, how programs reach them, and how Nathan uses the whole system.

## Rejected

None yet.

## Open choices

Each pick is a recommendation, not a decision.

1. **How the control server gives a turtle work.**
   - Lua text that the turtle runs on arrival, one step per message, as eight of nine existing projects do.
   - A fixed list of actions.
   - Jobs: a job is a Lua program with an ID and a time limit, which the turtle program runs in a protected call beside a small library for moving, tracking position, and digging safely.

   Pick: jobs, since AI agents can then write programs, a turtle keeps working through a dropped connection, and every job ends in a result, an error, or a timeout.
2. **How a turtle knows where it is.**
   - GPS hosts: four computers with modems in a loaded chunk, and a modem on every turtle.
   - The turtle program tracks itself: Nathan types the first turtle's coordinates and facing once, the program saves them after every move and turn, and each child gets its position from its parent.

   Pick: the turtle program tracks itself, since that needs no extra blocks or upgrade slot, and existing projects drift when the control server does the tracking.
3. **How the fleet stays loaded while Nathan is offline.**
   The options are under "Chunk loading" in `docs/pack.md`, and a server setting is not one of them.

   Pick: a Chunk Controller on each turtle that leaves the base, once a test in the game confirms it works on the server.
4. **How AI agents reach the fleet.**
   - A Model Context Protocol server inside the control server, with a closed list of tools: list turtles, read a turtle, read the map, start a job, cancel a job, approve a new turtle, and stop everything.
   - A command line tool.

   Pick: the Model Context Protocol server, since Claude Code and Codex both support it and the existing model driven projects settled on a closed list.
5. **How large the fleet may grow.**

   Pick: 4 turtles until one replication has run from start to finish under watch.
6. **Which host name the tunnel to this Mac uses.**
   A Cloudflare named tunnel needs a domain held at Cloudflare, and every turtle stores the address.
7. **Where the control server runs once the Mac is not enough.**
   - A Raspberry Pi behind the same tunnel: the same program, no new cost.
   - Cloudflare Workers with a Durable Object: 5 dollars a month, with code written for that platform and memory that resets when idle.

## Waiting on Nathan

1. Whether a turtle on the server can open a WebSocket at all, which one line typed into the turtle shows.
2. Which FTB Teams team he is on, and whether a teammate is usually online.

## Worth reading before building

- [runi95/turtle-control-panel](https://github.com/runi95/turtle-control-panel) is the most developed control server: TypeScript, SQLite, path finding, and a 3D map.
- [exa-byte/CCTurtleRemoteController](https://github.com/exa-byte/CCTurtleRemoteController) has the turtle own its position and save it after every move.
- [Jumbub/replicating-robots](https://github.com/Jumbub/replicating-robots) replicates from raw resources inside the game, furnace routine included.
- [west3436/claudecraft](https://github.com/west3436/claudecraft) and [pants-the-person/cc-mcp](https://github.com/pants-the-person/cc-mcp) show tool lists for a language model.

What each one does and where it failed is in `research/prior-art-and-network.md`.
