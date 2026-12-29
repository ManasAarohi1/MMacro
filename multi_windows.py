# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account windows, RAM, Roblox settings and Windows tools (from M.J.JARAM)."""
import ctypes
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time
from ctypes import wintypes
from xml.sax.saxutils import escape

import psutil

import bgmode
import game
import multi_accounts
import multi_tools
import plat

if plat.WIN:
    import winreg

u32 = getattr(game, 'u32', None)
TICK_S = 3
SWP = 0x0414                # NOZORDER | NOACTIVATE | NOSENDCHANGING (skips Roblox's minimum size)
STICK, TRIES = 3, 30        # checks in place before a window is left alone; tries before giving up
GAP = 4
WIN = multi_tools.WIN
SYS32 = os.path.join(WIN, 'System32')


def cfg():
    return game.load_settings()


def _say(say, what, fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        say('ERROR %s type=%s msg="%s"' % (what, type(e).__name__, e))


# ------------------------------------------------------------------ window spot and size
def _rects(hwnd):
    o, c = wintypes.RECT(), wintypes.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(o))
    u32.GetClientRect(hwnd, ctypes.byref(c))
    return o, c


def bare(hwnd):
    """No title bar or borders: the window is only the game picture."""
    style = u32.GetWindowLongW(hwnd, -16)
    new = style & ~(0x00C00000 | 0x00040000 | 0x00080000 | 0x00030000)     # caption, frame, menu, min/max
    if new != style:
        u32.SetWindowLongW(hwnd, -16, new)
        u32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020 | 0x0400)


def spot(slot, mode, x, y, outer, area):
    """Top-left of a window: all at x, y, or a grid from there inside the area."""
    return multi_tools.cell(slot, outer, area, x, y, GAP) if mode == 'grid' else (x, y)


def fits(o, c, x, y, w, h):
    return abs(o.left - x) <= 2 and abs(o.top - y) <= 2 and abs(c.right - w) <= 2 and abs(c.bottom - h) <= 2


def place_pass(hwnds, state, c):
    """Moves alt windows to the saved spot and size, each pass, until they stay. state: hwnd -> [slot, ok, tries]."""
    mode = c.get('multi_win_place', 'off')
    for gone in set(state) - set(hwnds):
        del state[gone]
    if mode == 'off':
        state.clear()
        return
    w, h, x, y = c.get('multi_win_w', 800), c.get('multi_win_h', 600), c.get('multi_win_x', 0), c.get('multi_win_y', 0)
    for hwnd in hwnds:
        if hwnd not in state:
            used = {s[0] for s in state.values()}
            state[hwnd] = [next(i for i in range(len(hwnds) + 1) if i not in used), 0, 0]
    area = multi_tools.work_area(x, y)
    for hwnd, s in state.items():
        if s[1] >= STICK or s[2] >= TRIES:
            continue
        if c.get('multi_win_bare'):
            bare(hwnd)
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 4)
        o, cl = _rects(hwnd)
        dw, dh = (o.right - o.left) - cl.right, (o.bottom - o.top) - cl.bottom
        cw, ch = (min(w, area[2] - area[0] - dw), min(h, area[3] - area[1] - dh)) if mode == 'grid' else (w, h)
        px, py = spot(s[0], mode, x, y, (cw + dw, ch + dh), area)
        if fits(o, cl, px, py, cw, ch):
            s[1] += 1
            continue
        s[1], s[2] = 0, s[2] + 1
        u32.SetWindowPos(hwnd, 0, px, py, cw + dw, ch + dh, SWP)


def alt_windows(pids):
    if not plat.WIN:
        return []               # no window placing outside Windows
    return [hw for p in multi_tools.alts(pids) for hw in multi_tools.windows_of(p)[:1]]


def save_spot(pids):
    """The first alt window's spot and size become the saved ones."""
    for hwnd in alt_windows(pids)[:1]:
        o, c = _rects(hwnd)
        got = {'multi_win_x': o.left, 'multi_win_y': o.top, 'multi_win_w': c.right, 'multi_win_h': c.bottom}
        game.save_settings(got)
        return got
    raise ValueError('no alts are open')


# ------------------------------------------------------------------ extra windows, *strap helpers, error popups
def _name(pid):
    try:
        return psutil.Process(pid).name().lower()
    except psutil.Error:
        return ''


def extra_windows(runs, limit=1):
    """Alt clients with more game windows than limit are closed; the alt starts again by itself."""
    count = {}
    for w in game.mkey.get_all_windows() if plat.WIN else ():
        if w.class_name == 'WINDOWSCLIENT' and w.status == 'visible':
            count[w.pid] = count.get(w.pid, 0) + 1
    out = []
    for r in runs:
        if count.get(r['pid'], 0) > limit:
            try:
                p = psutil.Process(r['pid'])
                if abs(p.create_time() - r['at']) <= 1:
                    p.kill()
                    out.append(r['pid'])
            except psutil.Error:
                pass
    return out


def strap_extras(min_age_s=60, now=None):
    """Keeps the oldest *strap helper; extras that have run a minute or more are closed."""
    now = time.time() if now is None else now
    helpers = []
    for p in psutil.process_iter(['name', 'create_time']):
        n = (p.info['name'] or '').lower()
        if n.endswith('strap.exe') and p.pid != os.getpid() and game.mine(p.pid):
            helpers.append(p)
    helpers.sort(key=lambda p: p.info['create_time'])
    out = []
    for p in helpers[1:]:
        if now - p.info['create_time'] >= min_age_s:
            try:
                p.kill()
                out.append(p.pid)
            except psutil.Error:
                pass
    return out


POPUPS = ('connectivity error',)


def close_popups():
    """Closes *strap 'Connectivity error' popups (many alts start at once). Title and owner must match."""
    n = 0
    for w in game.mkey.get_all_windows() if plat.WIN else ():
        if w.status == 'visible' and (w.windowtext or '').strip().lower() in POPUPS and _name(w.pid).endswith('strap.exe'):
            u32.PostMessageW(w.hwnd, 0x0010, 0, 0)     # WM_CLOSE
            n += 1
    return n


# ------------------------------------------------------------------ RAM cap
def cap_pass(runs, done, mb):
    """Each alt client gets the cap once. done: {(pid, start)}."""
    out = []
    for r in runs:
        key = (r['pid'], r['at'])
        if key not in done and multi_tools.ram_cap(r['pid'], mb):
            done.add(key)
            out.append(r['pid'])
    return out


# ------------------------------------------------------------------ old Roblox logs
def old_logs(dirs, hours, keep, now=None):
    """Top-level .log files untouched for `hours`, never a folder's newest or one in `keep`."""
    cut = (time.time() if now is None else now) - hours * 3600
    keep = {os.path.normcase(os.path.abspath(k)) for k in keep if k}
    out = []
    for d in dirs:
        try:
            files = [e for e in os.scandir(d) if e.name.lower().endswith('.log') and e.is_file(follow_symlinks=False)]
        except OSError:
            continue
        files.sort(key=lambda e: e.stat().st_mtime)
        out += [e.path for e in files[:-1] if e.stat().st_mtime < cut and os.path.normcase(os.path.abspath(e.path)) not in keep]
    return out


def clean_logs(hours, dirs=None, now=None):
    """Deletes old Roblox logs. (files, MB) deleted; one in use stays."""
    keep = [r.get('log') for r in list(multi_accounts.RUN.values())] + [game.newest_log()]
    n = size = 0
    for path in old_logs(dirs or game.log_dirs(), hours, keep, now):
        try:
            b = os.path.getsize(path)
            os.remove(path)
            n, size = n + 1, size + b
        except OSError:
            continue
    return n, size / 2 ** 20


# ------------------------------------------------------------------ Roblox settings file: values, profiles, lock
SETTINGS = multi_tools.SETTINGS
PROFILES = os.path.join(game.APP_DIR, 'roblox_profiles')
LEAF = re.compile(r'<(bool|int|int64|float|double|string|token) name="([^"<>]+)">([^<]*)</\1>')
PROFILE_NAME = r'[A-Za-z0-9][\w .-]{0,39}'


def rs_read(path=SETTINGS):
    """[[name, kind, value]] for each plain value in Roblox's settings file, first of each name."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    seen, out = set(), []
    for kind, name, v in LEAF.findall(text):
        if name not in seen:
            seen.add(name)
            out.append([name, kind, v])
    return out


def _check(kind, v):
    v = str(v).strip() if kind != 'string' else str(v)
    if kind == 'bool' and v not in ('true', 'false'):
        raise ValueError('true or false')
    if kind in ('int', 'int64', 'token'):
        int(v)
    if kind in ('float', 'double'):
        float(v)
    return escape(v) if kind == 'string' else v


def rs_write(values, path=SETTINGS):
    """Sets {name: value}; the lock stays as it was. Unknown names raise."""
    kinds = {n: k for n, k, _ in rs_read(path)}
    with open(path, encoding='utf-8', newline='') as f:
        text = f.read()
    for name, v in values.items():
        if name not in kinds:
            raise ValueError('no setting called %s' % name)
        try:
            v = _check(kinds[name], v)
        except ValueError:
            raise ValueError('%s needs a %s value' % (name, kinds[name]))
        text = re.sub(r'(<%s name="%s">)[^<]*(</%s>)' % (kinds[name], re.escape(name), kinds[name]),
                      lambda m: m.group(1) + v + m.group(2), text, count=1)
    _put(path, text.encode('utf-8'))


def _put(path, body):
    was = multi_tools.locked(path)
    if was:
        multi_tools.lock(False, path)
    try:
        with open(path, 'wb') as f:
            f.write(body)
    finally:
        if was:
            multi_tools.lock(True, path)


# ------------------------------------------------------------------ FPS limit
FPS_FLAG = 'DFIntTaskSchedulerTargetFps'
FPS_MIN, FPS_MAX = 10, 240      # under 10 the reel misses most fish


def fps_cap(v):
    """The setting as a frame cap: 0 = none, else FPS_MIN to FPS_MAX."""
    v = int(v or 0)
    return 0 if v <= 0 else max(FPS_MIN, min(FPS_MAX, v))


def run_fps(c):
    """The frame cap a Roblox opened with these settings runs at: your FPS limit, else low graphics' own, 0 = none."""
    return fps_cap(c.get('multi_fps_cap')) or (multi_tools.LOW['FramerateCap'] if c.get('multi_low') else 0)


_values = threading.Lock()


def _old_backups(c, path):
    """The originals earlier versions kept: a copy of the whole file for low graphics, one value for the FPS limit."""
    bak, on = path + '.mmacro.bak', int(c.get('fps_cap_on') or 0)
    try:
        old = {n: v for n, _, v in rs_read(bak) if n in multi_tools.LOW}
        low = True
    except FileNotFoundError:
        old, low = {}, False
    caps = [v for v in (old.pop('FramerateCap', None), c.get('fps_cap_old') if on or low else None)
            if v is not None and (not on or str(v) != str(on))]
    if caps:        # whichever went on second saved the other's low value: the higher one is yours (0 and under = no cap)
        old['FramerateCap'] = max(caps, key=lambda v: int(v) if int(v) > 0 else 1 << 30)
    got = {'roblox_old': old}
    game.save_settings(got)
    if low:
        try:
            os.replace(bak, path + '.mmacro.old')
        except OSError:
            pass                    # read once only: roblox_old is saved
    return got


def roblox_set(low=None, fps=None, path=SETTINGS):
    """Low graphics and the FPS limit in Roblox's settings file; None = as it was. One original is kept per value
    and put back once neither needs it. False when Roblox has no settings file yet: the next Start tries again."""
    with _values:
        c = cfg()
        if 'roblox_old' not in c:
            c.update(_old_backups(c, path))
        low = bool(c.get('multi_low')) if low is None else bool(low)
        fps = int(c.get('fps_cap_on') or 0) if fps is None else fps
        want = dict(multi_tools.LOW) if low else {}
        if fps or low:
            want['FramerateCap'] = fps or run_fps(dict(c, multi_low=True))
        old = dict(c['roblox_old'])
        try:
            now = {n: v for n, _, v in rs_read(path)}
        except FileNotFoundError:
            now = {}
        old.update({n: now[n] for n in want if n in now and n not in old})
        game.save_settings({'roblox_old': old, 'fps_cap_on': fps})      # before the file is changed
        if not now:
            return False
        back = {n: v for n, v in old.items() if n not in want}
        new = {n: str(v) for n, v in {**back, **want}.items() if n in now and now[n] != str(v)}
        if new:
            rs_write(new, path)
        if back:
            game.save_settings({'roblox_old': {n: v for n, v in old.items() if n in want}})
        return True


def flag_files(local=None):
    """ClientAppSettings.json in each Roblox version folder, and in *strap launchers' Modifications (copied in at launch)."""
    local = glob.escape(local or os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local'))
    dirs = [os.path.dirname(p) for p in glob.glob(os.path.join(local, '*', 'Versions', '*', 'RobloxPlayerBeta.exe'))]
    dirs += glob.glob(os.path.join(local, '*strap', 'Modifications'))
    return [os.path.join(d, 'ClientSettings', 'ClientAppSettings.json') for d in dirs]


def fps_flag(fps, was=0, files=None):
    """Sets the frame rate flag (fps > 0), or takes out the one set before (was). A file that isn't plain JSON is left alone."""
    done = 0
    for path in flag_files() if files is None else files:
        try:
            with open(path, encoding='utf-8-sig') as f:
                flags = json.load(f)
        except FileNotFoundError:
            flags = {}
        except (OSError, ValueError):
            continue
        if not isinstance(flags, dict):
            continue
        if fps:
            flags[FPS_FLAG] = int(fps)
        elif was and str(flags.get(FPS_FLAG)) == str(was):
            del flags[FPS_FLAG]
        else:
            continue
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(flags, f, indent=2)
            done += 1
        except OSError:
            continue
    return done


def fps_apply(fps, path=SETTINGS, files=None):
    """Every Roblox opened after this runs at most `fps` (0 = Roblox's own value back). Run at each Start:
    a Roblox update makes a new version folder. Returns the flag files written."""
    fps = fps_cap(fps)
    was = int(cfg().get('fps_cap_on') or 0)
    n = fps_flag(fps, was, files)
    try:
        roblox_set(fps=fps, path=path)
    except (OSError, ValueError):
        pass                            # the flag alone
    game.save_settings({'fps_cap_on': fps})
    return n


def profiles(folder=PROFILES):
    try:
        return sorted(f[:-4] for f in os.listdir(folder) if f.lower().endswith('.xml'))
    except OSError:
        return []


def _profile(name, folder):
    if not isinstance(name, str) or not re.fullmatch(PROFILE_NAME, name.strip()):
        raise ValueError('use letters and numbers in the name, 40 at most')
    return os.path.join(folder, name.strip() + '.xml')


def profile_save(name, path=SETTINGS, folder=PROFILES):
    os.makedirs(folder, exist_ok=True)
    shutil.copyfile(path, _profile(name, folder))


def profile_apply(name, path=SETTINGS, folder=PROFILES):
    with open(_profile(name, folder), 'rb') as f:
        _put(path, f.read())


def profile_delete(name, folder=PROFILES):
    os.remove(_profile(name, folder))


# ---- Windows clock, desktop heap, multi-instance
def _admin(exe, args):
    """Windows asks the player for admin. Raises if they say no."""
    if not plat.WIN:
        raise PermissionError(multi_tools.NA)
    if ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, args, None, 0) <= 32:
        raise PermissionError('Windows permission window closed')


def clock_sync(admin=_admin):
    """Asks Windows Time to set the clock now. Without admin, Windows asks for it."""
    w32 = os.path.join(SYS32, 'w32tm.exe')
    try:
        r = subprocess.run([w32, '/resync'], capture_output=True, text=True, errors='replace', timeout=30,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return 'could not run: %s' % e
    if r.returncode == 0:
        return 'clock synced'
    if '0x80070005' in r.stdout + r.stderr or 'denied' in (r.stdout + r.stderr).lower():
        admin(w32, '/resync')
        return 'asked Windows to sync the clock'
    return ' '.join((r.stdout or r.stderr).split())[:200] or 'failed (%d)' % r.returncode


SUBSYS = r'SYSTEM\CurrentControlSet\Control\Session Manager\SubSystems'
HEAP_KB = 131072
HEAP_BAK = os.path.join(game.APP_DIR, 'desktop_heap_backup.txt')
SHARED = re.compile(r'SharedSection=(\d+),(\d+)(,\d+)?')


def heap_now():
    """(full value, desktop heap KB) or (None, None)."""
    if not plat.WIN:
        return None, None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SUBSYS) as k:
            v = winreg.QueryValueEx(k, 'Windows')[0]
        m = SHARED.search(v)
        return v, int(m.group(2)) if m else None
    except OSError:
        return None, None


def heap_value(v, kb):
    m = SHARED.search(v)
    if not m:
        raise ValueError('this PC has an unusual Windows setting, so nothing was changed')
    return v[:m.start(2)] + str(kb) + v[m.end(2):]


def _reg_write(v, admin=_admin):
    if '"' in v or v.endswith('\\'):
        raise ValueError('this PC has an unusual Windows setting, so nothing was changed')
    admin(os.path.join(SYS32, 'reg.exe'), 'add "HKLM\\%s" /v Windows /t REG_EXPAND_SZ /d "%s" /f' % (SUBSYS, v))


def heap_raise(kb=HEAP_KB, admin=_admin):
    """More room for windows (needs a restart). The first original value is kept for heap_restore."""
    v, now = heap_now()
    if v is None:
        raise ValueError('could not read a Windows setting')
    if now and now >= kb:
        return False
    new = heap_value(v, kb)
    if not os.path.exists(HEAP_BAK):
        os.makedirs(game.APP_DIR, exist_ok=True)
        with open(HEAP_BAK, 'w', encoding='utf-8') as f:
            f.write(str(now))
    _reg_write(new, admin)
    return True


def heap_restore(admin=_admin):
    try:
        with open(HEAP_BAK, encoding='utf-8') as f:
            saved = f.read().strip()
    except OSError:
        raise ValueError('nothing to undo: MMacro never changed it')
    m = SHARED.search(saved)            # a backup may hold the whole value: only its number counts
    kb = int(m.group(2)) if m else int(saved) if saved.isdigit() else 0
    if not 1024 <= kb <= HEAP_KB:
        raise ValueError('the backup is damaged, so nothing was changed')
    v, _ = heap_now()
    if v is None:
        raise ValueError('could not read a Windows setting')
    _reg_write(heap_value(v, kb), admin)
    os.remove(HEAP_BAK)


MI = {'say': ''}


def clients():
    """Every Roblox client of this Windows session, main and alts."""
    out = []
    for p in psutil.process_iter(['name']):
        try:
            if (p.info['name'] or '').lower() in game.CLIENT_EXES and p.pid != os.getpid() and game.mine(p.pid) \
                    and not game.studio_helper(p):
                out.append(p)
        except psutil.Error:
            continue
    return out


def multi_ok():
    """Holds the multi-instance guard, taking it if no Roblox has it."""
    return multi_accounts.hold_mutex()


def multi_repair(close, wait_s=3600, halt=None):
    """Thread body: close Roblox (or wait for it to close), then take the guard."""
    end = time.monotonic() + wait_s
    while not multi_ok():
        left = clients()
        if close:
            for p in left:
                try:
                    p.kill()
                except psutil.Error:
                    pass
        MI['say'] = 'Waiting for %d Roblox windows to close' % len(left) if left else 'Getting ready'
        if time.monotonic() >= end or (halt and halt.is_set()):
            MI['say'] = 'Gave up: Roblox did not close'
            return False
        time.sleep(1 if close else 3)
    MI['say'] = ''
    return True


def multi_start(close):
    if multi_ok():
        return 'several Roblox windows can already open'
    MI['say'] = 'Closing Roblox' if close else 'Waiting for Roblox to close'
    threading.Thread(target=multi_repair, args=(close, 30 if close else 3600), daemon=True).start()
    return MI['say']


# ---- the loop next to the alts
def watch(pids, halt, say):
    """One thread for all of it; every setting is read each pass so it can change while alts run."""
    state, capped, t = {}, set(), 0
    while not halt.wait(TICK_S):
        t += TICK_S
        c = cfg()
        runs = list(multi_accounts.RUN.values())
        if (state or c.get('multi_win_place', 'off') != 'off') and not bgmode.WORKER:   # windows in the worker are stacked, so no placing
            _say(say, 'place_failed', place_pass, alt_windows(pids), state, c)
        if c.get('multi_ram_cap'):
            for pid in _say(say, 'ram_cap_failed', cap_pass, runs, capped, c.get('multi_ram_cap_mb', 2048)) or []:
                say('RAM cap %d MB on alt %d' % (c.get('multi_ram_cap_mb', 2048), pid))
        if c.get('multi_popups'):
            n = _say(say, 'popups_failed', close_popups)
            if n:
                say('Closed %d Roblox launcher error popup(s)' % n)
        if c.get('multi_one_window') and t % 15 == TICK_S:
            for pid in _say(say, 'extra_windows_failed', extra_windows, runs) or []:
                say('Alt %d had more than one window, closed' % pid)
        if c.get('multi_strap_one') and t % 30 == TICK_S:
            for pid in _say(say, 'strap_failed', strap_extras) or []:
                say('Closed extra launcher helper %d' % pid)
        if c.get('multi_logs_clean') and t % 3600 == TICK_S:
            n, mb = _say(say, 'logs_failed', clean_logs, c.get('multi_logs_h', 24)) or (0, 0)
            if n:
                say('Deleted %d old Roblox logs (%.0f MB)' % (n, mb))


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    out = [(watch, (app._alt_pids, halt, say))]
    if cfg().get('multi_clock_start'):
        out.append((lambda: say('Clock: %s' % _say(say, 'clock_failed', clock_sync)), ()))
    return out
