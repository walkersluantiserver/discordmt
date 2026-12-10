#!/usr/bin/env python3
import sys
from aiohttp import web
import aiohttp
import discord
from discord.ext import commands
import asyncio
import collections
import json
import time
import configparser
import re
import traceback
import hmac
import os

# Line-buffered output so logs show up immediately (e.g. in docker logs)
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

config = configparser.ConfigParser()

try:
    if len(sys.argv) > 1:
        config_path = sys.argv[1]
        if not config.read(config_path):
            sys.exit(f'Could not read config file: {config_path}')
    else:
        config.read('relay.conf')
except configparser.Error as e:
    sys.exit(f'Invalid config file: {e}')


# Settings come from environment variables or relay.conf; environment
# variables take precedence. Empty values count as unset.
def get_setting(env, section, key, default=None, required=False):
    value = os.environ.get(env, '')
    if value == '':
        try:
            value = config.get(section, key, fallback='')
        except configparser.Error as e:
            sys.exit(f'Invalid value for [{section}] {key} in config file: '
                     f'{e}')
    if value == '':
        if required:
            sys.exit(f'Missing required setting: set {env} or "{key}" in '
                     f'[{section}] of relay.conf.')
        return default
    return value


def get_bool_setting(env, section, key, default):
    value = get_setting(env, section, key)
    if value is None:
        return default
    if value.lower() not in config.BOOLEAN_STATES:
        sys.exit(f'Invalid value for {env} / [{section}] {key}: '
                 f'{value!r} (expected true or false).')
    return config.BOOLEAN_STATES[value.lower()]


def get_int_setting(env, section, key, default=None, required=False):
    value = get_setting(env, section, key, default, required)
    try:
        return int(value)
    except ValueError:
        sys.exit(f'Invalid value for {env} / [{section}] {key}: '
                 f'{value!r} (expected a number).')


class Queue:
    def __init__(self):
        self.queue = []

    def add(self, item):
        self.queue.append(item)

    def get(self):
        if len(self.queue) >= 1:
            return self.queue.pop(0)

    def get_all(self):
        items = self.queue
        self.queue = []
        return items

    def isEmpty(self):
        return len(self.queue) == 0


def clean_invites(string):
    return ' '.join(word for word in string.split()
                    if not ('discord.gg' in word) and
                    'discordapp.com/invite' not in word)


outgoing_msgs = Queue()
command_queue = Queue()
login_queue = Queue()

token = get_setting('DISCORD_TOKEN', 'BOT', 'token', required=True)
prefix = get_setting('DISCORD_COMMAND_PREFIX', 'BOT', 'command_prefix', '!')
channel_id = get_int_setting('DISCORD_CHANNEL_ID', 'RELAY', 'channel_id',
                             required=True)
hosts = [h.strip() for h in
         get_setting('RELAY_HOST', 'RELAY', 'host', 'localhost').split(',')
         if h.strip()] or ['localhost']
port = get_int_setting('RELAY_PORT', 'RELAY', 'port', 8080)
secret = get_setting('RELAY_SECRET', 'RELAY', 'secret', '')
logins_allowed = get_bool_setting('RELAY_ALLOW_LOGINS', 'RELAY',
                                  'allow_logins', True)
do_clean_invites = get_bool_setting('RELAY_CLEAN_INVITES', 'RELAY',
                                    'clean_invites', True)
do_use_nicknames = get_bool_setting('RELAY_USE_NICKNAMES', 'RELAY',
                                    'use_nicknames', True)
if get_bool_setting('RELAY_SEND_EVERY_3S', 'RELAY', 'send_every_3s', False):
    incoming_msgs = collections.deque()
else:
    incoming_msgs = None
in_container = os.environ.get('RELAY_IN_CONTAINER', '') == '1'

bot = commands.Bot(
    command_prefix=prefix,
    intents=discord.Intents(messages=True, message_content=True),
)

last_request = 0

channel = bot.get_partial_messageable(channel_id)
authenticated_users = {}


def check_timeout():
    return time.time() - last_request <= 1


translation_re = re.compile(r'\x1b(T|F|E|\(T@[^\)]*\))')


async def handle(request):
    global last_request
    last_request = time.time()
    try:
        data = await request.json()
        if data['type'] == 'DISCORD-RELAY-MESSAGE':
            msg = translation_re.sub('', data['content'])
            msg = discord.utils.escape_mentions(msg)[:2000]
            if 'context' in data:
                id = int(data['context'])
                target_channel = bot.get_partial_messageable(id)
                await target_channel.send(msg)
            elif incoming_msgs is None:
                await channel.send(msg)
            else:
                incoming_msgs.append(msg)

            # discord.send should NOT block extensively on the Lua side
            return web.Response(text='Acknowledged')
        if data['type'] == 'DISCORD_LOGIN_RESULT':
            user_id = int(data['user_id'])
            user = bot.get_user(user_id)
            if user is None:
                user = await bot.fetch_user(user_id)

            if data['success']:
                authenticated_users[user_id] = data['username']
                await user.send('Login successful.')
            else:
                await user.send('Login failed.')
    except Exception:
        traceback.print_exc()

    response = json.dumps({
        'messages': outgoing_msgs.get_all(),
        'commands': command_queue.get_all(),
        'logins': login_queue.get_all()
    })
    return web.Response(text=response)


async def healthz(request):
    # Only reports status, no data; reachable without secret
    if discord_connected and not bot.is_closed():
        return web.Response(text='ok')
    return web.Response(status=503, text='discord not connected')


@web.middleware
async def check_secret(request, handler):
    if request.path == '/healthz':
        return await handler(request)
    sent = request.headers.get('X-Relay-Secret', '')
    if not hmac.compare_digest(sent.encode('utf-8', 'surrogateescape'),
                               secret.encode('utf-8')):
        print(f'Rejected request from {request.remote}: '
              f'missing or wrong X-Relay-Secret header')
        raise web.HTTPForbidden()
    return await handler(request)


app = web.Application(middlewares=[check_secret] if secret else [])
app.add_routes([web.get('/', handle),
                web.post('/', handle),
                web.get('/healthz', healthz)])

discord_connected = False


@bot.event
async def on_ready():
    global discord_connected
    discord_connected = True
    print(f'Connected to Discord as {bot.user}.')


@bot.event
async def on_resumed():
    global discord_connected
    discord_connected = True


@bot.event
async def on_disconnect():
    global discord_connected
    discord_connected = False


@bot.event
async def on_message(message):
    global outgoing_msgs
    if check_timeout():
        if (message.channel.id == channel_id and
                message.author.id != bot.user.id):
            msg = {
                'author': (message.author.display_name
                           if do_use_nicknames else message.author.name),
                'content': message.content.replace('\n', '/')
            }
            if do_clean_invites:
                msg['content'] = clean_invites(msg['content'])
            if msg['content'] != '':
                outgoing_msgs.add(msg)

    await bot.process_commands(message)


@bot.command(help='Runs an ingame command from Discord.')
async def cmd(ctx, command, *, args=''):
    if not check_timeout():
        await ctx.send("The server currently appears to be down.")
        return
    if ((ctx.channel.id != channel_id and ctx.guild is not None) or
            not logins_allowed):
        return
    if ctx.author.id not in authenticated_users.keys():
        await ctx.send('Not logged in.')
        return
    command = {
        'name': authenticated_users[ctx.author.id],
        'command': command,
        'params': args.replace('\n', '')
    }
    if ctx.guild is None:
        command['context'] = str(ctx.channel.id)
    command_queue.add(command)


@bot.command(help='Logs into your ingame account from Discord so you can run '
                  'commands. You should only run this command in DMs with the '
                  'bot.')
async def login(ctx, username, password=''):
    if not logins_allowed:
        return
    if ctx.guild is not None:
        await ctx.send(ctx.author.mention + ' You\'ve quite possibly just '
                       'leaked your password by using this command outside of '
                       'DMs; it is advised that you change it at once.\n*This '
                       'message will be automatically deleted.*',
                       delete_after=10)
        try:
            await ctx.message.delete()
        except discord.errros.Forbidden:
            print(f"Unable to delete possible password leak by user ID "
                  f"{ctx.author.id} due to insufficient permissions.")
        return
    login_queue.add({
        'username': username,
        'password': password,
        'user_id': str(ctx.author.id)
    })
    if not check_timeout():
        await ctx.send("The server currently appears to be down, but your "
                       "login attempt has been added to the queue and will be "
                       "executed as soon as the server returns.")


@bot.command(help='Lists connected players and server information.')
async def status(ctx, *, args=None):
    if not check_timeout():
        await ctx.send("The server currently appears to be down.")
        return
    if ctx.channel.id != channel_id and ctx.guild is not None:
        return
    data = {
        'name': 'discord_relay',
        'command': 'status',
        'params': '',
    }
    if ctx.guild is None:
        data['context'] = str(ctx.channel.id)
    command_queue.add(data)


async def send_messages():
    while True:
        await asyncio.sleep(3)
        if channel is None or not incoming_msgs:
            continue

        to_send = []
        msglen = 0
        while incoming_msgs and msglen + len(incoming_msgs[0]) < 1999:
            msg = incoming_msgs.popleft()
            to_send.append(msg)
            msglen += len(msg) + 1

        try:
            await channel.send('\n'.join(to_send))
        except Exception:
            traceback.print_exc()


async def run_bot():
    try:
        await bot.start(token)
    except discord.LoginFailure as e:
        print(f'Discord login failed: {e}')
    except Exception:
        traceback.print_exc()


background_tasks = []


async def on_startup(app):
    background_tasks.append(asyncio.create_task(run_bot()))
    if incoming_msgs is not None:
        background_tasks.append(asyncio.create_task(send_messages()))


async def on_cleanup(app):
    # Log the bot out and stop background tasks (SIGTERM, SIGINT)
    global discord_connected
    discord_connected = False
    await bot.close()
    for task in background_tasks:
        task.cancel()
    await asyncio.gather(*background_tasks, return_exceptions=True)
    print('Relay stopped.')


app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)


if __name__ == '__main__':
    try:
        print('='*37+'\nStarting relay. Press Ctrl-C to exit.\n'+'='*37)
        if (not secret and not in_container and
                any(h not in ('localhost', '127.0.0.1', '::1')
                    for h in hosts)):
            print('WARNING: The relay is reachable from outside without a '
                  f'secret (host = {", ".join(hosts)}). '
                  'Set "secret" in [RELAY] or RELAY_SECRET.')
        # run_app handles SIGINT and SIGTERM and then runs on_cleanup
        web.run_app(app, host=hosts[0] if len(hosts) == 1 else hosts,
                    port=port, shutdown_timeout=5)
    except KeyboardInterrupt:
        pass
