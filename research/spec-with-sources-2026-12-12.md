# Turtle fleet specification, with sources

This is the research snapshot of 2026-12-12, kept for its source lines and never updated.
The living docs are in `../docs/`.

A control server outside the game can drive every turtle on the All the Mods 10 server, because each turtle's Lua program can open a WebSocket to it.
The mod that adds turtles is CC: Tweaked, and the config the pack ships allows WebSocket connections to any public address.
This document records how turtles work, how that connection works, what self replication needs, which other mods in the pack help, and which choices are still open.
Nothing here has been built or tested in the game yet.

The facts were read on 2026-12-12 from the pack installed on this Mac and from each mod's source code at the installed version.
The server's own files were not read, so its versions and config may differ.

## Goals

The requirements, from 2026-12-12:

- Command and coordinate many turtles from a program outside the game, without being logged in to the server.
- Send groups of turtles on mining sessions.
- Have groups of turtles build structures.
- See and command the turtles through an interface.
- Let AI agents give turtles tasks, write programs for them, and command them directly.
- Start from one turtle and have the fleet grow itself: turtles gather resources, craft more turtles, program them, and keep themselves fueled.

## Terms

- **Turtle**: a programmable robot block from CC: Tweaked that moves, digs, places, and crafts.
- **Turtle program**: the Lua program that runs on each turtle.
- **Control server**: the program outside the game that every turtle connects to.
- **AI agent**: a language model session that reads fleet state and sends work through the control server.

## What is installed

| Item | Value | Source |
| --- | --- | --- |
| Pack | All the Mods 10, version 8.7 | `pack/manifest.json` |
| Minecraft | 1.21.1 | `pack/manifest.json` |
| Mod loader | NeoForge 21.1.268 | `pack/manifest.json` |
| CC: Tweaked | 1.120.2 | `pack/logs/latest.log` lists `CC: Tweaked 1.120.2 (computercraft)` |
| Advanced Peripherals | 0.8.2a | `pack/mods/AdvancedPeripherals-1.21.1-0.8.2a.jar` |
| More Red x CC:Tweaked Compat | 1.3.0 | `pack/mods/MoreRed-CCT-Compat-1.21.1-1.3.0.jar` |
| Size of the pack | 495 files in `mods/`, and 500 entries in the launcher's list, which also counts shader and texture packs | `pack/mods/`, `pack/minecraftinstance.json` |

The `mods/` folder holds two CC: Tweaked jars, 1.113.1 and 1.120.2, and the game log shows that 1.120.2 is the one that loads.
Advanced Peripherals 0.8.2a requires CC: Tweaked 1.119.0 or later, as its `META-INF/neoforge.mods.toml` states.

## How to read the sources

Each fact names the file and line it came from.
The roots are:

- `pack/` is the install on this Mac, `~/Documents/curseforge/minecraft/Instances/All the Mods 10 - ATM10/`.
- Every other path is in the CC: Tweaked source at tag `v1.21.1-1.120.2`, <https://github.com/cc-tweaked/CC-Tweaked/tree/v1.21.1-1.120.2>, with these prefixes:
  - `shared/` is `projects/common/src/main/java/dan200/computercraft/shared/`.
  - `core/` is `projects/core/src/main/java/dan200/computercraft/core/`.
  - `lua/` is `projects/core/src/main/resources/data/computercraft/lua/`.
  - `data/` is `projects/common/src/generated/resources/data/`.
  - `doc/` is the repo's `doc/` folder, which is also published at <https://tweaked.cc>.

## How a turtle works

### The computer inside

| Fact | Value | Source |
| --- | --- | --- |
| Language | Lua 5.2 on the Cobalt runtime, with some 5.3 features | `doc/reference/feature_compat.md:12` |
| Where programs run | On the Minecraft server, never in a player's game client | `shared/computer/blocks/AbstractComputerBlockEntity.java:412` |
| Disk space | 1,000,000 bytes per turtle | `pack/config/computercraft-server.toml:2` |
| Event queue | 256 events, and any event past that is dropped | `core/computer/ComputerExecutor.java:60`, `:277` |
| Longest run without yielding | 7 seconds, then the program gets the error "Too long without yielding", and 1.5 seconds later the computer is shut down | `core/computer/TimeoutState.java:24` to `:61` |
| Identity | A numeric ID assigned on first boot, plus an optional label | `shared/computer/blocks/AbstractComputerBlockEntity.java:412` |
| Who can open its screen | Any player who can reach it, since the only check is the vanilla container lock | `shared/computer/blocks/AbstractComputerBlockEntity.java:89` |
| JSON | `textutils.serialiseJSON` and `textutils.unserialiseJSON` are built in | `lua/rom/apis/textutils.lua:933`, `:936` |

A turtle keeps its files across a chunk unload or a server restart, and loses the running program and its variables.
A turtle that was on turns itself back on when its chunk loads again (`shared/computer/blocks/AbstractComputerBlockEntity.java:109`, `:174`).
On boot it runs a `startup` file from an attached disk drive if there is one, and otherwise `/startup.lua` and every file in `/startup/` (`doc/reference/startup.md`).

### The body

| Fact | Value | Source |
| --- | --- | --- |
| Inventory | 16 slots, laid out 4 by 4 | `shared/turtle/blocks/TurtleBlockEntity.java:52` |
| Upgrade slots | Two, left and right | `shared/turtle/apis/TurtleAPI.java:666`, `:686` |
| Upgrades CC: Tweaked ships | Diamond pickaxe, axe, shovel, hoe, and sword, crafting table, wireless modem, ender modem, and speaker | `data/minecraft/computercraft/turtle_upgrade/`, `data/computercraft/computercraft/turtle_upgrade/` |
| Changing upgrades | `turtle.equipLeft()` and `turtle.equipRight()` swap the upgrade with the item in the selected slot, while the program runs | `shared/turtle/apis/TurtleAPI.java:650` |
| What a pickaxe breaks | Any block that is not unbreakable | `shared/turtle/upgrades/TurtleTool.java:140`, `data/minecraft/computercraft/turtle_upgrade/diamond_pickaxe.json` |
| Reach | 2 blocks | `shared/turtle/core/TurtlePlayer.java:37` |

A turtle that mines and crafts uses both slots, one for the pickaxe and one for the crafting table.
Anything else, such as a modem, has to be swapped in from the inventory.

### What a turtle can do

Every function returns `true`, or `false` and a reason (`shared/turtle/apis/TurtleAPI.java:100` to `:801`).
The full reference is at <https://tweaked.cc/module/turtle.html>.

| Group | Functions |
| --- | --- |
| Move | `forward`, `back`, `up`, `down`, `turnLeft`, `turnRight` |
| Dig and attack | `dig`, `digUp`, `digDown`, `attack`, `attackUp`, `attackDown` |
| Place | `place`, `placeUp`, `placeDown`, which also use items such as buckets |
| Items | `select`, `getSelectedSlot`, `getItemCount`, `getItemSpace`, `getItemDetail`, `transferTo`, `drop`, `dropUp`, `dropDown`, `suck`, `suckUp`, `suckDown`, `compare`, `compareUp`, `compareDown`, `compareTo` |
| Sense | `detect`, `detectUp`, `detectDown`, `inspect`, `inspectUp`, `inspectDown` |
| Fuel | `getFuelLevel`, `getFuelLimit`, `refuel` |
| Upgrades | `equipLeft`, `equipRight`, `getEquippedLeft`, `getEquippedRight` |
| Craft | `craft`, only with a crafting table equipped |

### Speed

- The server runs at most one turtle command per game tick, and none while an animation plays (`shared/turtle/core/TurtleBrain.java:585`).
- A successful move, turn, dig, attack, place, drop, suck, refuel, equip, or craft starts an animation of 8 ticks, which is 0.4 seconds (`shared/turtle/core/TurtleBrain.java:63`, and the `playAnimation` calls in `shared/turtle/core/`).
- So a turtle moves 2.5 blocks per second through open space, and tunnels 1.25 blocks per second, since each block takes one dig and one move.
- A turtle refuses new commands once more than 16 are waiting (`shared/turtle/core/TurtleBrain.java:400`).
- All computers on the server share one Lua thread (`pack/config/computercraft-server.toml:44`).
- All computers together get 10 milliseconds of the server's main thread per tick, and one computer gets 5 (`pack/config/computercraft-server.toml:51`, `:57`).
  A turtle command waits for a later tick once that time is spent (`shared/turtle/core/TurtleBrain.java:589`), so each turtle slows down as the fleet grows.

### Fuel

- Moving one block costs 1 fuel, and no other CC: Tweaked action costs fuel (`shared/turtle/core/TurtleMoveCommand.java:61`, `shared/turtle/apis/TurtleAPI.java:548`).
- An item gives its furnace burn time in ticks, times 5, divided by 100 (`shared/turtle/FurnaceRefuelHandler.java:37`).
- A lava bucket gives 1,000 and hands back the empty bucket, and a block of coal gives 800.
  A furnace takes 200 ticks per item, a lava bucket smelts 100 items, and a block of coal smelts 80 (<https://minecraft.wiki/w/Smelting>).
- Coal and charcoal give 80 each, since one piece burns for 80 seconds, which is 1,600 ticks (<https://minecraft.wiki/w/Coal>).
- A turtle holds at most 20,000 fuel, and an advanced turtle 100,000 (`pack/config/computercraft-server.toml:206`, `:210`).
- A turtle with no fuel cannot move, and can still dig, place, craft, and talk to the control server (`shared/turtle/core/TurtleMoveCommand.java:55`).

### Movement limits

A move fails, with the reason in the second return value, when:

- a block that is not air or replaceable is in the way, or an entity that cannot be pushed (`shared/turtle/core/TurtleMoveCommand.java:44`, `:51`),
- the target is in a chunk that is not loaded, with "Cannot leave loaded world" (`:84`),
- the target is under spawn protection, outside the world border, or outside the build height (`:74` to `:88`).

### Digging and placing

- Drops go into the turtle's inventory, and whatever does not fit falls on the ground (`shared/turtle/TurtleUtil.java:45`).
- Nothing protects another turtle, a computer, or a chest from `turtle.dig()` (`shared/turtle/upgrades/TurtleTool.java:266`).
- A broken turtle becomes an item that keeps its ID, label, fuel, and upgrades, and its inventory spills out (`shared/turtle/blocks/TurtleBlockEntity.java:173`, `shared/turtle/blocks/TurtleBlock.java:139`).
  This also means one turtle can pick another up and carry it.
- `turtle.place()` cannot press buttons or flip levers (`shared/turtle/apis/TurtleAPI.java:218`).

### Sensing

- `turtle.inspect()`, `inspectUp()`, and `inspectDown()` return the name, state, and tags of the one block in front, above, or below (`shared/turtle/apis/TurtleAPI.java:722`).
- A turtle sees nothing to its sides, behind it, or further away without turning or moving.

### Position and facing

- CC: Tweaked gives a turtle no function that returns its coordinates or its facing (`shared/turtle/apis/TurtleAPI.java`).
- The `gps` API works out a position from four host computers that already know theirs.
  It needs a modem on the turtle, which takes an upgrade slot, and the hosts must sit in loaded chunks (`doc/guides/gps_setup.md`).
  It gives no facing.
- Advanced Peripherals adds a compass upgrade that returns the facing, and a Player Detector upgrade that gives the position while a player is online, as described under "What Advanced Peripherals adds".
- Without any of these, the turtle program has to start from a known position and facing and update them after every successful move and turn.
- A turtle placed by another turtle sits one block away in the direction of the place, and faces the same way as its parent (`shared/turtle/blocks/TurtleBlock.java:112`, `shared/turtle/core/TurtlePlayer.java:122`).
  So a parent that knows its own position and facing knows its child's.

### Ownership

- A turtle acts in the world as a fake player that carries the game profile of the player who placed it (`shared/turtle/core/TurtlePlayer.java:49`, `shared/turtle/blocks/TurtleBlock.java:147`).
- A turtle placed by another turtle gets the same owner, because the parent's fake player carries the owner's profile.
- A turtle with no owner acts as a profile named `[ComputerCraft]` (`shared/turtle/core/TurtlePlayer.java:29`).

### Crafting

- With a crafting table equipped, `turtle.craft()` crafts from the turtle's own inventory (`lua/rom/apis/turtle/turtle.lua:17`).
- The ingredients sit in a 3 by 3 block of the 4 by 4 inventory, and every other slot must be empty (`shared/turtle/upgrades/TurtleInventoryCrafting.java:30`, `:63`).
  So a turtle has to put everything else into a chest before it crafts.

### Containers and neighbours

- `drop` and `suck` use the face of the container that the turtle touches (`shared/turtle/core/TurtleDropCommand.java:44`).
- Any block next to a turtle that holds items is a peripheral with `size`, `list`, `getItemDetail`, `getItemLimit`, `pushItems`, and `pullItems`, and the pack disables none of them (`shared/peripheral/generic/methods/AbstractInventoryMethods.java:43`, `pack/config/computercraft-server.toml:34`).
- A turtle or computer next to a turtle is a peripheral with `turnOn`, `shutdown`, `reboot`, `getID`, `isOn`, and `getLabel` (`shared/computer/blocks/ComputerPeripheral.java:37`).
- A disk drive holds one item, so a turtle can drop a floppy disk into it, and the disk then shows up as a `disk` folder on every computer touching the drive (`shared/peripheral/diskdrive/DiskDriveBlockEntity.java:61`, `shared/peripheral/diskdrive/DiskDrivePeripheral.java:21`).

## Connecting a turtle to the control server

### Who opens the connection

The Minecraft server process opens the WebSocket, because that is where turtle programs run.
The control server must therefore be reachable from the machine that hosts the Minecraft server, and a player's game client plays no part.

### The Lua API

```lua
local ws, err = http.websocket({
  url = "wss://control.example.com/turtle",
  headers = { ["X-Fleet-Token"] = token },
  timeout = 30,
})
ws.send(textutils.serialiseJSON({ type = "hello", id = os.getComputerID() }))
local message = ws.receive(30) -- nil after 30 seconds, or when the socket closes
ws.close()
```

| Fact | Value | Source |
| --- | --- | --- |
| URL schemes | `ws://` and `wss://` | `core/apis/http/websocket/WebsocketClient.java:87` |
| Connect timeout | 30 seconds by default, 60 at most | `core/apis/HTTPAPI.java:32` |
| Methods on the socket | `receive([timeout])`, `send(message[, binary])`, `close()`, `getResponseHeaders()` | `core/apis/http/websocket/WebsocketHandle.java:67`, `:86`, `:111`, `:135` |
| Events | `websocket_success`, `websocket_failure`, `websocket_message`, `websocket_closed` | `core/apis/http/websocket/WebsocketClient.java:21`, `doc/events/` |
| Ping frames | The server answers a ping from the control server with a pong by itself, and Lua can neither see a ping nor send one | `core/apis/http/websocket/Websocket.java:111`, and Netty's `WebSocketProtocolHandler` at <https://netty.io/4.1/xref/io/netty/handler/codec/http/websocketx/WebSocketProtocolHandler.html> |

### Limits the pack ships

All of these are in `pack/config/computercraft-server.toml`.

| Setting | Value | Line |
| --- | --- | --- |
| HTTP API on | `true` | 64 |
| WebSockets on | `true` | 66 |
| Open WebSockets per computer | 4 | 76 |
| HTTP requests in flight per computer | 16 | 72 |
| Largest WebSocket message, each way | 131,072 bytes | 159 |
| Largest download and upload | 16 MiB and 4 MiB | 154, 157 |
| Bandwidth shared by all computers | 32 MiB per second each way | 83, 87 |
| Address rules, in order | deny `$private`, then allow `*` | 126, 148 |

### Which addresses a turtle can reach

- `$private` covers loopback, link local, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, multicast, `100.64.0.0/10`, and other reserved ranges (`core/apis/http/options/AddressPredicate.java:119`).
- A denied address fails with "Domain not permitted" (`core/apis/http/NetworkUtils.java:144`).
- So `ws://localhost` and a home network address are refused, even if the Minecraft server ran on the same network as the control server.
- Tailscale gives devices addresses from `100.64.0.0/10`, so a turtle cannot reach a Tailscale device address either (<https://tailscale.com/kb/1015/100.x-addresses>).
- Any public host name works.
- Whoever runs the Minecraft server can add an allow rule above the deny rule.
  On NeoForge 1.21.1 the file is `config/computercraft-server.toml` in the server folder, and a copy in `world/serverconfig/` overrides it for that world (<https://docs.neoforged.net/docs/1.21.1/misc/config>).

### Ways to give the control server a public address

A control server on this Mac is unreachable whenever the Mac sleeps, whichever tunnel carries it.
Every option can also drop a socket without warning, so the turtle program's reconnect loop is needed with all of them.
The quotes behind this table are in [`prior-art-and-network.md`](prior-art-and-network.md).

| Option | Address | Limits | Cost | While the Mac sleeps |
| --- | --- | --- | --- | --- |
| Cloudflare named tunnel to the Mac | A host name on a domain held at Cloudflare | Closes a socket that stays silent, after a time the docs do not state | Free | Unreachable |
| Cloudflare quick tunnel to the Mac | Changes at every start | No uptime guarantee, and 200 requests in flight | Free | Unreachable |
| ngrok free plan to the Mac | One fixed dev domain | 5 minute idle timeout, 20,000 HTTP requests and 1 GB out per month | Free | Unreachable |
| Tailscale Funnel to the Mac | `name.tailnet.ts.net` on port 443, 8443, or 10000 | A bandwidth limit the docs do not state, and the docs never mention WebSockets | All plans | Unreachable |
| The same program on a host that is always on | The host's own | None from a middleman | The host's price | Turtles stay connected |
| Cloudflare Workers with a Durable Object | `workers.dev` or an own domain | 100,000 requests a day on the free plan, where 20 incoming messages count as one request, and a deploy drops every socket | Free plan, or 5 dollars a month at least | Turtles stay connected |

Sources:
<https://developers.cloudflare.com/cloudflare-one/faq/cloudflare-tunnels-faq/>,
<https://developers.cloudflare.com/network/websockets/>,
<https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/>,
<https://ngrok.com/docs/pricing-limits/free-plan-limits>,
<https://tailscale.com/docs/features/tailscale-funnel>,
<https://developers.cloudflare.com/durable-objects/platform/limits/>,
<https://developers.cloudflare.com/durable-objects/platform/pricing/>.

### What these facts require of the turtle program

1. **Receive in a coroutine of its own.**
   A turtle function waits for a `turtle_response` event, and the `parallel` API only hands a coroutine the events that match what it waits for (`shared/turtle/core/TurtleBrain.java:732`, `lua/rom/apis/parallel.lua:90`).
   A program with one coroutine never sees a `websocket_message` that arrives during a move.
   The turtle program must run a receive loop next to its worker with `parallel.waitForAny`, and keep incoming messages in a Lua table.
2. **Reconnect.**
   The socket closes when the Minecraft server restarts, when the turtle's chunk unloads, and when the control server goes away, so the turtle program retries with a growing delay.
3. **Resume after a restart.**
   The turtle program keeps its position, facing, and current job in a file, and `/startup.lua` picks them up.
4. **Look before digging.**
   The turtle program inspects a block before it digs, and never digs a block whose name starts with `computercraft:turtle`.
5. **Report on a timer.**
   A pong only proves that the socket is open, so the turtle program sends a short status message on a timer to prove that the program itself still runs.
6. **Carry a secret.**
   A public address can be found by anyone, so each turtle sends a token that the control server checks.
   Any player who can reach a turtle can read that token from its files.

## Self replication

### What one new turtle costs

These are CC: Tweaked's own recipes, from `data/computercraft/recipe/`.

| Part | Ingredients | Source |
| --- | --- | --- |
| Computer | 7 stone, 1 redstone dust, 1 glass pane | `computer_normal.json` |
| Turtle | 7 iron ingots, 1 computer, 1 wooden chest | `turtle_normal.json` |
| Mining upgrade | 1 diamond pickaxe, which is 3 diamonds and 2 sticks | `data/minecraft/computercraft/turtle_upgrade/diamond_pickaxe.json` |
| Crafting upgrade | 1 crafting table, which is 4 planks | `data/minecraft/computercraft/turtle_upgrade/crafting_table.json` |

A turtle item crafted in a row with a tool on its left, its right, or both comes out with those upgrades equipped (`shared/turtle/recipes/TurtleUpgradeRecipe.java:43`).

In raw materials, one turtle that mines and crafts costs:

- 7 cobblestone, smelted into stone,
- 7 raw iron, smelted into ingots,
- 3 diamonds,
- 1 redstone dust,
- 1 glass pane, where 6 smelted sand make 16 panes,
- 4 logs, for the 14 planks in the chest, the crafting table, and the sticks.

The first turtle also needs these once:

- a furnace, which is 8 cobblestone,
- a disk drive, which is 7 stone and 2 redstone dust (`disk_drive.json`),
- a floppy disk, which is 1 redstone dust and 1 paper (`shared/media/recipes/DiskRecipe.java:38`),
- a chest to hold its items while it crafts.

### How a child gets its program

A new turtle has no files, and the only way another turtle can put files on it is a floppy disk in a disk drive.

1. The parent places the child with `turtle.place()`.
2. The parent places a disk drive that touches the child, and drops in a floppy disk that holds a `startup.lua`.
3. The parent turns the child on with `peripheral.call(side, "turnOn")`.
4. The child boots and runs the disk's `startup.lua`, since `shell.allow_disk_startup` is on by default (`lua/bios.lua:617`).
5. That file downloads the turtle program from the control server with `http.get`, saves it as the child's own `/startup.lua`, sets a label, and starts it.
6. The child connects to the control server, and the parent reports the child's position and facing.
7. The parent takes the floppy disk and the disk drive back.

A floppy disk holds 125,000 bytes (`pack/config/computercraft-server.toml:4`).
Keeping only a small download script on it means the control server always hands out the current turtle program.

A disk's startup file wins over the turtle's own while the drive is attached (`doc/reference/startup.md`), so step 7 has to happen before the child next reboots.

### Fuel for a growing fleet

- Coal ore gives coal directly, at 80 fuel each.
- Logs smelt into charcoal, at 80 fuel each.
- Lava gives 1,000 fuel per bucket, and the bucket, which is 3 iron ingots, comes back empty for the next trip.

### What limits growth

- **Diamonds.** Every turtle that mines needs 3.
- **Server time.** The 10 milliseconds per tick are shared, so a larger fleet makes every turtle slower.
- **Loaded chunks.** A turtle stops when its chunk unloads and cannot enter an unloaded one.
  A Chunk Controller lifts this for the turtle that carries it, and costs an ender eye, which mining alone does not produce.
- **Upgrade slots.** A pickaxe, a crafting table, and a Chunk Controller are three upgrades for two slots, so a turtle has to swap one in from its inventory when it changes from mining to crafting.
- **Other players.** Growth doubles by design, so the control server has to approve each new turtle, hold the fleet under a set size, and be able to stop every turtle at once.

## What Advanced Peripherals adds

Advanced Peripherals 0.8.2a gives a turtle chunk loading, its facing, ore scanning, cheap travel over long distances, fuel from stored energy, and access to a storage network.
The pack ships no config for these features, so the mod's defaults apply unless the server changed them.
Paths that start with `ap/` are in the mod's source at tag `1.21.1-0.8.2a`, under <https://github.com/IntelligenceModding/AdvancedPeripherals/tree/1.21.1-0.8.2a/src/main/java/de/srendi/advancedperipherals>.
Every method, default, and recipe is in [`advanced-peripherals.md`](advanced-peripherals.md).

| What it gives | Item to equip | Lua type | How it works | Source |
| --- | --- | --- | --- | --- |
| Chunk loading | Chunk Controller, which is 4 iron ingots, 4 redstone dust, and 1 ender eye | `chunky` | Keeps the turtle's own chunk loaded with no program running, and across a server restart. The radius is a server setting, 0 by default. The chunk stays loaded for 10 to 11 minutes after the upgrade comes off. | `ap/common/configuration/PeripheralsConfig.java:349` to `:355`, `ap/common/addons/computercraft/peripheral/ChunkyPeripheral.java:40` |
| Facing | A vanilla compass | `compass` | `getFacing()` returns `north`, `south`, `east`, or `west`. | `ap/common/addons/computercraft/peripheral/CompassPeripheral.java:28` |
| Position | Player Detector | `player_detector` | `getPlayer(name)` returns a player's coordinates and that player's offset from the turtle, which together give the turtle's own coordinates once its facing is known. It works only while a real player is online in the same dimension. | `ap/common/addons/computercraft/peripheral/PlayerDetectorPeripheral.java:228`, `ap/common/configuration/PeripheralsConfig.java:227` |
| Ore scanning | Geo Scanner | `geo_scanner` | `scanBlocks(radius)` returns every block that is not air in a cube around the turtle. It is free up to radius 8, costs 330 fuel at radius 9 and 5,274 at radius 16, and has a 2 second cooldown. `chunkAnalyze()` counts the ores in the turtle's chunk for free. | `ap/common/addons/computercraft/peripheral/GeoScannerPeripheral.java:76`, `:87`, `ap/common/addons/computercraft/operations/SphereOperation.java:14` |
| Travel | End Automata Core | `end_automata` | `savePoint(name)` stores where the turtle stands, and `warpToPoint(name)` moves it there from any distance in the same dimension for fuel equal to the square root of the distance. | `ap/common/addons/computercraft/peripheral/plugins/AutomataWarpingPlugin.java:94`, `:130`, `ap/common/addons/computercraft/operations/SingleOperation.java:21` |
| Fuel from energy | Weak Automata Core | `weak_automata` | `chargeTurtle()` turns the energy in a held item into fuel, at 575 FE for each point of fuel. | `ap/common/addons/computercraft/peripheral/plugins/AutomataChargingPlugin.java:25`, `ap/common/configuration/MetaphysicsConfig.java:24` |
| A storage network | ME Bridge or RS Bridge, which are blocks | `me_bridge`, `rs_bridge` | A turtle beside the bridge can take named items with `exportItem`, hand items over with `importItem`, and start a craft with `craftItem`. | `ap/common/addons/computercraft/peripheral/AbstractStorageSystemPeripheral.java:281`, `:301`, `:737` |

What to know before relying on these:

- An End Automata Core has no crafting recipe.
  A turtle with a Weak Automata Core equipped makes one by feeding a second weak core to 10 endermen (`ap/common/items/WeakAutomataCore.java:40`).
- A Geo Scanner at radius 8 can return up to 4,913 block tables, which can exceed the 131,072 bytes that one WebSocket message holds, so the turtle program has to filter the result before it sends it.
- Method names differ from the mod's docs and older versions: the scan is `scanBlocks`, and the list of warp points is `listPoints`.
- Read from the code and not tested: a Chunk Controller left on a turtle during a warp to another dimension throws an error inside the server's tick (`ap/common/util/ChunkManager.java:135`), a warp does not check that its destination is empty, and a failed warp still spends its fuel.

## Keeping the fleet running while its owner is offline

Under the settings the pack ships, a claim stops keeping its chunks loaded once the whole team has logged off.
The fleet therefore needs either a change by whoever runs the server, or a chunk loader that works without its owner.

### FTB Chunks

The pack ships no server config for FTB Chunks, so the mod's defaults apply.
Sources are in FTB Chunks at tag `v2101.1.25`, file [`FTBChunksWorldConfig.java`](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/FTBChunksWorldConfig.java).

| Setting | Default | Line |
| --- | --- | --- |
| Claimed chunks per player | 500 | 70 |
| Force loaded chunks per player | 25 | 86 |
| `force_load_mode` | `default`: chunks stay loaded offline only if a team member holds the FTB Ranks permission `ftbchunks.chunk_load_offline` | 84, 153 |

No rank that FTB Ranks creates by default grants that permission ([`RankManagerImpl.java`](https://github.com/FTBTeam/FTB-Ranks/blob/v2101.1.5/common/src/main/java/dev/ftb/mods/ftbranks/impl/RankManagerImpl.java), lines 259 to 275).
Whoever runs the server can set `force_load_mode` to `always` or grant the permission.
A teammate who stays online also keeps the team's chunks loaded.

### Chunk loaders the pack turns off

- The Mekanism Anchor Upgrade has no recipe (`pack/kubejs/server_scripts/mods/Mekanism/Recipes.js:21`).
- PneumaticCraft drones and Programmable Controllers stop loading chunks 300 seconds after their owner logs out (`pack/config/pneumaticcraft-common.toml:474`).
- Flux Networks chunk loading is off (`pack/config/fluxnetworks-server.toml:20`).

### Chunk loaders that remain

| Block | What it loads | Notes | Source |
| --- | --- | --- | --- |
| Advanced Peripherals Chunk Controller, equipped on a turtle | The chunk the turtle is in, wherever it goes | Needs no program and no claim, and the mod sets no limit on how many turtles carry one. Costs 4 iron ingots, 4 redstone dust, and 1 ender eye. | See "What Advanced Peripherals adds" |
| Railcraft World Spike | The 3 by 3 chunks around it, from the moment it is placed | No fuel, no power, and no owner check, so a turtle can place it and dig it up again. Costs 4 gold ingots, 2 diamonds, 2 obsidian, and 1 ender pearl. | [`WorldSpikeBlock.java`](https://github.com/Sm0keySa1m0n/Railcraft/blob/1.2.18/src/main/java/mods/railcraft/world/level/block/worldspike/WorldSpikeBlock.java#L41-L65) |
| Mekanism Dimensional Stabilizer | Up to 5 by 5 chunks while powered | A peripheral of type `dimensionalStabilizer`, with `setChunkLoadingAt(x, z, load)`. | `data/mekanism/computer_help/methods.csv` in the Mekanism jar, `pack/config/Mekanism/general.toml:4` |
| Applied Energistics 2 Spatial Anchor | Every chunk its network touches, for network power | Whether it needs its owner online was not read. | The AE2 guide page in the jar |
| Immersive Engineering Resonanz Observer, Nature's Aura World Eye | An area around the block | Whether they need their owner online was not read. | The mods' jars |

Whether a turtle keeps running in a chunk held by a World Spike needs a test in the game, because the spike asks for a loaded chunk without full chunk ticks.

## Where a turtle may dig and build

A turtle acts as its owner, so FTB Chunks treats it as that player.
Under the mod's defaults a turtle can dig and place in unclaimed land, in its owner's team's claims, and in the claims of allied teams.
It is blocked in any other team's claim, and FTB Chunks logs the attempt.
A turtle with no owner is blocked inside every claim unless that team opts in.
Sources: [`ChunkTeamDataImpl.java`](https://github.com/FTBTeam/FTB-Chunks/blob/v2101.1.25/common/src/main/java/dev/ftb/mods/ftbchunks/data/ChunkTeamDataImpl.java#L303-L316), and `FTBChunksWorldConfig.java` lines 64, 102, 104, and 113.

## Supply lines

A roaming turtle can send items home and take fuel without travelling, by carrying a linked chest.

- An Ender Storage ender chest holds 27 slots, exposes a normal item inventory, and keeps its frequency when it is broken and placed again (`pack/config/EnderStorage.cfg:8`, [`BlockEnderStorage.java`](https://github.com/TheCBProject/EnderStorage/blob/1.21.1/src/main/java/codechicken/enderstorage/block/BlockEnderStorage.java) line 70).
  It costs 4 blaze rods, 2 obsidian, wool, a chest, and an ender pearl.
- A DimStorage Dimensional Chest behaves the same way.
- The turtle places the chest, drops its haul in, takes fuel out, and digs the chest up.
  The base keeps the same frequency stocked with fuel.
- `turtle.suck()` only takes the first stack in a container.
  To take a chosen slot, a turtle that touches two containers can move items between them with `pushItems` and `pullItems`, since every peripheral attached to a computer can be named as the other end (`core/apis/PeripheralAPI.java:155`, `projects/forge/src/main/java/dan200/computercraft/shared/peripheral/generic/methods/InventoryMethods.java:75`).

None of this was tested in the game.

## What in the pack can stop the fleet

- **Item clearing.** Crash Utilities checks every 5 minutes, and when more than 1,000 item entities are loaded it removes all of them (`pack/config/crashutilities-server.toml:1` to `:10`).
  Turtles must not leave items on the ground, and a fleet that spills items can trigger the clear for every player.
- **The ban list.** A pack script lets whoever runs the server ban a block entity, and a banned one turns into a sign when its chunk loads (`pack/kubejs/server_scripts/banlist_script.js`).
  The list is empty as shipped.
- **Profilers.** spark and Observable are installed, so a fleet that slows the server shows up by name.

## What exists already

Outside programs that drive turtles over a WebSocket exist, and none of them grows a fleet from raw resources.
The full survey, with every source line, is in [`prior-art-and-network.md`](prior-art-and-network.md).

| Project | What it is | What it shows |
| --- | --- | --- |
| [ottomated/turtle-gambit](https://github.com/ottomated/turtle-gambit) | TypeScript on Node, a 3D view of every block seen, last changed in 2020. It shares this project's name. | The control server sends Lua text that the turtle runs. A command has no timeout, and every turtle shares one queue, so one lost reply stalls the fleet. |
| [runi95/turtle-control-panel](https://github.com/runi95/turtle-control-panel) | TypeScript, Next.js, and SQLite, with path finding and a 3D map. The most developed one, last changed in March 2026. | Tasks run on the control server, one step per message. Its author chose not to automate replication. |
| [AlicornLunaa/rusty_turtles](https://github.com/AlicornLunaa/rusty_turtles) | A control server written in Rust. | The only one that sends a fixed list of actions instead of Lua text. It finds facing by moving one block between two GPS fixes. |
| [exa-byte/CCTurtleRemoteController](https://github.com/exa-byte/CCTurtleRemoteController) | A controller with a replicate button. | The turtle owns its position and writes it to a file after every move, and a child gets its parent's position through the floppy disk. |
| [Jumbub/replicating-robots](https://github.com/Jumbub/replicating-robots), turtlogenesis | Lua programs that run inside the game. | Replication from raw resources has only been done this way. Both smelt by dropping fuel in from the side, input from above, and pulling output from below. |
| [west3436/claudecraft](https://github.com/west3436/claudecraft), [pants-the-person/cc-mcp](https://github.com/pants-the-person/cc-mcp), [slashracer5/computercraft-live-mcp](https://github.com/slashracer5/computercraft-live-mcp) | Projects that let a language model drive a computer or turtle. | They give the model a closed list of tools, and run long work as a job on the turtle that survives a reboot. |

What these projects teach:

1. **Give every command an ID and a timeout.**
   Of the nine control servers whose code was read, eight send Lua text for the turtle to run, and a search of their code found no timeout on a sent command.
2. **Let the turtle own its position.**
   Position drift is the failure users report most, and it comes from the control server guessing the start or missing a move during a shutdown.
3. **Copy the program off the floppy disk.**
   turtle-gambit left the child's program on the floppy, and the child lost it when the parent took the drive away.
4. **Keep the floppy's file small and the address stable.**
   Two turtle programs outgrew the floppy's size limit, and turtle-gambit's address changed each time its tunnel restarted.
5. **Expect hours per copy.**
   One author reports 2 hours 50 minutes for a full replication in vanilla Minecraft, and another measured 6,959 seconds with tree growth sped up.
   The first also says their program "would not work with any modpacks, simply because of the large numbers of different blocks".
6. **Treat text from the game as data.**
   Sign text, item names, and chat can hold anything another player writes, so an AI agent must never take them as instructions.
7. **Watch the Geo Scanner.**
   A user of turtle-control-panel on All the Mods 10 reports that sending a Geo Scanner result fails with "Too long without yielding" ([issue 19](https://github.com/runi95/turtle-control-panel/issues/19)).

## Other mods in the pack

The full survey is in [`other-mods.md`](other-mods.md).

### Mods a computer can drive

| Mod | What a computer or turtle can do with it |
| --- | --- |
| Mekanism 10.7.19 | Most machines are peripherals. A computer can run a Digital Miner (`start`, `stop`, `setRadius`, `addFilter`), a Dimensional Stabilizer, and a Formulaic Assemblicator that crafts on command. Setters work only when the machine's security is Public. The pack's Digital Miner recipe needs vibranium. |
| PneumaticCraft 8.2.24 | A Drone Interface, type `drone_interface`, lets a computer command a drone to dig, place, pick up items, move items in and out of inventories, craft, and go to a place. |
| Create 6.0.10 | 18 peripherals. A Stock Ticker's `requestFiltered` orders items out of a Create logistics network to a named address, and Packagers, Frogports, and Postboxes send and receive packages. |
| Extreme Reactors 2.4.28 | Full reactor and turbine control through computer ports. |
| Immersive Engineering 12.4.2 | Mostly status reads on its multiblock machines. |

Create Crafts & Additions, Draconic Evolution, Supplementaries, Energy Meter, Logistics Network, Modular Bees, Neo Vitae, and Ars Controle add smaller peripherals.

### Automation that needs no computer

- Super Factory Manager runs a text program that moves items, fluids, and energy between labelled inventories, which suits keeping an ender chest stocked with fuel.
- Integrated Dynamics with Integrated Scripting is a second scripting system for base logistics.

### Machines that mine or build without turtles

- Mining: the Mekanism Digital Miner, the Additional Enchanted Miner quarry, the RFTools Builder, and the Modern Industrialization quarries.
  Pack scripts make the first three expensive.
- Building: the RFTools Builder, Create's Schematicannon, and MineColonies builders.
- The pack also has a dimension made for mining (`pack/kubejs/server_scripts/modpack/miningDim.js`).

## Choices still open

Each choice below is still to be made.
The pick is a recommendation, with its reason.

### 1. Where the control server runs

- **This Mac, behind a Cloudflare named tunnel.** Everything runs and is debugged in one place, and the fleet loses the control server whenever the Mac sleeps.
- **An ordinary program on a host that is always on.** The same program as on the Mac, reachable all day, for the price of the host.
- **Cloudflare Workers with a Durable Object.** Turtles stay connected, free within the plan's daily limits, but the program must be written for that platform, which counts incoming messages against those limits and resets its memory when idle.

Pick: write one ordinary long running program that keeps its state in a SQLite file, run it on this Mac behind a named tunnel while it is being built, and move it unchanged to a host that is always on once the fleet has to run unattended.
Path finding and the map of seen blocks need a process that stays up, the most developed existing project runs this way, and the same code runs in both places.

### 2. How the control server gives a turtle work

- **Lua text that the turtle runs on arrival.** Eight of nine existing projects do this, one step per message, so a turtle stops whenever the connection does.
- **A fixed list of actions.** Safe and simple, and an AI agent cannot write a new behaviour.
- **Jobs.** A job is a Lua program with an ID and a time limit, which the turtle program runs in a protected call beside a small library for moving, tracking position, and digging safely.

Pick: jobs.
The goals ask for AI agents that write programs, a turtle keeps working through a dropped connection, and every job ends in a result, an error, or a timeout.
A single step is a job of one line.

### 3. How a turtle knows where it is

- **GPS hosts.** Four computers with modems in a loaded chunk, and a modem on every turtle.
- **The turtle tracks itself.** The first turtle's coordinates and facing are typed in once, the turtle program saves them after every move and turn, and each child gets its position from its parent.

Pick: the turtle tracks itself.
It needs no extra blocks and no upgrade slot, and it avoids the drift that existing projects report when the control server does the tracking.
A compass or a Player Detector can check a turtle whose position is in doubt.

### 4. How the fleet stays loaded while its owner is offline

- **A server setting.** Whoever runs the server sets FTB Chunks `force_load_mode` to `always`, and the fleet works inside 25 force loaded chunks for each player.
- **A Chunk Controller on each turtle.** The loaded chunk follows the turtle, with no claim and no limit, for an ender eye each.
- **A World Spike at each work site.** One block loads 3 by 3 chunks, for 2 diamonds, 4 gold ingots, 2 obsidian, and an ender pearl.

Pick: a Chunk Controller on each turtle that leaves the base, once a test in the game confirms that it works with the server's settings.

### 5. How AI agents reach the fleet

- **A Model Context Protocol server inside the control server.** Agents get a closed list of typed tools, such as list turtles, read a turtle, read the map, start a job, cancel a job, approve a new turtle, and stop everything.
- **A command line tool.** Agents run commands and read their output.

Pick: the Model Context Protocol server, since Claude Code and Codex both support it and a closed list is what the existing model driven projects settled on.
Text that comes from the game is always passed to an agent marked as data.

### 6. How large the fleet may grow

Pick: a limit of 4 turtles until one replication has run from start to finish under watch, raised after that.

## Questions the sources cannot answer

1. Who runs the Minecraft server, and will they change a setting if asked?
2. Does the server have rules about automation, lag, or chunk loading, and how many other players share it?
3. Is there a domain at Cloudflare that the control server's address can sit on?
4. Which FTB Teams team is the turtles' owner on, and is a teammate usually online?
5. What is the one turtle today: normal or advanced, which upgrades, how much fuel, and where?
6. May the first turtle be handed starter items, such as ender eyes and diamonds, or must the fleet start from nothing?

## Not verified

- Nothing was run in the game, so every behaviour here is read from source code, config files, or docs.
- The server's own files were not read: its mod versions, its CC: Tweaked, FTB Chunks, FTB Ranks, and Advanced Peripherals settings, and its ban list.
- Whether Cloudflare, ngrok, or Tailscale accept the WebSocket handshake that CC: Tweaked sends.
- Whether a turtle keeps running in a chunk held by a World Spike, and whether a turtle with a Chunk Controller at radius 0 can always step into the next chunk.
- That a child faces the same way as its parent, and that an ender chest keeps its frequency when a turtle digs it up.
- Which face of a furnace takes input, fuel, and output for a turtle.
  Two existing replication programs use input from above, fuel from the side, and output from below.
- The three Advanced Peripherals hazards listed under "What Advanced Peripherals adds".
- Whether any replication program works in this pack, with its extra ores and blocks.

## Research notes

The detail behind this document, with every source line, is in three notes:

- [`advanced-peripherals.md`](advanced-peripherals.md)
- [`other-mods.md`](other-mods.md)
- [`prior-art-and-network.md`](prior-art-and-network.md)

The notes call the control server "the hub".
They also cite copies of source code in a temporary folder that will not last, and the GitHub links beside those paths point at the same files.
