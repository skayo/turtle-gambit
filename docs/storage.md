# The storage at home

The turtles keep what they bring home in one storage, and take what they need out of it.
A wired modem that touches a turtle's home leads to it, and what is on that modem's network says which of two kinds it is:

- **A Refined Storage system**, if there is an RS Bridge.
  It holds any number of different items, and a person finds each one by its name on a single screen.
- **Every chest and barrel there**, if there is no bridge.
  They need no power, and do until there is a system.

The scripts work the same with both.

## Connecting a turtle

1. Craft a wired modem from 8 stone and 1 redstone dust.
   Put it into the crafting grid by itself, which makes a full block of it.
2. While the turtle stands at home, put the modem against it, on any side but the one it leaves by.
   A Geo Scanner, or any other upgrade that is a peripheral, hides a modem on the same side, as it did on the pack's server.
3. Put the RS Bridge, or chests and barrels, against the other sides of the modem.
   More modems side by side, or cable between them, reach further.
4. Right click each modem once everything around it stands.
   The chat then names each block that it shares.

Each turtle that comes home counts what is in there, and `turtles storage` shows the last count, with how much more fits into a Refined Storage system.
`turtles storage iron` shows only the items with that word in their name, and `--since 22:30` what came and what went since then.
`turtles run 5 storage` has turtle 5 go home and count right away.

- Keep one of those blocks against the modem that touches the turtle.
  A modem turns itself off when it has nothing left to share, and the turtle leaves.
- Turtles whose homes touch the same network share the storage, and can all use it at the same time.
  For a row of turtles, put a barrel behind each one and a modem on top of it, since modems side by side join.
- Leave some coal in it, since the turtles take it from there when their fuel runs low, unless there is a lava tank.

## A lava tank

With a tank of lava on their network, all turtles refuel at home, and the coal is left for the furnaces.
"Lava as fuel" in `docs/pack.md` says how to build a tower that keeps one full.

- It takes a Refined Storage system, since the turtles have its RS Bridge put an empty bucket into the tank and take the full one out.
  So leave a few buckets in the storage.
- Put a modem against the tank, join it to the others, and right click it once the tank stands.
- A turtle that comes home with less than 3,000 fuel burns one bucket after another until it has that much.
- Several tanks can be on the network.
  Every block there with `tank` in its name counts as one, so keep one with another liquid off it.

## A Refined Storage system

The first version is a controller, a crafting grid, a disk drive with a 16k disk, an RS Bridge, an External Storage with a barrel, and 12 cables.
Without the barrel, it takes 106 nether quartz, 86 iron ingots, 70 redstone dust, 36 glass, 12 gold ingots, 12 string, 9 copper ingots, 7 diamonds, 6 slimeballs, 5 chests, 5 glowstone dust, 4 stone, and a crafting table.
A turtle makes all of it out of these and 16 coal, as "Crafting and smelting" says.

Its blocks join by touching, and it grows one block at a time:

| For | Add | Which takes mostly |
| --- | --- | --- |
| 16,384 more items | A 16k disk in a drive, which has room for 8 disks | 56 nether quartz, 32 redstone dust, 29 glass, and 24 iron ingots |
| 65,536 more items | A 64k disk | 171 nether quartz, 95 redstone dust, 83 glass, 69 iron ingots, and 4 diamonds |
| 8 more disks | A drive against any other block of the system | 12 iron ingots, 5 nether quartz, a diamond, and a chest |
| Stone and logs in bulk | A gold barrel, as below, with an External Storage between it and the system | 7 nether quartz, 6 copper ingots, 5 iron ingots, and 2 chests, without the barrel |

- A person has to put each disk into its drive.
  A drive takes one from a turtle too, and the system then has no more room than before.
- A turtle can put down every block of the system, and it has to stand right for three of them:
  - A drive or a crafting grid faces the turtle if something is behind the place, and points up if nothing is.
  - An External Storage points at the block that the turtle clicked.
    So `turtle.placeUp()` from below joins it to the barrel above it.
- What is in a barrel behind an External Storage shows up with everything else.
  The External Storage serves the block that it was placed against, so the barrel goes up first.
  A turtle does all of it with `fill`, once for each kind of block.
  Under a barrel that stands on a floor, it first digs out the block there from below, with `turtles send 5 digUp`.
- **With a bridge, the turtles leave every other chest and barrel on the modems' network alone.**
  So put an External Storage against one that they should use, or empty it into the system.

### Its power

The system stops when it runs out of power, and so does a turtle's job that needs it.
The first version takes 44 FE a tick, and the 50,000 FE that the controller keeps last it for 57 seconds.

| Block | FE a tick |
| --- | --- |
| Crafting grid | 14 |
| Disk drive | 10, and 4 for each disk |
| RS Bridge | 10 |
| External Storage | 6 |

- **Lava:** an Extractor right on top of a starter Magmator from Powah, which stands beside the controller or on it, makes 60 FE a tick, and nobody has to carry lava.
  That is enough for the first version with 5 disks.
  Two such pairs, each beside a controller of its own, ran a system that takes 118.
  "Lava as fuel" in `docs/pack.md` says how to build the Extractor and what stops it.
- **Sun:** a basic solar panel from Powah on an energy cell ran a system that takes 48 FE a tick for three days and nights.
  In a thunderstorm it makes almost nothing.
- **Breaks:** a starter energy cell from Powah between the Magmator and the controller keeps 1,000,000 FE more, which is 19 minutes for the first version.
  With the parts that are left over from crafting the Magmator, it takes 8 iron ingots.

## Chests and barrels

| On the network | Slots | Each holds | In all | What it takes |
| --- | --- | --- | --- | --- |
| A chest | 27 | 64 | 1,728 | 8 planks |
| A gold barrel from Sophisticated Storage, with two tier 3 Stack Upgrades | 81 | 4,096 | 331,776 | 64 iron ingots, 56 gold ingots, 16 logs, 16 planks, 2 slabs, and a lever |
| A diamond barrel with two tier 4 ones | 108 | 16,384 | 1,769,472 | 56 diamonds on top of that |

- One gold barrel holds as much as 192 chests, needs nothing from the Nether, and costs about the iron and gold that a turtle mines in a night.
  On the whole pack, a turtle put 1,024 items into one in a second, and took exactly 700 out again.
- Start with chests if the gold is missing, and put the barrel in their place later.
  The turtles need no change for it.
- A slot holds one kind of item.
  So a second barrel is mostly for more kinds, and the turtles use all of them as one storage.
- A person puts the Stack Upgrades in, on the barrel's screen, and a barrel takes two at most.
- A barrel opens with a block on top of it, and a chest does not.
- A block counts if its name has `chest`, `barrel`, `shulker_box`, `crate`, or `vault` in it.
  So the turtles leave a furnace or a hopper on the same network alone.
- Two double chests that hold exactly the same count as one, since modems on both halves of a double chest look just like that.
- Put items where you like, and take them out again.
  The turtles look into every chest each time they come, and never go by an older count.

## Stone

- All the stone that a turtle digs goes into the storage too.
  A night of mining fills about 4 chests without it and 8 with it.
- An Item Trash Can on the network destroys the kinds of stone in `JUNK` in `scripts/put_away.py`, whichever turtle brings them.
  So put one there only if nobody wants that stone.
  Diorite is not one of them, since Create's Crushing Wheels get quartz out of it.

## Away from home

A linked barrel or an ender chest in each turtle would save the trips home.
`docs/pack.md` compares them under "Supply lines", and says how to get their blaze rods without the Nether.
No script uses one yet, and the dig rules do not let a turtle dig one up.

## Crafting and smelting

A turtle at home makes things out of what the storage has, and leaves them there.
It needs no crafting grid or furnace of the system for that.

- `craft(turtle, item, count)` makes an item, and first every part that the storage lacks, as in `turtles run 9 craft computercraft:turtle_normal`.
  If something is missing in the end, the job fails before it uses anything up, and names all of it.
- `craft_all(turtle, items)` makes as many of several items as the storage lacks, as in `turtles run 9 craft_all '{"chest": 2, "barrel": 4}'`.
  So it also tells what is left to gather for everything on such a list, and started again after it was cut off, it carries on.
- `smelt(turtle, item, count)` smelts an item, as in `turtles run 9 smelt raw_iron 64`.
  It spreads the items over the furnaces that stand against the turtles' modems, and burns charcoal, coal, lava, or planks, whichever of them the storage has enough of first.
  A furnace takes 10 seconds for each item, so several save time.
  Several turtles can smelt at the same time, each in the furnaces that nobody else uses, and one waits while all are in use.
  What a job that was cut off left in a furnace goes into the storage.
- Where any wood will do, it takes the one that the storage has most of.
- The turtle needs a crafting table, which it puts on and off by itself.
  One that stands at the storage for good can wear it all the time, and leaves a spare table in the storage for the others.
- It puts everything that it holds into the storage first.

`turtles recipe hopper 4` shows how turtles would make four more hoppers out of what the storage held at the last count, or what is left to gather for them.

## Every recipe of the pack

`scripts/recipes.py` has some hundred recipes, such as those for a turtle, its Geo Scanner, a Refined Storage system, and the pots and the altar of a garden that grows resources.
Turtles know all others as well once the file `recipes.json` lies beside the config file.
It is about 10 megabytes, and has no place in this repo, since its content belongs to the mods.
To make it for the pack's version:

1. Copy `server/recipes.js` into `kubejs/server_scripts/` of an install of the pack, on a server or for a single player.
2. Open any world once, which makes `kubejs/turtle-gambit-recipes.json` within some 20 seconds.
3. Move that file to `~/.turtle-gambit/recipes.json`, and take the script out again.

The control server reads the file anew when it changes.
On All the Mods 10 at version 8.7, it had 44,946 recipes for the crafting grid and 736 for a furnace on 2026-12-14.
What another machine makes, such as Create's Mechanical Mixer, is left out, and so is an item that differs from another only in its components, such as a potion.

- Of several ways to make something, a turtle takes the one in `scripts/recipes.py` first, and then one that the storage has the parts for.
  So it makes string and wool out of the fibers of hemp and red dye out of lead, and it takes a block of iron apart when there are no ingots.
- What it cannot make is named by what a person has to gather, such as raw zinc for an ingot of it, or an andesite casing that only a player can make.
- An item of a mod goes by its short name too, as in `turtles run 9 craft andesite_alloy`, unless several mods have one with that name.
- A tool that stays in the grid, such as an infusion crystal, is needed only once.

## Scripts that use it

- Every script with `@in_trips` above it, such as a mine or a quarry, brings its loads here, as `docs/scripts.md` says.
- `put_away(turtle)` goes home and puts everything the turtle holds into the storage.
  With `keep=("minecraft:bucket",)`, an item that the turtle needs for its work stays in it.
  It also refuels the turtle, as "Refueling" in `docs/scripts.md` says.
- `fetch(turtle, item, count)` goes home and takes exactly that many out, or fails and takes none if there are fewer.
  An item of the game itself goes by its short name, as in `turtles run 5 fetch coal 16`.
- `storage(turtle)` goes home and returns how many there are of each item.
- A script whose turtle is at home can use `Storage(turtle)` from `scripts/storage.py` itself, with `counts`, `put`, and `take`.
  Give `counts` the items that the script is about, since listing everything in a big system is a lot of work for the Minecraft server.
