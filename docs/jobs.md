# Having turtles do a job

A job made only of goals and scripts that are on main starts right away on the live control server.
Its parts are tested, every dig and move passes the check that `docs/design.md` describes, and `turtles stop` halts it at once.
So there is nothing to simulate or rehearse first, and this page is all you need to read.
The one exception is a step that nobody can undo, which "Steps that nobody can undo" below covers.

1. **See what there is.**
   `uv run turtles base` shows which homes are free, where the mines are, what is dug there, and who is in them.
   `uv run turtles list` shows what each turtle is doing.
2. **Find the goal.**
   `uv run turtles scripts` lists every goal and script, with what each does and takes.
   Prefer a goal, since turtles can share one, and it carries on after a lost connection.
3. **Start it** for the turtles that should do it, as in `uv run turtles goal quarry hill "[26,22]" --turtles 7 8`.
   It says at once if something is wrong, such as a mine that does not exist.
   Add `--spare` to work that should only fill gaps between other goals, as `docs/goals.md` says.
   With `--preview` at the end of that line, the GUI's map only shows what would be dug, so that a person can check the place first.
   They accept or decline it there, or ask for another try, and `uv run turtles answers quarry --wait` waits for that and prints it.
   "Asking a person with a preview" in `docs/orchestrate.md` says what to do about each answer.
4. **Watch until every turtle has brought its first load home**, with `uv run turtles goals` and `uv run turtles show 7`.
   A turtle that needs help comes home first, and `turtles goals` says why.

`uv run turtles drop 3` ends goal 3, and its turtles finish the part that they are on.

## Steps that nobody can undo

These are steps with lava, water on a deck or in a building, fire, or explosives, and steps that take away or change what belongs to a person.
Of these, the check stops only two: a dig that would let lava run out by the map, and a bucket of lava over a place that no turtle just saw to be closed.

1. **Rehearse the whole of it**, from the first job to the last, with a real turtle on a private Minecraft server that has the same blocks in the same places, as `docs/testing.md` says.
   A script that has worked elsewhere counts as new when it is used for something else.
2. **Tell the person what will happen and where**, and start only once they say go.
3. **Run one job at a time**, and queue none behind it, since a queue goes on whatever the job before it really did.
4. **Look after each job**, with a scan or with `turtles send 7 inspectDown`, and start the next one only if the world is as it should be.
   What a script reports is no proof of that.
   If anything is different, stop there and tell the person.

For example, a turtle takes down a tower of lava like this: a job empties the lava into a bucket, a look shows air where the lava was and a full bucket in the turtle, and only then does the next job dig the trapdoors around it.

## Taking down what no turtle digs

Turtles leave machines, containers, and the blocks of `never_dig` alone.
When a person asks for some of these to come down, name each by its place and the block that stands there:

`uv run turtles take-down 7 '[[120,64,-40,"powah:magmator_starter"],[121,64,-40,"minecraft:dripstone_block"]]' --wait`

- Name only blocks that a person asked for, and take the places from `turtles block X Y Z`, not from memory.
- The turtle has to wear or carry a Block Reader, and to have an empty slot for each block.
- It looks at every block first, and digs none if one is refused, such as a chest that is not empty.
  The refusal says what each of them holds, or what else is wrong.
- It brings the blocks home and into the storage there, and says what came home.
- The permission is for one time, so name a block again if the job failed before it came down.

"Blocks that a person names" in `docs/design.md` says what the permission covers.

## Looking things up

The control server keeps a database, and these commands read it, so nobody has to search it by hand:

- `uv run turtles jobs` shows the last 20 jobs, with what each told or why it failed, and `turtles jobs 639` all that job 639 told.
  `--turtles 5 8`, `--scripts smelt`, `--failed`, `--running`, and `--since 22:15` pick among them.
- `uv run turtles wait 639 640` waits until both jobs are over, and prints how each ended.
  Without a number, it waits for all that run or wait in line, or with `--turtles 5 8` for those of these two.
- `uv run turtles show 7 --last 100` shows the last 100 commands of turtle 7, with what each returned.
- `uv run turtles storage iron` shows how much iron the storage held when a turtle last counted it, and `--since 22:30` what came and went since then.
- `uv run turtles recipe hopper 4` shows how turtles would make four more hoppers, step by step, or what is left to gather for them.
- `uv run turtles map 120 60 -44 136 66 -30` draws what turtles have seen between these two places, one height after another, and counts each kind of block.
  With `--list`, it names each block that is not air, with its place and its state.
- `uv run turtles check house 120 64 -40` shows how far the plan `house` is at that place, what is in its way, and what is left to gather for the rest, in stacks.
  It takes off what the storage held at the last count, and what turtles can craft or smelt out of that.
- `uv run turtles requests 3` prints request 3 from the page again, with what stands around its place, how high others of its kind stand, and which jobs placed and dug there.
  Without a number, it prints those that no agent has read yet, each only once.
- `uv run turtles find lily_pad` counts the blocks with that word in their name, and says where the nearest ones are.

## When one step is missing

Write only that step, and let the parts below do the rest.

- A script for one turtle holds the new step.
  With `@in_trips` above it, the turtle goes home whenever it is full or low on fuel, and `go_to(..., dig=True)` finds the way into a mine and out of it.
  `docs/scripts.md` describes both.
- A goal divides the work into parts and names those that are left.
  `goals/quarry.py` does so in a few lines, and `docs/goals.md` says how it works.

Add one test with a real turtle, as `docs/testing.md` says, and then start the job.
If another script already does something close, have both call the same function instead of copying it.

## Writing down the base

`base.toml`, beside the config file in `~/.turtle-gambit/`, says where turtles live and mine:

```toml
corners = [[64, -96], [191, 31]]
homes = [[120, 64, -40], [120, 64, -39], [120, 64, -38]]

[mines.hill]
corners = [[90, -60], [137, -13]]
top = 40
shafts = [[114, -40], [114, -38]]
```

- The first `corners`, which can be left out, are the x and z of two opposite corners of what the whole base should stay between.
  B on the page shows a fence there, and nothing stops a turtle at it.
- `homes` lists every place meant for a turtle to live, taken or not.
  Each one also needs the storage that `docs/storage.md` describes.
- The `corners` of a mine are the x and z of two opposite ones.
  Keep them inside the chunks that are loaded.
- `top` is the greatest height that is dug.
  Leave some 5 blocks between it and the bottom of a sea or a lake.
  A turtle with a Geo Scanner shows how deep the water is: send it down there with `go_to`, and then `turtles send 5 scan`.
- `shafts` are the only ways in and out, each by its x and z, and each has to be inside the corners.
  A turtle takes the one nearest to its home, and of two that are as near, the one listed first.
  So give turtles that work at the same time one each.
  A shaft can start on the floor of a sea with nothing built around it, as two did on the pack's server.
  Water then runs into the tunnels near it, which slowed no turtle on a private Minecraft server.

The control server reads the file anew each time it needs it, so a change takes no restart.

The same goes for two rules in `config.toml`, which `README.md` shows how to write.
`dig_in_chunks` names the only chunks that turtles dig in, and `leave_alone` the places that no turtle touches.
After a change, `uv run turtles base` shows which ones hold.

### A mine with doors

A mine can have galleries that people walk through, and doors in their walls:

```toml
[mines.hill]
corners = [[90, -60], [137, -13]]
top = 40
shafts = [[114, -40], [114, -38]]
doors = [[112, 30, -44, "north"], [112, 30, -34, "south"]]
```

- Each door is the place where a turtle stands to go into the rock, and the way that it faces there.
- The goal `mine_from_doors` has turtles dig only behind these doors, and their tunnels stay open behind them.
- Each ore belongs to the door that is nearest to it, and each door to the shaft that is.
  So with a shaft and doors of its own, no turtle gets in the way of another.
- A turtle digs up to 48 blocks sideways from a door, and 8 up and down, but nothing outside of the corners.
- With doors, no turtle digs its way through the mine, so build the shafts and the galleries before you write the doors down.
