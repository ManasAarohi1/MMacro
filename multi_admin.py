# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account admin (from M.J.JARAM): notes, groups, bulk actions, clean up, backups, Account Manager import."""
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

PATH = os.path.join(game.APP_DIR, 'alts_admin.json')     # user_id -> note, group, exempt, launched, active
BACKUPS = os.path.join(game.APP_DIR, 'backups')
KEEP = 30
DAY_S = 86400
FILE_MAX = 8 << 20              # Bigger files in a backup are skipped on restore.
FLAGS = ('nolink', 'bad', 'off')
HIDDEN = {}                     # user_id -> windows we hid
JOINED = {}                     # user_id -> (client start, first seen in the server)
u32 = getattr(game, 'u32', None)
_lock = threading.RLock()
_extra = _seen = None


def _stamp():
    try:
        s = os.stat(PATH)
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def extra():
    global _extra, _seen
    with _lock:
        at = _stamp()
        if _extra is None or at and at != _seen:            # the Background window's MMacro writes it too
            try:
                with open(PATH, encoding='utf-8') as f:
                    got = json.load(f)
            except (OSError, ValueError):
                got = _extra or {}
            _extra, _seen = got if isinstance(got, dict) else {}, at
        return _extra


def of(uid):
    return extra().get(str(uid)) or {}


def _write():
    global _seen
    if _extra is None:
        extra()
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = '%s.%d.tmp' % (PATH, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(_extra, f, indent=1)
    os.replace(tmp, PATH)
    _seen = _stamp()


def put(uid, **kw):
    with _lock:
        extra().setdefault(str(uid), {}).update(kw)
        _write()


def edit(uid, note=None, group=None, exempt=None):
    """Checked per-account fields."""
    kw = {}
    for key, v, most in (('note', note, 200), ('group', group, 40)):
        if v is not None:
            if not isinstance(v, str) or len(v) > most or re.search(r'[\x00-\x1f\x7f]', v):
                raise ValueError('%s: %d characters at most' % (key, most))
            kw[key] = v.strip()
    if exempt is not None:
        if not isinstance(exempt, bool):
            raise ValueError('exempt is true or false')
        kw['exempt'] = exempt
    put(uid, **kw)
    return of(uid)


def exempt_ids():
    """Alts that never count against the window limit."""
    return {u for u, r in list(extra().items()) if r.get('exempt')}


def flag(a, f):
    return {'nolink': not a.get('link'), 'bad': bool(a.get('bad')) or not a.get('cookie'),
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
    """Start (or close then start) these alts, off, flagged and closed ones too. A running keep() opens them, ahead of
    the others; with none running, or paused, they open here one after another on a thread."""
    accounts = {str(a.get('user_id')): a for a in app.alts}
    uids = [u for u in uids if (accounts.get(u) or {}).get('cookie')]
    for uid in list(uids):
        try:
            multi_accounts.not_main(accounts[uid])
            if accounts[uid].get('away'):
                raise ValueError('%s opens in the second Background window' % accounts[uid].get('name'))
        except ValueError as e:
            say(str(e))
            uids.remove(uid)
            continue
        accounts[uid]['on'] = True
        multi_accounts.clear_flags(uid, app.alts)
        multi_accounts.HELD.discard(uid)
    multi_accounts.save(app.alts)
    if multi_accounts.KEEPING and not multi_accounts.PAUSED and app.multi_live():
        multi_accounts.FIRST[:] = uids + [u for u in multi_accounts.FIRST if u not in uids]
        for uid in uids if restart else ():
            multi_accounts.kill(uid)
        return
    gap = max(2, int(game.load_settings().get('multi_stagger', multi_accounts.STAGGER_S)))
    import multi_sol
    multi_sol.play_watch(app)                   # alts started before Start need Play clicked too

    def run():
        done, closes = 0, multi_accounts.CLOSES
        for i, uid in enumerate(uids):
            a = accounts[uid]
            if i:
                time.sleep(gap)
            if multi_accounts.CLOSES != closes:             # Close all pressed
                break
            if a not in app.alts or not multi_accounts.ready(a):    # removed, closed or turned off meanwhile
                continue
            if restart:
                multi_accounts.kill(uid)
            old = a['cookie']
            try:
                multi_accounts.launch(a, a.get('link') or link)
                put(uid, launched=time.time())
                done += 1
            except multi_accounts.Closed:
                continue
            except multi_accounts.Refused as e:
                if a['cookie'] == old:
                    multi_accounts.store(a, bad=True)
                say(str(e))
            except (OSError, ValueError) as e:
                say(str(e))
            except Exception as e:                          # Log the error type only: the text may hold a sign-in ticket
                say('%s: could not open (%s at %s)' % (a.get('name'), type(e).__name__, multi_accounts.where(e)))
            if a['cookie'] != old and not multi_accounts.store(a, cookie=a['cookie']):
                say('%s: could not save the new sign-in' % a.get('name'))
        app._set(ok='Opened %d alt%s' % (done, '' if done == 1 else 's'))
    threading.Thread(target=run, daemon=True).start()


def close(uids):
    """Close these alts; they stay closed this run until started by hand."""
    for uid in uids:
        multi_accounts.HELD.add(uid)                # before the kill, so keep() doesn't open it again
        multi_accounts.kill(uid)
        HIDDEN.pop(uid, None)
    return len(uids)


def set_on(app, uids, on):
    for a in app.alts:
        if str(a.get('user_id')) in uids:
            a['on'] = on
    multi_accounts.save(app.alts)
    if on:
        multi_accounts.HELD.difference_update(uids)
    else:
        close(uids)


def clear_flags(uids, accounts=()):
    """accounts: the live list (app.alts), so a running keep() sees it at once."""
    for uid in uids:
        multi_accounts.clear_flags(uid, accounts)
        multi_accounts.RESTARTS.pop(uid, None)


def delete(uids):
    """One load and save for any number. A backup first."""
    backup('before delete')
    close(uids)
    gone = set(uids)
    with multi_accounts.LOCK:
        left = [a for a in multi_accounts.load() if str(a.get('user_id')) not in gone]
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
        raise OSError({400: 'in Roblox Account Manager, turn on Allow external connections and Allow GetCookie',
                       401: 'Roblox Account Manager did not accept the password'}.get(e.code, 'Roblox Account Manager had a problem '
                                                                                '(HTTP %d)' % e.code)) from None
    except (OSError, ValueError):
        raise OSError('could not reach Roblox Account Manager on port %d. Is its web server turned on?' % int(port)) from None
    return rows if isinstance(rows, list) else []


def _ram_link(row):
    link = game.tidy_link(str((row.get('Fields') or {}).get('SavedJobId') or ''))
    return link if link and game.deeplink(link) else ''


def ram_import(*args, **kw):
    """_ram_import() with the accounts file to itself."""
    with multi_accounts.LOCK:
        return _ram_import(*args, **kw)


def _ram_import(rows, merge=True, cookies=False, links=False):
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
                             'main': False, 'on': True}
            accounts.append(a)
            if link:
                a['link'] = link
        else:
            if cookies:
                a['cookie'] = cookie
                multi_accounts.unflag(a)
            if links:
                a.pop('link', None)
                if link:
                    a['link'] = link
        grp = row.get('Group')
        if isinstance(grp, str) and grp.strip() and not of(uid).get('group'):
            ex.setdefault(uid, {})['group'] = grp.strip()[:40]
        got.append(uid)
    if not got:
        raise ValueError('Roblox Account Manager has no accounts to add')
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
        raise ValueError('that backup is gone')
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
        with multi_accounts.LOCK:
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
            rows = extra()
            for uid, run in list(multi_accounts.RUN.items()):
                r = rows.setdefault(uid, {})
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
