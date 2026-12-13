# How a turtle behaves

These are the facts about a CC: Tweaked 1.120.2 turtle that its API reference leaves out or makes hard to find.
The API reference is at <https://tweaked.cc/module/turtle.html>.

## The computer

- Programs run on the Minecraft server, in Lua 5.2.
- A turtle has 1,000,000 bytes of disk.
- Its event queue holds 256 events, and it drops any past that.
- A program that runs for 7 seconds without yielding gets the error "Too long without yielding", and the computer shuts down 1.5 seconds later.
- Files survive a chunk unload and a server restart, and the running program does not.
- A turtle that was on turns itself back on when its chunk loads.
  It runs the `startup` file on an attached disk drive if there is one, and otherwise its own `/startup.lua`.
- Any player who can reach a turtle can open it and read its files.

## Events

Every turtle function, such as a move, waits for a `turtle_response` event.
If the program has only one coroutine, any other event that arrives during that wait, such as `websocket_message`, is lost.
Run each listener in its own coroutine under `parallel`, which hands every coroutine the events it is waiting for.

## Body

- The inventory is 16 slots, laid out 4 by 4.
- There are two upgrade slots.
  `turtle.equipLeft()` and `turtle.equipRight()` swap an upgrade with the item in the selected slot, while the program runs.
- A diamond pickaxe breaks every block that can be broken.

## Speed

- A turtle runs at most one turtle function per tick, and each successful action then blocks it for 8 ticks, which is 0.4 seconds.
- That is 2.5 blocks per second through open space, and 1.25 when tunneling, since each block then takes a dig and a move.
- A turtle refuses new calls once more than 16 are queued.
- All computers on the server share one Lua thread and 10 milliseconds of the main thread per tick, so every turtle slows down as the fleet grows.

## Fuel

- Moving one block costs 1 fuel, and no other built in action costs any.
- An item gives 1 fuel for every 20 ticks it burns in a furnace.
  Coal and charcoal give 80, a block of coal gives 800, and a lava bucket gives 1,000 and hands back the empty bucket.
- A turtle holds at most 20,000 fuel, and an advanced turtle 100,000.
- A turtle with no fuel can still dig, place, craft, and talk to the control server.

## Moving

- A move fails, with a reason, when a block or an entity is in the way.
- A move into a chunk that is not loaded fails with "Cannot leave loaded world".

## Digging

- Drops go into the inventory, and what does not fit falls on the ground.
- `turtle.dig()` breaks another turtle, a computer, or a chest like any other block.
  Inspect a block before digging it, and leave every block named `computercraft:turtle_*` alone.
- A broken turtle becomes an item that keeps its ID, label, fuel, and upgrades, while its inventory spills out.
  So one turtle can pick another up and carry it.

## Sensing and position

- `turtle.inspect()`, `turtle.inspectUp()`, and `turtle.inspectDown()` each see one block: the one in front, above, or below.
  A turtle sees nothing else without turning or moving.
- No turtle function returns the turtle's coordinates or facing.
- `gps.locate()` works out the coordinates and not the facing.
  It needs four host computers in loaded chunks, and a modem in one of the turtle's upgrade slots.
- **Untested:** a turtle placed by another turtle sits one block away in the direction it was placed, and faces the same way as its parent.

## Ownership

A turtle acts as the player who placed it, who is its owner.
A turtle placed by another turtle has the same owner.

## Crafting

With a crafting table equipped, `turtle.craft()` uses a 3 by 3 block of the inventory, and every other slot must be empty.

## Containers and neighbors

- `turtle.drop()` and `turtle.suck()` act on the face of the container that the turtle touches, and `turtle.suck()` takes only the first stack.
- A container next to a turtle is a peripheral with `list`, `pushItems`, and `pullItems`.
  A turtle that touches two containers can move a chosen slot from one to the other by naming the other's side.
- A turtle or computer next to a turtle is a peripheral with `turnOn`, `shutdown`, `reboot`, `getID`, `isOn`, and `getLabel`.
- `turtle.drop()` puts a floppy disk into a disk drive, and the disk appears as `/disk` on every computer that touches the drive.
