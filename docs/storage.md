# The storage at home

The turtles keep what they bring home in one storage, and take what they need out of it.
It is every chest and barrel on the wired network that touches a turtle's home.

## Setting it up

1. Craft a wired modem from 8 stone and 1 redstone dust.
   Put it into the crafting grid by itself, which makes a full block of it.
2. While the turtle stands at home, put the modem against it, on any side but the one it leaves by.
3. Put chests or barrels against the other sides of the modem, as the next section compares them.
4. Right click the modem.
   The chat then names each block that it shares.

`turtles run 5 storage --wait` sends turtle 5 home and prints what is in there.

- More modems side by side, or cable between them, reach more chests.
  Each modem needs a right click of its own, and a chest that is put against it later joins by itself.
- Keep a chest or a barrel against the modem that touches the turtle.
  A modem turns itself off when it has nothing left to share, and the turtle leaves.
- Turtles whose homes touch the same network share the storage, and can all use it at the same time.
  For a row of turtles, put a barrel behind each one and a modem on top of it, since modems side by side join.
- Leave some coal in it, since the turtles take it from there when their fuel runs low.

## What to keep the items in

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
- **Later, a linked barrel or an ender chest in each turtle** saves the trips home.
  `docs/pack.md` compares them under "Supply lines", and says how to get their blaze rods without the Nether.
  No script uses one yet, and the dig rules do not let a turtle dig one up.

## What belongs to it

- A block belongs to it if its name has `chest`, `barrel`, `shulker_box`, `crate`, or `vault` in it.
  So the turtles leave a furnace or a hopper on the same network alone.
- All the stone that a turtle digs goes into the storage too.
  A night of mining fills about 4 chests without it and 8 with it, and a gold barrel has room for both.
- An Item Trash Can on the network destroys the kinds of stone in `JUNK` in `scripts/put_away.py`, whichever turtle brings them.
  So put one there only if nobody wants that stone.
  Diorite is not one of them, since Create's Crushing Wheels get quartz out of it.
- Two double chests that hold exactly the same count as one, since modems on both halves of a double chest look just like that.
- Put items where you like, and take them out again.
  The turtles look into every chest each time they come, and the control server keeps no list.

## Scripts that use it

- `put_away(turtle)` goes home and puts everything the turtle holds into the storage.
  With `keep=("minecraft:bucket",)`, an item that the turtle needs for its work stays in it.
  It burns the coal that the turtle holds, and takes more out of the storage while the turtle has less than 3,000 fuel.
- `fetch(turtle, item, count)` goes home and takes exactly that many out, or fails and takes none if there are fewer.
  An item of the game itself goes by its short name, as in `turtles run 5 fetch coal 16`.
- `storage(turtle)` goes home and returns how many there are of each item.
- A script whose turtle is at home can use `Storage(turtle)` from `scripts/storage.py` itself, with `counts`, `put`, and `take`.
