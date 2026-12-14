# A turtle making another turtle

No existing project makes turtles from raw resources under an outside control server.
The programs that do it run wholly inside the game and take hours for each copy.

The turtle that makes another is the parent, and the new turtle is its child.

## What one turtle costs

- A computer is 7 stone, 1 redstone dust, and 1 glass pane.
  Stone is smelted cobblestone, and 6 smelted sand make 16 panes.
- A turtle is 7 iron ingots, the computer, and a wooden chest.
- Its two upgrades are a crafting table and a diamond pickaxe, which is 3 diamonds and 2 sticks.
  Crafting the turtle in a row with one on each side equips both.
- 4 logs cover the chest, the crafting table, and the sticks.

The first turtle also needs these once:

- a furnace,
- a disk drive, which is 7 stone and 2 redstone dust,
- a floppy disk, which is 1 redstone dust and 1 paper,
- a chest to empty its inventory into before each craft.

The pack leaves all of these recipes unchanged.

`turtles run 9 craft computercraft:turtle_normal` makes a turtle, with all the parts that are missing, out of 2 logs, 7 cobblestone, 7 raw iron, 6 sand, 1 redstone dust, and 3 coal in the storage.
"Crafting and smelting" in `docs/storage.md` says what that takes.
A turtle did it on the private Minecraft server on 2026-12-13.

A turtle beside a wired modem fills a furnace on its network and takes the output without moving, as `docs/turtle.md` says.
Without a modem, it puts fuel in from the side and input from above, and takes the output from below.

## How a child joins the fleet

The script `add_turtle` does all of it, as in `turtles run 5 add_turtle 120 64 -40`.
The parent puts the child down there, and that place becomes the child's home.
It has to be open, and so do the block above it and the two blocks beside those, where the parent stands.
The parent carries the child, a disk drive, and a floppy disk, and it gets the drive and the floppy disk back.
It also hands the child 16 coal, or the items that `gives` names, as in `gives='{"minecraft:lava_bucket": 2, "minecraft:spruce_sapling": 10}'`.
The child burns the coal and the lava among them.
If the job is cut off, it carries on once the turtle is back.
A turtle that was in the fleet before is refused, since it would go by the position in its old label.

A new turtle has no files, and the only way another turtle can put files on it is a floppy disk in a disk drive.

1. The parent places the drive where it will touch the child from above, and drops in the floppy disk.
   It writes a `startup.lua` on it that runs the line that `turtles install` prints.
2. It places the child below the drive, drops the items into it, and turns it on.
3. The child boots and runs the floppy disk's `startup.lua`, which downloads the installer and runs it.
4. The installer saves itself as the child's own `/startup.lua`, downloads the turtle program, and starts it.
5. The child connects.
   The control server has it burn its fuel, and tells it the position and facing that the parent saw it in.
6. The child's position is also its label, which tells the parent that the child is ready.
   The parent digs up the drive, and the floppy disk comes with it.

What to keep when changing this:

- **The floppy disk's `startup.lua` tries again until the installer runs.**
  A child that boots while the control server is down would otherwise wait at its prompt forever.
- **`turnOn` starts the child.**
  `reboot` also turns a turtle on, but that one starts before it sees the drive.
- **The floppy disk holds only that one line**, since it fits 125,000 bytes and two existing programs outgrew it.
- **The installer is saved on the child itself**, since one project's children lost a program that lived only on the floppy disk.

It takes about 15 seconds, and the way there and back.
A turtle did it on the pack's server on 2026-12-13, and nothing was typed into the new one.

## Fuel

`docs/turtle.md` says how much fuel each item gives.

- Coal ore gives coal, and smelted logs give charcoal.
- Lava is carried in a bucket, which is 3 iron ingots and comes back empty.
  "Lava as fuel" in `docs/pack.md` says how to have enough of it for several turtles.

## What limits growth

- **Diamonds.** Every turtle that mines needs 3.
- **Server time.** Every turtle slows down as the fleet grows.
- **Loaded chunks.** A turtle stops when its chunk unloads, and `docs/pack.md` lists what keeps a chunk loaded.
- **Upgrade slots.** A pickaxe, a crafting table, and a Chunk Controller are three upgrades for two slots, so a turtle swaps one in when it changes from mining to crafting.
- **Other players.** The fleet can double again and again on a server that others share, so the control server approves each new turtle, holds the fleet under its limit, and can stop every turtle at once.

## What others measured

- One author reports 2 hours 50 minutes for a full replication in vanilla Minecraft, and says the program "would not work with any modpacks, simply because of the large numbers of different blocks".
- Another measured 6,959 seconds, just under 2 hours, with tree growth sped up.
