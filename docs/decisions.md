# Decisions

`docs/design.md` says how the system is organized.
This file holds what it leaves out: what Nathan wants, the reasons behind his choices, and the choices still open.
Each entry under Decisions and Rejected is one line, added only after Nathan's yes, and an open choice moves there once he picks.

## What Nathan wants

His requirements, from 2026-12-12:

- Command and coordinate many turtles from a program outside the game, without being logged in to the server.
- Send groups of turtles on mining sessions.
- Have groups of turtles build structures.
- Tell an agent what he wants, and have the agent write what the turtles run, so that nothing depends on an agent while it runs.
- Watch every turtle in a GUI.
- Start from one turtle and have the fleet grow itself: turtles gather resources, craft more turtles, program them, and keep themselves fueled.

The server is a shared club server that stays up for about a month from December 2026.

## Decisions

- The fleet plays as a guest: no cheats, no server settings changed, and only what the pack gives every player.
- Nathan hands the first turtle whatever gets it going fastest.
- Work stays on a single turtle until Nathan is happy with how it is commanded and watched, so that the fleet starts from a turtle whose abilities are known and written down.
- One turtle must do six things before the fleet starts, built in this order: connect and keep its position through a restart, go to a coordinate and come home, dig a tunnel, a strip mine, and an ore vein, manage its inventory and fuel, place blocks from a plan, and craft and smelt.
- The control server runs on this Mac while it is tested, behind a tunnel at a subdomain of Nathan's personal site, and hosting is picked later, a Raspberry Pi or Cloudflare, whichever is easiest.
- The control server does the thinking, since nearly all code then runs and is tested on the Mac, and a turtle stops soon after the connection drops.
- Agents write the scripts and goals, and nothing calls an agent while they run, since Nathan does not want the system spending tokens on its own.
- A job that fails parks its turtle instead of waking an agent, since Nathan chooses when an agent looks.
- Scripts run inside the control server and never in an agent's shell, so there is one place to log, check, and stop.
- Scripts are Python because Nathan likes them apart from the GUI's TypeScript, and the control server is Python because scripts run inside it.
- The GUI only watches and stops for now, so there is one way to command, the command line tool.
- The top layer of work is called a goal, since Nathan found "order" unclear.
- A turtle looks around after every move by default because Nathan wants to see what it sees, and a script turns that off for work such as mining.
- The dig rules stay simple, since the fleet works far from other players' bases and mostly underground.
- Nathan types the position of the first turtle only, since every later turtle must set itself up and join the fleet without him.

## Rejected

- Uploading whole programs that run on a turtle alone for hours, since each would have to save and resume its own state and would plan blind to the other turtles.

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
