# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Several Roblox accounts at once: saved sign-ins, launch into one server, keep them running."""
import base64
import ctypes
import hashlib
import http.client
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes

import psutil

import game
import plat

PATH = os.path.join(game.APP_DIR, 'accounts.json')
UA = 'Roblox/WinInet'
PLAYER = 'robloxplayerbeta.exe' if plat.WIN else 'robloxplayer' if plat.MAC else 'sober'
STAGGER_S = 8.0          # between launches
RETRY_S = 60.0           # after a failed launch
POLL_S = 5.0
JOIN_S = 360.0           # open this long and never in the server: start it again
RUN = {}                 # user_id -> {'pid', 'log', 'pos', 'at', 'in'}: clients we launched
RESTARTS = {}            # user_id -> times keep() started it again, this macro run
RUN_PATH = os.path.join(game.APP_DIR, 'alts_running.json')     # RUN across macro restarts, no cookies
PAUSE_PATH = os.path.join(game.APP_DIR, 'alts_paused')         # there = alt manager paused, across restarts
PAUSED = os.path.exists(PAUSE_PATH)
STREAK = {}              # user_id -> restarts in a row without getting into the game (captcha-lock count)
KEPT = ('priority', 'last_once', 'bad', 'cap')     # per-account launch fields saved with the account
MARK = '796379'          # browsertrackerid start: our alt clients, for orphan cleanup
_mutex = None
SECRETS = os.path.join(plat.data_dir(), 'secrets')     # sign-ins where there is no keyring (not Windows)
ONE_ONLY = 'several Roblox at once is not available on this system: Sober runs one'
_launching = threading.Lock()


class _Blob(ctypes.Structure):
    _fields_ = [('n', wintypes.DWORD), ('p', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, enc):
    f = ctypes.windll.crypt32.CryptProtectData if enc else ctypes.windll.crypt32.CryptUnprotectData
    src, out = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))), _Blob()
    if not f(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):    # UI_FORBIDDEN
        raise OSError('Windows could not %s a saved sign-in' % ('lock' if enc else 'unlock'))
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        ctypes.windll.kernel32.LocalFree(out.p)


def _keyring(key, secret=None):
    """macOS Keychain or libsecret: keeps `secret` under key, or reads it back. None when it can't."""
    if plat.MAC:
        # ponytail: the sign-in is on security's command line for a moment, it takes it no other way
        cmd = ['security', 'find-generic-password', '-s', 'MMacro', '-a', key, '-w'] if secret is None else \
              ['security', 'add-generic-password', '-U', '-s', 'MMacro', '-a', key, '-w', secret]
        secret = None
    elif shutil.which('secret-tool'):
        cmd = ['secret-tool', 'lookup', 'app', 'MMacro', 'id', key] if secret is None else \
              ['secret-tool', 'store', '--label=MMacro sign-in', 'app', 'MMacro', 'id', key]
    else:
        return None
    try:
        r = subprocess.run(cmd, input=secret, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.rstrip('\n') if r.returncode == 0 else None


def _lock_posix(cookie):
    key = hashlib.sha256(cookie.encode()).hexdigest()[:32]
    if _keyring(key, cookie) is not None:
        return 'keyring:' + key
    # ponytail: no keyring here, so the sign-in sits in a file only this user can read
    os.makedirs(SECRETS, mode=0o700, exist_ok=True)
    with os.fdopen(os.open(os.path.join(SECRETS, key), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write(cookie)
    return 'file:' + key


def _unlock_posix(text):
    kind, _, key = (text or '').partition(':')
    if not re.fullmatch('[0-9a-f]{32}', key):
        return ''
    if kind == 'keyring':
        return _keyring(key) or ''
    try:
        with open(os.path.join(SECRETS, key)) as f:
            return f.read() if kind == 'file' else ''
    except OSError:
        return ''


def lock(cookie):
    if not plat.WIN:
        return _lock_posix(cookie)
    return 'dpapi:' + base64.b64encode(_dpapi(cookie.encode(), True)).decode()


def unlock(text):
    if not plat.WIN:
        return _unlock_posix(text)
    if not (text or '').startswith('dpapi:'):
        return ''            # never trust a plain one on disk
    try:
        return _dpapi(base64.b64decode(text[6:]), False).decode()
    except (OSError, ValueError):
        return ''            # other Windows user / PC: sign in again


def clean_cookie(value):
    """Raw .ROBLOSECURITY value from a pasted cookie, header or 'name=value; ...' line."""
    s = (value or '').strip()
    i = s.lower().find('roblosecurity=')
    if i != -1:
        s = s[i + len('roblosecurity='):]
    s = re.sub(r'\s+', '', s.split(';', 1)[0]).strip('"\'')
    return s if re.fullmatch(r'[!-~]+', s) else ''      # header-safe or nothing


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return []
    return [dict(r, cookie=unlock(r.get('cookie'))) for r in rows if isinstance(r, dict)]


def save(accounts):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    rows = [{'name': a.get('name', ''), 'user_id': str(a.get('user_id', '')), 'cookie': lock(a['cookie']) if a.get('cookie') else '',
             'main': bool(a.get('main')), 'on': bool(a.get('on', True)), **({'link': a['link']} if a.get('link') else {}),
             **({'window': 2} if a.get('window') == 2 else {}), **{k: a[k] for k in KEPT if a.get(k)}}
            for a in accounts if not a.get('lent')]         # lent ones are another Windows account's
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    os.replace(tmp, PATH)


def _http(url, cookie=None, body=None, csrf=''):
    """(status, headers, json or None, fresh cookie). Never puts the cookie in an error."""
    head = {'User-Agent': UA, 'Referer': 'https://www.roblox.com/', 'Accept': 'application/json'}
    if cookie:
        head['Cookie'] = '.ROBLOSECURITY=' + cookie
    if csrf:
        head['X-CSRF-TOKEN'] = csrf
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        head['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=head, method='GET' if data is None else 'POST')
    try:
        r = urllib.request.urlopen(req, timeout=15)
    except urllib.error.HTTPError as e:
        r = e
    except ValueError:                                     # bad header text: its message holds the cookie
        raise OSError('that sign-in has a bad character, add the account again') from None
    except (OSError, http.client.HTTPException) as e:
        raise OSError('Roblox did not answer (%s)' % type(e).__name__) from None
    with r:
        try:
            raw = r.read()
        except (OSError, http.client.HTTPException) as e:      # cut-off answer: not OSError, would end keep()
            raise OSError('Roblox did not answer (%s)' % type(e).__name__) from None
        fresh = cookie
        for c in r.headers.get_all('Set-Cookie') or []:
            if c.lower().startswith('.roblosecurity='):
                fresh = clean_cookie(c) or cookie
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = None
        return r.status, r.headers, parsed, fresh


def _post_csrf(url, cookie, body=None):
    """POST, redoing it once with the token a 403 hands back."""
    status, head, data, cookie = _http(url, cookie, {} if body is None else body)
    if status == 403 and head.get('x-csrf-token'):
        status, head, data, cookie = _http(url, cookie, {} if body is None else body, csrf=head['x-csrf-token'])
    return status, head, data, cookie


def whoami(cookie):
    status, _, data, _ = _http('https://users.roblox.com/v1/users/authenticated', cookie)
    if status != 200 or not data or 'id' not in data:
        raise ValueError('that sign-in was refused (HTTP %s)' % status)
    return str(data['id']), data.get('name') or str(data['id'])


def add(cookie):
    """Save an account from its .ROBLOSECURITY cookie; same user = cookie replaced."""
    cookie = clean_cookie(cookie)
    if not cookie:
        raise ValueError('no cookie given')
    uid, name = whoami(cookie)
    accounts = [a for a in load() if a.get('user_id') != uid]
    acct = {'name': name, 'user_id': uid, 'cookie': cookie, 'main': not any(a.get('main') for a in accounts), 'on': True}
    save(accounts + [acct])
    return acct


def remove(user_id):
    accounts = [a for a in load() if a.get('user_id') != str(user_id)]
    if accounts and not any(a.get('main') for a in accounts):
        accounts[0]['main'] = True
    save(accounts)
    return accounts


def import_ram(port=7963, password=''):
    """Pull accounts from Roblox Account Manager's local web server (needs 'Allow GetCookie'). Returns how many."""
    url = 'http://127.0.0.1:%d/GetAccountsJson?IncludeCookies=true' % int(port)
    if password:
        url += '&Password=' + urllib.parse.quote(password)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'MMacro'}), timeout=15) as r:
            rows = json.loads(r.read() or b'[]')
    except (OSError, ValueError):
        raise OSError('Roblox Account Manager did not answer on port %d (is its web server on?)' % int(port)) from None
    accounts = load()
    have = {a['user_id']: a for a in accounts}
    n = 0
    for row in rows if isinstance(rows, list) else []:
        uid, cookie = str(row.get('UserID') or ''), clean_cookie(row.get('Cookie'))
        if not uid or not cookie:
            continue
        if uid in have:
            have[uid]['cookie'] = cookie
        else:
            accounts.append({'name': row.get('Username') or uid, 'user_id': uid, 'cookie': cookie,
                             'main': not any(a.get('main') for a in accounts), 'on': True})
        n += 1
    save(accounts)
    return n


def hold_mutex():
    """Hold Roblox's one-client lock so more clients can open. Call before the first client starts."""
    global _mutex
    if not plat.WIN:
        return plat.MAC             # macOS opens another with `open -n`
    if not _mutex:
        _mutex = ctypes.windll.kernel32.CreateMutexW(None, True, 'ROBLOX_singletonEvent') or None
    return bool(_mutex)


def target(link_or_place, cookie=None):
    """(place_id, link_code or '') from a game / private / share link or a bare place id."""
    s = str(link_or_place or '').strip()
    if s.isdigit():
        return s, ''
    deep = game.deeplink(game.tidy_link(s)) or ''
    m = re.search(r'placeId=(\d+)(?:&linkCode=(\w+))?', deep)
    if m:
        return m.group(1), m.group(2) or ''
    m = re.search(r'share_links\?code=(\w+)', deep)
    if not m:
        raise ValueError('not a Roblox game or private server link')
    if not cookie:
        raise ValueError('a share link needs a signed-in account to open')
    status, _, data, _ = _post_csrf('https://apis.roblox.com/sharelinks/v1/resolve-link', cookie,
                                    {'linkId': m.group(1), 'linkType': 'Server'})
    invite = (data or {}).get('privateServerInviteData') or {}
    if status != 200 or not invite.get('linkCode'):
        raise ValueError('that share link could not be opened (HTTP %s)' % status)
    return str(invite.get('placeId')), invite['linkCode']


class Refused(ValueError):
    """Roblox turned the saved sign-in down: the cookie is bad."""


def ticket(account):
    """One-use sign-in ticket. Saves a cookie Roblox rotates into account['cookie']."""
    status, head, _, fresh = _post_csrf('https://auth.roblox.com/v1/authentication-ticket', account['cookie'])
    account['cookie'] = fresh
    t = head.get('rbx-authentication-ticket')
    if not t:
        raise (Refused if status == 401 else ValueError)('%s: sign-in refused (HTTP %s), add the account again' % (account.get('name'), status))
    return t


def player_uri(tick, place, code='', job=''):
    req = ('RequestPrivateGame&placeId=%s&linkCode=%s' % (place, code) if code else
           'RequestGameJob&placeId=%s&gameId=%s' % (place, job) if job else 'RequestGame&placeId=%s' % place)
    return ('roblox-player:1+launchmode:play+gameinfo:%s+launchtime:%d+browsertrackerid:%s%06d'
            '+placelauncherurl:https://assetgame.roblox.com/game/PlaceLauncher.ashx?request=%s'
            '+robloxLocale:en_us+gameLocale:en_us') % (tick, time.time() * 1000, MARK, random.randint(0, 999999), req)


def _players():
    out = {}
    for p in game.roblox_processes():
        try:
            if p.name().lower() == PLAYER:
                out[p.pid] = p.create_time()
        except psutil.Error:
            continue
    return out


def _ours(pid, mark):
    try:
        return mark in ' '.join(psutil.Process(pid).cmdline())
    except psutil.Error:
        return False


def _new_pid(before, t0, mark, wait=60.0, stable=3.0):
    """New client pid that lives `stable` s (the first one can hand off to a second).
    Prefers one with `mark` in its command line: the main's client may restart at the same time."""
    end, pick, since = time.monotonic() + wait, None, 0.0
    while time.monotonic() < end:
        now = _players()
        if pick not in now:
            fresh = [p for p, ct in now.items() if p not in before and ct >= t0 - 2]
            fresh = [p for p in fresh if _ours(p, mark)] or fresh
            pick, since = (max(fresh, key=now.get), time.monotonic()) if fresh else (None, 0.0)
        elif time.monotonic() - since >= stable:
            return pick
        time.sleep(0.5)
    return pick if pick in _players() else None


def save_run():
    try:
        tmp = RUN_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({uid: dict(r) for uid, r in list(RUN.items())}, f)
        os.replace(tmp, RUN_PATH)
    except OSError:
        pass


def restore_run():
    """Clients a previous macro run launched that still live (same pid and start time)."""
    try:
        with open(RUN_PATH, encoding='utf-8') as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return
    for uid, r in (rows.items() if isinstance(rows, dict) else ()):
        try:
            p = psutil.Process(int(r['pid']))
            if p.name().lower() == PLAYER and abs(p.create_time() - float(r['at'])) <= 1 and game.mine(p.pid):
                RUN[str(uid)] = {'pid': int(r['pid']), 'log': r.get('log'), 'pos': int(r.get('pos') or 0), 'at': float(r['at']),
                                 'in': bool(r.get('in', True))}
        except (psutil.Error, KeyError, TypeError, ValueError, AttributeError):
            continue


def claim_log(t0):
    """Client log born nearest after t0 (client start) that no other account has; never a later one (the main's)."""
    taken = {r.get('log') for r in RUN.values()}
    near = [(game._stat(p, 'st_ctime') - t0, p) for p in game.player_logs() if p not in taken]
    near = [n for n in near if 0 <= n[0] <= 120]       # born before t0 = another client's
    return min(near)[1] if near else None


def launch(account, link_or_place, job=''):
    """Start a client signed in as `account` in that server. Returns its pid (also kept in RUN).
    One at a time: a keeper from a run just stopped may still be launching the same account."""
    with _launching:
        uid = str(account['user_id'])
        if uid in RUN:
            return RUN[uid]['pid']
        return _launch(account, link_or_place, uid, job)


BLOCKED = ('a Roblox opened before MMacro is in the way, so only one can open at a time: use Fix next to '
           'Multi-instance on the Accounts page, then start the alts again')


def where(e):
    """'file:line function' where an error came from: never its text, which may hold a ticket."""
    tb = traceback.extract_tb(e.__traceback__)
    return '%s:%d %s' % (os.path.basename(tb[-1].filename), tb[-1].lineno, tb[-1].name) if tb else '?'


def _launch(account, link_or_place, uid, job=''):
    if plat.LINUX:
        raise OSError(ONE_ONLY)
    if not hold_mutex():                # a new client would close the one before it
        raise OSError(BLOCKED)
    place, code = target(link_or_place, account.get('cookie'))
    uri = player_uri(ticket(account), place, code, job)
    before, t0 = set(_players()), time.time()
    mark = 'browsertrackerid:' + uri.split('browsertrackerid:')[1].split('+')[0]
    try:
        if plat.WIN:
            os.startfile(uri)
        else:
            subprocess.run(['open', '-n', uri], check=True, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise OSError('Roblox is not installed or would not start') from None     # the error text holds the ticket
    pid = _new_pid(before, t0, mark)    # ponytail: ignores halt, stopping mid-wait would leave an untracked client
    if not pid:
        raise OSError('%s: no Roblox window came up' % account.get('name'))
    at = _players().get(pid, t0)        # lost() and kill() check this to spot a reused pid
    RUN[uid] = {'pid': pid, 'log': claim_log(at), 'pos': 0, 'at': at, 'in': False}
    save_run()
    return pid


def account_of(pid):
    return next((uid for uid, r in RUN.items() if r['pid'] == pid), None)


MAIN = {'uid': None}                # the account the main Roblox joined as, from its log
_JOIN_USER = re.compile(rb'game_join_loadtime.*?userid:(\d+)')
_users = {}                         # log path -> [bytes read, user id]


def log_user(path):
    """The account a client log last joined as, or None. Reads only new lines."""
    if not path:
        return None
    seen = _users.setdefault(path, [0, None])
    start = max(0, seen[0] - 300)                   # a join line cut by the last read
    try:
        with open(path, 'rb') as f:
            f.seek(start)
            data = f.read()
    except OSError:
        return seen[1]
    seen[0] = start + len(data)
    ids = _JOIN_USER.findall(data)
    if ids:
        seen[1] = ids[-1].decode()
    return seen[1]


def lost(run, join_s=None):
    """Why this client needs starting again, or None. Also notes its server, main menu time and last log line."""
    try:
        p = psutil.Process(run['pid'])
        if p.name().lower() != PLAYER or abs(p.create_time() - run['at']) > 1:
            return 'closed'
    except psutil.Error:
        return 'closed'
    now = time.time()
    stuck = None if run.get('in', True) or now - run['at'] < (JOIN_S if join_s is None else join_s) else 'never got into the server'
    if not run.get('log'):
        run['log'] = claim_log(run['at'])
        if run['log']:
            save_run()
        return stuck
    try:
        with open(run['log'], 'rb') as f:
            f.seek(run['pos'])
            data = f.read()
            data = data[:data.rfind(b'\n') + 1]        # a half-written last line waits for the next read
            run['pos'] += len(data)
    except OSError:
        return stuck
    if data:
        run['seen'] = now
    for line in data.decode('utf-8', 'replace').splitlines():
        if game.RPC_MARKER in line:
            run['rpc'] = now
            if game.aura_from_line(line) is not None:
                run['menu'], run['play'] = 0, True
            elif 'In Main Menu' in line:
                run['menu'] = run.get('menu') or now
            continue
        m = JOB.search(line)
        if m:
            run['job'] = m.group(1).lower()
        if game.GAME_OUTPUT in line:
            continue
        if any(k in line for k in game.LOST):
            return 'disconnected'
        if not run.get('in', True) and any(k in line for k in game.JOINED):
            run['in'], run['in_at'], stuck = True, now, None
            save_run()
    return stuck


JOB = re.compile(r"Joining game '([0-9a-fA-F-]+)'")


def stale(run, cfg, now=None):
    """Idle or stuck by the user's limits (0 = off), or None."""
    now, num = time.time() if now is None else now, lambda k: float(cfg.get(k) or 0)
    if num('multi_offline_s') and now - max(run['at'], run.get('seen', 0)) >= num('multi_offline_s'):
        return 'log quiet for %d s' % num('multi_offline_s')
    if num('multi_inactive_s') and run.get('in', True) and not run.get('rpc') and \
            now - run.get('in_at', run['at']) >= num('multi_inactive_s'):
        return 'no game status for %d s' % num('multi_inactive_s')
    if num('multi_menu_min') and run.get('menu') and now - run['menu'] >= num('multi_menu_min') * 60:
        return 'sat in the main menu %g min' % num('multi_menu_min')
    return None


CAP_WHY = ('never got into the server', 'no game status')     # count toward the captcha-lock flag


def public(link):
    """A public game (any server), not a private one."""
    s = str(link or '').strip()
    return s.isdigit() or not re.search(r'linkCode=|share_links', game.deeplink(game.tidy_link(s)) or 'linkCode=')


def prio(a):
    try:
        return max(-3, min(3, int(a.get('priority') or 0)))
    except (TypeError, ValueError):
        return 0


def order(accounts):
    """Launch order: main, then priority +3..-3, 'last once' ones at the end; list order breaks ties."""
    return sorted(accounts, key=lambda a: (not a.get('main'), bool(a.get('last_once')), -prio(a)))


def set_paused(on):
    global PAUSED
    PAUSED = bool(on)
    try:
        if PAUSED:
            open(PAUSE_PATH, 'w').close()
        elif os.path.exists(PAUSE_PATH):
            os.remove(PAUSE_PATH)
    except OSError:
        pass


def _nap(halt, s):
    end = time.monotonic() + s
    while not halt() and time.monotonic() < end:
        time.sleep(0.5)


def kill(uid):
    run = RUN.pop(uid, None)
    if run:
        save_run()
        try:
            p = psutil.Process(run['pid'])
            if abs(p.create_time() - run['at']) <= 1:     # same client, not a new one on a reused pid
                p.kill()
        except psutil.Error:
            pass


def keep(accounts, link, halt, say=print, limit=4, stagger=None, spares=False, max_age_h=0, exempt=set,
         main_id=lambda: None):
    """Thread body: keep every 'on' account in a server, main first, at most `limit` clients.
    spares: a running one keeps its place; one that won't start hands its place to the next, which joins that alt's server.
    max_age_h: restart a client open this many hours (0 = never).
    main_id(): the account the main Roblox is signed in to; never an alt (it would kick the main)."""
    failed, over, rest, hand, first = {}, set(), set(), [], True
    told = set()
    stagger = STAGGER_S if stagger is None else stagger
    hold_mutex()
    while not halt():
        if PAUSED:
            _nap(halt, POLL_S)
            continue
        cfg = game.load_settings()
        on = order([a for a in accounts if a.get('on') and a.get('cookie') and not (a.get('bad') or a.get('cap') or a.get('away'))])
        by = {str(a['user_id']): a for a in accounts}
        mid = MAIN['uid'] = main_id()
        if mid in by:
            on = [a for a in on if str(a['user_id']) != mid]
            if mid not in told:
                told.add(mid)
                say('%s is the account your main Roblox is signed in to, so it is not started as an alt. Remove it '
                    'from Alts, or sign Roblox in to another account for your main' % by[mid].get('name', mid))
            if mid in RUN:
                kill(mid)

        def pick():
            pool, now = on, time.time()
            if spares:
                pool = sorted((a for a in on if now >= failed.get(str(a['user_id']), 0)),
                              key=lambda a: (str(a['user_id']) not in RUN, str(a['user_id']) in rest))
            ids, free = [str(a['user_id']) for a in pool], exempt()       # 'no window limit' alts always start
            return [u for u in ids if u in free] + [u for u in ids if u not in free][:max(0, int(limit))]
        want, servers = pick(), {}
        for uid in list(RUN):
            run, a = RUN.get(uid), by.get(uid, {})
            if run is None:                 # closed meanwhile: started again on the next pass
                continue
            name = a.get('name', uid)
            why = (run.pop('gone', None) or lost(run, cfg.get('multi_join_s', JOIN_S))) if uid in want else 'not wanted'
            why = why or stale(run, cfg)
            if not why and max_age_h and time.time() - run['at'] >= max_age_h * 3600:
                why = 'ran %g h' % max_age_h
            job = run.get('job')
            if not why and job and cfg.get('multi_one_server') and public(a.get('link') or link):
                if job in servers:
                    why = 'shared a public server with %s' % servers[job]
                servers.setdefault(job, name)
            if run.get('play'):
                STREAK.pop(uid, None)
            if why:
                if why != 'not wanted':
                    RESTARTS[uid] = RESTARTS.get(uid, 0) + 1
                    say('%s %s, starting it again' % (name, why))
                    if why.startswith(CAP_WHY) and a:
                        _strike(a, cfg, accounts, say)
                    if spares:          # a spare takes its place, in its server
                        rest.add(uid)
                        hand.append((uid, a.get('link') or link, job if public(a.get('link') or link) else ''))
                kill(uid)
        if spares and hand:
            want = pick()           # the restarted ones go behind the spares
        left_out = {a['name'] for a in on if str(a['user_id']) not in want}
        if left_out - over:
            say('%s %s' % (', '.join(sorted(left_out - over)),
                           'waiting as spares' if spares else 'not started: the window limit is %d' % int(limit)))
        over = left_out
        for a in on:
            uid = str(a['user_id'])
            if halt() or uid not in want or uid in RUN or a.get('cap') or time.time() < failed.get(uid, 0):
                continue
            if first and cfg.get('multi_first_s'):
                _nap(halt, float(cfg['multi_first_s']))
                if halt():
                    break
            first = False
            old, lk, job = a['cookie'], a.get('link') or link, ''
            took = next((h for h in hand if h[0] != uid), None)
            if took:
                hand.remove(took)
                _, lk, job = took
            try:
                say('Starting %s' % a['name'] + (' in its server' if took else ''))
                launch(a, lk, job) if job else launch(a, lk)
                failed.pop(uid, None)
                rest.discard(uid)
                if a.pop('last_once', None):
                    save(accounts)
            except Refused as e:
                say(str(e))
                a['bad'] = True
                save(accounts)
                say('%s flagged: bad sign-in. Add the account again, then clear the flag' % a['name'])
            except (OSError, ValueError) as e:
                say(str(e))
                failed[uid] = time.time() + RETRY_S
            except Exception as e:                      # type only: the text may hold a ticket
                say('%s: could not start (%s at %s)' % (a['name'], type(e).__name__, where(e)))
                failed[uid] = time.time() + RETRY_S
            if a['cookie'] != old:
                try:
                    save(accounts)
                except OSError:
                    say('%s: new sign-in not saved' % a['name'])
            gate(uid, cfg, halt)
            _nap(halt, stagger)
        hand.clear()                # unused: no spare was free
        _nap(halt, POLL_S)


def gate(uid, cfg, halt):
    """Wait for this alt's log to show it joined before the next launch (multi_gate, up to multi_gate_s)."""
    if not cfg.get('multi_gate', True):
        return
    end = time.monotonic() + float(cfg.get('multi_gate_s') or 120)
    while uid in RUN and not RUN[uid].get('in', True) and time.monotonic() < end and not halt():
        why = lost(RUN[uid], cfg.get('multi_join_s', JOIN_S))
        if why:
            RUN[uid]['gone'] = why          # keep() acts on it next
            return
        time.sleep(1.0)


def _strike(a, cfg, accounts, say):
    """One more start in a row that never got into the game: at the limit the account is flagged."""
    uid, limit = str(a['user_id']), int(cfg.get('multi_cap_limit', 3) or 0)
    STREAK[uid] = STREAK.get(uid, 0) + 1
    if limit and STREAK[uid] >= limit:
        STREAK.pop(uid)
        a['cap'] = True
        save(accounts)
        say('%s flagged: did not get in %d times in a row, it may need a captcha. Sign in to it in a browser, '
            'then clear the flag' % (a['name'], limit))


restore_run()
