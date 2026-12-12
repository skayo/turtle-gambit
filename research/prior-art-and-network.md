# Prior art and network path for a turtle fleet hub

Researched 2026-12-12.
Every state below was read on that date.
Repositories were cloned without credentials into `/private/tmp/claude-501/s/927867156173/scratchpad/prior-art/`, one folder each, and nothing from them was run.
Line numbers refer to the commit named beside each repository.

## What most affects the design

1. Eight of the nine turtle control hubs in section 1 whose turtle programs I read send Lua source text to the turtle, which runs it with `loadstring` or `load`.
   `AlicornLunaa/rusty_turtles` is the one that restricts the turtle to a fixed table of named actions.
   The two agent bridges in section 3, cc-mcp and computercraft-live-mcp, also run Lua text.
2. The command functions of turtle-gambit and turtle-control-panel have no timeout, and a search for timeout words in five other hubs found none on a sent command.
   A turtle that drops mid command leaves a promise that never settles, and in turtle-gambit that stalls one queue shared by all turtles.
3. Most of these hubs track position by dead reckoning on the hub, and their issue lists and README files report it drifting.
   The designs that guard against drift save position on the turtle after each move, or ask GPS on connect.
4. Each implementation I found that programs a child turtle uses a floppy disk: turtle-gambit, turtle-control, CCTurtleRemoteController, turtle-overhaul, turtle-control-panel's manual steps, Inksaver's script, turtlogenesis, the 140er turtle factory, and Mastermine.
   The program must be copied onto the child's own disk, the floppy has a size limit, and the hub address inside the program must stay valid.
5. The programs I found that gather raw resources and build a turtle all run inside the game with no outside hub: Inksaver (2014, rewritten 2018), Jumbub (2021), the turtlogenesis script, and za3k (2025).
   The outside hubs that offer replication (turtle-gambit, CCTurtleRemoteController, turtle-overhaul) place a turtle item that a player supplied.
6. Reported time for one unattended replication run is between 2 hours 50 minutes and 12 hours, from forum and blog posts.
7. The projects that let a language model drive turtles give it a short list of tools, run long jobs as local programs on the turtle, and put risky actions behind a player's confirmation.
8. CC: Tweaked blocks private and carrier NAT address ranges by default, and its default WebSocket message limit is 131072 bytes.
   That is smaller than every message size limit the vendors state below, so it is the one the protocol must respect.
9. A Cloudflare named tunnel is the best documented fit for a hub on a laptop: free, stable hostname, WebSockets supported.
   It cannot serve while the laptop sleeps, since `cloudflared` must be running.
   A hub on Cloudflare Workers with a Durable Object keeps the turtles connected while the laptop sleeps.

## 1. Outside programs that control turtles

### How I searched

I ran unauthenticated GitHub repository searches (top 20 to 25 results per query) for turtle remote control, WebSocket, swarm, replication, and model related terms, plus web searches.
The search is not exhaustive.
Stars and push dates come from the GitHub search API.

### ottomated/turtle-gambit

https://github.com/ottomated/turtle-gambit, commit `bb266c2237`, 3 commits, last 2020-11-25, 248 stars, described by its author as "[OLD] code to connect to minecraft turtles".

- **Hub.** TypeScript on Node, the `ws` library on port 5757 (`src/index.ts:9`), a Next.js page shown through `carlo`, a Chrome app shell.
- **Wire protocol.** The hub sends `{type: 'eval', function: 'return <lua>', nonce}` (`src/turtle.ts:87`).
  The turtle runs it with `loadstring` and replies `{data, nonce}` (`turtle/startup.lua:614`).
  Two more message types run a fixed routine on the turtle: `mitosis` and `mine` (`turtle/startup.lua:617` and `:626`).
- **Position.** Dead reckoning on the hub, starting from `[0, 0, 0, 0]` for a turtle it has not seen (`src/world.ts:19` to `:24`, `src/turtle.ts:186` to `:215`).
  There is no GPS call in the repository.
  Position is saved per computer ID in `world.json` through `node-json-db` (`src/world.ts:9`, `:16`).
- **World.** After each move the hub asks the turtle to inspect forward, up, and down, and stores the blocks keyed `x,y,z` (`src/turtle.ts:217` to `:223`, `src/world.ts:26` to `:37`).
- **User interface.** A 3D view of every block seen, coloured by a hash of the block name, turtle models, a hover tooltip with the block name, a 16 slot inventory, a fuel gauge, and buttons for dig, place, suck, drop, craft, refuel, refresh, "Undergo Mitosis", "Run Command", and "Mine Tunnel" (`frontend/components/World.tsx:250`, `frontend/components/Turtle.tsx:122` to `:159`).
- **Reconnects.** The turtle wraps its socket loop in `pcall`, sleeps 5 seconds, and connects again (`turtle/startup.lua:637` to `:648`).
  The hub deletes the turtle on close and builds a new object on the next connection, restoring position from `world.json` (`src/index.ts:54`, `src/turtle.ts:58`).
- **What went wrong or was left.**
  - `exec` has no timeout and no reject path (`src/turtle.ts:84` to `:105`), and all turtles share one queue with `concurrency: 1` (`src/index.ts:15`, `:31`).
  - The eval branch calls `func()` with no `pcall` (`turtle/startup.lua:615`), so a Lua error leaves the socket loop without a reply for that nonce.
    The turtle then opens a new connection 5 seconds later, and the close call at `turtle/startup.lua:633` is skipped for the old one.
  - The hub address is hard coded: `http.websocket("ws://ottomated.net:43509")` (`turtle/startup.lua:598`).
    The README lists "Don't use ngrok" under "BEFORE RELEASE" (`README.md:41`).
    Issue 55 reports the cause: "Everytime you open ngrok you will need to update it. As Ngrok will reset to a new URL everytime." (https://github.com/ottomated/turtle-gambit/issues/55)
  - The child's program lives only on the floppy.
    `undergoMitosis` places a disk drive, drops the floppy in, places the new turtle above it, turns it on, then takes the floppy and drive back (`turtle/startup.lua:503` to `:533`), and nothing copies the file to the child.
    Issue 17: "i can see that the turtle turns on breifly running the code, but then it seems to be completely erased when the original turtle breaks the drive block?" (https://github.com/ottomated/turtle-gambit/issues/17)
  - Same issue, on position: "a lack of accurate coords from the turtles, resulting in them all appearing on top of one another when multiple run at once".
  - The README marks "Pathfinding?" and "Interface with peripherals?" as not done (`README.md:11`, `:15`).
  - `/usr/bin/grep` for `token`, `authoriz`, `password`, `secret`, and `api key` in `src/` and `turtle/startup.lua` returned no lines, so I found no authentication.

### PrintedScript/turtle-control

https://github.com/PrintedScript/turtle-control, commit `bc73fc50d6`, last 2023-06-19, a fork of turtle-gambit.

- It keeps the Lua eval protocol (`turtle/startup.lua:627`).
- It copies the floppy program onto the child: `if fs.exists("/disk/startup") then if not fs.exists("/startup") then fs.copy("/disk/startup", "/startup")` (`turtle/startup.lua:502` to `:504`).
- It adds `gps.locate(5)` (`turtle/startup.lua:541`).
- Its README calls replication "still a bit messy and not currently supported", and its open list includes "Some sort of authentication for the control panel?" and "Change the database".

### runi95/turtle-control-panel

https://github.com/runi95/turtle-control-panel, commit `d0f5952bf6`, 213 commits from 2024-01-22 to 2026-03-03, 22 stars.
This is the most developed outside hub I found.

- **Hub.** TypeScript: a Next.js portal, Fastify, socket.io for the browser, and a second `ws` server for turtles on port 5757 (`portal/src/server/index.ts:163`).
  State is in SQLite through `better-sqlite3` (`portal/src/server/db/index.ts:57`).
- **Wire protocol.** Lua eval again: the hub sends `{type: "EVAL", uuid, function}` (`portal/src/server/entities/turtle.ts:2346`) and the turtle runs `loadstring(f)` (`turtle/startup.lua:36`).
  Other message types are `HANDSHAKE`, `RENAME`, `DISCONNECT`, and `REBOOT` (`turtle/startup.lua:129` to `:155`).
  The turtle pushes `INVENTORY_UPDATE`, `PERIPHERAL_ATTACHED`, and `PERIPHERAL_DETACHED` on its own (`turtle/startup.lua:196` to `:271`).
  Replies are split into frames under `maxBytesPerMessage = 131072` with a message index and the request UUID in a binary header (`turtle/startup.lua:7` to `:30`), and the hub joins them (`portal/src/server/entities/turtle.ts:91` to `:137`).
  Errors come back as `{type = "ERROR", message}` through `xpcall` (`turtle/startup.lua:156` to `:164`).
- **Position.** The user types location and facing in the UI (`portal/src/server/index.ts:259` to `:262`) or presses a button that calls `gps.locate()` (`portal/src/server/entities/turtle.ts:1944`).
  After that the hub dead reckons and writes each move to SQLite (`portal/src/server/entities/turtle.ts:756` to `:790`).
  With no location set the move still runs and nothing is tracked: `if (!this.location || !this.direction) return forward;` (`:756`).
- **World.** Inspect results and block scanner peripherals fill a block table.
  The README says: "The 3D map only shows you what the turtle can see (or have seen) and may not be a realistic interpretation of the world" and recommends the Advanced Peripherals `Geo Scanner`, Plethora `Block Scanner`, or UnlimitedPeripheralWorks `Universal Scanner` (`README.md:13`).
- **User interface.** A dashboard with online state, activity, and fuel per turtle.
  A page per turtle with a 3D map drawn from the game's own textures, inventory, peripherals, and dialogs for mine, build, farm, move, refuel, and go home (`portal/src/app/servers/[serverId]/turtles/[id]/`).
- **Tasks.** Each turtle has a state object (mining, building, farming, exploring, extraction, moving, refuelling, scanning, go home) that runs on the hub and issues one eval per step (`portal/src/server/entities/states/`).
  Path finding is D* Lite (`portal/src/server/dlite/index.ts`, used at `portal/src/server/entities/states/base.ts:599`).
- **Reconnects.** The turtle reconnects with a sleep of `math.min(reconnectionAttempts, 30)` seconds (`turtle/startup.lua:102` to `:125`).
  On reconnect the hub loads the saved state and resumes it through `getRecoveredState` (`portal/src/server/entities/turtle.ts:374`, `:595` to `:622`).
- **What went wrong or was left.**
  - `#execRaw` has no timeout (`portal/src/server/entities/turtle.ts:2326` to `:2351`).
    The same holds by search for rusty_turtles, turtle-overhaul, replicca, computercraft-go, and cc-Remote: `/usr/bin/grep -i` for `timeout`, `deadline`, `wait_for`, `tokio::time`, and `context.With` in their hub code found no limit on a sent command.
  - Issue 19, open since 2025-03-05, on All the Mods 10 with CC: Tweaked 1.115.1: a Geo Scanner scan fails with `/rom/apis.textutils.lua:448 Too long without yielding`.
    The author's guess: "Advanced Peripherals returns an object with infinite recursion that we then try to serialize" (https://github.com/runi95/turtle-control-panel/issues/19).
  - The author declined to automate replication: "I don't really want to automate this task because it really doesn't seem that fun or useful to me" and documented a ten step manual path through the UI instead (https://github.com/runi95/turtle-control-panel/issues/7).
  - On getting items automatically: "Turtles can't actually grab items directly from chests in any good way. If they chest is connected to an activated `Wired Modem` then the turtle can grab whatever it wants by utilizing the modem otherwise it can only grab the first item in the chest." (https://github.com/runi95/turtle-control-panel/issues/14)
  - The hub decides which game server a turtle belongs to by the socket's remote address (`portal/src/server/entities/turtle.ts:192`), which a tunnel would replace with the tunnel's local address.
  - The same `/usr/bin/grep` for authentication words in `portal/src/server/index.ts`, `portal/src/server/entities/turtle.ts`, and `turtle/startup.lua` returned no lines.

### exa-byte/CCTurtleRemoteController

https://github.com/exa-byte/CCTurtleRemoteController, commit `0a639d6238`, 2022-05-05 to 2025-09-27, 43 stars.
It uses HTTP polling, not WebSocket.

- **Hub.** Node with Express on port 80 (`src/server/server.js:253`) and a Vue page with a 3D scene.
- **Wire protocol.** The turtle posts to `/api/getCommand`, receives a Lua string, runs it with `loadstring`, and posts the result to `/api/commandResult` (`turtle/rcTurtle.lua:19` to `:36`).
  A second coroutine polls `/api/getStopSignal` once a second so a running program can be stopped (`turtle/rcTurtle.lua:38` to `:55`).
- **Position.** The turtle owns it.
  A library replaces the native move functions, updates a location object, and writes `loc.sav` after every move (`turtle/tapi:154` to `:162`, `:214` to `:220`).
  On first start with no file it asks the player to type coordinates and facing (`turtle/tapi:187` to `:208`).
  The README warns: "if you use the native move functions of the turtle, you will desync the turtle location".
- **Updates.** `startup` downloads the current turtle files from the hub on every boot (`turtle/startup:14` to `:35`).
- **User interface.** Textured 3D world, inventory with drag and drop, a Lua terminal, fuel gauge, keyboard movement, double click to move, click a chest to see its contents.
- **Replication.** `skynetExpander.lua` writes a boot file to the floppy that copies the real startup and the parent's saved location onto the child (`src/turtlePrograms/skynetExpander.lua:21` to `:27`, `turtle/diskboot:1` to `:3`).
  It needs a turtle, a disk, and a disk drive already in the inventory (`skynetExpander.lua:4` to `:9`).
- **What went wrong or was left.**
  - README: "if you don't have a chunkloader you will have to stay in render distance of the turtle, else the currently running program will be stopped and cannot be easily continued (the turtle will restart and reconnect when you come into range again though)".
  - Open issues: "add basic authentification to server/ui" (7) and "add ability to stop the currently running program" (6) (https://github.com/exa-byte/CCTurtleRemoteController/issues).
  - Hub state is one JSON file written with `writeFileSync` (`src/server/server.js:244`).

### AlicornLunaa/rusty_turtles

https://github.com/AlicornLunaa/rusty_turtles, commit `6648e8333e`, 78 commits from 2026-04-04 to 2026-05-17, 0 stars.
This is the one hub I read with a structured protocol.

- **Hub.** Rust server with managers for blocks, inventory, turtles, and paths, plus a scheduler.
- **Wire protocol.** JSON with a request ID and three kinds: `Query`, `Procedure`, and `Oneshot` (`turtle/turtle.lua:378` to `:450`).
  A `Procedure` is a list of `{action, args}` looked up in `action_table` (`turtle/turtle.lua:21`, `:405` to `:421`).
  The turtle stops at the first failure and replies `{success, reason, last_action}`, where `last_action` is how many actions finished (`turtle/turtle.lua:423` to `:431`).
- **Position.** On connect the turtle tries `gps.locate()`, finds its facing by moving forward one block and comparing two fixes, then falls back to a saved `location.json`, then to typed input (`turtle/turtle.lua:313` to `:372`).
  The hub dead reckons after that.
- **Updates.** The hub sends a version and the script in `TurtleInit`, and an older turtle writes it to `startup.lua` and reboots (`turtle/turtle.lua:286` to `:303`).
- **Reconnects.** A 5 second retry loop that resends the hello (`turtle/turtle.lua:480` to `:493`).
- **What was left.** The README's goal 8, the state machine for building, mining, strip mining, and "Swarm: Combines strip mining with a reproduction state", is unchecked (`README.md:39`).
  It also says: "Fresh turtle setup is a little rough, needs help fuelling and such" (`README.md:29`).

### OGBlackDiamond/turtle-overhaul

https://github.com/OGBlackDiamond/turtle-overhaul, commit `69a7be00cd`, 148 commits from 2022-07-01 to 2025-04-29, 0 stars.

- **Hub.** Python with `websockets`, a console, world state in JSON files.
- **Wire protocol.** A three character type prefix followed by text.
  The exec type runs the text with `loadstring` (`minecraft/startup.lua:222` to `:224`).
  After every message the turtle replies with a JSON text built by `string.format` holding status, fuel, the blocks up, front, and down, and all 16 slots (`minecraft/startup.lua:257` to `:288`).
- **Position.** The first turtle gets coordinates from a command line argument.
  A child reads its parent's computer ID with `peripheral.call("back", "getID")` and sends it in the handshake (`minecraft/startup.lua:302`, `:205` to `:206`), and the hub places the child relative to the parent (`server_control/turtle.py:612` to `:623`).
- **Replication.** `clone()` places a disk drive, inserts the disk, downloads the newest `startup.lua` from GitHub onto the disk with `wget`, places a `computercraft:turtle_normal` item, gives it half the coal, and turns it on (`minecraft/startup.lua:95` to `:149`).
  The child copies the file to its own disk on first boot (`minecraft/startup.lua:304`).
- **What was left.** The README says the first turtle "will autonomously mine for resources, reproduce, harvest more resources".
  `/usr/bin/grep` for `turtle.craft` across the repository's Lua and Python returned no lines, so the turtle item must be supplied.
  The last two commit messages are "started debugging".

### Smaller or unfinished hubs

- **Ai-Kiwi/cc-Remote** (https://github.com/Ai-Kiwi/cc-Remote, last 2024-07-10).
  Node hub, Lua eval through `load(tableMessage.code)` (`client/startup.lua:136`), and the client reboots the whole computer when the socket fails (`client/startup.lua:241`).
  Its README lists as not done: "fix desync on shutdown (fixes if shutdown when movement happens)", "add location and direction saving and loading information for the turtle so it can save it after restart", and "client software should retry and start a new connection instead of restart whole computer on websocket failure".
- **m4schini/computercraft-go** (https://github.com/m4schini/computercraft-go, last 2023-02-20).
  A Go library that wraps the turtle API, with Lua eval underneath (`lua/startup.lua:69`).
- **SoofOverkamp/replicca** (https://github.com/SoofOverkamp/replicca, 6 commits, last 2021-04-11).
  A Rust hub "attempting to program remote controlled turtles (robots) to replicate themselves".
  Three command kinds: eval, a named task that runs on the turtle and can ask the hub questions, and a move string (`lua-scripts/websocket.lua:110` to `:140`).
  The task folder holds tree felling and refuelling only (`lua-scripts/tasks/`).
- **Lupus590-MC/Players-Need-Not-Apply** (https://github.com/Lupus590-MC/Players-Need-Not-Apply, last 2025-05-18), "Currently in the proof of concept stage".
  Its `datapackets.md` defines a status packet whose fields are all optional: "nil values should be assumed to have not changed".
- **merlinlikethewizard/Mastermine** (https://github.com/merlinlikethewizard/Mastermine, 116 stars, last 2025-01-04).
  Not an outside program: an in game hub computer drives a strip mining fleet over rednet.
  Its README troubleshooting list is about GPS coordinates entered wrong, turtles that "get lost and end up in `halt` mode" away from the control area, and the floppy size limit (`README.md:55`).
  It recommends "chunky turtles" from a peripherals mod to keep chunks loaded (`README.md:15`).

I did not read `SquidDev-CC/cloud-catcher`, CraftOS-PC Remote, `Syntax3rr/MC-Turtle-Controller`, or `samaelzim/TurtleEmpire` beyond a file listing.

## 2. Self replicating turtle programs

### The 2012 forum competition

Archive: https://ccf.squiddev.cc/topic/4462-competition.html, a read only snapshot of the ComputerCraft forums taken in April 2020.
The original address, http://www.computercraft.info/forums2/index.php?/topic/4462-competition/, returned HTTP 522 today.

- Started by pruby on 26 September 2012: "While theoretically, turtles can now produce more turtles and reproduce, we haven't yet seen this in practice."
- Start: "A crafty mining turtle starts at base of a normal tree in a large oak forest", with no fuel, no internet, vanilla Minecraft plus ComputerCraft 1.42 or 1.43 and a chunk loader.
- Goal: "Must craft two crafty mining turtles, and place them in a chest near the starting location."
- Programming children was expected to need a floppy: "To enable programming more turtles without any other mods, one sugar cane will be planted by the sand/water."
- Chunks: "Turtle should stay within a 3x3 chunk area to avoid being unloaded."
- Result, 1 November 2012: "OK, so it looks like nobody quite completed the challenge this time."
  "In the absence of eligible submissions, the $50 prize will be donated as cash to the CC project".

### Inksaver's self replicating turtle script (forum thread, 2014, rewritten 2018)

Archive: https://ccf.squiddev.cc/topic/18592-selfreplicating-turtle--revisited.html.
Everything here comes from forum posts.
Both pastebin links for the source (`2Zf5an8H` and `JVD1RPfg`) return HTTP 404 today, so I could not read the code.

- **Pipeline.** "the first tree is harvested, a cobble base camp is constructed with a furnace in the centre, then the trees in a 33 X 33 area are harvested, with mineshafts dug down to level 40 at the end of each run to get coal and ironore only."
  A tree farm follows, then a deep shaft to level 14 and mined chambers at three levels for diamonds.
- **Smelting.** One furnace at the base camp.
  The posts do not say which sides the turtle feeds it from.
- **Child program.** Two new turtles "are placed on top of and to the right of a disk drive, which copies the file start.lua over to them, and sets their labels to Miner2 and Miner3."
- **Time.** "This completes in 2hours 50 minutes" on the first sample world.
  Another user reported "~4-5 hours".
  Inksaver in December 2018: "a run session lasting up to 12 hours".
- **Pitfalls reported.**
  - Floppy size: "if you do not do this, the file start.lua is too big to copy to a floppy disk", fixed by raising `floppySpaceLimit` in the mod config, which a player on someone else's server cannot do.
    The later version added the option "to allow the new turtles crafted to download the code from pastebin via an instruction stored on the floppy disc. This allows server users to run the script, as no modifications are needed on the computercraft config files".
  - Modpacks: "It would not work with any modpacks, simply because of the large numbers of different blocks, and the difficulty identifying them."
    The 2014 version predates block and item names: "developed before the ability to identify blocks and items was added, which is why it is so complicated".
  - Chunks: "Beware of chunk loading issues causing the turtle to stop working."
  - Water read as bedrock, sand and gravel misidentified, a furnace dropped from a full inventory and then missing when needed.
  - State tracking: "the huge difficulty of keeping track of all the items during a run session lasting up to 12 hours was a nightmare. I am amazed it ever worked at all."

### Jumbub/replicating-robots

https://github.com/Jumbub/replicating-robots, commit `1f6f9def84`, 62 commits, last 2021-05-17 with the message "SUCCESSFULL TEST ON RANDOM FOREST YAY", for CC: Tweaked 1.93.1 on Minecraft 1.16.3.

- **Pipeline.** Chop the first tree, scan the surface for sand and logs, mine until goals are met, smelt, craft (`src/apps/replicate.lua:7` to `:47`).
- **Resource goals for two turtles.** 6 sand, 12 logs, 6 coal, 6 diamonds, 2 redstone, 14 iron ore, and `14 + 8 * 3` cobblestone (`src/common/goal.lua:49` to `:59`).
- **Smelting.** Three furnaces, one each for iron ore, sand, and cobblestone (`src/common/smelt.lua:7` to `:26`).
  The turtle faces the furnace and uses `turtle.drop` for fuel, moves above it and uses `turtle.dropDown` for the input, then moves below and uses `turtle.suckUp` for the output (`src/common/smelt.lua:78` to `:122`).
  It waits by reading the furnace's `lit` block state through `turtle.inspect` (`src/common/smelt.lua:113`, `:183`).
  It budgets fuel per item smelted (`src/common/smelt.lua:30` to `:64`).
- **Child program.** None.
  It follows the competition and puts two crafted turtles in a chest (`src/apps/replicate.lua:52` to `:58`).
- **Time.** Not stated in the README.
- **Pitfalls.** Code comments only: "Diamond picks don't stack, so you can't craft them together" (`src/apps/replicate.lua:44`) and "Ensure does not try to refuel under furnace" (`src/common/smelt.lua:164`).

### turtlogenesis, credited to MerlinLikeTheWizard

I read a third party copy at https://perlytiara.github.io/turtles.tips/raw/programs/MerlinLikeTheWizard/turtlogenesis.lua (1599 lines, 45395 bytes).
That site says its files "are forked copies; our versions may have issues".
The GitHub address the guide gives, `MerlinLikeTheWizard/turtlogenesis`, returns 404, and the author's public repository list does not include it.
The guide points to a video for the explanation, which I did not watch.

- **Era.** It names `minecraft:raw_iron`, deepslate ores, and diamond depth `-57` (lines 107, 170 to 183), so it targets Minecraft 1.18 or later.
- **Pipeline.** A full material tree: turtle, diamond pickaxe, crafting table, disk drive, disk (paper from sugar cane), chests, 3 furnaces, and 16 coal (lines 91 to 160).
  The main loop mines when underground items or fuel are missing, explores the surface when surface items are missing, and otherwise runs `genesis()` (lines 1397 to 1415).
- **Smelting.** Three furnaces placed above the turtle with `PLACE.up()`, coal fed from below with `turtle.dropUp`, input dropped in from above with `turtle.dropDown` (sand, cobblestone, raw iron), output taken from below with `turtle.suckUp` until 14 items arrive (lines 1210 to 1279).
- **Child program.** `populateDisk()` writes a `disk/startup` that holds the whole program as a string, writes it to the child's `/startup`, and runs it (lines 1566 to 1582).
  The parent gives the child a chest, a sugar cane, and 16 coal, then calls `peripheral.call('bottom', 'turnOn')` (lines 1334 to 1343).
- **Height.** It finds its height by digging down to bedrock (lines 731 to 741).
- **Time and pitfalls.** Not stated in the file or the guide page.

### za3k, "Computercraft Turtle Replication Challenge" (blog post, 21 December 2025)

https://blog.za3k.com/computercraft-turtle-replication-challenge/.
A write up with a silent video and no source link on the page.

- **Pipeline.** Fixed phases: one log for fuel, chop and regrow trees, find height by going to world height, "Dig at ideal gold ore height, gather gold", dig above bedrock for diamonds and redstone, dig sideways at sea level for sand, "Craft and place a furnace. Smelt the gold and sand", then craft.
- **Time.** "main (1 times): 6959 seconds" with trees sped up.
  The author's estimate without that: "So the real time is 5.8 hours waiting for trees to grow, plus 1.9 hours for everything else", which the post totals as 7.75 hours for two copies.
- **Pitfalls.** "if the turtle moves itself out of loaded chunks, it shuts off and forgets everything."
  Chests: "Take the FIRST item out of a chest".
- The post does not describe programming the child.

### Other attempts

- **timooo0/Doom-turtle** (https://github.com/timooo0/Doom-turtle, 114 commits, last 2020-08-21).
  The programs ship as a resource pack under `assets/computercraft/lua/rom/programs/`, so every turtle already has them and no child needs programming.
  That needs access to the server's files.
  It builds a chest array, a furnace array, a tree farm, and a turtle factory, and sends a new turtle its coordinates over rednet through a wired modem (`turtleFactory.lua:127` to `:150`).
- **140er/computercraft-scripts**, `factory.lua` (https://github.com/140er/computercraft-scripts, commit `5c0a434c2a`, last 2026-11-17).
  A crafty turtle orders parts from a storage system, crafts a mining turtle, and programs it through a small floppy boot file: "every new turtle boots from it once and asks the factory for its program" (`factory.lua:237`), and the factory sends the files over rednet (`factory.lua:672`).
- **HideLord/Self-replicating-turtle** (https://github.com/HideLord/Self-replicating-turtle, one 309 line file, 2020).
  Its commit messages reach tree chopping and vein digging, and a search of the file for crafting, furnace, and disk words found nothing.
- **maraver/Prey** (https://github.com/maraver/Prey, one 1325 line file, 2013 to 2014), "An attempt to create a self-replicating turtle".
  It has functions named `farmTrees`, `buildFurnace`, `findBedrock`, `findIron`, `saveState`, and `copyStartup`.
  I read only its function names.
- **Michael Reeves' turtles.** I found no published source.
  turtle-gambit's README shows it was written to approach him, not to share his code.

### Patterns across the implementations

- Materials for one mining crafty turtle, from turtle-gambit's README (`README.md:19` to `:24`) and matching the turtlogenesis tree: 7 iron ingots, 7 smooth stone, 1 redstone, 1 glass pane, 3 diamonds, and logs for a chest, a crafting table, and sticks.
  A disk drive adds 7 stone and 2 redstone, and a floppy adds paper and 1 redstone (turtlogenesis lines 132 to 148).
- Smelting from a turtle: fuel from the side or below, input from above, output from below.
- Chest access is the weak point.
  za3k lists "Take the FIRST item out of a chest" as the turtle's ability, and the turtle-control-panel author says a turtle can pick a chosen item only when the chest is on a wired modem.
  turtlogenesis works around it by dumping everything except what the next craft needs (`dumpExcept`, lines 1146 and 1202).

## 3. Language models driving turtles

### west3436/claudecraft (ClaudeCraft)

https://github.com/west3436/claudecraft, commit `d15c2bbc34`, 80 commits from 2026-03-20 to 2026-11-27.
It is a mod installed on the game server, so it needs server access.

- **Tools.** `turtle_move`, `turtle_dig`, `turtle_place`, `turtle_inspect`, `turtle_inventory`, `turtle_goto` ("Navigate to GPS coordinates with pathfinding"), and `build_structure` with a `dry_run` that "reports size, materials vs inventory and fuel without moving" (`README.md:92` to `:98`).
  Job tools: `start_job`, `job_status`, `list_jobs`, `cancel_job` (`docs/background-jobs.md`).
- **World state.** Per call inspection, GPS, and a saved atlas: named waypoints and `atlas_search`, which answers from stored `scan_inventory` results "with scan age" (`README.md:105` to `:106`).
- **What the author settled on.** Long work runs as a background job that "can pick up where it left off after a reboot or chunk reload" (`docs/background-jobs.md:4`).
  Template jobs take parameters, and custom Lua jobs show their code and ask the player first.
  "A job runs unattended, so it never stops to ask." (`docs/background-jobs.md:26`)
  The guard on custom code is stated as partial: "They are not a sandbox: the player approves the code itself." (`docs/background-jobs.md:45`)

### 140er/computercraft-scripts, `buddy.lua`

Same repository as above.
The model loop runs on the turtle and calls any chat API that supports tool calling.

- **Tools.** `move` (straight line, up to 16 blocks, no digging), `turn`, `look`, `status`, `dig`, `place`, `drop`, `pick_up`, `refuel`, `go_home`, `set_home`, `remember_place`, `go_to`, `forget_place`, `remember`, `forget`, and `craft` on a crafty turtle (`buddy.lua:269` to `:459`).
- **World state.** `look` returns three block names (`buddy.lua:288` to `:294`).
  The system prompt carries known places, notes, game time, fuel, and position relative to home (`buddy.lua:605` to `:625`).
- **What the author settled on.** The turtle refuses large jobs and hands them to the scripted mining fleet (`buddy.lua:610`).
  "It counts its own steps from home and never goes more than 32 blocks from home on any axis" (`README.md:740`).
  `README.md:742` adds that it can't see the player, so "come here" makes it ask where the player is.
  On the network: "The requests come from the Minecraft server, so the model server must be reachable from there" (`README.md:705`).
  On timing: "Answers are streamed, so a slow model doesn't hit ComputerCraft's 60 second limit as long as it keeps producing text." (`README.md:717`)

### g4solio/MindCraft

https://github.com/g4solio/MindCraft, commit `9d13c9548b`, 55 commits from 2026-11-12 to 2026-11-15, a Forge mod for Minecraft 1.20.1, described as "an early version, not a release".
Its decision log is the useful part (`docs/DECISIONS.md`).

- **Actions.** "a provider gives one action from a closed list, with its parameters: start, change, pause, resume, cancel, report, none." (line 573)
- **Confirmation.** The model's choice runs at once only if it stops or reads; "Each other action becomes a proposal. The server writes the text of each proposal, never the model." (line 574)
- **Checking the model.** Decided on 2026-11-13 and marked "Not implemented" (line 819): "each number in the sentence must be one of the numbers that the server sent. If the check fails, Uno uses the fixed template." (line 824)
  The log names the limit of that check: a model can still write "All done, I delivered 64" for a blocked job with true numbers (line 828).
- **Evidence.** One play session by the author on 2026-11-14 (line 1043).

### pants-the-person/cc-mcp

https://github.com/pants-the-person/cc-mcp, commit `bbbae2a860`, 12 commits from 2026-11-24 to 2026-11-26.
It is the same hosting idea as the Workers option in section 4: a Cloudflare Worker and a Durable Object with WebSocket hibernation, exposed to agents as MCP tools.

- **Tools.** `enqueue_task` ("Enqueues arbitrary Lua code targeting a gateway or Rednet runner"), `get_task_output`, `list_network_topology`, and `register_learned_tool`, which saves a Lua template as a new tool (`README.md`).
  The turtle side runs the code with `load(...)` in an environment table (`src/lua/gateway.lua:258`).
- **Keepalive.** `this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"))` (`src/bridge_do.ts:793`).
- **Reconnects.** Exponential backoff from 2 seconds up to 30 (`src/lua/gateway.lua:715` to `:737`).
- **Authentication.** Cloudflare Access service token headers passed to `http.websocket(ws_url, cfg.headers)` (`src/lua/gateway.lua:720`).
- **State of the work.** Its own test notes say in game testing is "Pending" and "Deferred" (`docs/in-game-testing.md:1` to `:3`), so nothing shows it has run against a game server.

### slashracer5/computercraft-live-mcp

https://github.com/slashracer5/computercraft-live-mcp, commit `e6b0cc8d8c`, 32 commits, last 2026-11-18.
A Python relay on the user's machine, an in game `bridge.lua` that connects out to it, and MCP tools for an assistant.
It is aimed at computers in general, not at turtle tasks.

- **Tools.** `cc_exec` (Lua), `cc_shell`, file tools, `cc_call` and `cc_batch` for peripherals, `cc_log`, `cc_cancel` (`README.md`).
- **Practices worth copying.**
  - Data from the game is wrapped in `<untrusted source="..." id="...">` blocks "with a random id, so it cannot pose as the server's own lines" (`README.md:40`).
  - Each computer has its own token.
  - One request at a time per computer, a job timer on the bridge, a relay timeout of `timeout + 5` seconds, and a queued cancel when the relay times out (`docs/PROTOCOL.md:148` to `:151`).
  - Sizes are budgeted under the game's limit: "CC default `http.websocket_message` | 131072 bytes in either direction", relay request 100000 bytes, bridge result 120000 bytes (`docs/PROTOCOL.md:190` to `:192`).
  - A 30 second WebSocket ping from the relay, and a bridge reconnect 2 seconds after close (`docs/PROTOCOL.md:97` to `:98`).

### Others, from their READMEs only

- **supersnug/craftos-mcp** (https://github.com/supersnug/craftos-mcp, last 2026-10-04): an MCP server that reaches in game computers through the public CraftOS-PC Remote relay at `wss://remote.craftos-pc.cc/`; "Turtle and peripheral control use normal CraftOS programs or the Lua REPL."
- **F0kriska/CC-AI-Synapse** (https://github.com/F0kriska/CC-AI-Synapse, one commit, 2026-09-23): a NeoForge 1.21.1 mod that needs CC: Tweaked 1.120.2 or later, with tool calling through `peripheral.call` and a server side block raycast image for vision.
- **REALEncryptal/computercode** (https://github.com/REALEncryptal/computercode, last 2026-08-02): a coding agent that runs on an in game computer through OpenRouter, with a plan approval step.
- I did not read `LDexter/DavinCC`, `omoresearch/omo-space`, `Katterton/cc-tweaked-mcp-bridge`, `Klannato/computercraft-llm`, or `Ecdcaeb/ComputerCraft-Codex`.

I found no project that has a model drive several turtles through an outside hub, and no write up of lessons from one.

## 4. Network path

### What the CC: Tweaked docs say

- The docs do not state in one sentence that the game server process makes the connection.
  They show it by where the rule lives: "The configuration file can be located at serverconfig/computercraft-server.toml inside the world folder on either single-player or multiplayer", and after editing, "save the file and relaunch Minecraft (Server)" (https://tweaked.cc/guide/local_ips.html).
- Private addresses: "By default, ComputerCraft blocks access to local IP addresses for security. This means you can't normally access any HTTP server running on your computer." (same page)
- The default rule is `[[http.rules]] host = "$private" action = "deny"`, and the comment above it says "If no rules, the domain is blocked."
- The same page shows the default allow rule with `max_websocket_message = 131072` ("The maximum size (in bytes) that a computer can send or receive in one websocket packet") and `timeout = 30000` milliseconds.
- The `http` page lists `receive`, `send`, and `close` on a WebSocket, and says `send` throws "If the message is too large." (https://tweaked.cc/module/http.html)
  It lists no way to send a ping frame.
- From the CC: Tweaked source at tag `v1.21.1-1.120.2`, which you are reading yourself: `$private` also covers `100.64.0.0/10`, the carrier NAT range (`projects/core/src/main/java/dan200/computercraft/core/apis/http/options/AddressPredicate.java:141`).
  Tailscale assigns device addresses "from the 100.64.0.0/10 subnet" (https://tailscale.com/docs/concepts/tailscale-ip-addresses), so a direct tailnet address would be refused by default.

### Options compared

| | Cloudflare quick tunnel | Cloudflare named tunnel | Tailscale Funnel | ngrok free | Workers and a Durable Object |
| --- | --- | --- | --- | --- | --- |
| WebSocket | Yes | Yes | Not mentioned in the docs | Yes | Yes |
| Hostname | Changes each start | Your own domain | `name.tailnet.ts.net` | One fixed dev domain | `workers.dev` or your domain |
| Idle limit | Unstated number | Unstated number | Not documented | 5 minutes | Ping frames answered by the platform |
| Message size | Not stated | Not stated | Not stated | "No limit" | 32 MiB received |
| Cost | Free, no account | Free, needs a domain | "available for all plans" | Free with monthly quotas | Free plan with daily quotas, or 5 dollars a month |
| Laptop asleep | Unreachable | Unreachable, error 1033 | Unreachable | Unreachable | Turtles stay connected |

### Cloudflare Tunnel

- WebSockets: "Yes. Cloudflare Tunnel has full support for Websockets." (https://developers.cloudflare.com/cloudflare-one/faq/cloudflare-tunnels-faq/)
  "WebSockets are supported on all Cloudflare plans." (https://developers.cloudflare.com/network/websockets/)
- Idle: "Cloudflare will close a WebSocket connection when no data is transmitted in either direction for a period of time. Enterprise customers can contact their account team to configure a custom idle timeout. To keep long-lived connections alive during periods of inactivity, implement a client-side heartbeat (ping/pong) mechanism." (same page)
  The page gives no number.
  The connection limits page lists a "Proxy Read Timeout" of 125 seconds and says both layers apply to a tunnel's published application, but it does not tie that row to WebSockets (https://developers.cloudflare.com/fundamentals/reference/connection-limits/).
- Forced drops: "When Cloudflare releases new code to its global network, we may restart servers, which terminates WebSockets connections." (network/websockets page)
- Quick tunnels on `trycloudflare.com`: "Quick Tunnels are for testing and development."
  "Quick Tunnels have no uptime guarantee."
  "Each Quick Tunnel supports up to 200 in-flight requests. Additional requests return a 429 response."
  "Quick Tunnels do not support Server-Sent Events (SSE)."
  "The hostname changes each time you create a Quick Tunnel."
  (https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- Named tunnel: prerequisites are "A Cloudflare account" and "A domain on Cloudflare (required to publish applications)" (https://developers.cloudflare.com/tunnel/get-started/).
- Cost: "any organization can use the secure, outbound-only connection feature of the product at no cost" (Cloudflare blog, 15 April 2021, https://blog.cloudflare.com/tunnel-for-everyone/).
- Laptop asleep: error 1033 means "your tunnel is not connected to Cloudflare's network because Cloudflare's network cannot find a healthy `cloudflared` instance to receive the traffic", and the Down status lists "the machine being powered off" as a cause (https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1033/).
- Message size: I found no WebSocket message size limit for proxied or tunnelled connections in these pages.

### Tailscale Funnel

Source: https://tailscale.com/docs/features/tailscale-funnel and https://tailscale.com/docs/reference/tailscale-cli/funnel.

- "Tailscale Funnel is available for all plans."
- "Funnel can only use DNS names in your tailnet's domain (tailnet-name.ts.net)."
- "Funnel can only listen on ports 443, 8443, and 10000."
- "Funnel only works over TLS-encrypted connections."
- "Traffic sent over a Funnel is subject to non-configurable bandwidth limits."
  No number is given.
- Path: public DNS answers "with the IP address of a Funnel relay server, not your device's IP address", so the game server connects to a public address, and the relay opens "a TCP proxy to your device".
- On a Mac the page says two things: "To use Funnel on macOS, you must use one of the open source variants of the Tailscale application for macOS" and "You can only use Funnel to share ports if you installed Tailscale for macOS from the App Store or as a Standalone variant system extension."
- With `--bg`, "When you reboot the device or restart Tailscale ... Funnel will automatically resume sharing."
- The words WebSocket, idle, and timeout do not appear on the Funnel, Serve, or funnel command pages.

### ngrok free plan

Source: https://ngrok.com/docs/pricing-limits/free-plan-limits and https://ngrok.com/docs/gateway/endpoints/http.

- WebSockets: "Websocket connections are supported out-of-the-box. No configuration is required."
- Duration: the page says free endpoints have no timeout and "can stay online indefinitely".
- Idle: "5 minutes | Client Idle Timeout" and "5 minutes | Server Idle Timeout".
- Size: "No limit | Data transmitted".
- Monthly quotas: "Data transfer out | 1 GB / month", "HTTP requests | 20,000 / month".
  At the request quota, "All HTTP endpoints return `403` with this error until the quota resets."
- Rate: "HTTP request rate | 4,000 / min".
- Hostname: "one automatically assigned dev domain ... It doesn't change when you restart the agent".
  This differs from the 2020 to 2022 reports in turtle-gambit's issues.
- Warning page: "ngrok shows the interstitial only for `GET` requests that send a browser `User-Agent` header. Webhooks, `curl`, and other non-browser clients don't see it, and neither do WebSocket connections".
- Paid: the Pay-as-you-go plan has a "$20 monthly base fee".

### Workers with a Durable Object

Sources: https://developers.cloudflare.com/durable-objects/best-practices/websockets/, https://developers.cloudflare.com/durable-objects/platform/limits/, https://developers.cloudflare.com/durable-objects/platform/pricing/, https://developers.cloudflare.com/durable-objects/concepts/durable-object-lifecycle/, https://developers.cloudflare.com/workers/platform/limits/.

- Hibernation: "Clients remain connected while the Durable Object is not in memory", "Billable Duration (GB-s) charges do not accrue during hibernation", and "When a message arrives, the Durable Object wakes up automatically".
  It hibernates "after 10 seconds of inactivity".
- State: in hibernation "In-memory state is reset", so fleet state belongs in the object's SQLite storage.
  A per socket attachment is limited: "Maximum serialized size is 16,384 bytes".
- Keepalive: "Incoming ping frames receive automatic pong responses" and "Ping/pong handling does not interrupt hibernation".
  For text keepalives, "Application level auto-response messages handled by `state.setWebSocketAutoResponse()` will not incur additional wall-clock time, and so they will not be charged."
- Size: "WebSocket message size | 32 MiB (only for received messages)".
- Free plan: "Requests | 100,000 / day" and "Duration | 13,000 GB-s / day", storage "5GB (Free)", and "Only Durable Objects with SQLite storage backend are available."
  "If you exceed any one of the free tier limits, further operations on your Durable Objects may fail with an error."
- Paid plan: "1 million / month, + $0.15/million" requests, "400,000 GB-s / month, + $12.50/million GB-s", and a "minimum $5/mo usage".
- Message billing: "a 20:1 ratio is applied to incoming WebSocket messages ... 100 WebSocket incoming messages would be charged as 5 requests", and "There is no charge for outgoing WebSocket messages".
- My arithmetic from those numbers, not a quote: 100,000 requests a day is 2,000,000 incoming messages a day, which is about 23 turtles each sending one message a second all day.
  One object that never hibernates uses 86,400 seconds times 0.128 GB, about 11,059 GB-s a day, under the 13,000 free allowance.
- Forced drops: "When a Durable Object shuts down, WebSocket connections are terminated automatically."
  "A forced code update disconnects WebSockets attached to the running instance."
  A deploy of the hub can therefore drop every turtle, so the turtle's reconnect loop is needed here too.
- Hostname: "Cloudflare Workers accounts come with a `workers.dev` subdomain" (https://developers.cloudflare.com/workers/configuration/routing/workers-dev/), so no domain is needed.
- Laptop asleep: the laptop is only a client of the hub, so the turtles' sockets do not depend on it.

### What this means when the laptop sleeps

This is my reading of the pages above, not a test.
With any of the three tunnels the hub stops answering, every turtle socket closes, and each turtle's connect attempts fail until the laptop wakes.
A turtle then needs to finish or pause its current job on its own, keep its position, and retry with backoff.
With the Workers option the sockets stay up and only the agents that drive the hub pause.

## What I could not verify

- Whether the user's game server uses the default CC: Tweaked HTTP rules.
  All the Mods 10 or the server owner may have changed `computercraft-server.toml`.
- Whether Cloudflare, Tailscale, or ngrok accept the WebSocket handshake that CC: Tweaked 1.120.2 sends.
  I ran no connection test.
  Cloudflare's bot features can challenge clients that are not browsers, and I did not check that against a turtle.
- The number of seconds behind Cloudflare's WebSocket idle timeout.
- What a sleeping Mac does to `cloudflared`, `tailscaled`, or the ngrok agent, and how fast each recovers on wake.
  The vendor pages cover a stopped process or a powered off machine, not sleep.
- Whether Tailscale Funnel carries WebSockets, its bandwidth limit, and which of its two macOS sentences holds.
- Whether connect attempts to an offline ngrok endpoint count toward the 20,000 request quota, and what a turtle sees while the agent is down.
- Which CPU limit applies to a Durable Object handling a WebSocket message on the Workers Free plan.
  The Workers page says 10 ms per request on Free, and the Durable Objects page says 30 seconds by default.
- Whether auto response keepalive messages count as billed incoming messages.
- Inksaver's source code: both pastes return 404.
- That the turtlogenesis file I read matches the author's original, and anything said only in its video.
- Any video content, including za3k's and Inksaver's 14 episodes.
- Replication time for Jumbub's program and for turtlogenesis.
- Whether any replication program works on All the Mods 10, where ores, recipes, and world generation differ from vanilla.
- That my GitHub search found every relevant project.
- That cc-mcp, rusty_turtles, or turtle-overhaul work in a real game; their own notes say testing or debugging was unfinished.
