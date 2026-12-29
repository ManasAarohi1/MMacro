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

try:
    import msvcrt
except ImportError:             # not Windows
    import fcntl
    msvcrt = None

PATH = os.path.join(game.APP_DIR, 'accounts.json')
UA = 'Roblox/WinInet'
PLAYER = 'robloxplayerbeta.exe' if plat.WIN else 'robloxplayer' if plat.MAC else 'sober'
STAGGER_S = 8.0          # between launches
RETRY_S = 60.0           # after a failed launch
POLL_S = 5.0
GATE_S = 45.0            # wait for an alt to join before the next one
JOIN_S = 360.0           # open this long and never in the server: start it again
RUN = {}                 # user_id -> {'pid', 'log', 'pos', 'at', 'in'}: clients we launched
RESTARTS = {}            # user_id -> times keep() started it again, this macro run
RUN_PATH = os.path.join(game.APP_DIR, 'alts_running.json')     # RUN across macro restarts, no cookies
PAUSE_PATH = os.path.join(game.APP_DIR, 'alts_paused')         # there = alt manager paused, across restarts
PAUSED = os.path.exists(PAUSE_PATH)
MAIN_PATH = os.path.join(game.APP_DIR, 'alts_main')            # the main's user id, as last seen
STREAK = {}              # user_id -> restarts in a row without getting into the game (captcha-lock count)
RETRY = {}               # user_id -> when a failed start is tried again
HELD = set()             # user ids closed by hand this run: left closed until started by hand
FIRST = []               # user ids started by hand this run: they open before the others
KEEPING = False          # a keep() loop is running
CLOSES = 0               # goes up when every alt is closed: a start still going then is closed too
NOTE = {}                # user_id -> {'code', 'text', 'until'}: why an enabled alt is not open
LAST = {}                # user_id -> (when, why) keep() last started it again
READ = {}                # id(account in the live list) -> (it, its fields as last read or saved), see save()
KEPT = ('priority', 'last_once', 'bad', 'cap')     # per-account launch fields saved with the account
MARK = '796379'          # browsertrackerid start: our alt clients, for orphan cleanup
_mutex = None


class _Lock:
    """Around load, change and save of accounts.json: one thread and one MMacro at a time (the Background window has
    its own MMacro on the same file)."""

    def __init__(self):
        self.own, self.deep, self.f = threading.RLock(), 0, None

    def __enter__(self):
        self.own.acquire()
        self.deep += 1
        if self.deep == 1:
            end = time.monotonic() + 3
            try:
                self.f = open(PATH + '.lock', 'a+b')
                while not self._take():
                    if time.monotonic() > end:              # hung there: save anyway
                        break
                    time.sleep(0.02)
            except OSError:                                 # no folder yet
                pass

    def _take(self):
        try:
            if msvcrt:
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def __exit__(self, *_):
        if self.deep == 1 and self.f:
            try:
                if msvcrt:
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:                                 # never got it
                pass
            self.f.close()                                  # lets go of it too
            self.f = None
        self.deep -= 1
        self.own.release()


LOCK = _Lock()
SECRETS = os.path.join(plat.data_dir(), 'secrets')     # sign-ins where there is no keyring (not Windows)
ONE_ONLY = 'Multi Macro does not work on Linux yet, because only one Roblox can be open'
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
        if secret is not None:      # `security` takes a sign-in only on its command line, which other accounts can read
            return None             # so new ones go in the file below; ones kept before are still read
        cmd = ['security', 'find-generic-password', '-s', 'MMacro', '-a', key, '-w']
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


def _again(fn):
    """A file another program holds for a moment (antivirus): a few tries, then the error."""
    for left in range(9, -1, -1):
        try:
            return fn()
        except FileNotFoundError:
            raise
        except OSError:
            if not left:
                raise
            time.sleep(0.05)


def load():
    """The saved accounts. OSError when the file can't be read now: never an empty list, a save after it would wipe them."""
    def read():
        with open(PATH, encoding='utf-8') as f:
            return f.read()
    try:
        rows = json.loads(_again(read))
    except FileNotFoundError:
        return []
    except ValueError:                      # broken for good: kept aside, there are backups too
        os.replace(PATH, PATH + '.broken')
        return []
    return [dict(r, cookie=unlock(r.get('cookie'))) for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _fields(a):
    return {k: a.get(k) for k in ('name', 'cookie', 'main', 'on', 'link', 'window') + KEPT}


def _merged(accounts):
    """The live list as it should be saved: what another MMacro changed in the file since refresh() stays, except the
    fields changed here too. A list just loaded goes as it is."""
    if not any(id(a) in READ for a in accounts):
        return accounts
    disk, out = {str(r.get('user_id')): r for r in load()}, []
    if not disk:                                    # not readable now: better an old list than none
        return accounts
    for a in accounts:
        was, now = READ.get(id(a), (a, None))[1], disk.pop(str(a.get('user_id')), None)
        if was is None or a.get('lent'):
            out.append(a)
        elif now is not None:                       # else removed there
            out.append(dict(now, **{k: v for k, v in _fields(a).items() if v != was[k]}))
    return out + list(disk.values())                # added there


def save(accounts):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with LOCK:
        _save(_merged(accounts))
        for a in accounts:
            if id(a) in READ:
                READ[id(a)] = a, _fields(a)


def _save(accounts):
    rows = [{'name': a.get('name', ''), 'user_id': str(a.get('user_id', '')), 'cookie': lock(a['cookie']) if a.get('cookie') else '',
             'main': bool(a.get('main')), 'on': bool(a.get('on', True)), **({'link': a['link']} if a.get('link') else {}),
             **({'window': 2} if a.get('window') == 2 else {}), **{k: a[k] for k in KEPT if a.get(k)}}
            for a in accounts if not a.get('lent')]         # lent ones are another Windows account's
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    _again(lambda: os.replace(tmp, PATH))


def refresh(accounts):
    """The saved accounts into this list. Dicts already in it stay the same ones: keep() and launch() hold them."""
    with LOCK:
        have, rows = {str(a.get('user_id')): a for a in accounts if not a.get('lent')}, []
        try:
            saved = load()
        except OSError:                     # the list stays as it is
            return
        for new in saved:
            a = have.get(str(new.get('user_id')), new)
            a.update(new, main=False)
            for k in set(a) - set(new) - {'away', 'main'}:
                del a[k]
            rows.append(a)
        accounts[:] = rows + [a for a in accounts if a.get('lent')]
        READ.clear()
        READ.update({id(a): (a, _fields(a)) for a in rows})


def store(a, **kw):
    """Change one account, live and on disk, and nothing else in the file. False if it could not be saved."""
    with LOCK:
        a.update(kw)
        if a.get('lent'):
            return True
        try:
            rows = load()
        except OSError:
            return False
        for row in rows:
            if str(row.get('user_id')) == str(a.get('user_id')):
                row.update(kw)
                try:
                    save(rows)
                except OSError:
                    return False
                if id(a) in READ:
                    READ[id(a)][1].update(kw)
        return True


def clear_flags(uid, accounts=()):
    """No more flags, strikes or retry wait: in `accounts` (the live list) and on disk."""
    uid = str(uid)
    with LOCK:
        rows = load()
        for a in [*accounts, *rows]:
            if str(a.get('user_id')) == uid:
                unflag(a)
        save(rows)


def unflag(a):
    a.pop('bad', None), a.pop('cap', None)
    STREAK.pop(str(a.get('user_id')), None), RETRY.pop(str(a.get('user_id')), None)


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
        raise OSError('that sign-in does not work. Add the account again') from None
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
        raise ValueError('Roblox did not accept that sign-in (HTTP %s)' % status)
    return str(data['id']), data.get('name') or str(data['id'])


def add(cookie):
    """Save an account from its .ROBLOSECURITY cookie; same user = new cookie, the rest of its settings stay."""
    cookie = clean_cookie(cookie)
    if not cookie:
        raise ValueError('paste a cookie first')
    uid, name = whoami(cookie)
    with LOCK:
        accounts = load()
        acct = next((a for a in accounts if a.get('user_id') == uid), None)
        if acct:
            acct.update(name=name, cookie=cookie)
        else:
            acct = {'name': name, 'user_id': uid, 'cookie': cookie, 'main': False, 'on': True}
            accounts.append(acct)
            HELD.discard(uid)
        unflag(acct)
        save(accounts)
    return acct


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
        raise ValueError('that is not a Roblox game link or private server link')
    if not cookie:
        raise ValueError('that share link only works with a signed-in account')
    status, _, data, _ = _post_csrf('https://apis.roblox.com/sharelinks/v1/resolve-link', cookie,
                                    {'linkId': m.group(1), 'linkType': 'Server'})
    invite = (data or {}).get('privateServerInviteData') or {}
    if status != 200 or not invite.get('linkCode'):
        raise ValueError('could not open that share link (HTTP %s)' % status)
    return str(invite.get('placeId')), invite['linkCode']


class Refused(ValueError):
    """Roblox turned the saved sign-in down: the cookie is bad."""


class Closed(ValueError):
    """Closed by hand while it was starting."""


def ticket(account):
    """One-use sign-in ticket. Saves a cookie Roblox rotates into account['cookie']."""
    sent = account['cookie']
    status, head, _, fresh = _post_csrf('https://auth.roblox.com/v1/authentication-ticket', sent)
    with LOCK:
        if fresh != sent and account['cookie'] == sent:     # not when a new sign-in was added meanwhile
            store(account, cookie=fresh)
    t = head.get('rbx-authentication-ticket')
    if t:
        return t
    if status == 401:
        raise Refused('%s: signed out by Roblox. Sign in to it again' % account.get('name'))
    raise ValueError('%s: %s (HTTP %s)' % (account.get('name'), 'Roblox is busy' if status == 429 or status >= 500 else
                                           'Roblox did not let it sign in', status))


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
        fresh = [p for p, ct in now.items() if p not in before and ct >= t0 - 2]
        ours = [p for p in fresh if _ours(p, mark)]
        fresh = ours or fresh
        if pick not in now or ours and pick not in ours:
            pick, since = (max(fresh, key=now.get), time.monotonic()) if fresh else (None, 0.0)
        elif time.monotonic() - since >= stable:
            return pick
        time.sleep(0.5)
    return pick if pick in _players() else None


OLD_LOGS = []           # logs of alt clients that closed: never to be taken for the main's


def _gone(run):
    log = run.get('log')
    if log and log not in OLD_LOGS:
        OLD_LOGS.append(log)


def save_run():
    try:
        tmp = RUN_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({**{uid: dict(r) for uid, r in list(RUN.items())}, 'old_logs': OLD_LOGS[-50:]}, f)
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
    if not isinstance(rows, dict):
        return
    old = rows.pop('old_logs', None)
    OLD_LOGS.extend(p for p in (old if isinstance(old, list) else ()) if isinstance(p, str))
    for uid, r in rows.items():
        if isinstance(r, dict) and isinstance(r.get('log'), str):
            OLD_LOGS.append(r['log'])               # an open one's own log too: it is in RUN as well
        try:
            p = psutil.Process(int(r['pid']))
            if p.name().lower() == PLAYER and abs(p.create_time() - float(r['at'])) <= 1 and game.mine(p.pid):
                RUN[str(uid)] = {'pid': int(r['pid']), 'log': r.get('log'), 'pos': int(r.get('pos') or 0), 'at': float(r['at']),
                                 'in': bool(r.get('in', True)), 'play': bool(r.get('play'))}
        except (psutil.Error, KeyError, TypeError, ValueError, AttributeError):
            continue


def claim_log(t0):
    """Client log born nearest after t0 (client start) that no other account has; never a later one (the main's)."""
    taken = {r.get('log') for r in list(RUN.values())}
    near = [(game._stat(p, 'st_ctime') - t0, p) for p in game.player_logs() if p not in taken]
    near = [n for n in near if 0 <= n[0] <= 120]       # born before t0 = another client's
    return min(near)[1] if near else None


def launch(account, link_or_place, job=''):
    """Start a client signed in as `account` in that server. Returns its pid (also kept in RUN).
    One at a time: a keeper from a run just stopped may still be launching the same account."""
    uid, closes = str(account['user_id']), CLOSES
    closed = lambda: CLOSES != closes or uid in HELD or opening()
    with _launching:
        run = RUN.get(uid)
        if run and game._same_client(run) and not run.get('gone'):
            return run['pid']
        kill(uid)                       # closed or dropped out since the last look
        not_main(account)
        if closed():                    # while it waited for the one before
            raise Closed('%s: closed before it started' % account.get('name'))
        try:
            pid = _launch(account, link_or_place, uid, job)
        except OSError:
            if not closed():
                raise
        if closed():
            kill(uid)
            raise Closed('%s: closed while it was starting' % account.get('name'))
        return pid


def last_main():
    """The main's user id as last seen, or None. Read from disk: another MMacro (Background mode) may have seen it."""
    try:
        with open(MAIN_PATH, encoding='utf-8') as f:
            MAIN['uid'] = f.read().strip() or MAIN['uid']
    except (OSError, ValueError):
        pass
    return MAIN['uid']


def set_main(uid):
    if uid and uid != MAIN['uid']:
        MAIN['uid'] = uid
        try:
            with open(MAIN_PATH, 'w', encoding='utf-8') as f:
                f.write(uid)
        except OSError:
            pass


def main_now():
    """The account your own Roblox (no alt's) is in the game as right now, from its log, or None."""
    if game.roblox_gone():
        return None
    players, logs = _players(), game.player_logs()
    starts = [ct for pid, ct in players.items() if not _ours(pid, 'browsertrackerid:' + MARK)]  # not an alt we lost track of
    if not players and (w := game.roblox_window()):         # the Microsoft Store Roblox has another file name
        logs = [p for p in logs if 'ROBLOXCORPORATION' in p]
        try:
            starts = [psutil.Process(w.pid).create_time()]
        except psutil.Error:
            pass
    for path in logs if starts else ():
        if game._stat(path, 'st_ctime') >= min(starts) - 2 and (uid := log_user(path)):     # older: from before it opened
            return None if uid in RUN and not RUN[uid].get('log') else uid      # that alt's own log, not known as its yet
    return None


# Roblox keeps one sign-in per Windows user, and an alt's can replace it: the main would come back as that alt
LOGIN_DIR = os.path.join(os.getenv('LOCALAPPDATA') or os.path.expanduser('~'), 'Roblox', 'LocalStorage')
LOGIN_FILES = ('RobloxCookies.dat', 'appStorage.json')
LOGIN_COPY = os.path.join(game.APP_DIR, 'main_login')   # locked to this Windows user by Roblox, as the originals
LOGIN_OPENED = os.path.join(LOGIN_COPY, 'opened.json')  # alts opened since the copy: only their sign-in is replaced


def saved_user(folder=None):
    """The user id Roblox is signed in as, or None."""
    def read():
        with open(os.path.join(folder or LOGIN_DIR, LOGIN_FILES[1]), encoding='utf-8') as f:
            return json.load(f)
    try:
        return str(_again(read).get('UserId') or '') or None
    except (OSError, ValueError, AttributeError):
        return None


def _copy_login(src, dst):
    new = [os.path.join(dst, n + '.mmacro') for n in LOGIN_FILES]
    try:
        for n, tmp in zip(LOGIN_FILES, new):            # both read before either is replaced
            _again(lambda: shutil.copyfile(os.path.join(src, n), tmp))
        for n, tmp in zip(LOGIN_FILES, new):
            _again(lambda: os.replace(tmp, os.path.join(dst, n)))
    finally:
        for tmp in new:
            if os.path.exists(tmp):
                os.remove(tmp)


def _opened():
    try:
        with open(LOGIN_OPENED, encoding='utf-8') as f:
            return [str(u) for u in json.load(f)]
    except (OSError, ValueError, TypeError):
        return []


def _set_opened(ids):
    with open(LOGIN_OPENED, 'w', encoding='utf-8') as f:
        json.dump(ids, f)


def _running():
    return [r for r in list(RUN.values()) if game._same_client(r)]


def keep_login(uid):
    """Before alt `uid` opens: copy the main's sign-in. Never raises."""
    if not plat.WIN:
        return
    try:
        os.makedirs(LOGIN_COPY, exist_ok=True)
        now, kept, opened = saved_user(), saved_user(LOGIN_COPY), _opened()
        _set_opened([u for u in opened if u != uid] + [uid])
        if (now and now != uid and now not in opened + MAIN['closed'] and not (opened and kept in (None, now))    # an alt's may be under it
                and (now == main_now() or now not in {str(a.get('user_id')) for a in load()})):
            _copy_login(LOGIN_DIR, LOGIN_COPY)
            _set_opened([u for u in opened if u in RUN and u != uid] + [uid])
    except Exception as e:
        print('WARN main_signin_not_kept type=%s' % type(e).__name__)


def opening():
    """The main is opening from a link: no alt may open now."""
    return time.time() < MAIN['opening']


def open_main(stop=lambda: False, hold_s=120):
    """Before the main opens from a link. With an alt open its new Roblox hands that one the link and closes itself, so
    the alts close first; the keeper opens them again once the main is in, or after hold_s."""
    if not plat.WIN:
        return
    MAIN['opening'] = time.time() + hold_s              # a launch going on now closes its alt again
    held = _lock_login(stop, 60, lambda: True)
    if stop():
        if held:
            _launching.release()
        return
    try:
        procs = []
        for uid, run in list(RUN.items()):
            try:
                procs += [psutil.Process(run['pid'])] if game._same_client(run) else []
            except psutil.Error:
                pass
            kill(uid)
        if procs:
            print('alts_closed n=%d why="the main opens first"' % len(procs))
            psutil.wait_procs(procs, timeout=10)
            time.sleep(game.CLOSED_SETTLE_S)
        MAIN['closed'] = _opened() or MAIN['closed']
        if _put_back() and MAIN['closed'] and not _running():
            _set_opened([])                             # the main opens now: from here on the saved sign-in is its own
    finally:
        if held:
            _launching.release()


def main_in():
    """The main opened from a link and is in the game. False, once a run, if it came up as an alt MMacro had opened."""
    if not plat.WIN:
        return True
    now, kept = main_now(), saved_user(LOGIN_COPY)      # from its own log
    if kept and now and now != kept and now in MAIN['closed'] and not MAIN['wrong']:
        MAIN['wrong'] = True
        print('ERROR main_opened_as_alt next=its_own_signin')
        return False
    MAIN['opening'] = 0
    if now and now == kept:
        MAIN['closed'] = []
    return True


def restore_login(wait_s=2):
    """After a run: the main's sign-in goes back if an alt's took its place."""
    if not plat.WIN or not _lock_login(lambda: False, wait_s, lambda: all(r.get('in', True) for r in _running())):
        return
    try:
        _put_back()
    finally:
        _launching.release()


def _lock_login(stop, wait_s, quiet):
    """Holds _launching once no alt is opening (and quiet() says so). False after wait_s or on Stop."""
    end = time.monotonic() + wait_s
    while not stop() and time.monotonic() < end:
        if _launching.acquire(timeout=0.2):
            if quiet():
                return True
            _launching.release()
            time.sleep(0.2)
    return False


def _put_back():
    """False when it should have gone back and couldn't."""
    try:
        main, now, opened = saved_user(LOGIN_COPY), saved_user(), _opened()
        # it can still say the main with the alt's sign-in under it (seen live), so any alt opened since counts
        if main and (now == main and opened or now != main and now in opened + MAIN['closed']):
            _copy_login(LOGIN_COPY, LOGIN_DIR)
            print('main_signin_restored')
            if opened and not _running():
                _set_opened([])                         # from here on another sign-in is your own doing
    except Exception as e:
        print('WARN main_signin_not_restored type=%s' % type(e).__name__)
        return False
    return True


def not_main(a):
    """Raises when the main plays on this alt's account now: a second client would kick it."""
    uid = str(a.get('user_id'))
    if uid == MAIN['held'] if KEEPING else uid == main_now():
        raise ValueError('%s is already the main account, so MMacro does not open it a second time' % a.get('name'))


BLOCKED = 'Roblox was opened before MMacro. Close Roblox, then press Start again'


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
    keep_login(uid)
    before, t0 = set(_players()), time.time()
    mark = 'browsertrackerid:' + uri.split('browsertrackerid:')[1].split('+')[0]
    try:
        if plat.WIN:
            os.startfile(uri)
        else:
            import plat_mac         # Roblox itself, never a launcher such as AppleBlox: it closes every Roblox first
            subprocess.run(['open', '-n', '-b', plat_mac.ROBLOX_APP, uri], check=True, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise OSError('Roblox is not installed or could not open') from None     # the error text holds the ticket
    pid = _new_pid(before, t0, mark)    # ponytail: ignores halt, stopping mid-wait would leave an untracked client
    if not pid:
        raise OSError('%s: the Roblox window did not open' % account.get('name'))
    at = _players().get(pid, t0)        # lost() and kill() check this to spot a reused pid
    RUN[uid] = {'pid': pid, 'log': claim_log(at), 'pos': 0, 'at': at, 'in': False}
    save_run()
    return pid


def account_of(pid):
    return next((uid for uid, r in RUN.items() if r['pid'] == pid), None)


OPEN_AS_MAIN = "Open as your main account. If that's wrong, sign in to your main in Roblox"
KICKED_S = 150
MAIN_FIRST_S = 120          # alts wait this long for the main: Roblox reads its one sign-in while it opens
MAIN_WAIT_S = 300           # an alt that was the main last time waits this long for the main to open
MAIN = {'uid': None, 'held': None, 'opening': 0, 'wrong': False, 'closed': []}  # uid: the account the main Roblox last joined as. held: the one it plays on now, for no alt to open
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
    stuck = None if run.get('in', True) or now - run['at'] < (JOIN_S if join_s is None else join_s) else 'could not join the server'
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
        if game.lost_line(line):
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
        return 'showed no activity for %d s' % num('multi_offline_s')
    if num('multi_inactive_s') and run.get('in', True) and not run.get('rpc') and \
            now - run.get('in_at', run['at']) >= num('multi_inactive_s'):
        return 'did not show up in the game for %d s' % num('multi_inactive_s')
    if num('multi_menu_min') and run.get('menu') and now - run['menu'] >= num('multi_menu_min') * 60:
        return 'was on the title screen for %g min' % num('multi_menu_min')
    return None


CAP_WHY = ('could not join the server', 'did not show up in the game')     # count toward the captcha-lock flag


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


def ready(a):
    """This account may be open right now."""
    return bool(a.get('on') and a.get('cookie') and not (a.get('bad') or a.get('cap') or a.get('away'))
                and str(a.get('user_id')) not in HELD)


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
        _gone(run)
        save_run()
        try:
            p = psutil.Process(run['pid'])
            if abs(p.create_time() - run['at']) <= 1:     # same client, not a new one on a reused pid
                p.kill()
        except psutil.Error:
            pass


_one_keeper = threading.Lock()


def fresh(say=print):
    """At Start: nothing is held back from the run before."""
    HELD.clear(), FIRST.clear(), RETRY.clear()
    MAIN['wrong'] = False
    if PAUSED:
        set_paused(False)
        say('Alts were paused. Start opened them again')


_looking = threading.Lock()


def look():
    """No keeper is watching (no run, or paused): drop alts that were closed, note the ones that dropped out."""
    with _looking:                          # the page and the Play watcher both ask
        for uid, run in list(RUN.items()):
            why = lost(run)
            if why == 'closed' and RUN.get(uid) is run:
                kill(uid)
            elif why == 'disconnected':
                run['gone'] = why           # the next Start opens it again


def keep(accounts, link, halt, say=print, *args, **kw):
    """Thread body: _keep() below, once the keeper of a run just stopped is done."""
    global KEEPING
    with _one_keeper:
        KEEPING = True
        try:
            while not halt():
                try:
                    _keep(accounts, link, halt, say, *args, **kw)
                except Exception as e:              # type only: the text may hold a ticket
                    say('Something went wrong with your alts, MMacro keeps going (%s at %s)' % (type(e).__name__, where(e)))
                    _nap(halt, POLL_S)
        finally:
            KEEPING = False
            NOTE.clear()


def _keep(accounts, link, halt, say=print, limit=4, stagger=None, spares=False, max_age_h=0, exempt=set,
          main_id=lambda: None, main_due=lambda: False):
    """Keep every 'on' account in a server, main first, at most `limit` clients.
    spares: a running one keeps its place; one that won't start hands its place to the next, which joins that alt's server.
    max_age_h: restart a client open this many hours (0 = never).
    limit, stagger, spares and max_age_h stand in until the settings have them.
    main_id(): the account the main Roblox plays on now; it is not opened as an alt too (that would kick the main).
    main_due(): the main is open or will be, so its last known account waits up to MAIN_WAIT_S for it."""
    main_at = time.time()
    over, rest, hand, ready_at = set(), set(), [], None
    told, usual = set(), {'multi_limit': limit, 'multi_stagger': STAGGER_S if stagger is None else stagger,
                          'multi_spares': spares, 'multi_age_h': max_age_h}
    said = {}               # user_id -> why its last start failed
    hold_mutex()

    def state():
        return PAUSED, [str(a['user_id']) for a in list(accounts) if ready(a)], list(FIRST)
    while not halt():
        cfg = game.load_settings()
        limit, stagger, spares, max_age_h = (cfg[k] if isinstance(cfg.get(k), (int, float)) else v for k, v in usual.items())
        was, now = state(), time.time()
        changed = lambda: halt() or state() != was      # paused, closed, turned off or started by hand: a new pass
        by = {str(a['user_id']): a for a in list(accounts)}
        on = order([a for a in by.values() if ready(a)])
        mid = main_id()
        set_main(mid)
        if mid:
            main_at, main_say, MAIN['opening'] = now, OPEN_AS_MAIN, 0
            if mid in FIRST:
                FIRST.remove(mid)
        MAIN['held'] = mid
        main_first = not mid and (main_due() and now - main_at < MAIN_FIRST_S or opening())
        if not mid and main_due() and now - main_at < MAIN_WAIT_S and MAIN['uid'] not in RUN and MAIN['uid'] not in FIRST:
            # the main is not in the game yet: the last known one stays free for it
            mid, main_say = MAIN['uid'], 'Waiting for your main account to open'
        if mid in by:
            on = [a for a in on if str(a['user_id']) != mid]
            if (mid, main_say) not in told:
                told.add((mid, main_say))
                say('%s: %s' % (by[mid]['name'], main_say))
            if mid in RUN:
                kill(mid)
        no_link = {str(a['user_id']): a['name'] for a in on if not (a.get('link') or link or str(a['user_id']) in RUN)}
        on = [a for a in on if str(a['user_id']) not in no_link]
        for uid in set(no_link) - told:
            told.add(uid)
            say('%s did not open: needs a private server link. Add one for the main account or this alt' % no_link[uid])

        def pick():
            pool = sorted(on, key=lambda a: FIRST.index(str(a['user_id'])) if str(a['user_id']) in FIRST else len(FIRST))
            if spares:
                pool = sorted((a for a in pool if time.time() >= RETRY.get(str(a['user_id']), 0)),
                              key=lambda a: (str(a['user_id']) not in FIRST, str(a['user_id']) not in RUN, str(a['user_id']) in rest))
            ids, free = [str(a['user_id']) for a in pool], exempt()       # 'no window limit' alts always start
            return [u for u in ids if u in free] + [u for u in ids if u not in free][:max(0, int(limit))]

        def notes():
            """Why each enabled alt that is not open is not."""
            new = {}
            for uid, a in by.items():
                if not a.get('on') or uid in RUN:
                    continue
                if uid == MAIN['held']:
                    new[uid] = 'main', main_say, 0
                elif uid in HELD:
                    new[uid] = 'held', 'Closed by you. Opens at the next Start', 0
                elif not ready(a):
                    continue                            # flagged or in the other window: the page shows that
                elif PAUSED:
                    new[uid] = 'paused', 'Alts are paused', 0
                elif uid == mid:
                    new[uid] = 'queued', main_say, 0
                elif uid in no_link:
                    new[uid] = 'nolink', 'Needs a private server link', 0
                elif (retry := RETRY.get(uid, 0)) > time.time():
                    why = said.get(uid, 'trying again soon')
                    new[uid] = ('blocked', why, retry) if why == BLOCKED else ('retry', 'Did not start: ' + why, retry)
                elif uid not in want:
                    new[uid] = ('spare', 'Waiting as a spare', 0) if spares else \
                               ('limit', 'Waiting. Max Alts Open is %d' % limit, 0)
                else:
                    new[uid] = 'queued', 'Waiting for your main account to open' if main_first else 'Waiting its turn', 0
            for uid in set(NOTE) - set(new):
                NOTE.pop(uid, None)
            NOTE.update({u: dict(zip(('code', 'text', 'until'), n)) for u, n in new.items()})
        want, servers = pick(), {}
        if PAUSED:
            notes()
            _nap(changed, POLL_S)
            continue
        for uid in list(RUN):
            run, a = RUN.get(uid), by.get(uid, {})
            if run is None:                 # closed meanwhile: started again on the next pass
                continue
            name = a.get('name', uid)
            why = (run.pop('gone', None) or lost(run, cfg.get('multi_join_s', JOIN_S))) if uid in want else 'not wanted'
            why = why or stale(run, cfg)
            if not why and max_age_h and time.time() - run['at'] >= max_age_h * 3600:
                why = 'was open for %g h' % max_age_h
            job = run.get('job')
            if not why and job and cfg.get('multi_one_server') and public(a.get('link') or link):
                if job in servers:
                    why = 'was in the same public server as %s' % servers[job]
                servers.setdefault(job, name)
            if run.get('play'):
                STREAK.pop(uid, None)
            if why and RUN.get(uid) is run:             # not one closed by hand meanwhile
                if why != 'not wanted':
                    RESTARTS[uid] = RESTARTS.get(uid, 0) + 1
                    LAST[uid] = time.time(), why
                    say('%s %s, so MMacro opens it again' % (name, why))
                    if why.startswith(CAP_WHY) and a:
                        _strike(a, cfg, say)
                    if spares:          # a spare takes its place, in its server
                        rest.add(uid)
                        if uid in FIRST:
                            FIRST.remove(uid)
                        hand.append((uid, a.get('link') or link, job if public(a.get('link') or link) else ''))
                kill(uid)
                if why == 'disconnected' and not MAIN['held'] and main_due():        # maybe the main just joined on this account:
                    said[uid] = 'it was disconnected'                       # time to see that, or the two kick each other
                    RETRY[uid] = time.time() + KICKED_S
        if spares and hand:
            want = pick()           # the restarted ones go behind the spares
        left_out = {a['name'] for a in on if str(a['user_id']) not in want}
        if left_out - over:
            say('%s %s' % (', '.join(sorted(left_out - over)),
                           'waiting as spares' if spares else 'waiting, because Max Alts Open is %d' % int(limit)))
        over = left_out
        for a in sorted(on, key=lambda a: str(a['user_id']) not in FIRST):
            uid = str(a['user_id'])
            notes()
            if uid not in want or uid in RUN or time.time() < RETRY.get(uid, 0) or main_first and uid not in FIRST or opening():
                continue
            if ready_at is None:
                ready_at = time.monotonic() + float(cfg.get('multi_first_s') or 0)
            _nap(changed, ready_at - time.monotonic())
            if changed() or uid == main_id():
                break
            old, lk, job = a['cookie'], a.get('link') or link, ''
            took = next((h for h in hand if h[0] != uid), None)
            if took:
                hand.remove(took)
                _, lk, job = took
            NOTE[uid] = {'code': 'starting', 'text': 'Opening Roblox', 'until': 0}
            try:
                say('Starting %s' % a['name'] + (' in its server' if took else ''))
                launch(a, lk, job) if job else launch(a, lk)
                RETRY.pop(uid, None)
                rest.discard(uid)
                if a.get('last_once'):
                    store(a, last_once=False)
            except Closed:
                pass
            except Refused as e:
                say(str(e))
                if a['cookie'] == old:              # else a new sign-in came in meanwhile
                    store(a, bad=True)
                    say('%s was signed out by Roblox. Sign in to it again on the Accounts page' % a['name'])
            except (OSError, ValueError) as e:
                say('%s (trying again in %d s)' % (e, RETRY_S))
                RETRY[uid], said[uid] = time.time() + RETRY_S, str(e).removeprefix('%s: ' % a['name'])
            except Exception as e:                      # type only: the text may hold a ticket
                say('%s: could not open (%s at %s)' % (a['name'], type(e).__name__, where(e)))
                RETRY[uid], said[uid] = time.time() + RETRY_S, 'something went wrong, see logs.txt'
            if a['cookie'] != old and not store(a, cookie=a['cookie']):       # ticket() saved it: this is a second try
                say('%s: could not save the new sign-in' % a['name'])
            NOTE.pop(uid, None)
            gate(uid, cfg, changed)
            ready_at = time.monotonic() + stagger
        if not changed():
            hand.clear()            # unused: no spare was free
        notes()
        _nap(changed, POLL_S)


def gate(uid, cfg, halt):
    """Wait for this alt's log to show it joined before the next launch (multi_gate, up to multi_gate_s).
    One that did not get in last time holds nobody up."""
    run = RUN.get(uid)
    if not run or not cfg.get('multi_gate', True) or STREAK.get(uid):
        return
    end = time.monotonic() + float(cfg.get('multi_gate_s') or GATE_S)
    while RUN.get(uid) is run and not run.get('in', True) and time.monotonic() < end and not halt():
        why = lost(run, cfg.get('multi_join_s', JOIN_S))
        if why:
            run['gone'] = why               # keep() acts on it next
            return
        time.sleep(1.0)


def _strike(a, cfg, say):
    """One more start in a row that never got into the game: at the limit the account is flagged."""
    uid, limit = str(a['user_id']), int(cfg.get('multi_cap_limit', 3) or 0)
    STREAK[uid] = STREAK.get(uid, 0) + 1
    if limit and STREAK[uid] >= limit:
        STREAK.pop(uid)
        store(a, cap=True)
        say('%s could not join %d times in a row. Roblox may want to check you are human: press Open in a browser '
            'next to it on the Accounts page' % (a['name'], limit))


restore_run()
last_main()
