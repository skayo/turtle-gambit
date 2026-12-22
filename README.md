# Turtle Gambit

Turtle Gambit is a control server that runs outside Minecraft and drives a fleet of turtles on an All the Mods 10 server.
A turtle is a robot block from the [CC: Tweaked](https://tweaked.cc) mod that moves, digs, places blocks, and crafts.
Each turtle opens a WebSocket to the control server, which sends it commands.
The aim is a fleet that mines, builds, and grows itself from one turtle, by running scripts that AI agents write.

So far, a turtle goes to a place and comes home by itself, digs a tunnel or a whole ore vein, puts the blocks it sees on a map, and knows where it is after a restart.
It also strip mines an area for hours, on the coal it finds, and brings the rest home to a storage that every turtle can take items from.
With a Geo Scanner, it sees through the rock around it, and digs only the ores it is told to.
Given a goal, such as strip mining or digging out a mine, several turtles share the work, and carry on after a lost connection.
It sets up another turtle, which then joins the fleet by itself.
A turtle with an axe goes around its trees, cuts down those that have grown, plants the next ones, and brings the wood home.
Another builds a house or a floor from a plan, with blocks from the storage.
One at the storage crafts and smelts what the others need, up to a whole new turtle.
A web page shows every turtle on a 3D map of what they have seen and what they are going to dig and build, and can stop and resume each of them.
There a person also accepts or declines what an agent suggests, before any turtle starts on it.
A fleet that grows by itself is still to be built.

## Running it

It needs Python 3.15, [uv](https://docs.astral.sh/uv/), and a public address that leads to port 8878 on the computer that runs it.
[`docs/connection.md`](docs/connection.md) says how a tunnel gives it one.

1. Create `~/.turtle-gambit/config.toml` with the address and a long random token:

   ```toml
   address = "https://turtles.example.com"
   token = "a long random string"
   ```

   `never_dig = ["minecraft:bookshelf", "#minecraft:logs"]` adds blocks that no turtle digs, by name or by tag.
   Turtles, computers, and containers are safe without it.
   `uv run turtles take-down` has a turtle dig such blocks all the same, each named by its place.
   `dig_in_chunks = [[[0, 0], [2, 2]]]` keeps every dig inside a rectangle of chunks, named by its northwest and southeast corners, and takes more than one.
   `leave_alone = [[[10, 63, -4], [12, 66, -2]]]` keeps turtles out of a box, named by two opposite corners, such as one where a player stands.
   No turtle digs, places, or takes anything in there.
   `stay_near = { player = "NAME", chunks = 6 }` keeps turtles within that many chunks of a player, since a turtle stands still in a chunk that doesn't run.
   It takes a turtle that wears a Player Detector.
   Set it to one less than how far chunks run around a player on your server, which "Chunk loading" in [`docs/pack.md`](docs/pack.md) says how to measure.
   A change to these four takes no restart, and `uv run turtles base` shows which chunks and boxes hold, and whether the control server knows where the player is.
2. Start the control server with `uv run control-server`.
3. Print the line for a turtle with `uv run turtles install`, and type or paste it into the turtle at its normal `>` prompt, not inside `lua`.
4. Tell the turtle where it is with `uv run turtles position ID X Y Z FACING`.
   Look at the turtle with F3 open, and the lines under "Targeted Block" show all four.
   That place becomes its home.
5. Send it somewhere with `uv run turtles run ID go_to X Y Z`, and bring it back with `uv run turtles run ID go_home`.
6. Give the turtles a storage at home, as [`docs/storage.md`](docs/storage.md) says, and write down where they mine, as [`docs/jobs.md`](docs/jobs.md) says.
7. Have them mine ore at heights 26 and 20 of a mine called hill with `uv run turtles goal strip_mine hill "[26,20]"`, or dig out all its stone with `uv run turtles goal quarry hill`.
   With `--preview` at the end, the page only shows on its map what that would dig, and `uv run turtles answers` prints what someone answered there.
   Someone can also click a block on that map and write what they want there, which `uv run turtles requests` prints with what is known about the place.
   Turtles with a Geo Scanner dig only its diamonds with `uv run turtles goal mine_ore hill '["diamond"]'`.
8. Add a turtle with `uv run turtles run ID add_turtle X Y Z`.
   [`docs/replication.md`](docs/replication.md) says what the first turtle has to carry for that.

9. Build a plan with `uv run turtles run ID build NAME X Y Z`, where the plan is a file that the mod Create saved.
   [`docs/scripts.md`](docs/scripts.md) says where it goes, under "Building".

`uv run turtles --help` lists the other commands.

## The GUI

The control server serves it at <http://localhost:8879>, to the computer it runs on and no other.
Building it needs Node 26.13 or newer, in `gui/`:

```sh
npm install
npm run textures -- path/to/1.21.1.jar path/to/mods
npm run build
```

The second line reads how blocks and text look from a Minecraft install with the same mods, which takes about 15 seconds.
Its first path is the game's own jar, and its second is the folder of mods.
What the pack itself changes about the mods is read too, from the folders `kubejs` and `config` beside that one.
Without it, every block is a cube in a flat color, and text is in a font of the system's.
Start the control server again after the first build.

To work on the page itself, use `npm run dev`, which follows the control server on the same computer.
At `/?sample`, the page it serves plays a made up mine instead, with one turtle or three.

## Where things are

- [`docs/design.md`](docs/design.md) says how the system is organized.
- [`docs/decisions.md`](docs/decisions.md) holds the requirements, the reason for each choice, and the choices still open.
- [`docs/jobs.md`](docs/jobs.md) says how to have turtles do a job.
- [`docs/scripts.md`](docs/scripts.md) says how to write a script for a turtle, and [`docs/goals.md`](docs/goals.md) how to write a goal.
- [`docs/testing.md`](docs/testing.md) says how to run the tests, also against a real Minecraft server.
- The rest of [`docs/`](docs/) holds what is known about turtles, the connection, replication, and the pack.
- [`research/`](research/) holds the dated notes behind those docs, with their sources.

This is a separate project from [ottomated/turtle-gambit](https://github.com/ottomated/turtle-gambit), an older one with the same name.
