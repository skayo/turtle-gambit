# The connection between a turtle and the control server

Turtle programs run on the Minecraft server, so that machine opens the WebSocket, and the control server needs an address that machine can reach.

## The address

A Cloudflare tunnel gives the control server one address that never changes.
On the Mac, `cloudflared` runs the tunnel as the launch agent `com.cloudflare.cloudflared`, which starts at login and restarts after a crash.
The address is down while the Mac sleeps.

- `~/.cloudflared/config.yml` on the Mac holds the address and the port it leads to.
  After changing it, run `launchctl kickstart -k gui/$(id -u)/com.cloudflare.cloudflared`.
- The repo is public, so the address and the tunnel's token stay out of it.
- The control server listens on that port at 127.0.0.1.
  The tunnel makes everything on that port public, so serve only what turtles need there.
- Cloudflare answers 502 when the tunnel is up and nothing listens on the port.
- A turtle in the game connected through the tunnel on 2026-12-12, so Cloudflare accepts the handshake CC: Tweaked sends.
- Cloudflare drops a socket after 125 seconds of silence, timed that day with the turtle and from the Mac.
  A message from either side or a ping from the control server restarts the count.

## What CC: Tweaked allows

- `http.websocket({ url = url, headers = { ... }, timeout = 30 })` returns a socket with `send`, `receive([timeout])`, and `close`.
  The `timeout` in the request is how many seconds to wait for the connection, 60 at most.
- One message holds at most 131,072 bytes, in either direction.
- One computer can hold 4 sockets open.
- The Minecraft server answers a ping by itself, and Lua can neither see a ping nor send one.
- A connection to a private address fails with "Domain not permitted".
  Private addresses include loopback, home networks, and `100.64.0.0/10`, which holds Tailscale device addresses.
- Whoever runs the Minecraft server can allow a private address with a rule in `config/computercraft-server.toml`, above the one that denies `$private`.

These limits come from the config the pack ships.
The Minecraft server's own copy was not read, and it may differ.

## Messages

The control server sends one command, the turtle carries it out and answers, and only then does the next command go out.
A turtle only ever answers.

```json
{"id": 42, "action": "turnLeft", "arguments": [], "look": ["front"]}
{"id": 42, "returned": [true], "position": {"x": 120, "y": 63, "z": -40, "facing": "west"}, "fuel": 911,
 "slots": [{"name": "minecraft:cobblestone", "count": 12}, null, ...], "selected": 1,
 "seen": {"front": {"name": "minecraft:furnace", "state": {"facing": "east", "lit": false}, "tags": {"minecraft:mineable/pickaxe": true}}}}
```

- `action` is a function of the [turtle API](https://tweaked.cc/module/turtle.html), and `returned` holds what that function returned.
  The turtle program adds seven actions:
  - `setPosition` takes the coordinates and the facing.
  - `status` does nothing.
  - `callPeripheral` calls a method of the block on one side, as in `["front", "turnOn"]`.
  - `countItems` returns how many of each item a storage system holds, as in `["rs_bridge_0", [{"name": "minecraft:coal"}]]`.
    Its second argument has one filter for each item to count, or a single empty one, `[{}]`, for every item.
    The list that the bridge itself returns is too long for one message from about 250 kinds of item on, since it has the tags of each.
  - `writeInstaller` writes the line that `turtles install` prints to the floppy disk in a drive on one side.
    The turtle puts in the token by itself, since the control server logs every argument.
  - `scan` finds every block up to 8 away in each direction, with a Geo Scanner that the turtle has equipped.
  - `tagsOf` returns the tags of the blocks that its arguments name, out of the last scan.
- An action that raises a Lua error is answered with `error` instead of `returned`.
- `look` names the sides to look at once the action is done: `front`, `up`, and `down`.
  `seen` holds the block on each of them as `turtle.inspect()` returns it, or `null` for air.
  A block that is a peripheral also gets the tag `turtle-gambit:peripheral`, and a turtle its `id`, in `state`.
  In `state`, a Botany Pot right ahead of a turtle that wears a Block Reader also gets its `soil` and its `seed`, each the ID of an item or `null` for none, and `grown`, from 0 to 1.
- `scan` holds what a scan found, packed so that thousands of blocks fit in one message.
  `kinds` lists each kind of block once, without its tags.
  `runs` says how many of which kind follow each other, as in `[[3, 12], [0, 5]]` for 12 blocks of the third kind and then 5 of air: along x, then z, then y, from the corner where all three are lowest.
  In the pack, that came to 4 kilobytes in rock and 10 in a village, and the tags to 50 to 77.
  So the control server asks with `tagsOf` for the tags of only those blocks that the map does not have yet, 20 blocks at a time.
- `slots` holds what is in each of the 16 slots, or `null` for an empty one, and `selected` is the number of the slot it uses.
- `equipment` holds the item on each side, and whether the turtle is an advanced one, as in `{"left": "minecraft:diamond_pickaxe", "advanced": false}`.
  It comes only with the answer to an equip or to a `status` without `look`, since reading it takes a tick for each side.
- `position` is left out until someone sets it, and the control server refuses to move a turtle that has none.

A turtle answers as soon as it has moved, and then its animation holds it for 0.4 seconds.
So sending one command at a time costs no speed as long as the answer and the next command take less than that together.
On the pack's server on 2026-12-12 they took 0.1 seconds, and a turtle driven through the tunnel kept up its top speed of 2.5 moves per second.
A turtle that looks around answers only after the animation and the looking, so those 0.1 seconds then add to every move.

## When one side goes quiet

- **A command that gets no answer** fails after 30 seconds, or after the limit given with it, and the control server hangs up.
  The turtle misses any message that arrives while it is busy, so it must start over on a new connection.
- **A turtle that connects** looks ahead, above, and below before anything else.
  The answer to its last command can be lost with the old connection, and what that did to a block is not on the map then.
- **An idle turtle** is sent a `status` every 30 seconds.
  The answer proves that its program is running, which an answered ping does not, and the traffic keeps Cloudflare from dropping the socket.
  A turtle that wears a Player Detector is also asked where the player is, if `stay_near` in the config file names one.
- **A turtle that hears nothing for 90 seconds** hangs up and connects again.
  After a failed try it waits 1 second, then 2, then 4, and so on up to 60.
- **Every turtle has its own line of commands**, so a turtle that goes quiet holds up no other.

## How a turtle gets its program

`turtles install` prints the one line to type into a turtle, at its `>` prompt.
It downloads the installer, `turtle/install.lua`, from the control server and runs it with the token.
A turtle can do that for a new one, as `docs/replication.md` describes.

The installer saves itself as `/startup.lua`, in place of any that was there, so that it runs at every boot.
Each time, it downloads the turtle program and runs it, and it does so again whenever the connection drops.
So every turtle runs the program the control server has now, and restarting the control server updates them all.

- The turtle sends the token when it connects, and the control server refuses a turtle without it.
  Any player who can reach the turtle can read the token from its files.
- The computer's ID names the turtle.
  The control server refuses a second turtle with the ID of one that still answers.
- Every turtle stores the address, so the address must never change.

## Rules for later work

- Split anything that can be larger than one message, as `tagsOf` does.
  A turtle answers with an error in place of a longer message.
- Mark text that came from the game, such as sign text, item names, and chat, as data before an AI agent reads it, since other players can write it.
  The command line tool prints what a turtle returns as JSON, so such text stays in quotes.

The best known existing project, ottomated/turtle-gambit, is a separate project with the same name.
It shows why the time limit, the separate lines, and the fixed address matter: its commands had no timeout, all its turtles shared one queue, and its address changed each time its tunnel restarted.
