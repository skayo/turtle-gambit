# Tanks that fill a turtle's bucket with lava

Made on 2026-12-13, and never updated.
The living docs are in `../docs/`.

The sources are the jars of All the Mods 10 version 8.7, and a private Minecraft server that ran the whole pack with nobody online, as the end of `storage-2026-12-13.md` describes.
Each tank stood under an Extractor, as "Lava as fuel" in `../docs/pack.md` describes it.

## The tanks

| Tank | Holds | Takes | As a peripheral |
| --- | --- | --- | --- |
| `pneumaticcraft:small_tank` | 32 buckets | 4 `pneumaticcraft:ingot_iron_compressed`, 4 iron bars, 1 glass | It has no methods |
| `enderio:fluid_tank` | 16 buckets | 4 iron ingots, 4 iron bars, 1 glass | `inventory` and `fluid_storage`, so `pullItems`, `pushItems`, and `tanks` work |
| `mekanism:basic_fluid_tank` | 32 buckets | 4 infused alloys, 4 iron ingots | Methods of its own, such as `getStored`, and none that moves items |

- After 24,400 ticks, the small tank held 12,435 millibuckets and Ender IO's 12,490, so both filled at the Extractor's full speed.
- The small tank fills one bucket a tick, from its first slot into its second, as `processFluidItem` in `AbstractPneumaticCraftBlockEntity` shows.
- A turtle crafted the small tank and placed it.
  Its state has `up`, `down`, and `waterlogged`, and no `facing`.
- A turtle that dug up a small tank with lava in it held a tank with that lava.

## Getting a bucket filled

- **Through an RS Bridge,** all three tanks work: `exportItem` with the tank's name puts an empty bucket in, and `importItem` takes the full one out.
- **From beside the tank,** a turtle filled its bucket at the first two with `place()`, and also with `drop()` and then `suck()`.
- **With less than a bucket of lava in the small tank,** `place()` returns true and the bucket stays empty.
  That was seen on the pack's server.

## The scripts

The control server ran them on real turtles, with a small tank and an empty second one on the network.

- `put_away` burned three buckets, 500 to 3,500 fuel, in 4 seconds.
  The coal that the turtle had brought was in the storage, and so were all three buckets.
- Two turtles that did this at the same time, three times over, shared five buckets of lava, and no bucket was lost or left in a tank.
- `refuel` up to 6,000 waited at 5,500 until another bucket came.
- `refuel_with_lava` burned two buckets out of a tank that held two and a half.

## A tower that a turtle builds

On a private server with the whole pack, one turtle built a tower over spruce planks in 48 seconds, with copper trapdoors around the dripstone and the lava.

- With the trapdoors closed, the lava stayed where it was.
  After 5 minutes with `randomTickSpeed` at 300, there was no fire and every plank was there.
- With them opened by command, the lava stayed too.
- On the pack's server, a turtle built two such towers, one over a small tank and one over a starter Magmator.
- That Magmator stands right on top of a controller of the Refined Storage system.
  13 seconds after the controller was placed, the system held 95,474 FE, and it had held 49,994 of 50,000 before.

## Pointed dripstone

`data/xycraft/recipe/extractor/pointed_dripstone.json` in `xycraft_machines-0.7.53.jar` makes one every 1,200 ticks, from a block of dripstone with water behind it.
On the pack's server, a turtle right below the Extractor got two that way, and later five.

## Not tried

- More than two turtles at one tank over the network.
- A night of mining on it.
