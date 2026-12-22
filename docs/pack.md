# What All the Mods 10 adds and blocks

The pack is version 8.7, on Minecraft 1.21.1 and NeoForge 21.1.268, with CC: Tweaked 1.120.2 and Advanced Peripherals 0.8.2a.
Every value here is a default, read from a local install of the pack.
The Minecraft server's own config was not read, and it may differ.

## Advanced Peripherals upgrades

A turtle equips each of these like any other upgrade, and its program reaches it with `peripheral.find(type)`.

| What it gives | Item to equip | Type | How it works |
| --- | --- | --- | --- |
| Chunk loading | Chunk Controller: 4 iron ingots, 4 redstone dust, 1 ender eye | `chunky` | Keeps the turtle's own chunk loaded, even with no program running and across a server restart. The chunk stays loaded for 10 to 11 minutes after the upgrade comes off. |
| Facing | A vanilla compass | `compass` | `getFacing()` returns `north`, `south`, `east`, or `west`. |
| Position | Player Detector | `player_detector` | `getPlayer(name)` returns a player's coordinates and that player's offset from the turtle. Once the turtle's facing is known, these give the turtle's own coordinates. A real player must be online in the same dimension. It costs no fuel and has no cooldown, and on the pack's server it worked from any distance on 2026-12-21. `isPlayerInRange(range, name)` is false for a player in another dimension by the mod's code, which is **untested**. |
| Ore scanning | Geo Scanner | `geo_scanner` | `scanBlocks(radius)` returns every block that is not air in a cube around the turtle. It is free up to radius 8, costs 330 fuel at radius 9 and 5,274 at radius 16, and has a 2 second cooldown. `chunkAnalyze()` counts the ores in the turtle's chunk for free. |
| What a block holds | Block Reader: 4 iron ingots, 2 blocks of redstone, 1 observer, 1 full wired modem, 1 Peripheral Casing | `block_reader` | `getBlockData()` returns all that the game saves about the block ahead of the turtle, such as the items in it, and takes a tick. It reads no block above or below. |
| Travel | End Automata Core | `end_automata` | `savePoint(name)` stores where the turtle stands. `warpToPoint(name)` moves it back there from any distance in the same dimension, for fuel equal to the square root of the distance. |
| Right clicks | Weak Automata Core | `weak_automata` | `useOnBlock()` right clicks a block with the item in the selected slot, for 1 fuel, and then rests for 5 seconds. It opens trapdoors and switches on wired modems, which `place()` can't. |
| Fuel from energy | Weak Automata Core | `weak_automata` | `chargeTurtle()` turns the energy in a held item into fuel, at 575 FE per point of fuel. |

- An ME Bridge or RS Bridge is a block that gives a turtle beside it the use of a storage network.
  `exportItem` takes named items out, `importItem` puts items in, and `craftItem` starts a craft.
- An End Automata Core has no recipe.
  A turtle with a Weak Automata Core equipped makes one by feeding a second weak core to 10 endermen.
- The control server refuses warps, feeding, and all else that the core rule in `docs/design.md` doesn't cover.
- A scan at radius 8 returns 4,913 block tables in solid ground, and took 31 to 96 milliseconds with the whole pack.
  Sent as they are, they do not fit in one message, so the turtle packs them, as `docs/connection.md` describes.
- On the pack's server, a turtle's Geo Scanner worked on 2026-12-13.
- The mod's docs are out of date: the scan is `scanBlocks`, and the list of warp points is `listPoints`.
- **Untested:** the code shows three things to plan for with warps.
  Take a Chunk Controller off before a warp to another dimension, since leaving it on causes an error on the server.
  Make sure the destination is empty, since the warp does not check.
  A failed warp still spends its fuel.

## Ores

These numbers come from a simulation that fills solid ground with the ore veins from the pack's files, so caves are left out.

About 1 block in 20 is ore, in more than 40 kinds.
Out of every 1,000 blocks at a height, these are:

| Height | Iron | Coal | Redstone | Gold | Diamond | Every kind |
| --- | --- | --- | --- | --- | --- | --- |
| 50 | 1 | 9 | 0 | 0 | 0 | 38 |
| 26 | 5 | 5 | 0 | 0 | 0 | 46 |
| 10 | 5 | 2 | 1 | 1 | 0 | 50 |
| -10 | 3 | 0 | 1 | 2 | 1 | 59 |
| -30 | 1 | 0 | 1 | 2 | 2 | 47 |
| -54 | 1 | 0 | 4 | 1 | 2 | 37 |

- The script `strip_mine` takes 10 to 15 ore blocks a minute.
  Its tunnels are 3 blocks apart, and wider ones would be at most 14% faster and take less from the same area.
- The goal `mine_ore` got turtles with a Geo Scanner 200 to 340 diamonds an hour each, on the whole pack on 2026-12-13.
  Four turtles worked from the bottom up for 20 minutes, and these numbers include a shaft of some 140 blocks and the trips home.
  Each diamond came with 7 to 10 blocks of stone and dirt, and each turtle burned 60 to 75 coal an hour.
- From height -30 to 0, a turtle's 16 slots are full after about 4 minutes of mining, with some 9 kinds of ore and 6 kinds of stone in them.
- A mine of 48 by 48 blocks beside the turtle's home takes 2,700 to 4,600 fuel, with a trip home whenever the slots are full.
  From height 26 up, it finds more than that in coal, and at -10 it finds none.
- In a simulation of mining one height after another, a turtle started with 5,600 fuel and brought home 500 to 600 blocks of ore an hour, in 7 or 8 trips.
  From height 36 down to -34, it lived on the coal it dug for about 6 hours.
  From -18 down to -54 it found no coal, took about 50 an hour out of the storage, and found about 80 diamonds in 6 hours.

## Stone in bulk

Two turtles dug stone with the script `quarry` on the pack's server on 2026-12-13, some 40 blocks below home and in ground that had been strip mined before.

- Each dug 70 blocks a minute and got 1.5 blocks out of 1 fuel, trips to the chests included.
  So 1 coal lasts for about 120 blocks, and a bucket of lava for about 1,500.
- They found no coal in their first 1,800 blocks.
  The strip mine had already taken what it saw there.
  So a quarry in such ground needs its fuel from elsewhere.
- A turtle brought up some 470 blocks at a time, since every kind of ore takes a slot of its own.
- At heights 20 to 39, a quarter of the rock that turtles saw there was granite, diorite, or andesite.
  They lie in patches some 8 to 16 blocks wide, and the map shows where earlier tunnels met one.

## Lava as fuel

An Extractor, from the mod XyCraft, makes a bucket of lava every 100 seconds.
It needs no power and uses nothing up.
That is 36,000 fuel an hour, as much as 450 coal gives.
A turtle that strip mined for a night on the pack's server burned 4,000 an hour.

These blocks go on top of each other, from the floor up:

1. A tank or a cauldron, with at least one side free for a modem or a turtle.
2. The Extractor, placed against the underside of the dripstone.
   Placed from the side, it faces the wrong way and does nothing.
3. A block of dripstone.
4. Lava from one bucket, with a block on each of its four sides and on top.
   A turtle that moves into lava destroys it.

A turtle can build all of it.
It pours the lava with `placeDown` from right above, and places the Extractor with `placeUp` from right below the dripstone, so the tank goes in last.
From two blocks above, the game says that the bucket worked, and the lava is one block too high, on top of the trapdoors.
Trapdoors hold the lava in when they are closed too, and a person can open them later to show it.
On a wooden deck, nothing around such a tower burned in 5 minutes with fire spreading 100 times as fast.

- The Extractor costs 2 kivi, 4 aluminum ingots, a piston, a pointed dripstone, and a port, which takes a bucket and 2 aluminum nuggets.
  None of them comes from the Nether.
- **A tank** keeps the lava that comes while no turtle does.
  PneumaticCraft's Small Fluid Tank holds 32 buckets, and takes 4 compressed iron ingots, 4 iron bars, and a glass block.
  Ender IO's Fluid Tank holds 16, and takes 4 iron ingots in place of the compressed ones.
  Mekanism's Basic Fluid Tank holds 32, but takes an alloy from a Metallurgic Infuser.
- **A cauldron** holds one bucket, and the Extractor keeps one more, so a turtle that comes by every few minutes gets two.
- It needs no player near it, only a chunk that runs.
  On a private Minecraft server with nobody online, it filled cauldrons up to 2 chunks away from a World Spike.
  After a restart of the pack's server, it does nothing until the first player joins.
- A redstone signal turns it off.
- With water in place of the lava, it makes a pointed dripstone every minute, which a turtle right below it gets.
  The next tower takes five: one for its Extractor, and four for its block of dripstone.
  Then a turtle takes the water out with a bucket, and pours the lava in.
- No turtle digs the tank, the cauldron, or the Extractor, or the trapdoors for as long as the lava is between them.
  With `minecraft:dripstone_block` in `never_dig` in the config file, no turtle digs the dripstone either, or any other.
  To move a tower, name them for `turtles take-down`, as `docs/jobs.md` says, once the lava is out of the tower, the tank, the cauldron, and the Extractor.
- On 2026-12-13, turtles refueled this way on a private Minecraft server that ran the whole pack, and from a Small Fluid Tank on the pack's server.

## Chunk loading

A turtle runs only in a loaded chunk.

Around a player on the pack's server, chunks ran up to 7 chunks away, and the 8th didn't, on 2026-12-21.
A turtle tried that to the east and to the north: at the end of each chunk it dropped gravel into the next one before going there, since gravel falls only in a chunk that runs.
The other two directions and the corners are **untested**, and should be the same, since the game counts a square around the player.
`stay_near` in the config file keeps turtles inside that square, as `docs/design.md` says.

These can keep a chunk loaded without a player there:

- **FTB Chunks claims.** A player can force load 25 chunks, and they unload once the player's whole team is offline.
  Whoever runs the server can change that by setting `force_load_mode` to `always` or by granting the permission `ftbchunks.chunk_load_offline`.
- **Chunk Controller on a turtle.** The loaded chunk follows the turtle, with no claim and no limit on how many turtles carry one.
  **Untested:** whether the turtle can always step into the next chunk at the default radius of 0.
- **Railcraft World Spike.** It loads the 3 by 3 chunks around it as soon as it is placed, with no fuel and no owner check, so a turtle can place it and dig it up again.
  It costs 4 gold ingots, 2 diamonds, 2 obsidian, and 1 ender pearl.
  **Untested:** whether a turtle keeps running in a chunk that the spike loads.
- **Mekanism Dimensional Stabilizer.** It loads up to 5 by 5 chunks while powered, and is a peripheral of type `dimensionalStabilizer`.

The pack turns off chunk loading by the Mekanism Anchor Upgrade and by Flux Networks, and stops PneumaticCraft chunk loading 300 seconds after its owner logs out.

## Claims

Under the FTB Chunks defaults, a turtle can dig and place in unclaimed land, in its owner's team's claims, and in allied teams' claims.
It is blocked in every other team's claim, and the attempt is logged.

## Supply lines

A turtle far from the base can empty itself where it stands, and take fuel and other items without traveling, by carrying one of these.
It puts the block down, drops its haul in, takes out what it needs, and digs the block up.

| | Linked barrel of Sophisticated Storage | Dimensional Chest of DimStorage | Ender chest of Ender Storage |
| --- | --- | --- | --- |
| What it opens | The store itself, with its 27 to 132 slots | 54 slots that its twins share | 27 slots that its twins share |
| What joins them | An Ender Linker, used on one and then on the other | An owner and a channel number | An owner and three colors |
| Cost of the one to carry | 6 planks, 2 slabs, a lever, and the linker: 5 obsidian, 2 ender pearls, 2 blaze rods | 20 iron ingots, 12 redstone dust, 2 ender pearls, 1 diamond | 4 blaze rods, 2 obsidian, wool, a wooden chest, 1 ender pearl |

Turtles did all of the following on 2026-12-13, on a private Minecraft server that ran the whole pack or the mods named here.

- **Every one of them** kept its link and its contents when a turtle dug it up, and worked with the other end in a chunk that was not loaded.
- **The upgrades of the barrel at home work in the field.**
  A Void Upgrade there destroyed the stone that a turtle dropped into its own barrel, and two tier 3 Stack Upgrades made each slot hold 4,096 items.
  A player puts upgrades in by hand.
- **A Sophisticated Backpack can be linked too**, so a player can wear the store.
- **Linking** works with `turtle.place()`, which returns false although the link is made.
  The barrel that joins has to be empty.
- **Whoever holds a linked barrel or an ender chest has what is in it**, since anyone can break one.
  Nobody but its owner can open or break a Dimensional Chest, though a hopper or a turtle beside it can empty it.
- **Every Dimensional Chest loses items when someone makes a new dimension**, such as with Ars Nouveau's Planarium.
  They all show an empty store until the next restart, and what goes in before that restart is gone after it.
- A new Dimensional Chest is on channel 1, which all players share.
  A player sets its owner and channel on its screen, and Advanced Peripherals' `setChannel` returns true and changes nothing.

Until there are blaze rods, a Sophisticated Storage chest can do: it keeps its items and upgrades when the turtle uses packing tape on it with `turtle.place()` before digging it up.
The tape is a slimeball and a sheet of paper, and lasts for 8 times.

## Blaze rods without the Nether

An Ender Linker takes 2 blaze rods, and the overworld is enough to get them.

**The first 3** come from the quest "Tomes", in the chapter Apothic Enchanting, which asks for a book.
The three quests before it ask for an enchanting table, for 15 bookshelves of any mod, and for one enchanted item.
The first of them gives 18 books.

**As many as you need** come from a Simulation Chamber, a machine from Hostile Neural Networks:

1. Craft the chamber, a Deep Learner, a Blank Data Model, and Prediction Matrices.
   The chamber takes a comparator, which takes 1 nether quartz.
   The quest "Chipped Gem Blocks", in the chapter Building Tips, asks for a block of redstone or lapis and gives 4 blocks of quartz, and each block can be crafted into 4 quartz.
2. Right click a cow with the blank model, and put the model into the Deep Learner.
   Then kill 6 cows with the Deep Learner in your inventory.
3. Put the model and the matrices into the chamber, with a generator beside it.
   Each matrix becomes one Overworld Prediction.
4. Craft 4 Overworld Predictions around 1 netherrack into a Nether Prediction, and 2 of those with a bone into a blaze rod.
   The ruined portals of the overworld have netherrack.

On the whole pack on 2026-12-13, a turtle crafted all of this, fed the chamber, and crafted an Ender Linker.
The 16 matrices for 2 blaze rods took 6.5 minutes and 6 coal, with one Gold Generator from Generator Galore.
A turtle that right clicked a cow with the blank model got nothing, so step 2 takes a person.
**Untested:** step 2 and the quests, which were read from the pack's files.

Create has no recipe for blaze rods.
Its Crushing Wheels get quartz out of diorite, but the Mechanical Crafters that make them take some first.

## Throwing things away

An Item Trash Can, from the mod Trash Cans, destroys whatever a turtle drops into it.
It costs a wooden chest, 3 stone, and 5 cobblestone.
On 2026-12-13, a turtle on a private Minecraft server with that mod put one down and emptied itself into it.

## Server tools that affect the fleet

- **Item clearing.** Every 5 minutes, Crash Utilities removes every item on the ground if more than 1,000 are loaded, so a turtle must leave nothing on the ground.
- **The ban list.** Whoever runs the server can ban a block entity through a list the pack ships, and a banned one turns into a sign when its chunk loads.
- **Profilers.** spark and Observable are installed, so whoever runs the server can see how much server time the fleet uses.

## Other mods

A computer can drive Mekanism machines, PneumaticCraft drones, Create's logistics blocks, and Extreme Reactors as peripherals.
When a script needs one, read its type names and methods in `research/other-mods.md`.
