# The connection between a turtle and the control server

The Minecraft server opens the WebSocket, so the control server needs an address that machine can reach.

## What CC: Tweaked allows

- `http.websocket({ url = url, headers = { ... }, timeout = 30 })` returns a socket with `send`, `receive([timeout])`, and `close`.
  The timeout is 60 seconds at most.
- One message holds 131,072 bytes each way.
- A computer may hold 4 sockets open.
- The server answers a ping frame by itself, and Lua can neither see a ping nor send one.
- Private addresses are refused with "Domain not permitted".
  That covers loopback, home networks, and `100.64.0.0/10`, which holds Tailscale device addresses.
- Whoever runs the server can allow an address in `config/computercraft-server.toml`, above the rule that denies `$private`.

These limits come from the config the pack ships, and the server's own copy was not read.

## What the turtle program must do

1. Receive in a coroutine of its own, beside the one that runs commands, and queue what arrives.
2. Reconnect with a growing delay, since a server restart, a chunk unload, or a control server that goes away closes the socket.
3. Save its position and facing to a file after each change, read them back in `/startup.lua`, and tell the control server which command a restart cut off.
4. Send a short status message on a timer, since a pong proves that the socket is open and not that the program runs.
5. Send a token that the control server checks, and expect that any player who reaches the turtle can read it.
6. Split anything larger than one message.

## What the control server must do

1. Give every command an ID and a time limit, and treat silence past the limit as a failure.
   Keep each command short, so a turtle stops by itself soon after the control server goes quiet.
2. Run each turtle on its own queue, so one silent turtle never holds up another.
3. Keep one address for good, since every turtle stores it.
4. Mark text that came from the game, such as sign text, item names, and chat, as data before an AI agent reads it.

ottomated/turtle-gambit, the best known existing project, failed on the first three: its commands had no timeout, every turtle shared one queue, and its address changed each time its tunnel restarted.
