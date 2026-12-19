# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account admin (from M.J.JARAM): notes, groups, pings, bulk actions, clean up, backups, Account Manager import."""
import ctypes
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import game
import multi_accounts
import multi_tools

PATH = os.path.join(game.APP_DIR, 'alts_admin.json')     # user_id -> note, group, ping, exempt, bad, launched, active
BACKUPS = os.path.join(game.APP_DIR, 'backups')
KEEP = 30
DAY_S = 86400
FILE_MAX = 8 << 20              # Bigger files in a backup are skipped on restore.
FLAGS = ('nolink', 'bad', 'off')
HIDDEN = {}                     # user_id -> windows we hid
JOINED = {}                     # user_id -> (client start, first seen in the server)
u32 = getattr(game, 'u32', None)
_lock = threading.RLock()
_extra = None


def extra():
    global _extra
    with _lock:
        if _extra is None:
            try:
                with open(PATH, encoding='utf-8') as f:
                    got = json.load(f)
            except (OSError, ValueError):
                got = {}
            _extra = got if isinstance(got, dict) else {}
        return _extra


def of(uid):
    return extra().get(str(uid)) or {}


def _write():
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(extra(), f, indent=1)
    os.replace(tmp, PATH)


def put(uid, **kw):
    with _lock:
        extra().setdefault(str(uid), {}).update(kw)
        _write()


def edit(uid, note=None, group=None, ping=None, exempt=None):
    """Checked per-account fields. ping: any text, the Discord user ids in it are kept."""
    kw = {}
    for key, v, most in (('note', note, 200), ('group', group, 40)):
        if v is not None:
            if not isinstance(v, str) or len(v) > most or re.search(r'[\x00-\x1f\x7f]', v):
                raise ValueError('%s: text up to %d characters' % (key, most))
            kw[key] = v.strip()
    if ping is not None:
        if not isinstance(ping, str) or len(ping) > 500:
            raise ValueError('pings: Discord user ids, up to 500 characters')
        kw['ping'] = list(dict.fromkeys(re.findall(r'\d{17,20}', ping)))[:10]
    if exempt is not None:
        if not isinstance(exempt, bool):
            raise ValueError('exempt is true or false')
        kw['exempt'] = exempt
    put(uid, **kw)
    return of(uid)


def pings(uid):
    """'<@id> <@id>' for this account's posts, or ''."""
    return ' '.join('<@%s>' % i for i in of(uid).get('ping', []))


def exempt_ids():
    """Alts that never count against the window limit."""
    return {u for u, r in extra().items() if r.get('exempt')}


def flag(a, f):
    return {'nolink': not a.get('link'), 'bad': bool(of(a.get('user_id')).get('bad')) or not a.get('cookie'),
            'off': not a.get('on', True)}[f]


def stale(alts, days=30, use_days=True, never=False, flags=(), all_flags=False, now=None):
    """user_ids to delete: not launched for `days` (and never launched, with `never`), and/or with the flags.
    Nothing picked = nothing matches."""
    now = time.time() if now is None else now
    if not use_days and not flags:
        return []
    out = []
    for a in alts:
        if use_days:
            t = of(a.get('user_id')).get('launched') or 0
            if not (now - t >= days * DAY_S if t else never):
                continue
        if flags:
            has = [f for f in flags if flag(a, f)]
            if len(has) < (len(flags) if all_flags else 1):
                continue
        out.append(str(a.get('user_id')))
    return out


# ------------------------------------------------------------------ windows
def show(uids, on):
    """Show or hide each alt's Roblox window; hidden ones keep running. How many windows changed."""
    n = 0
    for uid in uids if hasattr(ctypes, 'windll') else ():       # no window hiding outside Windows
        run = multi_accounts.RUN.get(uid)
        hwnds = (HIDDEN.pop(uid, None) if on else None) or (multi_tools.windows_of(run['pid']) if run else [])
        for hwnd in hwnds:
            if not u32.IsWindow(hwnd):
                continue
            u32.ShowWindow(hwnd, 5 if on else 0)            # SW_SHOW / SW_HIDE
            if on and u32.IsIconic(hwnd):
                u32.ShowWindow(hwnd, 9)                     # SW_RESTORE
            n += 1
        if not on and hwnds:
            HIDDEN[uid] = hwnds
    return n


# ------------------------------------------------------------------ bulk
def start(app, uids, link, restart=False, say=print):
    """Start (or close then start) these alts one after another on a thread, as keep() would."""
    accounts = {str(a.get('user_id')): a for a in app.alts}
    gap = max(2, int(game.load_settings().get('multi_stagger', multi_accounts.STAGGER_S)))
    import multi_sol
    multi_sol.play_watch(app)                   # alts started before Start need Play clicked too

    def run():
        done = 0
        for i, uid in enumerate(uids):
            a = accounts.get(uid)
            if not a or not a.get('cookie'):
                continue
            if restart:
                multi_accounts.kill(uid)
            if i:
                time.sleep(gap)
            old = a['cookie']
            try:
                multi_accounts.launch(a, a.get('link') or link)
                put(uid, launched=time.time(), bad=False)
                done += 1
            except (OSError, ValueError) as e:
                if 'refused' in str(e):
                    put(uid, bad=True)
                say(str(e))
            except Exception as e:                          # Log the error type only: the text may hold a sign-in ticket
                say('%s: could not start (%s at %s)' % (a.get('name'), type(e).__name__, multi_accounts.where(e)))
            if a['cookie'] != old:
                try:
                    multi_accounts.save(app.alts)
                except OSError:
                    say('%s: new sign-in not saved' % a.get('name'))
        app._set(ok='Started %d alt%s' % (done, '' if done == 1 else 's'))
    threading.Thread(target=run, daemon=True).start()


def close(uids):
    for uid in uids:
        multi_accounts.kill(uid)
        HIDDEN.pop(uid, None)
    return len(uids)


def set_on(app, uids, on):
    for a in app.alts:
        if str(a.get('user_id')) in uids:
            a['on'] = on
    multi_accounts.save(app.alts)
    if not on:
        close(uids)


def clear_flags(uids):
    for uid in uids:
        put(uid, bad=False)
        multi_accounts.RESTARTS.pop(uid, None)


def delete(uids):
    """One load and save for any number. A backup first."""
    backup('before delete')
    close(uids)
    gone = set(uids)
    left = [a for a in multi_accounts.load() if str(a.get('user_id')) not in gone]
    if left and not any(a.get('main') for a in left):
        left[0]['main'] = True
    multi_accounts.save(left)
    with _lock:
        for uid in gone:
            extra().pop(uid, None)
        _write()
    return len(gone)


# ------------------------------------------------------------------ Roblox Account Manager
def ram_rows(port=7963, password='', group=''):
    """Accounts from Roblox Account Manager's web server. Errors never hold the password."""
    q = {'IncludeCookies': 'true'}
    if password:
        q['Password'] = password
    if group:
        q['Group'] = group
    url = 'http://127.0.0.1:%d/GetAccountsJson?%s' % (int(port), urllib.parse.urlencode(q))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'MMacro'}), timeout=15) as r:
            rows = json.loads(r.read() or b'[]')
    except urllib.error.HTTPError as e:
        raise OSError({400: 'turn on Allow external connections and Allow GetCookie in Account Manager',
                       401: 'Account Manager refused the password'}.get(e.code, 'Account Manager answered HTTP %d' % e.code)) from None
    except (OSError, ValueError):
        raise OSError('Roblox Account Manager did not answer on port %d (is its web server on?)' % int(port)) from None
    return rows if isinstance(rows, list) else []


def _ram_link(row):
    link = game.tidy_link(str((row.get('Fields') or {}).get('SavedJobId') or ''))
    return link if link and game.deeplink(link) else ''


def ram_import(rows, merge=True, cookies=False, links=False):
    """Account Manager rows into the saved alts. merge off = replace them all. Returns how many came in."""
    accounts = multi_accounts.load() if merge else []
    have = {str(a.get('user_id')): a for a in accounts}
    got, ex = [], {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        uid, cookie = str(row.get('UserID') or ''), multi_accounts.clean_cookie(row.get('Cookie'))
        if not uid.isdigit() or not cookie:
            continue
        a, link = have.get(uid), _ram_link(row)
        if a is None:
            a = have[uid] = {'name': str(row.get('Username') or uid)[:40], 'user_id': uid, 'cookie': cookie,
                             'main': not any(x.get('main') for x in accounts), 'on': True}
            accounts.append(a)
            if link:
                a['link'] = link
        else:
            if cookies:
                a['cookie'] = cookie
                ex.setdefault(uid, {})['bad'] = False
            if links:
                a.pop('link', None)
                if link:
                    a['link'] = link
        grp = row.get('Group')
        if isinstance(grp, str) and grp.strip() and not of(uid).get('group'):
            ex.setdefault(uid, {})['group'] = grp.strip()[:40]
        got.append(uid)
    if not got:
        raise ValueError('Account Manager gave no account with a sign-in')
    backup('before import')
    if not merge:
        close([u for u in list(multi_accounts.RUN) if u not in have])
    multi_accounts.save(accounts)
    with _lock:
        for uid, kw in ex.items():
            extra().setdefault(uid, {}).update(kw)
        _write()
    return len(got)


# ------------------------------------------------------------------ backups
def backups():
    try:
        return sorted((f for f in os.listdir(BACKUPS) if f.endswith('.zip')), reverse=True)
    except OSError:
        return []


def backup(why=''):
    """Zip of the alts, their extras and the settings, named by time. Sign-ins stay locked to this Windows user."""
    os.makedirs(BACKUPS, exist_ok=True)
    name = time.strftime('%Y-%m-%d %H-%M-%S') + (' ' + why if why else '') + '.zip'
    with zipfile.ZipFile(os.path.join(BACKUPS, name), 'w', zipfile.ZIP_DEFLATED) as z:
        for p in (multi_accounts.PATH, game.CONFIG_FILE, PATH):
            if os.path.isfile(p):
                z.write(p, os.path.basename(p))
    for old in backups()[KEEP:]:
        try:
            os.remove(os.path.join(BACKUPS, old))
        except OSError:
            pass
    return name


def _put_file(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)


def restore(name):
    """Puts a backup's alts and extras back. Returns its settings (dict) for the caller to apply, or None."""
    global _extra
    if name not in backups():
        raise ValueError('no such backup')
    with zipfile.ZipFile(os.path.join(BACKUPS, name)) as z:
        files = {}
        for i in z.infolist():
            if i.filename in ('accounts.json', 'alts_admin.json', 'config.json') and i.file_size <= FILE_MAX:
                files[i.filename] = z.read(i)
    try:
        parsed = {k: json.loads(v) for k, v in files.items()}
    except ValueError:
        raise ValueError('that backup is damaged') from None
    if not isinstance(parsed.get('accounts.json', []), list) or not all(
            isinstance(parsed.get(k, {}), dict) for k in ('alts_admin.json', 'config.json')):
        raise ValueError('that backup is damaged')
    backup('before restore')
    if 'accounts.json' in files:
        _put_file(multi_accounts.PATH, files['accounts.json'])
    if 'alts_admin.json' in files:
        with _lock:
            _put_file(PATH, files['alts_admin.json'])
            _extra = None
    return parsed.get('config.json')


# ------------------------------------------------------------------ while alts run
def watch(halt):
    """Thread body: when each alt last started and was last in its server. Writes at most once a minute."""
    while not halt.is_set():
        now, dirty = time.time(), False
        with _lock:
            for uid, run in list(multi_accounts.RUN.items()):
                r = extra().setdefault(uid, {})
                if (r.get('launched') or 0) < run['at'] - 1:
                    r['launched'], dirty = run['at'], True
                if run.get('in'):
                    if JOINED.get(uid, (0,))[0] != run['at']:
                        JOINED[uid] = (run['at'], now)
                    if now - (r.get('active') or 0) >= 60:
                        r['active'], dirty = now, True
            if dirty:
                try:
                    _write()
                except OSError:
                    pass
        halt.wait(5.0)


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    names = backups()
    if not names or time.time() - os.path.getmtime(os.path.join(BACKUPS, names[0])) >= DAY_S:
        try:
            backup('daily')
        except OSError as e:
            say('WARN backup_failed msg="%s"' % e)
    return [(watch, (halt,))]
