# A turtle making another turtle

No existing project replicates from raw resources under an outside control server.
The programs that do it run wholly inside the game and take hours for each copy.

## What one turtle costs

- A computer is 7 stone, 1 redstone dust, and 1 glass pane.
  Stone is smelted cobblestone, and 6 smelted sand make 16 panes.
- A turtle is 7 iron ingots, the computer, and a wooden chest.
- A diamond pickaxe, which is 3 diamonds and 2 sticks, and a crafting table are its two upgrades.
  Crafting the turtle in a row with one on each side equips both.
- 4 logs cover the chest, the crafting table, and the sticks.

The first turtle also needs a furnace, a disk drive (7 stone and 2 redstone dust), a floppy disk (1 redstone dust and 1 paper), and a chest to empty its inventory into before each craft.
The pack leaves all of these recipes unchanged.

**Untested:** a furnace takes fuel from a turtle at its side, input from a turtle above it, and gives output to a turtle below it.

## How a child gets its program

A new turtle has no files, and the only way another turtle can put files on it is a floppy disk in a disk drive.

1. The parent places the child with `turtle.place()`.
2. The parent places a disk drive that touches the child, and drops in a floppy disk that holds a `startup.lua`.
3. The parent turns the child on with `peripheral.call(side, "turnOn")`.
4. The child boots and runs the disk's `startup.lua`.
5. That file downloads the turtle program from the control server with `http.get`, saves it as the child's own `/startup.lua`, sets a label, and starts it.
6. The child connects to the control server, and the parent reports the child's position and facing.
7. The parent takes the floppy disk and the disk drive back, before the child next reboots, since a disk's startup file wins over the turtle's own.

Keep the floppy's file to a small download script.
A floppy disk holds 125,000 bytes, two existing programs outgrew it, and one project's children lost their program because it lived only on the floppy.

## Fuel

- Coal ore gives coal, and smelted logs give charcoal, at 80 fuel each.
- Lava gives 1,000 fuel per bucket, and the bucket, which is 3 iron ingots, comes back empty.

## What limits growth

- **Diamonds.** Every turtle that mines needs 3.
- **Server time.** Every turtle slows as the fleet grows.
- **Loaded chunks.** A turtle stops when its chunk unloads, as `docs/pack.md` covers.
- **Upgrade slots.** A pickaxe, a crafting table, and a Chunk Controller are three upgrades for two slots, so a turtle swaps one in when it changes from mining to crafting.
- **Other players.** Growth doubles by design, so the control server approves each new turtle, holds the fleet under its limit, and can stop every turtle at once.

## What others measured

- One author reports 2 hours 50 minutes for a full replication in vanilla Minecraft, and another measured 6,959 seconds with tree growth sped up.
- The first also says the program "would not work with any modpacks, simply because of the large numbers of different blocks".
