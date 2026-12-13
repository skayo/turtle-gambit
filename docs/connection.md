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

## What the turtle program must do

1. Receive messages in a coroutine of its own, beside the one that runs commands, and queue each message as it arrives.
2. Reconnect when the socket closes, waiting longer after each failed try.
   A restart of the Minecraft server, a chunk unload, or a control server that goes away closes it.
3. Save the turtle's position and facing to a file after each change, and read them back in `/startup.lua`.
   After a restart, tell the control server which command was cut off.
4. Send a short status message on a timer, since an answered ping proves that the socket is open and not that the program is running.
5. Send a token that the control server checks.
   Any player who can reach the turtle can read the token from its files.
6. Split anything larger than one message.

## What the control server must do

1. Give every command an ID and a time limit, and treat silence past the limit as a failure.
   Keep each command short, so that a turtle stops by itself soon after the control server goes quiet.
2. Give each turtle its own queue, so that one silent turtle never holds up another.
3. Keep the same address for good, since every turtle stores it.
4. Mark text that came from the game, such as sign text, item names, and chat, as data before an AI agent reads it, since other players can write it.

The best known existing project, ottomated/turtle-gambit, is a separate project with the same name.
It shows why the first three matter: its commands had no timeout, all its turtles shared one queue, and its address changed each time its tunnel restarted.
