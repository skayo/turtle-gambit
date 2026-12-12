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
- Nathan commands turtles by telling an agent what he wants, and the agent writes the script, runs the logic, and sends the commands.
- A GUI lets Nathan watch every turtle, and clicking one shows where it is, what it has done, what it holds, its status, and what it sees around it.
- The control server does the thinking, and a turtle only runs the commands the control server sends it.
- With nobody driving, the control server keeps handing out work toward standing orders.
- Work stays on a single turtle until Nathan is happy with how it is commanded and watched, and the fleet comes after that.
- The system runs with no agent in the loop: agents write the scripts, and the control server runs them.
- Scripts always run inside the control server, and the command line only starts one or sends a single command.
- A turtle looks at the blocks around it after every move by default, and a script can turn that off for speed.
- Rules that keep a turtle from digging certain blocks are part of the system and stay simple, since the fleet works far from other players' bases.
- The control server is reached through a tunnel at a subdomain of Nathan's personal site.
- Nathan types the position and facing of the first turtle only, and every later turtle gets its own from its parent.
- The control server never starts an agent on its own: a job that fails parks its turtle and shows in the GUI, and Nathan chooses when an agent looks.
- The GUI is for watching and stopping for now, and commanding goes through the command line.
- The control server organizes work in four layers: a command is one turtle action, a script is a function an agent writes for one turtle, a job is one script running on one turtle, and a goal produces jobs, which the control server hands to idle turtles.
- Before the fleet starts, one turtle must do six things, built in this order: connect and keep its position through a restart, go to a coordinate and come home, dig a tunnel, a strip mine and an ore vein, manage its inventory and fuel, place blocks from a plan, and craft and smelt.
- The repo has one flat folder per part: `turtle/`, `server/`, `scripts/`, `goals/`, `cli/`, `gui/`, `docs/`, and `research/`.
- The map is 3D, with plain colored cubes first.

## Rejected

- Uploading whole programs that run on a turtle alone for hours, since each would have to save and resume its own state and would plan blind to the other turtles.

## Open choices, for one turtle

1. **The stack.**
   Nathan leans toward Python for the scripts.
   Scripts run inside the control server, so the pick is Python for the control server, scripts, goals, and command line, with TypeScript only for the GUI.

## Open choices, for the fleet

1. **How the fleet stays loaded while Nathan is offline.**
   The options are under "Chunk loading" in `docs/pack.md`, and a server setting is not one of them.

   Pick: a Chunk Controller on each turtle that leaves the base, once a test in the game confirms it works on the server.
2. **How large the fleet may grow.**

   Pick: 4 turtles until one replication has run from start to finish under watch.
3. **Where the control server runs once the Mac is not enough.**
   - A Raspberry Pi behind the same tunnel: the same program, no new cost.
   - Cloudflare Workers with a Durable Object: 5 dollars a month, with code written for that platform and memory that resets when idle.

## Worth reading before building

- [runi95/turtle-control-panel](https://github.com/runi95/turtle-control-panel) is the most developed control server: TypeScript, SQLite, path finding, and a 3D map.
- [exa-byte/CCTurtleRemoteController](https://github.com/exa-byte/CCTurtleRemoteController) has the turtle own its position and save it after every move.
- [Jumbub/replicating-robots](https://github.com/Jumbub/replicating-robots) replicates from raw resources inside the game, furnace routine included.
- [west3436/claudecraft](https://github.com/west3436/claudecraft) and [pants-the-person/cc-mcp](https://github.com/pants-the-person/cc-mcp) show tool lists for a language model.

What each one does and where it failed is in `research/prior-art-and-network.md`.
