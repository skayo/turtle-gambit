# Writing a script

A script is a Python function that works one turtle, in a file of the same name in `scripts/`.

```python
# scripts/climb.py
from scripts.go_home import go_home
from server.script import Turtle


def climb(turtle: Turtle, height: int) -> str:
    """Climbs straight up as far as it can, comes home, and tells how high it got."""
    for _ in range(height):
        if turtle.detectUp():
            break
        turtle.up()
    top = turtle.position.y
    go_home(turtle)
    return f"it got up to height {top}"
```

`turtles run 5 climb 20` starts it as a job on turtle 5, and `--wait` waits until the job ends.
The values on the command line go to the parameters after the turtle, in order or by name, as in `height=20`.
Give every parameter a type, so that a wrong value is refused before the job starts.
If a script returns text, that is what the job reports, and `--wait` prints it.

## What a call does

`Turtle` in `server/script.py` lists the calls.
Each is one command, and returns once the turtle is done.

- **A call that fails** raises `CommandFailed`.
  Unless the script catches it, the job fails there for that reason, and `docs/design.md` says what happens then.
  Some kinds of it are worth catching:
  - `PlaceTaken` for a trip by `go_to` to a place where something is that the turtle does not dig
  - `Blocked` for a move into something
  - `CannotDig` for a block that no turtle digs, such as one that holds lava in, or that nothing can break
  - `InventoryFull` for a dig without an empty slot
  - `TooLittleFuel` for a move, or a whole trip by `go_to`, that would leave too little fuel to get home
  - `ContainerFull` for a drop into a container that has no space for any of it
  - `NoPeripheral` for a `callPeripheral` on a side where there is none
- **A script that cannot go on** raises `ScriptFailed`, with a reason that tells a person what is wrong.
- **What the turtle holds**, in `turtle.slots`, is from its last command, which can be 30 seconds old when a job starts.
  So a script that goes by that right away gives a command first, such as `turtle.inspect()`, since a person may just have filled the turtle.
- **While the turtle is stopped**, a call waits until someone resumes the turtle.
- **While a place is too far from the player**, a move, a dig, or a placing there waits, and so does `go_to` if no other way leads to its goal.
  After 10 minutes that ends the job, as `docs/design.md` says, and the script can't catch it, but its `finally` blocks still run.
- **When the job is cancelled**, the script is interrupted where it is, and its `finally` blocks still run.

## Reporting what is there

A job that ends without a failure counts as done, and the next job builds on that.
So a script goes by what it sees after its commands, never by what it tried.

- **The map** has what is there now, without another command.
  After a placing, `turtle.map.at(place)` is the block that is there, also when the placing failed, and after a dig it is what is in the gap, unless the script has turned that look off with `not_looking`.
- **The slots** are up to date after every command, so `turtle.count(item)` tells whether an item was used up or came in.
- **A failure may be passed over** in three cases: the script looks afterwards, it tries another way and fails after the last one, or the world already is as it should be, as with `NothingToDig` for a block that has to go.
  Reading what a call returns belongs to that too, such as `storage.take`, which returns how many it got.
- **Work that isn't done** raises `ScriptFailed` with the block and its place.
- **A part that stays** is named in the text that the script returns.
  `what_stays(turtle, places)` in `scripts/reports.py` writes that text for places that should be open by now, and returns `None` if they all are.
- **A number in a report** counts what the map or the slots show.

## Going places

Call `go_to` and `go_home` to get anywhere without digging.
They go around what is in the way, refuse a trip that takes too much fuel, and give up when no way leads to the place.
Before giving up, they go and see whether the blocks on the map are still there.
If the map knows only a long way, they first look for a shorter one through places that no turtle has seen, and take the long one if that takes too many steps.
`go_to(turtle, x, None, z)` takes any height there, so it gets over ground that no turtle has seen.
`turn_to(turtle, "north")` then turns the turtle the short way.
`go_beside(turtle, x, y, z)` goes next to a place and faces it, such as a block to dig or to call.
With `digs`, both `go_to` and `go_beside` dig only the blocks that a script picks, as `fell_tree` does with leaves.
Underground, go to unseen places only with `dig=True`, as below, since otherwise the turtle tries every wall of the tunnel it is in.
All of them go around the places that `leave_alone` in the config file names, and a script that finds its own way asks `turtle.may_enter(place)`.
`turtle.is_in_reach(place)` tells whether the player is close enough for it right now, so that a script can take a near place first.
For a turtle that is too far out already, that includes every place on its way back.
`turtle.is_near_player(place)` leaves those out, so ask it before a turtle starts or goes on with work there.

## Refueling

A turtle that puts its things away at home also refuels there if it has less than 3,000 fuel.
It burns lava from the tanks on the storage's network, or coal out of the storage if there is no tank.
So a script that ends with `put_away`, or has `@in_trips` above it, needs nothing more.

- `refuel(turtle, at_least=20000)` goes home and does only that, up to this much fuel or a full tank.
  It waits while the lava tanks are empty, and fails if none comes for 10 minutes.
- `refuel_with_lava(turtle, x, y, z)` needs no storage.
  It goes to a cauldron or a tank at that place, burns the lava in it, and comes home.
  The turtle has to carry an empty bucket, and `fetch bucket` gets one out of a storage.
  It waits for at least one bucket of lava, or for as much fuel as `at_least` says, and gives up as above.
  With the cauldron right beside its home, a turtle can refuel there even without any fuel.
- "Lava as fuel" in `docs/pack.md` says how to build a cauldron or a tank that keeps filling up.

## Working in trips

A script whose work takes more than one load, or more than one tank of fuel, has `@in_trips` above it and holds only its own work:

```python
# scripts/trench.py
from scripts.go_to import go_to
from scripts.in_trips import in_trips
from scripts.reports import what_stays
from server.script import Turtle


@in_trips
def trench(turtle: Turtle, x1: int, x2: int, y: int, z: int) -> str | None:
    """Digs a row of blocks, brings them home, and tells what stays."""
    row = [(x, y, z) for x in range(x1, x2 + 1)]
    for place in row:
        if turtle.has_to_dig(place):
            go_to(turtle, *place, dig=True)
    return what_stays(turtle, row)
```

- **A turtle that is full or low on fuel** goes home, puts all it carries into the storage, refuels, and starts the script over.
  So the script has to find out what is left each time, and `turtle.has_to_dig(place)` tells it from the map.
  It looks at what is open, and not at what was seen, since a turtle with a Geo Scanner sees rock that nobody has dug.
- **At the end**, and before the job fails for any reason, the turtle comes home too.
  So every such job starts and ends at home with an empty turtle, and any other can follow it.
  It reports what the script returned the last time.
- **Without fuel at home**, the turtle goes on until what it has no longer lasts for the way there and back.
  Then it waits at home for lava, and the job fails if none comes for 10 minutes.
  Without a lava tank it fails right away.
  Lava that someone puts into the turtle is burned when it carries on, and so is coal if there is no lava tank.
- **Without room in the storage**, the job fails right away.
- `docs/storage.md` says what a home needs for this.

## When a job is cut off

A turtle that loses its connection, or a restart of the control server, cuts the turtle's job off in the middle.
A script that finds out by itself what is left to do has `@carries_on` above it, and then starts over as soon as the turtle is back:

```python
# scripts/light_up.py
from scripts.place_block import place_block
from server.messages import Block, Place
from server.script import Turtle, carries_on

LANTERN = Block("minecraft:lantern")


@carries_on
def light_up(turtle: Turtle, places: list[Place]) -> str:
    """Puts a lantern on each of these places that is open, and tells how many have one."""
    for place in places:
        if turtle.map.is_open(place):
            place_block(turtle, place, LANTERN)
    there = [turtle.map.at(place) for place in places]
    lit = sum(block is not None and block.name == LANTERN.name for block in there)
    return f"{lit} of {len(places)} places have a lantern"
```

- Leave it out where starting over would do something twice, as in `fetch`, `craft`, `smelt`, and `tunnel`.
  Such a job has to be started again by hand.
- `@in_trips` includes it.
- `turtles list` says what a turtle carries on with, `--wait` goes on waiting, and `turtles cancel` ends the job for good.

## Digging

In a mine that `base.toml` names, `go_to(turtle, x, y, z, dig=True)` goes down the shaft nearest to the turtle's home, and digs nothing on the way there.
`go_home` comes back up that shaft, and digs through gravel that fell into the way.
`docs/jobs.md` says how to write a mine down.

- `dig_step(turtle, "up")` takes one step up, down, or forward, and digs what is in the way, even when gravel keeps falling into the gap.
- `go_to(turtle, x, y, z, dig=True)` goes straight through whatever it may dig, and around the rest.
  Outside of a mine, use it underground only, since it would cut through trees and buildings.
- `base.mine_around(place, ...)` from `server` is the mine that holds these places, and fails the job if there is none.
- `tunnel(turtle, length)` digs straight ahead and comes home.
- `vein(turtle)` digs the ore that touches the turtle and all ore that touches that, and comes back to where it started.
  It follows ore from face to face only.
  In a simulation with the pack's ore settings, that found 98% or more of a vein of 10 blocks and up, and 75% of the smallest ones.
- `strip_mine(turtle, x1, z1, x2, z2, y)` digs tunnels all over an area of a mine at one height, and takes the ore it sees.
  `docs/pack.md` says which ore lies at which height.
- `quarry(turtle, x1, z1, x2, z2, y)` digs out all the rock of such an area, three blocks high around that height.
  Gravel that falls in from above stays on the floor.
- `mine_ore(turtle, x1, z1, x2, z2, y, ores)` digs only the ores you name out of such an area, as the next section says.
  It fails if no way led to where it has to scan.
- The last four report what they had to leave there, such as a chest, or ore that no turtle digs.

`turtle.check_dig()` fails as `turtle.dig()` would by the dig rules, and digs nothing, so a script can check several blocks before it digs the first one.

`take_down` digs blocks that no turtle digs otherwise, and only `turtles take-down` starts it with the permission for that.
Started in any other way, it digs none of them, as `docs/design.md` says.

The goals `strip_mine`, `quarry`, and `mine_ore` do the same for a whole mine, at each of several heights, and several turtles can share them.

## Digging only the ores you name

`turtles goal mine_ore hill '["diamond", "gold"]'` has the turtles with a Geo Scanner dig only those ores out of the mine, and bring them home.
Each scans 17 by 17 blocks at a time, up to 8 above and below it, and always goes to the nearest of those ores next.

- An ore goes by what comes after `c:ores/` in its tags, which is the same in every mod, and in stone and deepslate.
  The goal refuses one that no turtle has seen yet, and names those that it knows.
  To look for a new one, start the script `mine_ore` where it may be.
- Without heights, the goal starts at the bottom of the mine and goes all the way up.
  `docs/pack.md` says which ore lies at which height, and heights 17 apart leave nothing out.

## Digging behind doors

In a mine with doors, which `docs/jobs.md` describes, `turtles goal mine_from_doors hill` has turtles dig the ore behind them.
With `'["diamond", "gold"]'` at the end, they take only those kinds.
With `minutes=1`, the goal doesn't end when no ore is left, but looks every minute for ore that new scans have brought, until it is dropped.
Set it with `--spare` too, so that turtles do whatever else there is first.

- It takes only ore that the map knows, so have a turtle with a Geo Scanner look at the rock first.
  `turtles run 5 scan_from '[[112,30,-40],[130,30,-40]]'` scans from these places, and one scan shows 8 blocks in each direction.
  It digs its way only in a mine without doors, so it is safe over a building, and it fails if no open way leads to a place.
- A turtle digs the shortest tunnel that comes past all the ore it can get to, and goes back the same way.
  The tunnel stays open.
- It never digs a block beside a room, such as a gallery, a shaft, or a cave, so ore that shows in a wall stays there.
  The same goes for a block that shows behind what stands in a room, such as the floor under a rail or a girder.
- Nor does it dig where water or lava would run in, also from several blocks away through a cave, or beside a place that nobody has looked at, since there could be water or a cave.
  `what_could_run_in` in `server/way.py` says how far that goes.
  So a turtle leaves the ore at the edge of a scan until another scan shows what is behind it.
  Its job tells at the end how much ore stays for these reasons.
- Gravel or sand falls once a turtle digs the block below it, and leaves holes above, which stay.
  So a turtle digs there only if it could dig all of the gravel on top as well: the same goes for each block of it.
  What falls into the tunnel is dug away on the way in and out, and the map shows gravel in those holes until a turtle looks at them again.
- After it was cut off, it first goes back to the door, and then carries on.
- It digs only in chunks that are close enough to the player, and only if its home and the door are too.
  If the player moves away meanwhile, it digs nothing more out there and comes home.
  Once only ore that is too far away is left, the goal waits for the player to come closer.

## Keeping items and fetching them

`docs/storage.md` says what the storage at a turtle's home is, and which scripts use it.

- `put_away(turtle)` and `fetch(turtle, item, count)` go home and put items into the storage or take them out.
- `craft(turtle, item, count)` and `smelt(turtle, item, count)` make things out of what is in it.
- `burn_fuel(turtle)` burns the coal and lava that the turtle holds, as far as its tank has room.
- `turtle.dropDown()` drops on the ground when no container is below, so check with `inspectDown()` first.
- `with turtle.keeping_a_way_out():` makes a dig raise `InventoryFull` while a few slots are still empty.
  Gravel often falls into a tunnel behind a turtle, and one without an empty slot could not dig its way back.

## Building

`build(turtle, plan, x, y, z)` builds a plan, such as a house, and comes home.
The corner of the plan with the lowest x, y, and z goes to that place.

A plan is the structure file that the mod Create saves from its item Schematic and Quill, and its name ends in `.nbt`.
Put it into `~/.turtle-gambit/plans/`, and name it without the ending, as in `turtles run 7 build house 120 64 -40`.
`write_plan` in `server/plan.py` writes one from blocks that a program lists.
**Untested:** a design from createmod.com.

- The turtle takes the blocks out of the storage at home, as `docs/storage.md` describes, and comes back for more.
  It needs no storage if it holds them all.
  If any are missing, the job fails before the first block is placed, and says how many of which.
- `without='["minecraft:water"]'` leaves blocks out, such as those that a turtle has no item for.
- With `--preview` at the end of that line, the GUI only shows the plan at its place on the map.
  So a person can check the place before the first block is there.
- It digs nothing, and says what is in the way.
  With `dig=true`, it digs away what stands where a block goes, and leaves the rest, such as dirt that would fill a room.
  In water it then also digs any kelp on its way, which grows back within minutes.
- For stripped logs it places plain ones and strips them, with an axe that it takes out of the storage.
- What a chest holds and entities, such as item frames, are not built.
- `turtles check house 120 64 -40` tells at any time what is missing, what is in the way, and what is left to gather.
- At the end, the job tells which blocks came out different from the plan, for a person to change.
  Only a turtle with an automata core can open a trapdoor, for example, as "Clicking blocks" below says.
- Started again, it places what the map does not have yet, and tells how many blocks it did not look at again.
- It builds upward by layers, and puts the doors in last, since it can't open them.
- On the private Minecraft server, a deck of 345 blocks, most of them lying logs, took about 10 minutes and 720 fuel.

`fill(turtle, block, x1, y1, z1, x2, y2, z2)` does the same for a line, a wall, or a floor of one kind of block.

In a script, `build_blocks(turtle, {(x, y, z): Block("minecraft:stone")})` builds whatever the script lists.
`place_block(turtle, (x, y, z), Block("minecraft:spruce_log", {"axis": "x"}))` places a single block that the turtle holds, so that it comes out in that state if there is a way.
It returns the block as it came out, and fails if none could be placed.

`lava_tower(turtle, x, y, z)` builds the stack that "Lava as fuel" in `docs/pack.md` describes, with copper trapdoors around the lava, and puts a cauldron or another `foot` at that place.
Right before it pours, the turtle goes into the place for the lava and looks at what closes it, and pours nothing if a trapdoor is missing.
At the end it looks at every place beside the tower, and the job fails if there is lava.
It also fails if a block came out in another state than planned, such as an Extractor that faces sideways.
A person then opens the trapdoors, so that they stand up.
With `dripstones=5`, the tower first makes the pointed dripstones for the next one out of water, which takes a minute for each.

Any other script that pours lava also has to look at what closes the place first, as the pouring rule in `docs/design.md` says.

## Felling trees

`fell_tree(turtle, x, y, z)` cuts down the tree whose lowest log is at that place, with its leaves, and plants a sapling there if the turtle has one, or else reports that it planted none.
It takes what is within 2 blocks of the trunk, or within 3 for a spruce, and leaves that a player put down stay.

`fell_tree(turtle, x, y, z, 2)` does that to a tree with a trunk of 2 by 2, whose corner with the lowest x and z is at that place, and plants four saplings.
Such trees can stand side by side.
Of their hundreds of leaves, it takes only those right around the trunk, which drop enough saplings for the next tree on average.
The rest go away by themselves, and what they drop falls down.

With `leaves=False`, it digs only the leaves in its way.
A spruce with a trunk of 2 by 2 then takes 2 to 4 minutes and 80 to 140 fuel, but drops only about two saplings, and the next one takes four.

`plant_tree(turtle, x, y, z, 2)` plants four spruce saplings for such a tree, and without the 2 a single one.

`tend_trees(turtle, trees, 2)` goes around a list of such trees once, cuts down those that have grown, plants one wherever none stands, comes home, and reports where something else is in the way of a tree.
The turtle first burns the coal, charcoal, and lava that it holds.
Whenever it runs out of room, and at the end, it puts all but its saplings into the storage at home, if there is one.
When it has fewer saplings than a tree takes, fewer than 3 empty slots, or too little fuel, it comes home and the job fails with the reason.

The goal `tree_farm` has a turtle with an axe do that again and again, 10 minutes after each round, until it is dropped.
`turtles goal tree_farm "[[120,64,-40],[120,64,-38]]" 2 leaves=false` sets it for two trees.

- The leaves go first, and then the logs from the top down.
  So if the job is cut off, the tree still stands on its lowest log, and starting the job again finishes it.
  Leaves that it misses then go away by themselves.
- A birch or an oak takes about 90 seconds and 85 fuel, and gives 4 to 7 logs.
  A spruce takes up to 3 minutes and 135 fuel, and gives 5 to 8.
  A spruce with a trunk of 2 by 2 takes 2 to 8 minutes and 75 to 500 fuel, and gives 50 to 120.
- The leaves of one tree almost always drop a sapling for the next one, and usually several.
- Trees can stand 4 blocks apart.
  On the private Minecraft server, a turtle planted ten spruces in two rows that way, and cut and replanted all of them three times.
- A sapling grows only while a player is near it, and not in a chunk that only a `/forceload` keeps running.
- Four spruce saplings do not grow while a sapling or another block stands right to their north or west, except for a trunk.
  So of big spruces side by side, the one at the north or west end grows first, and then one after another.
  In a simulation of `tree_farm`, five side by side gave 10 trees an hour by day, and 12 with a row of dirt between them.

## Setting up a new turtle

`add_turtle(turtle, x, y, z)` puts down a turtle that this one carries and brings it into the fleet.
`docs/replication.md` says what that takes and how it works.

## The map

- `turtle.map.at((x, y, z))` is the block last seen there, which is `minecraft:air` for open space, or `None` where no turtle has looked.
  Someone can have changed it since.
- After a move, the blocks in front, above, and below are already on the map, so read them there instead of calling `inspect`, which takes another command.
  The same goes for the block that is there after a dig, such as gravel that fell into the gap.
- `with turtle.not_looking():` skips that look.
  On the pack's server, a trip of 12 moves then took 4.9 seconds instead of 7.8, and the map learned only where the turtle went.

## Scanning

`turtle.scan()` puts every block up to 8 away in each direction on the map, 4,913 places at once, also inside rock.
It takes a Geo Scanner on one side of the turtle, costs no fuel, and works every 2 seconds.

- A scan shows other turtles as open space, since they move on.
- A dig still looks at its block first, so the dig rules hold for what a scan found.

`survey(turtle, x1, z1, x2, z2)` flies over an area and puts its land on the map, with trees and buildings.
It goes as far up and down as it takes to see the top of the ground everywhere, digs nothing, and comes home.
It leaves out holes one block wide, such as the shaft of a mine.
Started again, it skips what the map knows by then.
It reports how much of the land the map still lacks, such as where no way led.

- On the whole pack, 48 by 48 blocks took 2 minutes of plains, 4 of forest, and 9 of steep land with trees, and 250 to 1,000 fuel.
- Keep the area inside chunks that something keeps running, since a turtle stands still in any other.

`scan_around(turtle, x, y, z)` scans a place again, whatever the map knows, and comes home.
The map then shows everything up to 6 blocks around the place as it is now, and up to 8 if nothing was in the way there.
It scans from up to 2 blocks beside a place that is taken, and digs nothing.

The goal `watch` keeps the map up to date where people and machines change things, until it is dropped:
`turtles goal watch "[[120,66,-40],[144,66,-40]]" 2 --turtles 7 --spare` has turtle 7 scan around both places every 2 minutes, whenever no other goal has a job for it.

- A place is due by the map's last look at it, so a scan by any other turtle counts too, and the oldest place comes first.
- A change shows after those minutes and one trip, or later if turtles are busy.
- Each scan is a trip of its own from the turtle's home, which takes 1 fuel for each block there and back.
  So pick few places to watch often, and set the goal a second time with more minutes for the rest.
- A turtle with less than 1,000 fuel refuels first, so it needs a storage with coal or lava at its home.

`put_on(turtle, "advancedperipherals:geo_scanner")` puts a scanner on that the turtle carries, or any other upgrade, and keeps its tool on.
A swap takes one tick, so a turtle can carry several upgrades and change them as it works.
`with wearing(turtle, "advancedperipherals:block_reader"):` does the same only for a while, and then puts on again what the turtle took off for it.

## Looking into Botany Pots

`look_into_pots(turtle, pots)` goes beside each Botany Pot of a list and puts on the map which soil and seed it holds, which the GUI then shows.
It takes a Block Reader, which the turtle wears or carries.
The turtle comes home, refuels there if it is low, and reports which pots it could not reach or read.
On the pack's server, a round of 48 pots in two rings took 9 minutes.

The goal `look_into_pots` has a turtle do that again and again, 30 minutes after each round, until it is dropped.
`turtles goal look_into_pots "[[120,64,-40],[121,64,-40]]" minutes=60 --spare` sets it for two pots, whenever a turtle has nothing else to do.

- The reader sees only what is right ahead, so a pot needs an open place at one of its four sides.
- Any turtle that wears a reader also reads each pot that comes right ahead of it in other work, when it looks around.
- Have the turtle wear the reader if it does other jobs too, since most of them put all that a turtle carries into the storage.

## Clicking blocks

`click(turtle, places, wanted)` has a turtle with an automata core right click blocks that lack the state you want, and comes home.
`turtles run 5 click '[[120,64,-40],[121,64,-40]]' '{"open": true}'` opens two trapdoors, and `'{"peripheral": true}'` at the end switches on wired modems that are full blocks.

- The turtle has to wear the core, and `put_on(turtle, "advancedperipherals:weak_automata_core")` puts on one that it carries.
- It leaves a block alone that is as wanted already, since another click could undo it, and digs nothing.
- It clicks from above, or from beside the block if no way leads there.
  A click from beside a closed trapdoor goes past it, and so does one from above an open one, so a turtle opens trapdoors from above and closes none.
- It needs an empty slot, since a click uses what is in the selected one.
- It fails if a block is not as wanted after the click, or if the core rule in `docs/design.md` refuses the click, as it does for the trapdoors around lava.

In a script of your own, `turtle.callPeripheral("left", "useOnBlock", {"pitch": 90})` clicks what is below, -90 what is above, and 0 what is ahead.
It returns `None` while the core still rests from the last click.

## Showing the work before it is done

A script can tell what it is going to dig and place, and the GUI then shows that on its map.
It tells that in a function called `preview`, in the same file and with the same parameters:

```python
# scripts/dig_cellar.py
def preview(turtle: Turtle, x: int, y: int, z: int, size: int) -> Preview:
    far_corner = x + size - 1, y + 2, z + size - 1
    lamp = Block("minecraft:lantern", {"hanging": False})
    return Preview(digs=[((x, y, z), far_corner)], places={(x, y, z): lamp})
```

- `digs` lists boxes that get dug out, each by two opposite corners that belong to it.
  Leave out the way there, such as a shaft.
- `places` says which block goes where.
- The control server calls it right before the script takes its first step.
  So it can go by `turtle.position` and `turtle.map`, but it cannot command the turtle.
- If it fails, the job runs all the same, and the map shows nothing ahead of it.
- A script that finds out on the way what there is to do, such as `fell_tree`, needs none.

`turtles run 5 dig_cellar 120 40 -40 5 --preview` only shows that job on the map.
The same line without `--preview` starts it, and `turtles hide 5` takes it off the map.

## Changing and testing one

- The control server reads a script anew for every job, together with the scripts it calls.
  A change to anything in `server/` takes a restart, which cuts off the jobs that are running.
- A script that needs something new from `server/` waits for that restart too.
  Until then, each job with it or with a script that calls it is refused, as in `mine.py cannot be loaded: ImportError`.
  So restart the control server as soon as such a change is in place.
- Run a new script once on the private Minecraft server, as `docs/testing.md` says.
- This repo is public, so keep a script that holds something private, such as where a base is, in `~/.turtle-gambit/scripts/`.
  It runs the same from there.
