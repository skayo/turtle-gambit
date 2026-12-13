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

**Untested:** a turtle puts fuel into a furnace from the side and input from above, and takes the output from below.

## How a child gets its program

A new turtle has no files, and the only way another turtle can put files on it is a floppy disk in a disk drive.

1. The parent places the child with `turtle.place()`.
2. The parent places a disk drive that touches the child, and drops in a floppy disk whose `startup.lua` runs the line that `turtles install` prints.
3. The parent turns the child on with `peripheral.call(side, "turnOn")`.
4. The child boots and runs the disk's `startup.lua`, which downloads the installer and runs it.
5. The installer saves itself as the child's own `/startup.lua`, downloads the turtle program, and starts it.
6. The child connects to the control server, and the parent reports the child's position and facing.
7. The parent takes back the floppy disk and the disk drive.
   This must happen before the child next reboots, since a disk's startup file runs instead of the turtle's own.

The floppy disk holds only that one line, since it fits 125,000 bytes and two existing programs outgrew it.
The installer is saved on the child itself, since one project's children lost a program that lived only on the floppy disk.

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
