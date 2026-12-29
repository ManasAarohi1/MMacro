# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Webhooks for many accounts: per-biome modes, merchant and player posts, one rate-limited queue per webhook, and an hourly report."""
import json
import math
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

import game
import multi_accounts
import multi_scope

MODES = ('off', 'post', 'ping')
RARE = ('GLITCHED', 'DREAMSPACE', 'CYBERSPACE')        # @everyone unless the user picks otherwise, never off
OTHER = ('multi_hook_merchant', 'multi_hook_players', 'multi_hook_report')    # single links, next to the list
MAX_WAIT_S = 60.0           # longer rate-limit wait: the post is dropped
PLAYER_BATCH_S = 60.0       # player joins in one server go out as one post
REPORT_S = 3600.0
URL = re.compile(r'https://\S{3,400}')
ROLE = re.compile(r'\d{5,25}')
DISCORD = re.compile(r'https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/', re.I)
HOOK = re.compile(DISCORD.pattern + r'api/(?:v\d+/)?webhooks/(\d+)/([\w-]+)/?(?:[?#].*)?$', re.I | re.A)
GONE = (10015, 50027, 50035)        # Discord's answers: unknown webhook, wrong token, not an id
STATES = {'': '', 'checking': 'Checking…', 'ok': 'Working', 'bad': 'Not working. Deleted, or the link is '
                                                                  'wrong',
          'unknown': 'Could not check right now', 'other': 'Could not check. Not a Discord link'}
HEX = re.compile(r'#[0-9a-fA-F]{6}')

_lock = threading.Lock()
_q = {}                     # url -> posts waiting; present while its sender thread runs
_until = {}                 # url -> monotonic time it may send again ('' = every webhook)
_health = {}                # url -> [state, monotonic time of the last check]
_players = {}               # server -> names waiting to be posted
STATS = {'sent': 0, 'failed': 0, 'limited': 0}
_open = urllib.request.urlopen
_sleep = time.sleep
_now = time.monotonic


def M(app):
    """The module App came from (app, or __main__ when run as a script)."""
    return sys.modules[type(app).__module__]


def clean(url):
    return ''.join((url or '').split())


# ---------------------------------------------------------------- the gate
def send(url, payload, files=None, on_error=None, on_ok=None):
    """Same call as app._post. Posts to one webhook go one at a time, never faster than Discord allows."""
    if not url:
        return
    with _lock:
        if url in _q:
            _q[url].append((payload, files, on_error, on_ok, _now()))
            return
        _q[url] = [(payload, files, on_error, on_ok, _now())]
    try:
        threading.Thread(target=_drain, args=(url,), daemon=True).start()
    except RuntimeError as e:                       # no thread to spare
        with _lock:
            _q.pop(url, None)
        if on_error:
            on_error('webhook failed: %s' % e)


def _drain(url):
    while True:
        with _lock:
            if not _q[url]:
                del _q[url]
                return
            item = _q[url].pop(0)
        try:
            _deliver(url, *item)
        except Exception:                           # keep the thread alive: the url stays queued till it ends
            STATS['failed'] += 1


def _body(payload, files):
    if not files:
        return json.dumps(payload).encode(), 'application/json'
    b = uuid.uuid4().hex
    body = ('--%s\r\nContent-Disposition: form-data; name="payload_json"\r\n'
            'Content-Type: application/json\r\n\r\n%s\r\n' % (b, json.dumps(payload))).encode()
    for i, (name, png) in enumerate(files.items()):
        body += ('--%s\r\nContent-Disposition: form-data; name="files[%d]"; filename="%s"\r\n'
                 'Content-Type: image/png\r\n\r\n' % (b, i, name)).encode() + png + b'\r\n'
    return body + ('--%s--\r\n' % b).encode(), 'multipart/form-data; boundary=' + b


def _pause(url, headers, limited=None):
    """Stop this webhook (or all on a global limit) for as long as Discord says. `limited` = a 429's body."""
    wait, every = 0.0, False
    if limited is not None:
        try:
            got = json.loads(limited or b'{}')
            got = got if isinstance(got, dict) else {}
        except ValueError:
            got = {}
        try:
            wait = float(headers.get('Retry-After') or got.get('retry_after') or 1.0)
        except (TypeError, ValueError):
            wait = 1.0
        if not math.isfinite(wait) or wait <= 0:
            wait = 1.0                              # a 429 always waits
        every = bool(got.get('global')) or str(headers.get('X-RateLimit-Global', '')).lower() == 'true'
    elif headers.get('X-RateLimit-Remaining') == '0':
        try:
            wait = float(headers.get('X-RateLimit-Reset-After') or 0)
        except ValueError:
            wait = 0.0
    if math.isfinite(wait) and wait > 0:
        key = '' if every else url
        with _lock:
            _until[key] = max(_until.get(key, 0.0), _now() + min(wait, 600.0))


def _deliver(url, payload, files, on_error, on_ok, queued):
    def fail(why):
        STATS['failed'] += 1
        if on_error:
            on_error('webhook failed: ' + why)

    body, kind = _body(payload, files)
    tries = 0
    while True:
        with _lock:
            wait = max(_until.get(url, 0.0), _until.get('', 0.0)) - _now()
        if wait > 0:
            if _now() + wait - queued > MAX_WAIT_S:
                return fail('Discord asked MMacro to slow down')
            _sleep(wait)
        try:
            r = _open(urllib.request.Request(url, data=body, headers={'Content-Type': kind,
                                                                     'User-Agent': 'SolsBiomeLogger/1.0'}), timeout=30)
            _pause(url, r.headers)
            r.close()
            STATS['sent'] += 1
            multi_scope.sample('webhook', (_now() - queued) * 1000)
            if on_ok:
                on_ok()
            return
        except urllib.error.HTTPError as e:
            if e.code == 429:
                STATS['limited'] += 1
                _pause(url, e.headers, e.read())
                continue
            if e.code < 500 or tries >= 2:
                return fail('HTTP %d' % e.code)
        except TimeoutError:                        # Discord may have posted it: a resend could ping twice
            return fail('timed out')
        except Exception as e:
            if tries >= 2:
                return fail(type(e).__name__)
        tries += 1
        _sleep(2.0 * tries)


# ---------------------------------------------------------------- is it still there
def check(url):
    """ok, bad, unknown or other. Reads the webhook's details from Discord, so nothing is posted."""
    hook = HOOK.match(url)
    if not hook:
        return 'bad' if DISCORD.match(url) or not URL.fullmatch(url) else 'other'
    try:
        with _open(urllib.request.Request('https://discord.com/api/webhooks/%s/%s' % hook.groups(),
                                          headers={'User-Agent': 'SolsBiomeLogger/1.0'}), timeout=10) as r:
            return 'ok' if json.loads(r.read()).get('id') == hook[1] else 'unknown'
    except urllib.error.HTTPError as e:
        try:
            return 'bad' if json.loads(e.read()).get('code') in GONE else 'unknown'
        except Exception:
            return 'unknown'
    except Exception:                               # offline or an odd answer. Never log it: it can hold the link
        return 'unknown'


def health(url, every=60):
    """{state, text} at once. The check runs on a thread, again after `every` seconds."""
    url = clean(url)
    if not url:
        return {'state': '', 'text': ''}
    with _lock:
        got = _health.setdefault(url, ['checking', -1e9])
        due = _now() - got[1] >= (60 if got[0] == 'unknown' else every)
        if due:
            got[1] = _now()
        state = got[0]

    def run():
        got[0] = check(url)
    if due:
        try:
            threading.Thread(target=run, daemon=True).start()
        except RuntimeError:                        # no thread to spare: the next check tries again
            got[0] = state = 'unknown'
    return {'state': state, 'text': STATES[state]}


# ---------------------------------------------------------------- posts
def _post(app, url, title, desc, colour, area, fields=(), content='', thumb=''):
    m = M(app)
    embed = {'author': {'name': 'MMacro · %s' % area, 'url': m.INVITE}, 'title': title[:256], 'color': colour,
             'timestamp': m._timestamp()}
    files = {}
    if m.logo_png():
        files['logo.png'] = m.logo_png()
        embed['author']['icon_url'] = 'attachment://logo.png'
    if desc:
        embed['description'] = desc[:4000]
    if fields:
        embed['fields'] = [{'name': n, 'value': str(v)[:1024] or '-', 'inline': i} for n, v, i in fields]
    if thumb:
        embed['thumbnail'] = {'url': thumb}
    send(url, {'content': content, 'embeds': [embed]}, files,
         on_error=lambda why: m.note('multi', 'WARN hook_failed area=%s msg="%s"' % (area, why)))


def custom_biomes():
    v = game.load_settings().get('multi_biomes')
    return v if isinstance(v, dict) else {}


def biome_names(app):
    """Biomes offered in the per-webhook modes: the known ones and your own."""
    m = M(app)
    return [b for b in m.BIOME_COLOURS if b not in m.HALLOWEEN] + [b for b in custom_biomes() if b not in m.BIOME_COLOURS]


def account_names(app):
    return [M(app).MAIN_NAME] + [a.get('name') or str(a.get('user_id')) for a in list(app.alts)]


def _link(app, who, cfg):
    """An alt's own server link, else the main one."""
    own = [a.get('link') for a in list(app.alts) if a.get('name') in who and a.get('link')]
    return (own or [cfg.get('private_server') or ''])[0]


def mode_of(hook, name, rare):
    """off / post / ping for this biome on this webhook; unset = ping rare biomes, post the rest."""
    mode = hook.get('modes', {}).get(name)
    return mode if mode and not (rare and mode == 'off') else 'ping' if rare else 'post'    # rare ones are never off


def event(app, kind, name, server, data):
    """Handle one multi_scope event. Never raises."""
    try:
        _event(app, kind, name, server, data)
    except Exception as e:
        getattr(M(app), 'note', lambda tag, m: None)('multi', 'ERROR hooks_event_failed type=%s msg="%s"' % (type(e).__name__, e))


def _event(app, kind, name, server, data):
    if kind not in ('biome', 'merchant', 'player'):
        return
    m, cfg = M(app), game.load_settings()
    row = next((r for r in multi_scope.servers() if r['server'] == server), {})
    who = row.get('accounts', [])
    link = _link(app, who, cfg)
    if cfg.get('multi_hook_skip_unknown') and (not server or not link or str(name).isdigit()):
        return
    if kind == 'player':
        url = clean(cfg.get('multi_hook_players'))
        if url:
            with _lock:
                _players.setdefault(server, []).append(data)
                if len(_players[server]) > 1:
                    return
            t = threading.Timer(PLAYER_BATCH_S, _flush_players, (app, server, url))
            t.daemon = True
            t.start()
        return
    if not multi_scope.allow('hook-' + kind, data, server):
        return
    fields = [('Private server', m.server_field(link), True), ('Accounts', ', '.join(who) or name, True)]
    if kind == 'merchant':
        url = clean(cfg.get('multi_hook_merchant'))
        ping = m.merchant_ping(data)
        if url and ping is not None:
            _post(app, url, 'Merchant Arrived - %s' % data, 'Found <t:%d:R>' % m.utc_now(),
                  m.MERCHANT_COLOURS.get(data, m.EMBED_GOLD), 'Merchant', fields, ping)
        return
    if m.MAIN_NAME in who and getattr(m.questboard, 'IN_PUBLIC', False):
        return
    base = m.base_biome(data)
    own = custom_biomes().get(base, {})
    colour = int(own['colour'][1:], 16) if own.get('colour') else m.biome_colour(data)
    timer = own.get('timer') or m.CONCERTS.get(base)
    found = 'Found <t:%d:R>' % m.utc_now() + ('\nEnds <t:%d:R>' % (m.utc_now() + timer) if timer else '')
    rare = m.pings_everyone(data)
    for hook in cfg.get('multi_hooks') or []:
        mode = mode_of(hook, base, rare)
        if mode == 'off' or hook.get('off') or hook.get('accounts') and not set(hook['accounts']) & set(who):
            continue
        role = hook.get('roles', {}).get(base)
        ping = ('<@&%s>' % role if role else '@everyone') if mode == 'ping' else ''
        _post(app, clean(hook.get('url')), 'Biome Started - %s' % m.pretty(data), found, colour, 'Biome', fields,
              ping, own.get('thumb', ''))


def _flush_players(app, server, url):
    with _lock:
        names = _players.pop(server, [])
    if not names:
        return
    row = next((r for r in multi_scope.servers() if r['server'] == server), {})
    listing = '\n'.join('- ' + n for n in names)
    _post(app, url, 'Players joined - %s' % M(app).pretty(row.get('biome') or 'NORMAL'), listing[:3900],
          M(app).EMBED_INFO, 'Players', [('Server', (server or '?')[:8], True),
                                         ('Accounts', ', '.join(row.get('accounts', [])) or '-', True)])


# ---------------------------------------------------------------- hourly report
def report(app, now=None):
    alts = list(app.alts)
    running = len(multi_accounts.RUN)
    servers = len(multi_scope.servers())
    got = multi_scope.found(3600, now)
    b, mer = sum(got['biome'].values()), sum(got['merchant'].values())
    return ('Alts report: %d alt%s, %d open, in %d server%s. Last hour: %d biome%s, %d merchant%s.'
            % (len(alts), '' if len(alts) == 1 else 's', running, servers, '' if servers == 1 else 's',
               b, '' if b == 1 else 's', mer, '' if mer == 1 else 's'))


def send_report(app):
    cfg = game.load_settings()
    url = clean(cfg.get('multi_hook_report') or cfg.get('webhook_url'))
    if url:
        send(url, {'content': report(app)},
             on_error=lambda why: M(app).note('multi', 'WARN hook_failed area=Report msg="%s"' % why))
    return bool(url)


def _hourly(app, halt, say):
    while not halt.wait(REPORT_S):
        if game.load_settings().get('multi_hook_hourly'):
            say('hourly_report sent=%s' % str(send_report(app)).lower())


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    return [(_hourly, (app, halt, say))]


# ---------------------------------------------------------------- setting checks
def check_hooks(v):
    if not isinstance(v, list) or len(v) > 25:
        raise ValueError('At most 25 webhooks')
    for h in v:
        if not isinstance(h, dict) or set(h) - {'name', 'url', 'accounts', 'modes', 'roles', 'off'}:
            raise ValueError('a webhook has unknown parts')
        if not isinstance(h.get('url'), str) or not URL.fullmatch(clean(h['url'])):
            raise ValueError('each webhook needs a link that starts with https://')
        if not isinstance(h.get('name', ''), str) or len(h.get('name', '')) > 40:
            raise ValueError('names can be 40 characters at most')
        if not isinstance(h.get('off', False), bool):
            raise ValueError('off is true or false')
        acc = h.get('accounts', [])
        if not isinstance(acc, list) or len(acc) > 200 or not all(isinstance(a, str) for a in acc):
            raise ValueError('accounts needs a list of names')
        modes, roles = h.get('modes', {}), h.get('roles', {})
        if not isinstance(modes, dict) or not all(isinstance(k, str) and x in MODES for k, x in modes.items()):
            raise ValueError('biome modes are off, post or ping')
        if any(x == 'off' and k.replace(' ', '') in RARE for k, x in modes.items()):
            raise ValueError("Glitched, Dreamspace and Cyberspace can't be turned off")
        if not isinstance(roles, dict) or not all(isinstance(k, str) and isinstance(x, str) and ROLE.fullmatch(x)
                                                  for k, x in roles.items()):
            raise ValueError('to ping a role, type its role ID (only numbers)')


def check_biomes(v):
    if not isinstance(v, dict) or len(v) > 100:
        raise ValueError('At most 100 biomes')
    for k, b in v.items():
        if not k.strip() or len(k) > 40 or k != k.upper().strip():
            raise ValueError('biome names must be in capitals, 40 characters at most')
        if not isinstance(b, dict) or set(b) - {'colour', 'thumb', 'timer'}:
            raise ValueError('a biome has unknown parts')
        if b.get('colour') and not (isinstance(b['colour'], str) and HEX.fullmatch(b['colour'])):
            raise ValueError('the colour must look like #ff6a00')
        if b.get('thumb') and not (isinstance(b['thumb'], str) and URL.fullmatch(b['thumb'])):
            raise ValueError('the picture needs a link that starts with https://')
        t = b.get('timer', 0)
        if isinstance(t, bool) or not isinstance(t, int) or not 0 <= t <= 86400:
            raise ValueError('a biome can last one day at most')
