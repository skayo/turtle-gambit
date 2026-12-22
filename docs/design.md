# How the system is organized

The reason for each choice is in `docs/decisions.md`.

Built so far:

- the turtle program, the control server, the command line tool, and the GUI
- the map, the dig rules, and the fuel rule
- scripts that run as jobs, and goals that several turtles share
- a storage at home, and trips home to empty and refuel a turtle
- a strip mine, a quarry, a mine that digs only the ores someone names, and one with doors that people can walk through
- a turtle that sets up another one
- a turtle that keeps cutting and planting trees
- a turtle that surveys land, and one that scans places again and again, so that the map there stays up to date
- a turtle that builds from a plan
- a turtle that crafts and smelts

Not built yet:

- goals in the GUI
- a way for turtles that meet in a tunnel to get past each other
- several turtles on one build
- turtles that reach the storage without going home

## The modules

Each module has its own folder at the top of the repo, and a small interface that is all its callers need to know.

- **The turtle program** (`turtle/`, Lua) runs on each turtle.
  It takes a command from the control server, runs it, and reports the result.
  It also tracks the turtle's position and facing.
  It makes no decisions.
  A small Lua file called the installer downloads it onto a turtle, as `docs/connection.md` describes.
- **The control server** (`server/`, Python) makes the decisions.
  It holds every turtle's connection, runs the jobs, hands jobs from the goals to idle turtles, and checks every command before sending it.
- **Scripts** (`scripts/`, Python) and **goals** (`goals/`, Python) are written by agents and run by the control server.
  `docs/scripts.md` says how to write a script, and `docs/goals.md` how to write a goal.
- **The command line tool** (`cli/`, Python) is how people and agents command the turtles.
  It sends one command, starts a job, sets a goal, reads a turtle's state, or stops a turtle.
  It can also show a job or a goal on the GUI's map without starting it.
- **The GUI** (`gui/`, TypeScript) is a web page the control server serves, for watching, stopping, and resuming turtles, for answering what an agent suggests, and for asking for something at a block.
  It has a port of its own that only the same computer can reach, since everything on the turtles' port is public.
  Any website open on that computer could send requests to this port too, so the control server refuses every page but the GUI.
  It can't tell the GUI from another program on that computer, so an answer, a request, or a stop is no proof that a person sent it.
  When it opens, it hears all that the control server knows, and from then on each change as it happens.
  The start comes in three messages, so that the map shows before all of it is there: the turtles with the blocks around the one that the view starts at, the rest of the map, and then the last commands of each turtle, which are the most.
  It shows a 3D map of every block seen, in its real shape and as it would look in Minecraft's spectator mode with a shader pack.
  Pipes and cables reach toward others of their kind.
  Those of Refined Storage, Applied Energistics 2, and Integrated Dynamics also reach toward their own mod's machines, and XNet's toward whatever their state names.
  None other reaches toward a machine or a chest, since a turtle can't see what a pipe has joined there.
  Where only the block's own data says what it holds, it shows its usual kind, such as fluix glass cable for any cable of Applied Energistics 2, and a machine of Modern Industrialization faces north and is off.
  Some blocks still show as plain cubes, since only their mod's code says what shape they have, such as Create's belts and copycats, and Twilight Forest's trophies.
  Glass and other blocks that join up in the game show no frame between them, whether the mod Fusion, Athena, CTM, Create, XyCraft, or Applied Energistics 2 joins them.
  Some still show a frame around each block, since their mods join them in ways of their own, such as Create's pillars and tanks.
  A Botany Pot shows the soil and the plant in it, once a turtle has looked inside.
  The plant is always fully grown, and the block's name says which seed it is from.
  Sophisticated Storage's chests and barrels are always spruce on the map, since a turtle can't see which wood they are made of.
  A block shows only its sides that face open space, so the rock around a tunnel never hides what is inside.
  Where no turtle has looked, a tunnel has a solid dark wall, and the sea a deep blue one that ends at its surface.
  Outdoors there is no such wall, since no turtle can see the sky and there is likely more open air, and blocks show all their sides.
  A place counts as outdoors at sea level or higher, unless something solid was seen right above it.
  Under the horizon the background never shows the sky, so that no daylight shines through rock that no turtle has seen.
  It is dark underground, and from above sea level the sea goes on to the horizon as its known part looks, so that only from high up its edge can still be made out.
  Blocks are lit by the game's own rules: a lamp's light loses a level with each block, and daylight falls straight down and then spreads the same way.
  Water, leaves, slabs, and stairs stop as much of it as in the game, and each corner of a block takes the average of the places around it.
  A turtle can't measure light, so all of it is worked out from the blocks on the map, and a place outdoors that no turtle has looked at counts as open sky.
  Two things differ from the game in a mine: a place without light is only a little darker, so that every ore in a tunnel still shows, and lamps light what is around them in a warm color.
  How much light a block gives comes from the game's code, and for a block of a mod from its state, or from its name if that says it is a lantern or a torch.
  A few blocks of mods that say it in neither are listed by hand.
  Far away over the sea it turns lighter and then into haze, so that the sea doesn't end at a hard edge where nobody has looked further.
  The haze lies low, so it hides hardly anything that is seen from above, and there is none underground.
  Far away and nearly level with the eye, the sea also hides what lies under its surface, or an island would seem to hang over the sea on its own mine.
  Where its known part ends, the open sea hides that from the side, or it would look like a tank of water that stands in the sea.
  Above sea level it is always the same afternoon, with the game's own sun and clouds.
  The sun stands in the west southwest, where the game never has it, so that the usual view from the southeast sees one side of a block lit and another in the shade.
  Everything outdoors throws a shadow in it except turtles, since every move of one would draw all shadows again.
  From above, the sea mirrors the sky and what stands over it, and its waves gather light on the sea floor.
  Whatever gives light has a soft glow around it.
  A dry place more than 4 blocks under sea level has neither sun nor shade, so that daylight in a shaft never makes a mine darker.
  Shadows are drawn again only after a change outdoors or once the view has moved far, and waves move on only while the map draws for another reason.
  The clouds have the game's height, size, and shades, and fade out wherever they would stand between the eye and the map.
  They drift only while the map draws for another reason, and go on from where they were after a pause.
  Seen from above, what lies under water turns bluer and dimmer with each block of water over it, except by a lamp, so that the depth of the sea shows.
  In the game only daylight fades with depth, which shows much less.
  Most of that comes with the first few blocks, so that rock, dirt, and ore on a deep floor can still be told apart.
  Under water there is the game's fog, whose end is 96 blocks away, in a blue that is less pure than the game's so that kelp and stone keep their colors.
  A turtle behind blocks shows faintly through them.
  If it can't be seen at all otherwise, it also has a white line around it, like a player who glows in the game.
  Its name says how high it is, such as `y 32`, since a mine's levels look alike.
  Names that would cover each other push each other up and down, and in a crowd they cover each other a little, since a name far from its turtle is of no use.
  Going to a turtle turns the view as little as it takes to see it past the blocks around it, and up or down only if no turn around it is enough.
  The map also shows what each job is going to do, as far as the job's script tells that.
  What is left to dig is tinted amber, and each block that is left to place is there already, but blue and see through.
  Both go away as the turtles see the work done, and the list says how much of it that is, such as `quarry 49%`.
  A line goes around the bounds of each job, and a thinner one around what its goal has left after that.
  A job or a goal that has not started has a dashed line, and a row of its own under the list.
  A click on that row brings all of it into view, from the side where blocks hide the fewest of its corners.
  Under it, a person accepts the job, declines it, or asks for another try, and sends a note with any of these or by itself.
  That starts nothing, since an agent has to check the materials first.
  The control server keeps the answer until an agent reads it with `turtles answers`, and the row says whether one has.
  It gives each answer to one command at a time, and to another one only if the first has not said within 5 seconds that it printed it.
  What is declined goes off the map at once, and what is to be tried again stays until the agent shows another one.
  The agent can replace what is shown at any moment, and nobody should accept what they haven't seen.
  So an answer names exactly what was on the page, and the control server refuses it once the map shows something else.
  The buttons also do nothing for half a second after they moved or came to be about something else.
  While the pointer is on these rows nothing in them moves, so that a second click in the same place never answers something else: what is gone stays there without buttons, and what is new in a row gets its buttons once the pointer has left.
  A note that was not sent before its row went away is back once the agent shows that turtle's job or that goal again.
  Pointing at a block names it, and pointing at such a wall says that the place is not seen yet.
  A planned block has a name too, and a note that it is not placed yet.
  A double click on any of them goes there, and leaves what is selected as it was.
  A click on any of them selects it, and a person writes there what they want at that place, such as that a tower is too low.
  R does the same for what the pointer is on, and goes right into the field, since after a click W, A, S, and D still fly.
  The text stays in the field until the control server has it, also when that restarts meanwhile.
  The field stands at the bottom in the middle, and goes aside only for a turtle's screen that would cover it.
  A request starts nothing.
  The control server keeps it until an agent reads it with `turtles requests`, and a row under the list says whether one has, for an hour after that.
  Fire, lava, and other pictures move as they do in the game.
  The map draws again only when something in view changes.
  When much changes at once, as when the page opens, it draws what's nearest first and the rest over the next frames, so that nothing freezes for long.
  The mouse drags, turns, and zooms the view, toward the pointer once it has left its turtle, and does so over a turtle's name too.
  W, A, S, D, Space, and Shift fly it as in spectator mode, the arrow keys turn it, and + and - zoom.
  G, or its button under the list, shows the borders of the chunks around the middle of the view, as F3 and G do in the game, and the name of a block then says which chunk it is in.
  B, or its button, shows a fence around what the whole base should stay between, if `base.toml` says that.
  C copies the coordinates of the block under the pointer, as the command line tool takes them.
  H lists every key.
  It follows one turtle until someone moves it away, and then stays put, so that a place can be watched while the turtles work.
  It can't be moved or zoomed out past what the turtles have seen or are going to do.
  A list in a corner of the map says what every turtle is doing, such as `build house 49%`, or since when it is idle, and marks the one that the view follows.
  A click on a turtle's line, or the number key that stands before it, goes to that turtle, and the same again opens its screen.
  While the turtle that the view follows is out of sight, or under its own screen, its name waits at the edge of what is clear, and a click on it or the F key leads back.
  Clicking a turtle opens a screen like the one CC: Tweaked opens for it in the game, in gold for an advanced turtle.
  The map doesn't move when a screen opens, closes, or changes to another turtle in view, since a person who clicks on something wants to go on looking at it.
  So the screen makes way instead: it goes to a side where it covers neither the turtle nor its name, and gets smaller if it fits on none.
  It covers the list only if nothing else leaves the turtle in sight.
  Once open it stays on its side until the turtle it is about would be under it.
  A turtle that was clicked is followed from where it stands in the window, while the list, its key, and F bring it to the middle of what the screen leaves clear.
  If a turtle walks under its open screen, or someone turns the map until it is there, neither the map nor the screen moves by itself.
  It shows where the turtle is, what it has done, what it holds, its status, and what it sees around it.
  Its commands are listed by the minute, with failures in red, and a round that repeats is one line, such as `(dig, forward) x24`.
  The list scrolls back through about the last 45 minutes of a turtle that mines.
  The blocks on its six sides lie in a crafting grid seen from above, with the turtle in the middle and what is ahead of it at the top.
  A side where no turtle has looked has a question mark, and any block that is not plain rock is named beside the grid.
  Going to another turtle while a screen is open opens that one's instead.
  A turtle that is offline, needs help, or needs fuel says so in red, in the list, over the turtle, and on its screen.
  The title of the browser's tab names every such turtle.
  Each job or goal that ends passes by in the lower left corner, where the game has its chat, and one that failed is red.
  The jobs of a goal and those that took less than a minute pass by only if they fail, since agents do most things in many small steps.
  E opens what the storage held at the last count, on a screen like a chest's, with a search.
  It can also show only what came and what went since someone was at the page last, or what each build on the map still takes, in stacks.
  For a build, what is left to gather comes first, after what the storage holds and what turtles make out of it.
  T shows the news of the last day.
  Until the control server's first message has come, the page says in the middle that the map is loading.
  The buttons for these windows stand right under the list of turtles, above the rows and notices that come and go.
  In a low window those rows get shorter and scroll, so that the news always have a few lines.
  Whoever comes back to the page after 10 minutes sees how much got done in the meantime, and which turtles need help now, if any.
  A button on its screen stops the turtle, and resumes it once it is stopped or parked.
  Presses in quick succession all do what the first one did, and a press right after the button changed does what it did before.
  So pressing Stop twice in a hurry, or just as a job fails, never resumes the turtle.

## The four layers of work

- A **command** is one turtle action, such as forward, dig, or inspect.
- A **script** is a function an agent writes for one turtle, such as "dig a tunnel 20 long".
  Scripts can call each other.
- A **job** is one script running on one turtle.
  A turtle runs one job at a time, and its other jobs wait in a queue.
  Until its job ends, it takes no single commands, since a move the script did not make would put the script off.
- A **goal**, such as "strip mine this area", names the jobs that are left.
  When a turtle is idle, the control server hands it the first of them that no turtle is on, until none is left.
  A goal can be for turtles with a certain tool only, such as a pickaxe, or for those that someone picked.
  A spare one only fills the gaps that the others leave, as `docs/goals.md` says.
  One that has no end, such as a tree farm, goes on until someone drops it.

Scripts and goals always run inside the control server, and no agent takes part while they run.
Each job's script has a thread of its own, so one that never returns holds up no other turtle.

## What the control server keeps

- **State**: each turtle's position, facing, home, fuel, inventory, what it carries on its sides, what it has done in total, and its jobs.
- **The map**: every block any turtle has seen, as it was when last seen, with its state, such as which way a furnace faces.
  The control server also holds all of it in memory, since a search for a way asks about tens of thousands of places.
  A million places take about 300 MB, and one or two more seconds at each start.
  So a running control server doesn't notice when another program changes the map in the database.
  A page that opens still gets the map from the database, since SQLite writes it as one JSON text while the other threads go on.
  Where a turtle is, it holds what stays there once the turtle has moved on, which is water in the sea and open air elsewhere.
  What is in a Botany Pot stays in the pot's state when a later look or scan shows only the pot, until another block is there.
  A pot without `soil` and `seed` in its state is one that no turtle has looked into, and `null` there means that it has none.
  It does not say which dimension a block is in, so all turtles have to work in the same one.
- **The log**: every command and its result.
- **The answers**: what a person said on the page about each job or goal that was only shown, and whether an agent has read it.
  What is only shown is not kept, so after a restart an agent has to show it again.
- **The requests**: what a person asked for at a place, what the page showed there at the time, and when an agent read it.
  What else is known about the place is looked up when an agent reads the request, so that it is not out of date.
  If the map around it is older than 5 minutes, the request says so and gives the command that has a turtle scan it again.
  Who placed a block is worked out from the log, which says where a turtle placed something, but not what.
  A block that no command placed was there before, or a person placed it.
- **The recipes**: every one of the pack for the crafting grid and the furnace, if someone has written them down as `docs/storage.md` says.
- **The base**: what all of it should stay between, where turtles can live, and where the mines and their shafts are.
  People and agents write it down in `base.toml`, as `docs/jobs.md` says, and the control server only reads it.

The command line tool reads all of these, and the GUI reads the first five and what the base should stay between.
After every move, a turtle looks at the blocks in front, above, and below, after every turn at the one in front, and after digging or placing a block at what is there now.
What it sees goes into the map.
A script can turn this off to go faster.
A turtle with a Geo Scanner can also put everything up to 8 blocks away on the map at once.

## The check

The control server checks every command before sending it.
The check sits between a script and the turtle, so no script can skip it.
It has seven parts:

- **The places to leave alone** are boxes that `leave_alone` in the config file names, such as one where a player stands.
  No turtle goes into one, and none digs, places, drops, or takes anything there.
  `go_to` finds its way around them, and a turtle that stands in one may still get out.
- **The dig rules** have a turtle look at a block right before it digs it, and refuse four kinds of dig:
  - One that would break something to keep: a turtle, a computer, anything that holds items, fluids, or energy, or a block that the turtle's pickaxe gets nothing from.
    `NEVER_DIG` in `server/fleet.py` lists these, and `never_dig` in `~/.turtle-gambit/config.toml` adds more.
    A disk drive may be dug, since a turtle that set up another one takes its drive along.
    A turtle without a pickaxe also digs nothing that needs one, such as stone and ore, since it would break that and get nothing.
    A person can name blocks to take down all the same, as the next section says.
  - One outside the chunks that `dig_in_chunks` in the config file names.
    A turtle stands still in a chunk that nothing loads, and a vein could lead it there.
  - One by a turtle without an empty slot, since what the block drops could fall on the ground.
  - One that would let lava run out, since that burns what people built and a turtle can't undo it.
    That is a block with lava beside it or on top of it by the map, or with open space that leads to lava at most 3 blocks away, which is as far as lava runs.
    It is also one below gravel or sand that would come down and open the way.
    A fluid of a mod counts as lava, since nothing tells a turtle which of them burn, and water doesn't.
    Lava that no turtle has seen can still run out.
    To take down a tower that holds lava, take the lava out with an empty bucket first.
- **The pouring rule** lets a turtle empty a bucket of lava, or of a mod's fluid, only into an empty place that turtles saw to be closed on its four sides and below in the last 60 seconds.
  An older look doesn't count, since someone can have taken a wall away since then.
  The refusal says how to look: go into the place, turn around once, look down, and then pour from right above.
  From going in until the pouring, that took a turtle 4 seconds on the private Minecraft server, and 24 while that server ran 3 ticks a second instead of 20.
  A turtle has to pour from above, since one at the side leaves a gap when it goes away.
  Rock, metal, glass, and trapdoors close it, and wood, dirt, and thin things such as torches and rails don't.
  A wall that goes missing between that look and the pouring still lets the lava out.
- **The core rule** is for a turtle that wears an automata core, which digs and right clicks with methods of its own.
  What a core digs passes the dig rules, and what it clicks passes the places to leave alone and the pouring rule.
  Both cost fuel, so they pass the fuel rule too.
  - A core reaches 4.5 blocks, through open space and past a block with a gap, such as an open trapdoor.
    So the control server first has it tell what it points at, and refuses all but the block right ahead of the turtle, above it, or below it.
  - No core clicks a trapdoor, a door, or a fence gate if digging it would let lava run out.
    On a private Minecraft server on 2026-12-21, lava stayed behind each of them while it was open.
    The rule refuses the click anyway, since nobody has tried those of other mods, and lava that ran out can't be taken back.
  - Any other method that changes something in the world is refused by its name, such as `placeBlock` or `warpToPoint`.
    `CORE_MAY` in `server/fleet.py` lists the methods that a core may use besides.
  - Afterwards the turtle always looks at that block, so the map shows what the core did.
- **The rule to stay near a player** keeps turtles in chunks that run, if `stay_near` in the config file names a player and a number of chunks.
  Chunks run in a square around a player, and a turtle in any other chunk stands still until a player comes by.
  - A turtle within that many chunks of the player goes into no chunk that is farther away, and digs and places nothing there.
    One that is farther out may go wherever it is no farther than now, so that it gets home after the player has moved.
  - The number is one less than how far chunks run, so that a player who moves one chunk leaves no turtle standing still.
  - The control server asks a turtle that wears a Player Detector for the player's place with every status, which is every 30 seconds.
    Any turtle can wear it, and it goes on with its work.
  - The rule is off while nobody knows the place: from 5 minutes after the last answer that had it, such as when the player logs out or the turtle goes offline, and at once when the player is in another dimension.
    The other rules then hold alone.
  - `go_to` finds its way within reach, and a job that can go on only out of reach waits, as "When a job has to wait for the player" says.
  - The place is only kept in memory, and neither it nor the name goes into the log, to the page, or to the command line tool.
    The page also leaves out every logged call to a peripheral that names a player or tells where one is.
- **The fuel rule** keeps enough fuel in a turtle to get home.
  It refuses a move after which the way home, through places the map knows to be open, would take more fuel than is left.
  If the map knows no such way, the rule counts the straight distance.
- **The stop switch** halts a turtle at once, from the GUI or the command line tool.
  The action under way finishes, which takes at most 0.4 seconds, and every command after it is refused until someone resumes the turtle.
  A job waits in the meantime, and carries on when the turtle is resumed.
  `turtles cancel` ends the job for good instead.

The control server reads `never_dig`, `dig_in_chunks`, `leave_alone`, and `stay_near` anew as soon as the config file changes.
While that file is wrong, the rules from before hold, and every `turtles` command says what is wrong with it.

## Blocks that a person names

`turtles take-down` starts a job that may dig protected blocks, each named by its place and by the block that a person expects there.
Only that command gives a job this permission, and no script and no goal can.

- It covers one block of that name at that place, for one dig by the turtle of that job.
- It lifts only `NEVER_DIG` and `never_dig`, and every other rule of the check still holds.
- It covers no turtle, no computer, and no block that the pickaxe gets nothing from.
- It is used up as the dig is sent, since the answer can get lost.
  It also ends when a turtle sees another block at the place, and with the job.
- It is stored with the job, so it survives a restart of the control server.

Right before the dig, the control server has the turtle read with a Block Reader what the block holds, and refuses if any of that would be lost.
The refusal names each item, fluid, and energy with its amount, or says that the turtle wears no reader.

- `KEPT_IN_THE_ITEM` in `server/contents.py` lists what a block keeps in the item it drops, and anything else counts as lost.
  Many more blocks of the pack keep what they hold, so add one there once you have checked it.
- A Magmator keeps its energy, but not all of its lava.
  Its item holds the lava of the tank, and the up to 100 mB that it is burning is gone, which no reader shows.
  So one with lava in it stays.
- An Extractor keeps nothing.
- The reader misses what a mod saves in another place than the block, such as the fluid of a tank that is several blocks big.

## When a job fails

A script deals with the problems it can, and when it cannot, its job fails.
A job that a goal gave gets one more try, and the failure stays on record.
When that fails too, or when a person started the job, the turtle parks, its status says why, and the GUI shows that it needs help and what to do next.
Goals give a parked turtle no jobs until someone resumes it, from the GUI or the command line tool.

A job is cut off when its turtle loses its connection and when the control server stops.
Nothing is wrong in the game then, so a goal carries on as soon as the turtle is back.
So does a job that a person started, with the same number and the jobs behind it, if its script can start over.
`@carries_on` marks such a script, as `docs/scripts.md` says, and any other has to be started again.

When a job that a person started ends early, the jobs waiting behind it are cancelled, since they were counting on it.
Those behind a goal's job wait for the turtle instead, unless someone cancels that job.
The control server never starts an agent.

## When a job has to wait for the player

A job whose next step is too far from the player waits where it is, and `turtles list` says so.
It goes on as soon as the player is close enough.
That holds for a move, a dig, and a placing, and for `go_to` when the map knows a way but only one that leads out of reach.
If the map knows no way at all, `go_to` fails at once.

After 10 minutes, the job ends as cancelled, with the reason.
Nothing is wrong with the turtle then, so it isn't parked: it goes home if it can, and takes the next job.
A goal gives that job to no turtle until the player is close enough for it, and gives its other jobs meanwhile.
The jobs behind one that a person started are cancelled with it.

What is left to do doesn't depend on where the player is.
So `turtle.has_to_dig` and the way home that the fuel rule counts leave this rule out, or a goal would be done while its far part still stands.

## Position

The first turtle's position and facing are typed in once, by hand.
From then on, the turtle program tracks them, and `docs/turtle.md` says how they survive a restart.
Every later turtle gets its position and facing from its parent, the turtle that placed it.
The parent looks at the new turtle and reads its ID, and once the new turtle connects, the control server tells it where the parent saw it.

A turtle's home is where its position was first set, until `turtles home` makes the place where it stands its home.
