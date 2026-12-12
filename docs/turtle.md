# How a turtle behaves

These are the facts about a CC: Tweaked 1.120.2 turtle that its API reference leaves out or buries.
The API itself is at <https://tweaked.cc/module/turtle.html>.

## The computer

- Programs run on the Minecraft server, in Lua 5.2.
- A turtle has 1,000,000 bytes of disk and an event queue of 256, and it drops events past that.
- A program that runs 7 seconds without yielding gets the error "Too long without yielding", and the computer shuts down 1.5 seconds later.
- Files survive a chunk unload and a server restart, and the running program does not.
- A turtle that was on turns itself on again when its chunk loads.
  It runs `startup` from an attached disk drive if one is there, and otherwise `/startup.lua`.
- Any player who can reach a turtle can open it and read its files.

## Events

Every turtle function waits for a `turtle_response` event, and `parallel` hands a coroutine only the events it is waiting for.
A program with one coroutine therefore loses any other event, such as `websocket_message`, that arrives during a move.
Run each listener in its own coroutine under `parallel`.

## Body

- The inventory is 16 slots, 4 by 4, and there are two upgrade slots.
- `turtle.equipLeft()` and `turtle.equipRight()` swap an upgrade with the selected slot while the program runs.
- A diamond pickaxe breaks every block that can be broken.

## Speed

- The server runs at most one turtle function per tick for a turtle, and each successful action then blocks that turtle for 8 ticks.
- That is 2.5 blocks per second in open space and 1.25 when tunnelling.
- A turtle refuses a new call once more than 16 are queued.
- All computers on the server share one Lua thread and 10 milliseconds of the main thread per tick, so every turtle slows as the fleet grows.

## Fuel

- One block moved costs 1 fuel, and no other built in action costs any.
- An item gives its furnace burn time in ticks, times 5, divided by 100.
  Coal and charcoal give 80, a block of coal 800, and a lava bucket 1,000 with the bucket handed back.
- The limit is 20,000, or 100,000 for an advanced turtle.
- A turtle with no fuel still digs, places, crafts, and talks to the control server.

## Moving

- A move fails, with a reason, when a block or an entity is in the way.
- A move into a chunk that is not loaded fails with "Cannot leave loaded world".

## Digging

- Drops go to the inventory, and what does not fit falls on the ground.
- `turtle.dig()` breaks another turtle, a computer, or a chest like any block.
  Inspect first, and leave every block named `computercraft:turtle_*` alone.
- A broken turtle becomes an item that keeps its ID, label, fuel, and upgrades, while its inventory spills.
  So one turtle can carry another.

## Sensing and position

- `turtle.inspect()` and its up and down forms see one block each, and a turtle sees nothing else without moving.
- No function returns a turtle's coordinates or facing.
- `gps.locate()` needs four host computers in loaded chunks and a modem in one of the turtle's upgrade slots.
- **Untested:** a turtle placed by another turtle sits one block away in the place direction and faces the same way as its parent.

## Ownership

A turtle acts as the player who placed it, and a turtle placed by a turtle acts as that same player.

## Crafting

With a crafting table equipped, `turtle.craft()` uses a 3 by 3 block of the inventory, and every other slot must be empty.

## Containers and neighbours

- `turtle.drop()` and `turtle.suck()` act on the face of the container the turtle touches, and `suck` takes the first stack.
- A container next to a turtle is a peripheral with `list`, `pushItems`, and `pullItems`.
  A turtle that touches two containers can move a chosen slot from one to the other by naming the other's side.
- A turtle or computer next to a turtle is a peripheral with `turnOn`, `shutdown`, `reboot`, `getID`, `isOn`, and `getLabel`.
- A disk drive takes a floppy disk from `turtle.drop()`, and the disk appears as `/disk` on every computer touching the drive.
