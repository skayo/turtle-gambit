# Testing

- `uv run pytest` runs the control server, the command line tool, and the scripts with a pretend turtle, in about 9 minutes.
- `uv run pytest -m minecraft` runs real turtles on a private Minecraft server, in about 23 minutes.
  It crashes, restarts, and unloads that server while the turtles work, and checks where each one stands.
- `uv run pyright` and `uv run ruff check` must pass, and `uv run ruff format` sets the layout.
- In `gui/`, `npm test`, `npm run typecheck`, and `npm run lint` check the GUI, and `npm run format` sets its layout.

Run the Minecraft tests after every change to the turtle program, to how the control server talks to it, or to a script.
Nothing else runs the Lua.

## Installing the private Minecraft server

It has CC: Tweaked at the pack's version, and it needs Java 21.

```sh
server=~/.cache/turtle-gambit/minecraft-server
mkdir -p $server/mods
curl -o $server/installer.jar https://maven.neoforged.net/releases/net/neoforged/neoforge/21.1.268/neoforge-21.1.268-installer.jar
java -jar $server/installer.jar --install-server $server
curl -o $server/mods/cc-tweaked.jar https://maven.squiddev.cc/cc/tweaked/cc-tweaked-1.21.1-forge/1.120.2/cc-tweaked-1.21.1-forge-1.120.2.jar
```

The tests of a turtle that scans also need Advanced Peripherals, and are skipped without it.
Copy its jar, `AdvancedPeripherals-1.21.1-0.8.2a.jar`, from an install of the pack to `$server/mods/`.

The test of what is planted in Botany Pots needs Advanced Peripherals too, and three more jars from there, whose names start with `botanypots-`, `bookshelf-`, and `prickle-`.

The test of a lava tower needs XyCraft in the same way, whose four jars start with `xycraft`.

The test of taking machines down needs Advanced Peripherals, XyCraft, and three more jars, whose names start with `Powah-`, `cloth-config-`, and `guideme-`.

Minecraft's server starts only for someone who accepts its [EULA](https://aka.ms/MinecraftEULA), by putting `eula=true` in `$server/eula.txt`.
The tests run in a temporary copy and leave the install as it is.
To keep it somewhere else, set `MINECRAFT_SERVER` to its folder.
To try a block from another mod, copy the folder, add the mod's jar and the libraries it needs to `mods/` in the copy, and set `MINECRAFT_SERVER` to that.
The whole pack runs there as well, and the end of `research/storage-2026-12-13.md` says how.

## Testing a script

Write it as a test in `tests/test_in_minecraft.py`, where `run` starts a script on a real turtle and waits until it is done.
The console commands `setblock` and `fill` build what the script should meet.

`tick rate 1000` runs the game 50 times faster than normal, and a trip of 52 moves then took 0.6 seconds instead of 29.
The turtle's clock runs faster too, so one that gets no commands hangs up after 2 seconds instead of 90, and connects again.

## Trying something by hand

`tests/minecraft.py` starts the private server, places turtles, and runs console commands.
These commands stand in for a player:

- `setblock X Y Z computercraft:turtle_normal[facing=north]{ComputerId:7,Fuel:1000,On:1b,RightUpgrade:{id:"minecraft:diamond_pickaxe"}}` places a turtle that is on and has a pickaxe.
  Its files are in `world/computercraft/computer/7`.
  It notices a modem beside it only once it has moved.
- `forceload add X Z X Z` runs the chunks in that area, and `gamerule spawnChunkRadius 0` lets the ones around the spawn unload.
- `computercraft dump` lists every turtle that runs and where it stands.
- `tick freeze` stops the game while the turtles' programs go on, so no action is carried out.
- `save-all flush` saves the world, which sets how far back a crash takes it.

What this server cannot show is how the pack's other mods, or a busy server, change any of it.
