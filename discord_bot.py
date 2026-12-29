"""Discord bot: run and watch MMacro from Discord, for its owners only. Setup is on the Discord page."""
import asyncio
import base64
import importlib.util
import io
import json
import os
import re
import subprocess
import threading
import time

from PIL import Image

import bgmode
import plat
from webui import server, settings
from webui.live_biomes import biome_counts, run_stats
from webui.live_accounts import live as accounts_live

STATE = {'state': 'off', 'text': 'Off'}         # the Discord page shows this
FEATURES = (('fish_on', 'Auto Fishing'), ('auto_items', 'Auto SC + BR'), ('merchant_on', 'Merchant Detection'), ('collect_on', 'Auto Merchant Buying'),
            ('eden_on', 'Eden Detector'), ('pop_on', 'Auto Potions'), ('bless_on', 'Auto Obby Blessing'), ('selector_on', 'Auto Biome Selector'), ('craft_on', 'Auto Craft'),
            ('craft_hp', 'Auto Heavenly Potion'), ('quest_on', 'Auto Quest Board'), ('memory_on', 'Auto Memory Match'), ('equip_on', 'Auto Equip Aura'),
            ('clip_on', 'Clip Rare Auras'), ('auto_reconnect', 'Auto Reconnect'), ('anti_afk', 'Anti-AFK'), ('multi_on', 'Multi Macro'))
PC = {'shutdown': ['shutdown', '/s', '/t', '60'], 'restart': ['shutdown', '/r', '/t', '60'], 'cancel': ['shutdown', '/a']}
if plat.LINUX:
    PC = {'shutdown': ['shutdown', '-h', '+1'], 'restart': ['shutdown', '-r', '+1'], 'cancel': ['shutdown', '-c']}
elif plat.MAC:       # no timed shutdown without admin rights there, so a waiting shell does it; cancel stops that shell
    PC = {k: ['sh', '-c', '(sleep 60 && osascript -e \'tell application "System Events" to %s\') &  # mmacro-pc' % v]
          for k, v in (('shutdown', 'shut down'), ('restart', 'restart'))}
    PC['cancel'] = ['pkill', '-f', 'mmacro-pc']
SHOT_WAIT_S = 10
RETRY_S = 60
LIVE_S = 5                      # live view: a new picture this often
LIVE_SLOW_S = 60                # Discord or Roblox not answering: wait up to this long between tries
TOKEN_S = 14 * 60               # a server the bot is not in: Discord lets it edit its answer for 15 minutes
REFUSE_S = 1.5                  # a refused Start says so by then
TICK_S = 30                     # pause end and stuck checks
LOOK_S = 60                     # stuck check: a picture this often while running
SAME = 1.0                      # pictures closer than this (0-255 grey levels) look the same
QUEUE_MAX = 8 << 20             # the main window's bot is off or can't send: stop adding
HELP = (
    ('Run', '`/start` `/stop` `/restart`\n`/status` shows if MMacro is running, the biome and the run time\n'
            '`/pause 30` stops for 30 minutes, then starts again. Use `close_roblox` to close Roblox for that time too\n'
            '`/resume` starts again now'),
    ('Watch', '`/screenshot` a picture of Roblox\n`/live` a picture that keeps updating. `seconds` sets how often\n'
              '`/stats` `/biomes` what MMacro did and found\n`/logs` the log file'),
    ('Alerts', '`/alerts` send alerts to your DMs, this channel or nowhere\n`/summary 60` a summary every 60 minutes\n'
               '`/stuck 10` pings you if Roblox is frozen for 10 minutes'),
    ('Settings', '`/features` turn features on and off with buttons\n`/setting` change any setting\n`/profile` load a profile'),
    ('More', '`/rejoin` rejoin the private server\n`/alts` `/alt` alt accounts\n`/close` close MMacro\n'
             '`/pc` shut down or restart the PC'),
)
_run = {'client': None, 'loop': None, 'thread': None, 'halt': threading.Event(), 'paused': 0}
_lock = threading.Lock()


def _m(app):
    return settings.mod(app)


def _queue_path(app):
    return os.path.join(_m(app).game.APP_DIR, 'bot_alerts.jsonl')


def start(app):
    """At launch and whenever a bot setting changes. Never in the Background session: the main window runs the bot."""
    _hook(app)
    if not bgmode.WORKER:
        threading.Thread(target=_restart, args=(app,), daemon=True).start()


def status():
    return dict(STATE)


def _say(state, text):
    STATE.update(state=state, text=text)


def _restart(app):
    with _lock:
        _run['halt'].set()              # first: a bot still starting sees it and gives up
        client, loop, t = _run['client'], _run['loop'], _run['thread']
        if client is not None and loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(client.close(), loop)
        if t is not None:
            t.join(15)
        _run.update(client=None, loop=None, thread=None, halt=threading.Event())
        cfg = _m(app).game.load_settings()
        token = (cfg.get('bot_token') or '').strip()
        if cfg.get('bot_on') is not True:
            return _say('off', 'Off')
        if not token:
            return _say('bad', 'Paste your bot token first')
        if importlib.util.find_spec('discord') is None:
            return _say('bad', 'This copy has no Discord bot. Download MMacro again')
        owners = str(cfg.get('bot_owner') or '').strip()
        ids = [p.strip() for p in owners.split(',')] if owners else []
        if not all(re.fullmatch('[0-9]+', p) for p in ids):    # never fall back to the bot's owner on a typo
            return _say('bad', 'Discord user IDs are only numbers, with commas between them')
        t = threading.Thread(target=_main, args=(app, token, [int(p) for p in ids], _run['halt']), daemon=True)
        _run['thread'] = t
        _say('wait', 'Connecting')
        t.start()


def _main(app, token, owners, halt):
    """Tries again every minute while Discord can't be reached (no internet yet, Discord down)."""
    try:
        import discord
    except Exception as e:                  # a build with a broken copy
        _m(app).note('bot', 'ERROR bot_import_failed type=%s msg="%s"' % (type(e).__name__, e))
        return _say('bad', 'Discord bot could not start (%s). Download MMacro again' % type(e).__name__)
    while not halt.is_set():
        try:
            asyncio.run(_serve(app, token, owners, halt))
        except discord.LoginFailure:
            return _say('bad', 'Discord did not accept the token. Copy it again from the Developer Portal')
        except Exception as e:
            _say('bad', 'Could not reach Discord (%s). Trying again in a minute' % type(e).__name__)
            _m(app).note('bot', 'WARN bot_offline type=%s msg="%s"' % (type(e).__name__, e))
            halt.wait(RETRY_S)
            continue
        break
    _say('off', 'Off')


def value_of(key, text):
    """'on', '3', 'Glitched' or JSON for lists, as the setting's kind wants."""
    kind = settings.SETTINGS[key]['kind']
    t = text.strip()
    if kind == 'bool':
        if t.lower() not in ('on', 'off', 'true', 'false', 'yes', 'no'):
            raise ValueError('%s can only be on or off' % key)
        return t.lower() in ('on', 'true', 'yes')
    if kind in ('int', 'float'):
        try:
            return int(t) if kind == 'int' else float(t)
        except ValueError:
            raise ValueError('%s needs a number' % key)
    if kind in ('multi', 'list', 'json'):
        try:
            return json.loads(t)
        except ValueError:
            return [n.strip() for n in t.split(',') if n.strip()] if kind == 'multi' else t
    return t

def shown(v):
    return 'on' if v is True else 'off' if v is False else json.dumps(v)[:900] if not isinstance(v, str) else v[:900] or '(empty)'


def small(png):
    """A screenshot as a JPEG at most 1280 wide: quick to send every few seconds."""
    im = Image.open(io.BytesIO(png)).convert('RGB')
    im.thumbnail((1280, 1280))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=70)
    return buf.getvalue()


def thumb(png):
    return list(Image.open(io.BytesIO(png)).convert('L').resize((64, 36)).getdata())


def same(a, b):
    return a is not None and len(a) == len(b) and sum(abs(x - y) for x, y in zip(a, b)) / len(a) < SAME


def running_now(app):
    """Running here, or in the Background window when Start goes there."""
    return bool(app.running) or app.bg_outer() and bgmode.summary(_m(app).game.load_settings())['running']


def in_limbo(app):
    """Waiting for Eden in Limbo, where the macro only jumps now and then: a still screen is normal there."""
    if app.running:
        return bool(app.crack_on and app.in_dimension)
    return bool(app.eden_on.get())          # Background window: the run's own state isn't here


def clock(t):
    return time.strftime('%H:%M', time.localtime(t))


# ------------------------------------------------------------------ alerts: webhook messages also go to Discord
def _hook(app):
    m = _m(app)
    if getattr(m.post_event, 'bot', False):
        return
    plain = m.post_event

    def post_event(url, title, description='', colour=m.EMBED_INFO, area='Macro', fields=(), ping='', shot=None, **kw):
        try:
            _alert(app, {'title': title, 'text': description, 'colour': colour, 'area': area,
                         'fields': [list(f) for f in fields], 'ping': bool(ping), 'shot': shot})
        except Exception as e:
            m.note('bot', 'WARN alert_failed type=%s msg="%s"' % (type(e).__name__, e))
        return plain(url, title, description, colour, area, fields, ping, shot, **kw)
    post_event.bot = True
    m.post_event = post_event


def _wanted(a, cfg):
    """Biome starts only when pinged, to keep messages down. The summary only if it is set to come here."""
    if a['area'] == 'Summary':
        return cfg.get('summary_bot', True) is not False
    return a['ping'] or not a['title'].startswith('Biome Started')


def _alert(app, a):
    m = _m(app)
    cfg = m.game.load_settings()
    if cfg.get('bot_on') is not True or (cfg.get('bot_alerts') or 'dm') == 'off' or not _wanted(a, cfg):
        return
    if bgmode.WORKER:               # the main window's bot sends it
        path = _queue_path(app)
        if os.path.exists(path) and os.path.getsize(path) > QUEUE_MAX:
            return
        line = dict(a, shot=base64.b64encode(a['shot']).decode() if a['shot'] else '')
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(line) + '\n')
        return
    client, loop = _run['client'], _run['loop']
    if client is not None and loop is not None and loop.is_running():
        asyncio.run_coroutine_threadsafe(client.alert(a), loop)


# ------------------------------------------------------------------ the bot
async def _serve(app, token, owners, halt):
    global app_commands             # a compiled build keeps the option types as text, read later from this module
    import discord
    from discord import app_commands

    m = _m(app)
    GOOD, BAD, INFO = m.EMBED_GOOD, m.EMBED_BAD, m.EMBED_INFO

    def embed(title, text='', colour=INFO):
        e = discord.Embed(title=title[:256], description=text[:4000] or None, colour=colour)
        e.set_footer(text='MMacro %s' % m.VERSION)
        return e

    class Bot(discord.Client):
        def __init__(self):
            super().__init__(intents=discord.Intents.none())
            self.owners = owners         # the first one gets the alerts in DMs
            self.tree = Tree(self, allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=True, private_channel=True),
                             allowed_installs=app_commands.AppInstallationType(guild=True, user=True))

        async def setup_hook(self):
            if not self.owners:
                info = await self.application_info()
                self.owners = [info.team.owner_id if info.team else info.owner.id]
            commands(self.tree)
            self.add_view(Panel())
            self.add_view(LiveStop())
            await self.tree.sync()
            self.live = None
            self.sender = asyncio.create_task(self.queue())
            self.ticker = asyncio.create_task(self.tick())

        async def on_ready(self):
            _say('ok', 'Online as %s' % self.user)
            m.note('bot', 'bot_online user="%s"' % self.user)

        async def where(self):
            dest = m.game.load_settings().get('bot_alerts') or 'dm'
            if dest.isdigit():
                return self.get_channel(int(dest)) or await self.fetch_channel(int(dest))
            return await self.fetch_user(self.owners[0])

        async def say(self, e, **kw):
            try:
                await (await self.where()).send(embed=e, **kw)
            except Exception as err:
                m.note('bot', 'WARN alert_not_sent type=%s msg="%s"' % (type(err).__name__, err))

        async def tick(self):
            """Pause end and the stuck check."""
            look, old, still, told = 0, None, time.monotonic(), False
            while not self.is_closed():
                await asyncio.sleep(TICK_S)
                try:
                    get = lambda k: settings.get(app, k)            # noqa: E731
                    running = await tk(lambda: running_now(app))
                    paused = _run['paused']
                    if plat.WIN:
                        plat.keep_awake(bool(paused))       # asleep, the pause would never end (only this thread's say)
                    if paused and time.time() >= paused:
                        _run['paused'] = 0
                        if not running or m.game.ABORT:         # still stopping: it starts right after
                            await self.act(start_run, 'Pause over: starting')
                    now = time.monotonic()
                    if not (running and get('bot_stuck')) or await tk(lambda: in_limbo(app)):
                        old, still, told = None, now, False
                    elif now >= look:
                        look = now + LOOK_S
                        png = await grab()
                        t = await asyncio.to_thread(thumb, png)
                        if not same(old, t):
                            still, told = now, False
                        old = t
                        if not told and now - still >= get('bot_stuck_min') * 60:
                            told = True
                            e = embed('Roblox looks frozen', 'Nothing has moved in Roblox for %s' % m.span(now - still), BAD)
                            e.set_image(url='attachment://shot.png')
                            await self.say(e, file=discord.File(io.BytesIO(png), 'shot.png'), view=Panel())
                except ValueError:                  # no picture of Roblox, or a start refused (act said why)
                    pass
                except Exception as err:
                    m.note('bot', 'WARN bot_tick_failed type=%s msg="%s"' % (type(err).__name__, err))

        async def act(self, fn, title):
            try:
                await fn()
                await self.say(embed(title, colour=GOOD))
            except ValueError as err:
                await self.say(embed('%s failed' % title, str(err), BAD))

        def start_live(self, msg, minutes, every=LIVE_S, cap=None):
            self.stop_live()
            until = time.monotonic() + minutes * 60 if minutes else float('inf')      # no minutes: follows the macro
            self.live = asyncio.create_task(self.watch_live(msg, until, every, time.monotonic() + cap if cap else until))

        def stop_live(self):
            if self.live is not None:
                self.live.cancel()
                self.live = None

        async def watch_live(self, msg, until, every=LIVE_S, cap=float('inf')):
            """Pinned while it runs (where the bot may pin), unpinned however it ends."""
            try:
                await msg.pin()
            except discord.HTTPException:
                pass
            try:
                await self.live_loop(msg, until, every, cap)
            finally:
                try:
                    await msg.unpin()
                except discord.HTTPException:
                    pass

        async def live_loop(self, msg, until, every, cap=float('inf')):
            """Edits one message with a new picture every few seconds. Rate limits make it wait; other failures wait longer each time, up to a minute."""
            wait, idle, follow, end = every, False, until == float('inf'), min(until, cap)
            while time.monotonic() < end:
                t0 = time.monotonic()
                try:
                    if follow and not await tk(lambda: running_now(app)):
                        if not idle:
                            await msg.edit(embed=embed('Live view paused', 'MMacro is not running. Pictures come '
                                                                           'back when it starts'),
                                           attachments=[])
                            idle = True
                        await asyncio.sleep(every)
                        continue
                    idle = False
                    jpg = await asyncio.to_thread(small, await grab())
                    left = 'while MMacro runs' if end == float('inf') else 'until %s' % clock(time.time() + end - t0)
                    e = embed('Live view', 'A new picture every %d s, %s' % (every, left))
                    e.set_image(url='attachment://live.jpg')
                    e.timestamp = discord.utils.utcnow()
                    await msg.edit(embed=e, attachments=[discord.File(io.BytesIO(jpg), 'live.jpg')])
                    wait = every
                except discord.NotFound:            # the message was deleted
                    return
                except (discord.HTTPException, ValueError, OSError):
                    wait = min(max(wait, LIVE_S) * 2, LIVE_SLOW_S)
                await asyncio.sleep(max(0.0, min(wait - (time.monotonic() - t0), end - time.monotonic())))
            self.live = None
            try:
                why = 'Discord lets an app keep a message here for 15 minutes. ' if cap < until else ''
                await msg.edit(embed=embed('Live view ended', why + '/live to watch again'), attachments=[], view=None)
            except discord.HTTPException:
                pass

        async def alert(self, a):
            try:
                e = embed(a['title'], a['text'], a['colour'])
                e.set_author(name=a['area'])
                for name, value, inline in a['fields'][:20]:
                    e.add_field(name=str(name)[:256], value=str(value)[:1024] or '-', inline=bool(inline))
                kw = {}
                if a['shot']:
                    kw['file'] = discord.File(io.BytesIO(a['shot']), 'shot.png')
                    e.set_image(url='attachment://shot.png')
                await (await self.where()).send(embed=e, **kw)
            except Exception as e:
                m.note('bot', 'WARN alert_not_sent type=%s msg="%s"' % (type(e).__name__, e))

        async def queue(self):
            """Alerts the Background session wrote to the shared file."""
            path, taken = _queue_path(app), _queue_path(app) + '.sending'
            while not self.is_closed():
                await asyncio.sleep(3)
                try:
                    os.replace(path, taken)
                    with open(taken, encoding='utf-8') as f:
                        lines = f.read().splitlines()
                    os.remove(taken)
                except (OSError, ValueError):       # nothing yet, the other MMacro is writing, or not text
                    continue
                for line in lines[-20:]:
                    try:
                        a = json.loads(line)
                        a['shot'] = base64.b64decode(a['shot']) if a.get('shot') else None
                    except (ValueError, TypeError, AttributeError):
                        continue
                    await self.alert(a)

    class Tree(app_commands.CommandTree):
        async def interaction_check(self, i):
            return await mine(i)

        async def on_error(self, i, error):
            err = getattr(error, 'original', error)
            if isinstance(err, app_commands.CheckFailure):
                return
            text = str(err) if isinstance(err, (ValueError, TimeoutError)) else 'Something went wrong: %s' % type(err).__name__
            if not isinstance(err, (ValueError, TimeoutError)):
                m.note('bot', 'ERROR command_failed type=%s msg="%s"' % (type(err).__name__, err))
            await reply(i, embed=embed(m.capital(text), colour=BAD))

    async def mine(i):
        if i.user.id in bot.owners:
            return True
        await i.response.send_message(embed=embed('Only the owner of this MMacro can use this bot', colour=BAD), ephemeral=True)
        return False

    def quiet(i):
        """Only you see the reply, except in your DM with the bot."""
        return not i.context.dm_channel

    async def reply(i, **kw):
        kw.setdefault('ephemeral', quiet(i))
        if i.response.is_done():
            await i.followup.send(**kw)
        else:
            await i.response.send_message(**kw)

    async def tk(fn):
        """Run fn() on the app's own thread."""
        return await asyncio.to_thread(server.on_tk, app, fn, 10)

    async def do(action, **args):
        return await tk(lambda: server.ACTIONS[action](app, args))

    async def state():
        return await tk(lambda: server.state(app, ''))

    # -------------------------------------------------------------- shared by commands and buttons
    def status_embed(s):
        live = s['live']
        if live.get('running'):
            e = embed('Running', live.get('phase') or '', GOOD)
            e.add_field(name='Run time', value=m.span(live.get('run_s', 0)))
        else:
            why = getattr(app, 'gave_up', '') or getattr(app, 'stop_why', '') or ''
            e = embed('Stopped', 'Last stop: %s' % why if why else '', BAD)
        if _run['paused']:
            e.add_field(name='Paused until', value=clock(_run['paused']))
        if live.get('biome'):
            e.add_field(name='Biome', value='%s (%s)' % (live['biome'], m.span(live.get('biome_since', 0))))
        if live.get('alts_running') is not None:
            e.add_field(name='Alts open', value=str(live['alts_running']))
        bg = live.get('background') or {}
        if bg.get('on'):
            e.add_field(name='Background Mode', value='\n'.join(bg.get('lines') or ['On'])[:1024], inline=False)
        recent = ', '.join('%s %s' % (r['name'], r['at']) for r in live.get('recent', [])[:5])
        if recent:
            e.add_field(name='Recent biomes', value=recent[:1024], inline=False)
        return e

    async def start_run():
        app.gave_up = ''
        got = await do('start')
        _run['paused'] = 0              # started by hand: the pause is over
        if got.get('link_needed'):
            raise ValueError('Background Mode needs a private server link: /setting private_server')
        if got.get('password_for'):
            raise ValueError('Background Mode needs the Windows password of %s once. Press Start on the PC and '
                             'type it there' % got['password_for'])
        await asyncio.sleep(REFUSE_S)
        if app.gave_up:                 # refused: the box is on the PC only
            raise ValueError(app.gave_up)
        return embed('Starting', colour=GOOD)

    async def stop_run():
        _run['paused'] = 0              # stopped for good, not till the pause ends
        await do('stop')
        return embed('Stopping', colour=BAD)

    shooting = asyncio.Lock()

    async def grab():
        """Roblox as PNG bytes, from the Background window when it runs there. One at a time."""
        async with shooting:
            if await tk(app.bg_outer):
                shot = os.path.join(m.game.APP_DIR, 'bot_shot.png')
                before = os.path.getmtime(shot) if os.path.exists(shot) else 0
                bgmode.want_shot()
                for _ in range(SHOT_WAIT_S * 2):
                    await asyncio.sleep(0.5)
                    if os.path.exists(shot) and os.path.getmtime(shot) != before:
                        await asyncio.sleep(0.3)        # still being written
                        with open(shot, 'rb') as f:
                            png = f.read()
                        break
                else:
                    raise ValueError('No picture came from the Background window. Is MMacro running?')
            else:
                png = await asyncio.to_thread(m.game.shot_png)
        if not png:
            raise ValueError('Could not see Roblox. Is it open?')
        return png

    async def screenshot():
        e = embed('Screenshot')
        e.set_image(url='attachment://shot.png')
        return e, discord.File(io.BytesIO(await grab()), 'shot.png')

    def can_rejoin():
        if not app.auto_reconnect.get():
            raise ValueError('Turn on Auto Reconnect first: /setting auto_reconnect on')
        if not app.bg_outer() and not m.game.deeplink(m.game.tidy_link(app.server.get())):     # Background mode never runs without one
            raise ValueError('Add a private server link first: /setting private_server')

    async def rejoin_run():
        def go():
            can_rejoin()
            if app.bg_outer():
                return bgmode.send('rejoin')
            if not app.running:
                raise ValueError('MMacro is not running')
            app.need_rejoin = m.game.ASKED
        await tk(go)
        return embed('Rejoining', colour=GOOD)

    async def flip_background():
        on = await tk(lambda: settings.put(app, 'bg_on', not settings.get(app, 'bg_on')))
        return embed('Background Mode is %s' % ('on' if on else 'off'), colour=GOOD if on else BAD)

    async def load_profile(name):
        from webui import actions_profiles as p
        got = await do('profiles.preset' if name in p.PRESETS and name not in await do('profiles.names') else 'profiles.load',
                       name=name)
        skipped = ', '.join(got.get('skipped') or [])
        return embed('Loaded %s' % name, 'Skipped: %s' % skipped if skipped else '', GOOD)

    async def profile_list():
        from webui import actions_profiles as p
        return list(dict.fromkeys(await do('profiles.names') + list(p.PRESETS)))

    def stats_for(view):
        old, app.stats_view = app.stats_view, view
        try:
            return run_stats(app)
        finally:
            app.stats_view = old

    class Panel(discord.ui.View):
        """Under /status; keeps working after MMacro restarts."""
        def __init__(self):
            super().__init__(timeout=None)
            for label, style, cid, fn in (('Start', discord.ButtonStyle.success, 'mm:start', self.go),
                                          ('Stop', discord.ButtonStyle.danger, 'mm:stop', self.halt),
                                          ('Screenshot', discord.ButtonStyle.secondary, 'mm:shot', self.shot),
                                          ('Refresh', discord.ButtonStyle.secondary, 'mm:refresh', self.refresh),
                                          ('Rejoin', discord.ButtonStyle.primary, 'mm:rejoin', self.rejoin),
                                          ('Background on/off', discord.ButtonStyle.secondary, 'mm:bg', self.bg),
                                          ('Profile', discord.ButtonStyle.secondary, 'mm:profile', self.profile)):
                b = discord.ui.Button(label=label, style=style, custom_id=cid)
                b.callback = fn
                self.add_item(b)

        async def interaction_check(self, i):
            return await mine(i)

        async def on_error(self, i, error, item):
            await bot.tree.on_error(i, error)

        async def go(self, i):
            await i.response.defer(thinking=True, ephemeral=True)       # it can take longer than Discord's 3 s
            await reply(i, embed=await start_run(), ephemeral=True)

        async def halt(self, i):
            await reply(i, embed=await stop_run(), ephemeral=True)

        async def shot(self, i):
            await i.response.defer(thinking=True, ephemeral=quiet(i))
            e, f = await screenshot()
            await i.followup.send(embed=e, file=f)

        async def refresh(self, i):
            await i.response.edit_message(embed=status_embed(await state()), view=self)

        async def rejoin(self, i):
            await reply(i, embed=await rejoin_run(), ephemeral=True)

        async def bg(self, i):
            await reply(i, embed=await flip_background(), ephemeral=True)

        async def profile(self, i):
            await reply(i, embed=embed('Load a profile'), view=Profiles(await profile_list()), ephemeral=True)

    class Profiles(discord.ui.View):
        def __init__(self, names):
            super().__init__(timeout=300)
            pick = discord.ui.Select(placeholder='Profile', options=[discord.SelectOption(label=n[:100]) for n in names[:25]])
            pick.callback = self.load
            self.add_item(pick)

        async def interaction_check(self, i):
            return await mine(i)

        async def on_error(self, i, error, item):
            await bot.tree.on_error(i, error)

        async def load(self, i):
            await i.response.edit_message(embed=await load_profile(i.data['values'][0]), view=None)

    class LiveStop(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=None)

        async def interaction_check(self, i):
            return await mine(i)

        @discord.ui.button(label='Stop live view', style=discord.ButtonStyle.danger, custom_id='mm:live:stop')
        async def halt(self, i, b):
            bot.stop_live()
            await i.response.edit_message(embed=embed('Live view stopped', '/live to watch again'), attachments=[], view=None)

    class Switches(discord.ui.View):
        def __init__(self, on):
            super().__init__(timeout=600)
            for key, label in FEATURES:
                if key in on:
                    b = discord.ui.Button(label=label, custom_id='mm:f:' + key,
                                          style=discord.ButtonStyle.success if on[key] else discord.ButtonStyle.secondary)
                    b.callback = self.flip
                    self.add_item(b)

        async def interaction_check(self, i):
            return await mine(i)

        async def on_error(self, i, error, item):
            await bot.tree.on_error(i, error)

        async def flip(self, i):
            key = i.data['custom_id'][5:]
            await tk(lambda: settings.put(app, key, not settings.get(app, key)))
            await i.response.edit_message(view=Switches(await switches()))

    class Sure(discord.ui.View):
        def __init__(self, fn):
            super().__init__(timeout=60)
            self.fn = fn

        async def interaction_check(self, i):
            return await mine(i)

        async def on_error(self, i, error, item):
            await bot.tree.on_error(i, error)

        @discord.ui.button(label='Confirm', style=discord.ButtonStyle.danger)
        async def yes(self, i, b):
            await i.response.edit_message(embed=await self.fn(), view=None)

        @discord.ui.button(label='Cancel', style=discord.ButtonStyle.secondary)
        async def no(self, i, b):
            await i.response.edit_message(embed=embed('Cancelled'), view=None)

    async def switches():
        return await tk(lambda: {k: settings.get(app, k) for k, _ in FEATURES if k in settings.SETTINGS})

    def changeable():
        return [k for k in settings.SETTINGS if k not in settings.SECRET and not k.startswith(('bot_', 'multi_hook'))]

    def alt_names():
        return [(a.get('name') or str(a.get('user_id')), str(a.get('user_id'))) for a in app.alts]

    async def pick(choices, typed):
        typed = typed.lower()
        return [app_commands.Choice(name=n[:100], value=v[:100]) for n, v in choices if typed in n.lower()][:25]

    # -------------------------------------------------------------- slash commands
    def commands(tree):
        @tree.command(description='Running or stopped, the biome and run time, with Start and Stop buttons')
        async def status(i):
            await reply(i, embed=status_embed(await state()), view=Panel(), ephemeral=False)

        @tree.command(description='Start MMacro')
        async def start(i):
            await i.response.defer(thinking=True, ephemeral=quiet(i))
            await reply(i, embed=await start_run())

        @tree.command(description='Stop MMacro')
        async def stop(i):
            await reply(i, embed=await stop_run())

        @tree.command(description='Stop MMacro, then start it again')
        async def restart(i):
            await i.response.defer(thinking=True, ephemeral=quiet(i))
            await do('stop')
            for _ in range(90):
                if not (await state())['live'].get('running'):
                    break
                await asyncio.sleep(1)
            else:
                raise ValueError('MMacro is still stopping after 90 seconds. Try again soon')
            await reply(i, embed=await start_run())

        @tree.command(description='Close Roblox and rejoin the private server')
        async def rejoin(i):
            await reply(i, embed=await rejoin_run())

        @tree.command(name='screenshot', description='A picture of Roblox right now')
        async def shot(i):
            await i.response.defer(thinking=True, ephemeral=quiet(i))
            e, f = await screenshot()
            await i.followup.send(embed=e, file=f)

        @tree.command(description='How many fish, points, items, merchants and biomes')
        @app_commands.choices(view=[app_commands.Choice(name=v, value=v) for v in m.stats.VIEWS if v != 'Custom'])
        async def stats(i, view: str = 'Last run'):
            d = await tk(lambda: stats_for(view))
            if d['empty']:
                return await reply(i, embed=embed('No stats for %s yet' % d['label']))
            e = embed('Stats: %s' % d['label'])
            for name, value in d['tiles']:
                e.add_field(name=name, value=value)
            for title, rows, _ in d['sections']:
                lines = ['%s: %s' % (k, v) for k, v in rows if v not in ('', '0')]
                if lines:
                    e.add_field(name=title, value='\n'.join(lines)[:1024], inline=len(lines) < 6)
            await reply(i, embed=e)

        @tree.command(description='Biomes MMacro saw, and the latest ones')
        async def biomes(i):
            counts, s = await tk(lambda: biome_counts(app)), await state()
            e = embed('Biomes (%d seen)' % counts['total'])
            e.add_field(name='Count', value='\n'.join('%s: %d' % (b['name'], b['n']) for b in counts['seen'][:20])[:1024] or 'None yet')
            e.add_field(name='Latest', value='\n'.join('%s %s' % (r['at'], r['name']) for r in s['live'].get('recent', []))[:1024] or 'None yet')
            await reply(i, embed=e)

        @tree.command(description='Last lines of logs.txt, or the whole file')
        async def logs(i, lines: app_commands.Range[int, 1, 200] = 25, whole_file: bool = False):
            path = os.path.join(m.game.APP_DIR, 'logs.txt')
            try:
                with open(path, 'rb') as f:
                    data = f.read()
            except OSError:
                raise ValueError('No logs.txt yet')
            if whole_file:
                return await reply(i, file=discord.File(io.BytesIO(data), 'logs.txt'))
            tail = '\n'.join(data.decode('utf-8', 'replace').splitlines()[-lines:])
            if len(tail) < 3900:
                await reply(i, embed=embed('Last %d lines of logs.txt' % lines, '```\n%s\n```' % tail.replace('```', "'''")))
            else:
                await reply(i, file=discord.File(io.BytesIO(tail.encode()), 'logs_tail.txt'))

        @tree.command(description='See or change any MMacro setting')
        @app_commands.describe(key='Setting name', value='on/off, a number, text, or a list (GLITCHED, DREAMSPACE)')
        async def setting(i, key: str, value: str = None):
            if key not in changeable():
                raise ValueError('No setting called %s' % key)
            if value is None:
                v = await tk(lambda: settings.get(app, key))
                return await reply(i, embed=embed(key, shown(v)))
            v = await tk(lambda: settings.put(app, key, value_of(key, value)))
            await reply(i, embed=embed('%s set' % key, shown(v), GOOD))

        @setting.autocomplete('key')
        async def setting_keys(i, typed: str):
            return await pick([(k, k) for k in changeable()], typed)

        @tree.command(description='Turn features on and off with buttons')
        async def features(i):
            await reply(i, embed=embed('Features', 'Green is on. Press a feature to switch it.'), view=Switches(await switches()))

        @tree.command(description='Load a saved or built-in profile (Idle, Fishing, Eden)')
        async def profile(i, name: str):
            await reply(i, embed=await load_profile(name))

        @profile.autocomplete('name')
        async def profile_names(i, typed: str):
            return await pick([(n, n) for n in await profile_list()], typed)

        @tree.command(description='Alts, with the server and biome of each one')
        async def alts(i):
            on, rows = await tk(lambda: (app.multi_on.get(), accounts_live(app)['acc_rows']))
            if not on:
                raise ValueError('Multi Macro is off. Turn it on with /setting multi_on on')
            lines = ['%s %s%s%s' % ('🟢' if a['running'] else '⚪' if a['on'] else '⛔', a['name'],
                                    ' · %s' % m.span(a['up']) if a['running'] else '',
                                    ' · %s' % a['biome'] if a['biome'] else '',) if a['tone'] != 'bad' else '⚠️ %s · %s' % (a['name'], a['say']) for a in rows]
            await reply(i, embed=embed('Alts (%d)' % len(rows), '\n'.join(lines) or 'None added'))

        @tree.command(description='Turn one alt on or off')
        async def alt(i, name: str, on: bool):
            ids = dict(await tk(alt_names))
            await do('alt_on', user_id=ids.get(name, name), on=on)
            await reply(i, embed=embed('Alt %s' % ('on' if on else 'off'), colour=GOOD if on else BAD))

        @alt.autocomplete('name')
        async def alt_pick(i, typed: str):
            return await pick(await tk(alt_names), typed)

        @tree.command(description='Send alerts to your DMs, this channel or nowhere')
        @app_commands.choices(where=[app_commands.Choice(name=n, value=n) for n in ('dm', 'here', 'off')])
        async def alerts(i, where: str):
            dest = str(i.channel_id) if where == 'here' else where
            await tk(lambda: m.game.save_settings({'bot_alerts': dest}))
            text = {'dm': 'Alerts come to your DMs', 'here': 'Alerts come to this channel', 'off': 'No alerts'}[where]
            await reply(i, embed=embed(text, 'Same messages as the webhook: start and stop, rare '
                                             'biomes, merchants, Eden, clips, reconnects and problems.' + (
                                                 ' Merchant alerts have the private server link, so everyone '
                                                 'here can use it.'
                                                 if where == 'here' else ''), GOOD))

        @tree.command(description='Close MMacro on the PC')
        async def close(i):
            async def go():
                await do('close')
                return embed('Closing MMacro', 'If it was running, it stops first. Then use /close again.', BAD)
            await reply(i, embed=embed('Close MMacro?'), view=Sure(go))

        @tree.command(description='Shut down or restart the PC after 60 seconds, or cancel it')
        @app_commands.choices(action=[app_commands.Choice(name=n, value=n) for n in PC])
        async def pc(i, action: str):
            async def go():
                await asyncio.to_thread(subprocess.run, PC[action], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
                return embed({'shutdown': 'Shutting down in 60 s', 'restart': 'Restarting in 60 s',
                              'cancel': 'Cancelled'}[action], '' if action == 'cancel' else '/pc cancel stops it', BAD)
            if action == 'cancel':
                return await reply(i, embed=await go())
            await reply(i, embed=embed('%s the PC?' % action.capitalize()), view=Sure(go))

        @tree.command(description='A picture of Roblox that keeps updating while MMacro runs')
        @app_commands.describe(minutes='Stop after this many minutes (empty = never)',
                               seconds='Seconds between pictures (1 to 60, usually 5)')
        async def live(i, minutes: app_commands.Range[int, 1, 720] = None, seconds: app_commands.Range[int, 1, 60] = LIVE_S):
            e, cap = embed('Live view', 'Starting'), None
            try:
                msg = await i.channel.send(embed=e, view=LiveStop())
            except (discord.HTTPException, AttributeError):
                if i.guild_id and not i.is_guild_integration():
                    # your own server: everyone sees it if Discord allows outside apps there, else only you
                    await i.response.send_message(embed=e, view=LiveStop())
                    msg, cap = await i.original_response(), TOKEN_S
                else:                                               # the bot can't post here: your DMs
                    msg = await (await bot.fetch_user(i.user.id)).send(embed=e, view=LiveStop())
            bot.start_live(msg, minutes, seconds, cap)
            how = 'For %d minutes' % minutes if minutes else 'Runs while MMacro runs'
            if cap:
                how = 'Up to 15 minutes here (Discord\'s limit for a bot that isn\'t in this server)'
            await reply(i, embed=embed('Live view on', how + '. Press Stop live view under it to end it.', GOOD), ephemeral=True)

        @tree.command(description='Stop now, start again after some minutes')
        @app_commands.describe(minutes='Start again after this many minutes',
                               close_roblox='Close Roblox too. It opens again by itself')
        async def pause(i, minutes: app_commands.Range[int, 1, 1440], close_roblox: bool = False):
            if close_roblox:
                await tk(can_rejoin)            # else nothing could open it again
            _run['paused'] = time.time() + minutes * 60     # first: a busy app still gets the stop
            await do('stop', close=close_roblox)
            await reply(i, embed=embed('Paused until %s' % clock(_run['paused']), '%s/resume starts it sooner' % (
                'Roblox closes too, and opens again then. ' if close_roblox else ''), BAD))

        @tree.command(description='End the pause and start now')
        async def resume(i):
            await i.response.defer(thinking=True, ephemeral=quiet(i))
            _run['paused'] = 0
            await reply(i, embed=await start_run())

        async def every(i, on, every_min, lo, minutes, title):
            if minutes:
                await tk(lambda: settings.put(app, every_min, max(lo, minutes)))
            await tk(lambda: settings.put(app, on, minutes > 0))
            await reply(i, embed=embed(title % max(lo, minutes), colour=GOOD) if minutes else embed('Off', colour=BAD))

        @tree.command(name='summary', description='A summary every few minutes while MMacro runs (0 = off)')
        async def summary_every(i, minutes: app_commands.Range[int, 0, 1440]):
            await every(i, 'summary_on', 'summary_min', 5, minutes, 'A summary every %d minutes while '
                                                                    'MMacro runs')

        @tree.command(name='stuck', description='Ping with a picture when Roblox looks frozen for this many '
                                                'minutes (0 = off)')
        async def stuck_after(i, minutes: app_commands.Range[int, 0, 240]):
            await every(i, 'bot_stuck', 'bot_stuck_min', 3, minutes, 'A ping when Roblox looks frozen for '
                                                                     '%d minutes')

        @tree.command(description='What each command does, in plain words')
        async def help(i):
            e = embed('MMacro commands', 'Type / and pick one. Numbers are in minutes')
            for title, text in HELP:
                e.add_field(name=title, value=text, inline=False)
            await reply(i, embed=e, ephemeral=True)

    bot = Bot()
    _run.update(client=bot, loop=asyncio.get_running_loop())
    if halt.is_set():               # turned off or changed while this one was starting
        return
    try:
        await bot.start(token)
    finally:
        if not bot.is_closed():
            await bot.close()
