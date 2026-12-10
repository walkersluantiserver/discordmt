## Minetest-Discord Relay `[discordmt]`

A feature-filled Discord relay for Minetest, supporting:

- Relaying server chat to Discord, and Discord chat to the server
- Allowing anyone to get the server status via a command
- Logging into the server from Discord *(configurable)*
- Running commands from Discord *(configurable)*
- A simple API

## Great! How do I use it?

Easy! `discordmt` works by running a Python program which converses with a serverside mod using HTTP requests.

Python 3.8+, `aiohttp` 3.7.4+ and `discord.py` 2.0.0+ are required.

### Basic setup

1. Download the source code and its dependencies.
2. Create an application at the [Discord Developer Dashboard](https://discordapp.com/developers/applications/) and enable it as a bot (in the Bot tab.) Also enable the **Message Content Intent**.
3. Copy the token from your newly-created bot, and use it to finish setting up `relay.conf`.

Example `relay.conf`: *(The token shown below has been regenerated)*
```
[BOT]
token = NjEwODk0MDU4ODY4NzAzMjMz.XVL5dA.8j8d2XN8_5UwRheG91P2XksYDoM
command_prefix = !
[RELAY]
port = 8080
channel_id = 576585506658189332
allow_logins = true
clean_invites = true
use_nicknames = true
```

4. Set `discord.port` in your `minetest.conf` to match the port you used in `relay.conf`, and grant the mod permission to use the HTTP API. You may also set `discord.text_color` to a hex color string if you'd like to color relayed messages from Discord.

Example `minetest.conf` excerpt:
```
secure.enable_security = true
secure.http_mods = discordmt
discord.port = 8080
discord.text_color = #a7a7a7
```
*(Side note: The port must be set in both `relay.conf` and `minetest.conf` because users may decide to run the relay in a different location than the mod, or to run multiple relays/servers at once.)*

5. Run the relay and, when you're ready, the Minetest server. The relay may be left up even when the server goes down, or may run continuously between several server restarts, for maximum convenience.

The relay reads `relay.conf` from the current directory. To use another file, pass its path: `python3 server.py /path/to/relay.conf`.

### Relay on another machine / mod in Docker

By default the relay only listens on `localhost` and the mod connects to `localhost`. If the two run on different machines or in different networks (for example Luanti in a Docker container and the relay as a normal process on the host), set the relay's address in the mod and let the relay listen on a reachable address. Protect it with a shared secret: every request from the mod then carries an `X-Relay-Secret` header, and the relay rejects requests without the correct value (HTTP 403).

Example `minetest.conf` excerpt (`192.168.0.32` is the machine running the relay):
```
discord.host = 192.168.0.32
discord.port = 8080
discord.relay_secret = some-long-random-string
```

Example `relay.conf` excerpt:
```
[RELAY]
host = 0.0.0.0
port = 8080
secret = some-long-random-string
```

`secret` must have the same value as `discord.relay_secret`; a long random string works well (e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`). `host` may also be a comma-separated list of addresses, e.g. `host = 127.0.0.1, 172.17.0.1` to listen on localhost and the Docker bridge only. The relay prints a warning at startup if it listens on a non-local address without a secret.

Use your firewall to open the relay's port only to the addresses that need it (e.g. the Luanti server or the Docker network). The connection is plain HTTP, so the secret and all messages are sent unencrypted; only use this across networks you trust, or tunnel it (VPN, SSH).

## Frequently Asked Questions

**Q: I just want a normal relay. Can I disable logins?**

*A: Yep! Just set `allow_logins = false` in `relay.conf`.*

**Q: Do I need to re-login after a server restart, like with the IRC mod?**

*A: Nope, logins persist as long as the relay is up.*

**Q: I'm getting an HTTP error - it says the server can't be found?**

*A: Make sure the relay is running and that you've configured the correct port in both `minetest.conf` and `relay.conf`. If the relay runs elsewhere, also check `discord.host` and the relay's `host`.*

**Q: The relay prints "Rejected request from ..."?**

*A: The request did not carry the right `X-Relay-Secret` header. Make sure `discord.relay_secret` in `minetest.conf` matches `secret` in `relay.conf`.*

**Q: Why is an external program required at all? And why use HTTP polling?**

*A: Discord's API uses websockets, which require a continuous connection. Minetest's Lua API is not set up to handle these, so running a Discord relay entirely within Minetest is infeasible. HTTP polling is used because it avoids additional dependencies (such as luasocket).*



