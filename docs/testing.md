# Testing

- `uv run pytest` runs the control server and the command line tool against a pretend turtle, in about 20 seconds.
- `uv run pytest -m minecraft` runs real turtles on a private Minecraft server, in about 3 minutes.
  It crashes, restarts, and unloads that server while the turtles work, and checks where each one stands.
- `uv run pyright` and `uv run ruff check` must pass, and `uv run ruff format` sets the layout.

Run the Minecraft tests after every change to the turtle program or to how the control server talks to it.
Nothing else runs the Lua.

## Installing the private Minecraft server

It has CC: Tweaked as its only mod, at the pack's version, and it needs Java 21.

```sh
server=~/.cache/turtle-gambit/minecraft-server
mkdir -p $server/mods
curl -o $server/installer.jar https://maven.neoforged.net/releases/net/neoforged/neoforge/21.1.268/neoforge-21.1.268-installer.jar
java -jar $server/installer.jar --install-server $server
curl -o $server/mods/cc-tweaked.jar https://maven.squiddev.cc/cc/tweaked/cc-tweaked-1.21.1-forge/1.120.2/cc-tweaked-1.21.1-forge-1.120.2.jar
```

Minecraft's server starts only for someone who accepts its [EULA](https://aka.ms/MinecraftEULA), by putting `eula=true` in `$server/eula.txt`.
The tests run in a temporary copy and leave the install as it is.
To keep it somewhere else, set `MINECRAFT_SERVER` to its folder.

## Trying something by hand

`tests/minecraft.py` starts the private server, places turtles, and runs console commands.
These commands stand in for a player:

- `setblock X Y Z computercraft:turtle_normal[facing=north]{ComputerId:7,Fuel:1000,On:1b}` places a turtle that is on.
  Its files are in `world/computercraft/computer/7`.
- `forceload add X Z X Z` runs the chunks in that area, and `gamerule spawnChunkRadius 0` lets the ones around the spawn unload.
- `computercraft dump` lists every turtle that runs and where it stands.
- `tick freeze` stops the game while the turtles' programs go on, so no action is carried out.
- `save-all flush` saves the world, which sets how far back a crash takes it.

What this server cannot show is how the pack's other mods, or a busy server, change any of it.
