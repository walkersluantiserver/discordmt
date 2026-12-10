## Minetest-Discord Relay `[discordmt]`

A feature-filled Discord relay for Minetest, supporting:

- Relaying server chat to Discord, and Discord chat to the server
- Allowing anyone to get the server status via a command
- Logging into the server from Discord *(configurable)*
- Running commands from Discord *(configurable)*
- A simple API

## Great! How do I use it?

Easy! `discordmt` works by running a Python program which converses with a serverside mod using HTTP requests.

Python 3.8+, `aiohttp` 3.7.4+ and `discord.py` 2.0.0+ are required (`pip install -r requirements.txt` installs the versions used in the container image). Alternatively, run the relay as a [Docker container](#relay-as-a-docker-container).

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

The relay reads `relay.conf` from the current directory. To use another file, pass its path: `python3 server.py /path/to/relay.conf`. Every setting can also be given as an [environment variable](#environment-variables), which takes precedence over `relay.conf`.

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

### Relay as a Docker container

The relay is available as a container image (amd64 and arm64):

```
ghcr.io/walkersluantiserver/discordmt-relay
```

| Tag | Meaning |
|---|---|
| `latest` | Current state of `master` |
| `sha-<commit>` | Relay for exactly this commit of the repository (full 40-character hash, or the first 7 characters). Every commit on `master` has such a tag; use the commit of the mod you have installed, so mod and relay always match. |
| `<version>` | For release tags `v<version>`, e.g. `1.2.0` |

#### Environment variables

The image is configured with environment variables; no `relay.conf` is needed. (A `relay.conf` can still be mounted and passed as argument; environment variables take precedence.)

| Variable | `relay.conf` | Default |
|---|---|---|
| `DISCORD_TOKEN` | `[BOT] token` | – (required) |
| `DISCORD_COMMAND_PREFIX` | `[BOT] command_prefix` | `!` |
| `DISCORD_CHANNEL_ID` | `[RELAY] channel_id` | – (required) |
| `RELAY_HOST` | `[RELAY] host` | `localhost` (in the image: `0.0.0.0`) |
| `RELAY_PORT` | `[RELAY] port` | `8080` |
| `RELAY_SECRET` | `[RELAY] secret` | empty (no secret) |
| `RELAY_ALLOW_LOGINS` | `[RELAY] allow_logins` | `true` |
| `RELAY_CLEAN_INVITES` | `[RELAY] clean_invites` | `true` |
| `RELAY_USE_NICKNAMES` | `[RELAY] use_nicknames` | `true` |
| `RELAY_SEND_EVERY_3S` | `[RELAY] send_every_3s` | `false` |

If a required value is missing, the relay exits with an error message.

#### Health check

`GET /healthz` returns `200` while the relay is running and connected to Discord, otherwise `503`. It needs no secret and returns no data. The image uses it as its Docker `HEALTHCHECK`.

#### Example: Luanti and relay with Docker Compose

Both containers run in the same Docker network, so the mod reaches the relay by its service name:

```yaml
services:
  luanti:
    image: your-luanti-image   # with discordmt installed
    ports:
      - "30000:30000/udp"
    # ...

  discord-relay:
    image: ghcr.io/walkersluantiserver/discordmt-relay:latest
    restart: unless-stopped
    environment:
      DISCORD_TOKEN: ${DISCORD_TOKEN}
      DISCORD_CHANNEL_ID: "576585506658189332"
      # RELAY_SECRET: ${RELAY_SECRET}   # optional, must match discord.relay_secret
```

`minetest.conf` of the Luanti container:
```
secure.http_mods = discordmt
discord.host = discord-relay
discord.port = 8080
# discord.relay_secret = ...   (only if RELAY_SECRET is set)
```

Don't publish the relay's port (no `ports:` for `discord-relay`): only containers in the same Docker network can reach it, which is enough for the mod. For the same reason the secret is optional here, and the relay does not warn about listening on `0.0.0.0` inside the container. `docker stop` shuts the relay down cleanly (it logs the bot out).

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



