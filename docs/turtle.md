# How a turtle behaves

These are the facts about a CC: Tweaked 1.120.2 turtle that its API reference leaves out or makes hard to find.
The API reference is at <https://tweaked.cc/module/turtle.html>.

## The computer

- Programs run on the Minecraft server, in Lua 5.2.
- A turtle has 1,000,000 bytes of disk.
- Its event queue holds 256 events, and it drops any past that.
- A program that runs for 7 seconds without yielding gets the error "Too long without yielding", and the computer shuts down 1.5 seconds later.
- Files survive a chunk unload and a server restart, and the running program does not.
- After a crash, the world goes back to its last save, and the files do not.
- A chunk can stay in memory without running, such as one just out of every player's reach.
  The turtles in it stand still, and after 5 seconds the mod shuts their computers down.
  When the chunk runs again, each turtle carries out the last action it was given and then boots.
- A turtle that was on turns itself back on when its chunk loads.
  It runs the `startup` file on an attached disk drive if there is one, and otherwise its own `/startup.lua`.
- Any player who can reach a turtle can open it and read its files.

## Events

Every turtle function, such as a move, waits for a `turtle_response` event.
If the program has only one coroutine, any other event that arrives during that wait, such as `websocket_message`, is lost.
A program that must hear one gives each listener its own coroutine under `parallel`, which hands every coroutine the events it is waiting for.
The turtle program needs none, since the control server sends nothing while the turtle is busy.

## Body

- The inventory is 16 slots, laid out 4 by 4.
- There are two upgrade slots.
  `turtle.equipLeft()` and `turtle.equipRight()` swap an upgrade with the item in the selected slot, while the program runs.
  `turtle.getEquippedLeft()` and `turtle.getEquippedRight()` take a tick each, while `turtle.getItemDetail(slot)` answers at once.
- A diamond pickaxe breaks every block that can be broken, but gets nothing from one that needs a better pickaxe.
- A diamond axe breaks them all too, but gets nothing from one that needs a pickaxe, such as stone and ore.

## Speed

- A turtle runs at most one turtle function per tick, and each successful action then blocks it for 8 ticks, which is 0.4 seconds.
- That is 2.5 blocks per second through open space, and 1.25 when tunneling, since each block then takes a dig and a move.
- Looking at one side takes a tick, once the animation is over.
  On the private Minecraft server, looking in front, above, and below added 0.19 seconds to a move.
- On the pack's server, a turtle that looks around took 1.04 seconds for each block of a tunnel.
- A turtle refuses new calls once more than 16 are queued.
- All computers on the server share one Lua thread and 10 milliseconds of the main thread per tick, so every turtle slows down as the fleet grows.

## Fuel

- Moving one block costs 1 fuel, and no other built in action costs any.
- An item gives 1 fuel for every 20 ticks it burns in a furnace.
  Coal and charcoal give 80, a block of coal gives 800, and a lava bucket gives 1,000 and hands back the empty bucket.
- A turtle holds at most 20,000 fuel, and an advanced turtle 100,000.
- A turtle with no fuel can still dig, place, craft, and talk to the control server.
- `turtle.place()` with an empty bucket takes the lava out of a full cauldron in front of the turtle.
  With several buckets in the slot and no empty slot, the full one falls on the ground.
- `turtle.refuel()` burns a whole bucket of lava even if the tank has room for less, and none if the tank is full.

## Moving

- A move fails, with a reason, when a block is in the way.
  Pigs, villagers, boats, and minecarts did not stop a turtle on the private Minecraft server, since it pushes them aside.
- A turtle moves into water, lava, grass, snow, and fire as if they were air.
  Those blocks carry the tag `minecraft:replaceable` in what `turtle.inspect()` returns.
  Water is still there once the turtle has left, even where seagrass grew in it, and the others are gone.
- A move into a chunk that is not loaded fails with "Cannot leave loaded world".
- A move into a chunk that is loaded and not running succeeds, and the turtle then stands still there until something runs the chunk.
  This happened two chunks past the last one a `/forceload` covered.

## Digging

- Drops go into the inventory, and what does not fit falls on the ground behind the turtle.
- `turtle.dig()` breaks another turtle, a computer, or a chest like any other block.
  The dig rules in `docs/design.md` keep the fleet from doing so.
- A broken turtle becomes an item that keeps its ID, label, fuel, and upgrades, while its inventory spills out.
  So one turtle can pick another up and carry it.
- A block that needs a better pickaxe than the turtle's breaks without dropping anything.
  For a diamond pickaxe, such a block has the tag `minecraft:incorrect_for_diamond_tool`.
  In the pack's files 67 blocks have it, among them the ores of allthemodium and mithril.
- Leaves that a turtle digs drop saplings and sticks as they do for a player.
- Digging water or lava fails with "Nothing to dig here", and digging bedrock with "Cannot break unbreakable block".

## Placing

Turtles did all of this on the private Minecraft server on 2026-12-13.
`research/placing-2026-12-13.md` says what came out for each of 57 kinds of blocks.

`turtle.placeDown()` works over open air and over water, so a turtle can lay a floor on the sea.

How a block comes out depends on the side of a block that the turtle clicks to place it, and on where the turtle looks.
It clicks the first of these that there is, and water does not count:

1. The block behind the new one, as the turtle sees it.
2. With `turtle.place()`, the block below the new one.
3. The turtle itself.
   With `turtle.place()`, the turtle then looks the other way, so a block that would face it faces away.

- **A log** lies along the line from the clicked block to the new one.
  So a turtle lays a floor of lying logs by backing up and placing each one where it just was.
  On a solid floor, the first log of a row stands on end, unless there is a block behind it.
- **A slab, stairs, or a trapdoor** takes the top half when the turtle clicked the underside of something, and the bottom half otherwise.
  So with `turtle.placeDown()`, it sits at the top over air and at the bottom over a block.
- **Stairs, gates, doors, beds, and campfires** face the way the turtle looks, which is where the tall side of stairs goes.
- **A trapdoor, a furnace, a chest, and most other blocks** face back at the turtle.
- **A barrel, a piston, a dispenser, and a rod** face away from the block that was clicked, and an observer and a hopper face it.
- **A torch, a ladder, a button, a lever, and a lantern** hold on to the block that was clicked, and without one the turtle can't place them.
- **A door** goes in only with `turtle.place()`, on top of a block.

Some blocks need more than that:

- A slab, a trapdoor, or a campfire placed into water holds the water.
- A trapdoor comes out closed, and using a shovel, a stick, or another trapdoor on it does not open it.
  An automata core does, as `docs/pack.md` says.
  The turtle's redstone opens it, and it closes again when the redstone stops or the turtle leaves.
  Over a redstone block it stays open.
  An open trapdoor stands on the side opposite its `facing`, so one placed from above by a turtle that faces out over the edge of a deck stands on the outer side.
- A campfire comes out lit, and a turtle above it puts it out by placing down with a shovel selected.
- Kelp is in the way of a block and of a turtle.
  A turtle digs it out of the water and gets one kelp, and can then place a block there.
- A log is stripped by placing with an axe selected, ahead or below, and lies the same way afterwards.
- In the pack, a lantern whose clicked block is beside it hangs on that wall, and is then a block of its own, such as `amendments:wall_lantern`.
  One that should hang from above needs the turtle right below it.

## Telling blocks apart

- Every ore of the game itself has the tag `c:ores` in what `turtle.inspect()` returns.
  In the pack's files, so do the other mods' ores, except a few that only have one below it, such as `c:ores/allthemodium`.
  On the pack's server, all 68 kinds of ore that a turtle met by 2026-12-13 had it, from the game itself and 12 mods.
- A block is a peripheral to a turtle beside it if it is a turtle or a computer, or if it holds items, fluids, or energy.
  That goes for a chest, a furnace, and a hopper, and not for Minecraft's own ender chest.
  `turtle.inspect()` does not tell, so the turtle program asks `peripheral.isPresent` and adds the tag `turtle-gambit:peripheral`.

## Sensing and position

- `turtle.inspect()`, `turtle.inspectUp()`, and `turtle.inspectDown()` each see one block: the one in front, above, or below.
  A turtle sees nothing else without turning or moving, unless it has a Geo Scanner from Advanced Peripherals.
- A Geo Scanner shows it every block up to 8 away in each direction at once, for no fuel and every 2 seconds.
  It sees through rock, leaves air out, and gives the same names and states as `turtle.inspect()`.
  It spells the tags differently, such as `minecraft:block/c:ores` for `c:ores`, and does not tell which blocks are peripherals or what ID a turtle has.
- No turtle function returns the turtle's coordinates or facing.
- `gps.locate()` works out the coordinates and not the facing.
  It needs four host computers in loaded chunks, and a modem in one of the turtle's upgrade slots.
- A turtle that another one places stands in the block ahead of that one and faces the same way.
  It has its upgrades, and no fuel.

## How the turtle program keeps its position

The turtle program counts its own moves and turns, and writes the result to two places after each one:

- **Its label**, such as `120 63 -40 N`.
  Minecraft saves the label together with the turtle, so the two agree even after a crash.
  A player who looks at the turtle sees it.
- **The file `/position`**, with the same text.
  A new label takes effect at the turtle's next tick, so a turtle whose chunk stops running before then misses it.
  That turtle still carries out its last action when the chunk runs again, and only the file tells of it.

When the program starts, it goes by the label if the turtle was loaded from the world's save, and by the file if the turtle stayed in memory.
The mod numbers a turtle's commands from 1 each time the turtle is loaded, so the number of the program's first command tells which it was.

A restart can cut an action off half way:

- **A move** costs 1 fuel, so the fuel tells whether it happened.
  Before a move, the program adds the move and the last two digits of the fuel, as in `120 63 -40 N f11`.
- **A turn** costs nothing, so nothing would tell.
  The program waits until the turtle is idle, and then changes the label and turns in the same tick, so that a save holds both or neither.
  This makes each turn 1 tick slower.

Two things it cannot notice:

- A turtle that a player moves, by hand or by breaking and placing it, keeps its old label, so its position must be set again.
- A crash can save two copies of a turtle that was crossing into another chunk, or none, since Minecraft saves each chunk by itself.

`tests/test_in_minecraft.py` checks all of this on real turtles, by crashing, restarting, and unloading a Minecraft server while they work.
On the pack's server, a turtle whose chunk unloaded in the middle of a turn came back on 2026-12-12 with the right position and facing.

## Ownership

A turtle acts as the player who placed it, who is its owner.
A turtle placed by another turtle has the same owner.

## Crafting

With a crafting table equipped, `turtle.craft()` uses a 3 by 3 block of the inventory, and every other slot must be empty.
A turtle on the private Minecraft server showed the rest on 2026-12-13.

- The recipe can lie anywhere in the 4 by 4 slots that it fits.
- `turtle.craft(5)` crafts five times at most, and `turtle.craft(0)` only tells whether there is a recipe for what lies there.
- The results go into the selected slot and the ones after it, and an empty bucket stays in the slot of the full one.
- A pickaxe on the other side does not get in the way.

## Containers and neighbors

- `turtle.drop()` and `turtle.suck()` act on the face of the container that the turtle touches, and `turtle.suck()` takes only the first stack.
- A container next to a turtle is a peripheral with `list`, `pushItems`, and `pullItems`, and each call takes a tick.
  To take a chosen item out, a turtle puts a plain chest on another side, calls `pushItems` with that side as the target, and sucks the item out of the plain chest.
- A furnace takes fuel from a turtle at its side and what to smelt from one above it, and gives the result to one below it.
- A block that a turtle has just placed is a peripheral from the next tick on.
- A Botany Pot is a peripheral only to a turtle below it, and shows that one its harvest, not its soil or its seed.
  A turtle that wears a Block Reader reads them, and how far the plant is, with `getBlockData()`, but only from the pot right ahead of it.
  This was tried on the private Minecraft server on 2026-12-21, with Botany Pots 21.1.44 and Advanced Peripherals 0.8.2a.
- A turtle beside a wired modem reaches every container on the modem's network, and moves any count between a slot there and a slot of its own.
  The turtle's name for this is what `getNameLocal()` on the modem returns.
  A furnace on the network has its input in slot 1, its fuel in slot 2, and its output in slot 3.
- A wired modem shares what touches it once a player or an automata core has right clicked it, and stops when nothing it shares is left.
  So a modem where turtles dock has to touch a chest as well.
- A turtle or computer next to a turtle is a peripheral with `turnOn`, `shutdown`, `reboot`, `getID`, `isOn`, and `getLabel`.
  `getID` also answers for one that was never on.
- A turtle is a container to the one beside it, which can drop coal into it.
- `turtle.drop()` puts a floppy disk into a disk drive, and the disk appears as `/disk` on every computer that touches the drive.
  Digging the drive puts both into the turtle.
