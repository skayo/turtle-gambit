# What All the Mods 10 adds and blocks

The pack is version 8.7 on Minecraft 1.21.1 and NeoForge 21.1.268, with CC: Tweaked 1.120.2 and Advanced Peripherals 0.8.2a.
Every value here is a default read from the install on this Mac, and the server's own config was not read.

## Advanced Peripherals upgrades

A turtle equips each of these like any upgrade and reaches it with `peripheral.find(type)`.

| Gives | Equip | Type | What it does |
| --- | --- | --- | --- |
| Chunk loading | Chunk Controller: 4 iron ingots, 4 redstone dust, 1 ender eye | `chunky` | Keeps the turtle's own chunk loaded, with no program running and across a server restart. The chunk stays loaded 10 to 11 minutes after the upgrade comes off. |
| Facing | A vanilla compass | `compass` | `getFacing()` returns `north`, `south`, `east`, or `west`. |
| Position | Player Detector | `player_detector` | `getPlayer(name)` returns a player's coordinates and offset from the turtle, which give the turtle's coordinates once its facing is known. A real player must be online in the same dimension. |
| Ore scanning | Geo Scanner | `geo_scanner` | `scanBlocks(radius)` returns every block that is not air in a cube: free to radius 8, 330 fuel at 9, 5,274 at 16, with a 2 second cooldown. `chunkAnalyze()` counts the ores in the turtle's chunk for free. |
| Travel | End Automata Core | `end_automata` | `savePoint(name)` stores where the turtle stands, and `warpToPoint(name)` returns it there from any distance in the same dimension, for fuel equal to the square root of the distance. |
| Fuel from energy | Weak Automata Core | `weak_automata` | `chargeTurtle()` turns the energy in a held item into fuel, at 575 FE per point. |

- An ME Bridge or RS Bridge block gives a turtle beside it a storage network: `exportItem` takes named items, `importItem` hands items over, and `craftItem` starts a craft.
- An End Automata Core has no recipe.
  A turtle with a Weak Automata Core equipped makes one by feeding a second weak core to 10 endermen.
- Filter a scan on the turtle before sending it.
  A scan at radius 8 can return up to 4,913 block tables, which can exceed one message, and a user on this pack reports the result failing with "Too long without yielding".
- The mod's docs are out of date: the scan is `scanBlocks`, and the list of warp points is `listPoints`.
- **Untested:** a Chunk Controller on a turtle during a warp to another dimension throws an error inside the server's tick, a warp does not check that its destination is empty, and a failed warp still spends its fuel.

## Chunk loading

A turtle runs only in a loaded chunk.

- **FTB Chunks claims.** A player may force load 25 chunks, and they unload once the whole team is offline.
  Whoever runs the server can change that by setting `force_load_mode` to `always` or by granting the permission `ftbchunks.chunk_load_offline`.
- **Chunk Controller on a turtle.** The loaded chunk follows the turtle, with no claim and no limit on how many turtles carry one.
  **Untested:** at the default radius of 0 the turtle can still step into the next chunk.
- **Railcraft World Spike.** Placing it loads the 3 by 3 chunks around it, with no fuel and no owner check, so a turtle can place it and dig it up again.
  It costs 4 gold ingots, 2 diamonds, 2 obsidian, and 1 ender pearl.
  **Untested:** a turtle keeps running in a chunk the spike holds.
- **Mekanism Dimensional Stabilizer.** It loads up to 5 by 5 chunks while powered, and is a peripheral of type `dimensionalStabilizer`.
- The pack turns off the Mekanism Anchor Upgrade and Flux Networks chunk loading, and stops PneumaticCraft chunk loading 300 seconds after its owner logs out.

## Claims

Under FTB Chunks defaults a turtle can dig and place in unclaimed land, in its owner's team's claims, and in allied teams' claims.
It is blocked in every other team's claim, and the attempt is logged.

## Supply lines

- An Ender Storage ender chest holds 27 slots and keeps its frequency when it is broken and placed again, and so does a DimStorage Dimensional Chest.
  The ender chest costs 4 blaze rods, 2 obsidian, wool, a chest, and an ender pearl.
- A roaming turtle places the chest, drops its haul in, takes fuel out, and digs the chest up, while the base keeps that frequency stocked.
- **Untested:** the chest keeps its frequency when a turtle is the one that digs it up.

## What can stop the fleet

- **Item clearing.** Every 5 minutes Crash Utilities removes every item on the ground if more than 1,000 are loaded, so a turtle leaves nothing on the ground.
- **The ban list.** Whoever runs the server can ban a block entity through a ban list the pack ships, and a banned one turns into a sign when its chunk loads.
- **Profilers.** spark and Observable are installed, so a fleet that slows the server shows up by name.

## Other mods

Mekanism machines, PneumaticCraft drones, Create's logistics blocks, and Extreme Reactors are peripherals a computer can drive.
When a script needs one, its type names and methods are in `research/other-mods.md`.
