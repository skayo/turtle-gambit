# Decisions

`docs/design.md` says how the system is organized.
This file holds the requirements, the reason for each choice, and the choices still open.
Each entry under Decisions and Rejected is one line, added only once it is approved, and an open choice moves there when it is settled.

## Requirements

As of 2026-12-12, the system must:

- Command and coordinate many turtles from a program outside the game, without anyone logged in to the Minecraft server.
- Send groups of turtles on mining sessions.
- Have groups of turtles build structures.
- Run scripts and goals that an agent writes when asked, and need no agent while they run.
- Show every turtle in a GUI.
- Grow the fleet from one turtle: turtles gather resources, craft more turtles, program them, and keep themselves fueled.

The Minecraft server is a shared club server that stays up for about a month from December 2026.

## Build order

One turtle must do six things before the fleet starts, built in this order:

1. Connect, and keep its position through a restart.
2. Go to a coordinate and come home.
3. Dig a tunnel, a strip mine, and an ore vein.
4. Manage its inventory and fuel.
5. Place blocks from a plan.
6. Craft and smelt.

Work stays on a single turtle until the way it is commanded and watched is approved, so that the fleet starts from a turtle whose abilities are known and written down.

## Decisions

- The fleet is a guest on the Minecraft server: it uses no cheats, changes no server settings, and uses only what the pack gives every player.
- The dig rules stay simple, since the fleet works far from other players' bases and mostly underground.
- The first turtle is handed whatever items get it going fastest.
- Only the first turtle's position is typed in by hand, since every later turtle must set itself up and join the fleet without help.
- The control server runs on a Mac while it is tested, behind a tunnel at a subdomain of an existing personal site.
- The control server makes the decisions and a turtle only runs commands, so that nearly all code runs and is tested on the Mac, and a turtle stops soon after its connection drops.
- Agents write the scripts and goals, and nothing calls an agent while they run, so the system never spends tokens on its own.
- A command names one function of the turtle API instead of carrying Lua code, so that the control server can read every command and refuse it.
- A turtle keeps its position in its label, since Minecraft saves the label together with the turtle, at the cost of naming turtles in the game.
- Scripts run inside the control server and never in an agent's shell, so there is one place to log, check, and stop what they do.
- Scripts are Python to keep them apart from the GUI's TypeScript, and the control server is Python because scripts run inside it.
- Each call in a script is one command, spelled as the mod's docs spell it, and a call that fails ends the script unless the script handles it.
- Resuming a stopped turtle carries on with its job, so that stopping one to look at it loses no work, and `turtles cancel` ends a job for good.
- Turtles that mine leave their tunnels open behind them, since filling them in costs time and stone.
- A new job is built from parts that other jobs already use, so that only its new step has to be written.
- A job that fails parks its turtle instead of starting an agent, so that a person chooses when an agent looks at it.
- An agent that a person started to run the fleet in a loop may resume a turtle whose job failed once it has fixed the cause, so that the turtle doesn't wait for a person, but never one that a person stopped.
- Work in the game that takes more than one job runs as a loop by default, in which one agent plans and checks and its subagents command the turtles.
- The fleet may grow to 24 turtles, three times the 8 that it had on 2026-12-21.
- The top layer of work is called a goal, since the name "order" was unclear.
- A goal names the jobs that are left each time a turtle is idle, instead of listing all of them once for the control server to tick off, so that it can react to what changes, such as low fuel.
- A goal can be spare, so that work that hardly ever runs out fills gaps instead of going first once it is the oldest.
- A goal's job that fails gets one more try, and if it fails again, its turtle gets no job from a goal until someone resumes it, while one that lost its connection carries on by itself.
- Every failed job stays on record, even when its second try works.
- For now the GUI only watches, stops, and resumes turtles, and passes a person's answers on to an agent, so that the command line tool is the one way to command them.
- A request from the page only informs an agent, and never starts a turtle.
- What is known about a place is looked up when a request is read, not when it is sent, so that it is not out of date.
- The map stays up to date through a spare turtle's scans, since a large placed scanner could freeze the game.
- One button in the GUI both stops and resumes a turtle, so that a stop is undone with a second click in the same place.
- The GUI follows the control server through a WebSocket, so that the stop button works however many tabs are open, since a browser allows one address six requests at a time and an event stream would hold one for each tab.
- The map draws blocks with the game's own textures, so that a player knows each one at a glance.
- It looks like Minecraft's spectator mode with a shader pack, with shadows, a sea that mirrors, and a glow around lamps, since that looks better than the game alone and still draws fast.
- No look may make an ore or a turtle harder to find, so a mine gets neither sun nor shade, and a place without light is hardly darker than one with it.
- Ore in a tunnel's ceiling shows only from below, as it does in spectator mode.
- The dark walls where no turtle has looked are solid, so that a tunnel looks like one from inside, as rock does in spectator mode.
- A turtle's height stands beside its name on the map, so that one look tells which of a mine's levels it is on.
- The map shows what a job has left to dig or place, so that a person sees where a turtle is going before it gets there.
- What is left to dig is tinted instead of only outlined, so that the map also shows how much of it is done.
- Blocks that are not placed yet are blue instead of in their own colors, so that nobody takes them for placed ones.
- What a goal has left after its jobs under way is only outlined, so that the jobs at hand stand out.
- A job or a goal can be shown on the map before it starts, so that a wrong place is caught before any block moves.
- Clicking a turtle opens a copy of the screen it has in the game, so that the page matches the map and a player already knows how to read it.
- A list on the map shows every turtle with what it is doing, so that one look tells which one needs help, whichever one the map follows.
- The six blocks around a turtle lie in a crafting grid seen from above, so that each one's place says which side it is on.
- The textures and fonts belong to Mojang and the mods' authors, so each person builds them from their own Minecraft install and git ignores them.
- A turtle looks around after every move by default, so that the GUI can show what it sees, and a script can turn this off for work such as mining.
- Every turtle refuels with lava from a cauldron at its own home, so that coming home is all it takes.
- One Refined Storage system holds everything, so that turtles and people find any item in it by its name, and it grows by adding drives.
- Lava powers that system for now, since there is already a source of it that never runs out.
- A plan is the structure file that the mod Create saves, so that designs made in the game, downloaded ones, and later ones from the GUI share one format.

## Rejected

- Views of the map that shrink or cut away the blocks in the way, since the map is meant to look like spectator mode.
- Dimming the levels of a mine that the turtle is not on, for the same reason.
- Uploading whole programs that run on a turtle alone for hours, since each would have to save and resume its own state, and would plan without knowing what the other turtles are doing.
- A simulated turtle for testing scripts, since the private Minecraft server runs them on real ones.

## Open choices for the fleet

1. **How the fleet's chunks stay loaded while the turtles' owner is offline.**
   The options are under "Chunk loading" in `docs/pack.md`, apart from the server settings, since the fleet changes none.

   Recommendation: a Chunk Controller on each turtle that leaves the base, once a test in the game confirms that it works on the server.
2. **Where the control server runs once the Mac is not enough.**
   Whichever of these is easiest:
   - A Raspberry Pi behind the same tunnel, which runs the same program at no new cost.
   - Cloudflare Workers with a Durable Object, which costs 5 dollars a month, needs code written for that platform, and loses what is in memory when idle.
3. **How the lava gets to the cauldron at each home.**
   "Lava as fuel" in `docs/pack.md` describes an Extractor, which makes enough for nine turtles that mine, and fills only what is right below it.
   Either each home has one of its own above its cauldron, or a single one feeds all of them, if something can carry its lava there.

   Recommendation: one for each home, since that is known to work and needs no pipes.
4. **What a turtle carries to use the storage without going home.**
   "Supply lines" in `docs/pack.md` compares a linked barrel with an ender chest.
   Either one only passes items to the storage system and back.

   Recommendation: a linked barrel, since it takes 2 blaze rods and an ender chest takes 4.

## Projects worth reading before building

- [runi95/turtle-control-panel](https://github.com/runi95/turtle-control-panel) is the most developed control server, with TypeScript, SQLite, path finding, and a 3D map.
- [exa-byte/CCTurtleRemoteController](https://github.com/exa-byte/CCTurtleRemoteController) has each turtle track its own position and save it after every move.
- [Jumbub/replicating-robots](https://github.com/Jumbub/replicating-robots) makes turtles from raw resources inside the game, smelting included.
- [west3436/claudecraft](https://github.com/west3436/claudecraft) and [pants-the-person/cc-mcp](https://github.com/pants-the-person/cc-mcp) show which tools a language model can be given to drive turtles.

What each one does, and the problems it ran into, are in `research/prior-art-and-network.md`.
