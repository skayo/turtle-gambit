# A Refined Storage system for turtles in All the Mods 10 version 8.7

Made on 2026-12-13, and never updated.
The living docs are in `../docs/`.

These sources are behind the notes:

- **The whole pack as a private Minecraft server** with nobody in it, as the end of [`storage-2026-12-13.md`](storage-2026-12-13.md) describes: Refined Storage 2.0.9, Advanced Peripherals 0.8.2a, and CC: Tweaked 1.120.2, with the pack's settings.
  What was tried there says so.
- **The pack's files** in a local install of version 8.7, for recipes and settings.
- **The source** of Advanced Peripherals at the tag [`1.21.1-0.8.2a`](https://github.com/IntelligenceModding/AdvancedPeripherals/tree/1.21.1-0.8.2a).
  `AP/` is its folder `src/main/java/de/srendi/advancedperipherals/common/`.

The question was which store holds many different items, lets turtles and people find each one by name, and is easy to make bigger.

## Why Refined Storage

| | Kinds in one unit | Finding an item | Power |
| --- | --- | --- | --- |
| Gold barrel of Sophisticated Storage | 81 | A person has to open the right barrel | None |
| Applied Energistics 2 | 63 in each cell | One screen | Yes |
| Refined Storage | Any number, since a disk counts items | One screen | Yes |

A first system of Applied Energistics 2 also takes more kinds of blocks than one of Refined Storage.

## The RS Bridge

A bridge on the turtles' wired network is a peripheral with the name `rs_bridge_0` and the type `rs_bridge`.
The turtle names itself with what its modem returns for `getNameLocal`.

| Call | What it did |
| --- | --- |
| `importItem(turtle, {fromSlot = 2})` | Moved the whole slot, and returned the count |
| `exportItem(turtle, {name = "minecraft:diamond", count = 7})` | Put 7 into the turtle, and returned 7 |
| `exportItem` for more than there is, or than fits | Moved what it could, and returned that count |
| `exportItem` for 700 logs | Filled 11 slots at once |
| `getItem({name = ...})` | Returned the count and all details of one kind |
| `getItems({})` | Returned all of that for every kind |
| `isOnline()` | True while the system has any power |

- Each call takes one tick of the game.
- `getItem` returns only the first match.
  Two swords of which one is worn are two matches, and `getItems` with the same filter returns both (`AP/addons/refinedstorage/RSApi.java:137-190`).
- A filter whose `name` starts with `#` matches a tag, and one with a name that the game does not have returns nothing (`AP/util/inventory/ItemFilter.java:52-66`).
- `fromSlot` counts from 1 (`AP/util/inventory/ItemFilter.java:80-82`).

With 1,601 kinds from 147 mods in the system, on the whole pack:

| | Seconds |
| --- | --- |
| Finding one kind by name | 0.05 |
| Taking it out | 0.05 |
| Putting 16 stacks of different kinds away | 0.80 |
| Listing every kind | 0.09 |

That list is 822,000 characters long, since each item comes with its tags and more, and CC: Tweaked takes 131,072 bytes in a message.
The names and counts alone, for 1,605 kinds, are 71,000 characters.
So the names and counts of some 2,900 kinds fit in a message.

## The scripts

The control server and the scripts ran on the whole pack, with a 64k storage block in the system unless a line says otherwise.

- `put_away` moved 14 stacks into the system in 0.9 seconds, and left a chest on the same modems alone.
- `fetch` got 700 logs in 0.1 seconds.
  With 5 empty slots, it got 320 of them and failed with the number that was missing.
- `storage` told all 1,605 kinds in 0.3 seconds.
- Four turtles side by side put 2,976 items away at the same moment and then each took 500 cobblestone, and every count was right.
- The goal `mine_levels` dug two heights of modded ore, with ten trips home.
  Of 12 kinds of ore and 6 kinds of stone, the system then held exactly as many as were dug, and nothing lay on the ground.
- With a 1k storage block, 1,024 items went in, and the turtle kept the rest and said that there is no room left.
- With an empty controller, each script failed and said that the system has no power.

## Growing

- Six drives in a row, and a storage block behind the last one, joined the system by touching.
- A turtle put a fresh 64k disk into a drive with `turtle.drop()`.
  The drive held it, and the system had no more room than before.
  Why was not looked up.
  A disk probably gets its storage while it is in a player's inventory.
- 1,024 cobblestone in a gold barrel behind an External Storage showed up in the bridge's count, and a turtle took 200 of them out through the bridge.

## Power

The settings are in `config/refinedstorage-common.toml`, and the bridge's is the default of `rsPowerConsumption` in Advanced Peripherals.

| Block | FE a tick |
| --- | --- |
| Crafting grid | 14 |
| Disk drive | 10, and 4 for each disk |
| RS Bridge | 10 |
| External Storage | 6 |
| Cable, controller | 0 |

A controller holds 50,000 FE.

These were tried on systems with a controller, a drive, a crafting grid, a 64k storage block, a bridge, and an External Storage, which take 48 FE a tick:

| Source | What it gave |
| --- | --- |
| An Extractor right on top of a starter Magmator of Powah, beside the controller | About 60 FE a tick, 12 more than the system took |
| Two such pairs in a larger system, each beside a controller of its own | The 118 FE a tick that the system took, and nothing over |
| One bucket of lava in a starter Magmator | 90,000 FE |
| A basic solar panel of Powah on an energy cell, in the sun | 130 FE a tick |
| The same in rain, and in a thunderstorm | 130, and 10 |
| A Heat Generator of Mekanism with lava on five sides | Less than 48, so the controller stayed empty |

- The system on the solar panel ran for three days and nights without a break.
  After the first evening, its energy cell and its controller together never held less than 670,000 FE.
- A starter energy cell between the Magmator and the controller passed the power on, and the controller filled up first.
  With 1,000,000 FE in the cell and the Extractor taken away, a system that takes 40 FE a tick ran on for 33,830 ticks, or 28 minutes.
  The cell alone would give 25,000, and the lava that was left in the Magmator probably gave the rest.
- The Extractor is the one that [`fuel-2026-12-13.md`](fuel-2026-12-13.md) describes.
  After a restart of the whole pack, it does nothing until the first player joins.
