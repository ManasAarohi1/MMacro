# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Alt-account helpers: anti-AFK, RAM trim, low CPU priority, small windows, low graphics."""
import ctypes
import os
import re
import shutil
import stat
import time
from ctypes import wintypes
from types import SimpleNamespace

import psutil

import game
import plat

NA = 'not available on this system'
u32 = getattr(game, 'u32', None)
if plat.WIN:
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL
    k32.SetProcessWorkingSetSizeEx.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
    k32.SetProcessWorkingSetSizeEx.restype = wintypes.BOOL

ACTIONS = {'jump': (0x20,), 'ws': (0x57, 0x53), 'zoom': (0x49, 0x4F)}
HOLD_S = 0.4
SETTLE_S = 0.03


def _ids(pids):
    return list(pids() if callable(pids) else pids)


def main_pid():
    try:
        w = game.roblox_window()
        return w.pid if w else None
    except Exception:
        return None


def windows_of(pid):
    try:
        return [w.hwnd for w in game.mkey.get_all_windows() if w.pid == pid and w.class_name == 'WINDOWSCLIENT']
    except Exception:
        return []


def alts(pids, main=None):
    main = main_pid() if main is None else main
    return [p for p in _ids(pids) if p != main]


def iconic(hwnd):
    return bool(game.u32.IsIconic(hwnd)) if plat.WIN else game._minimised(SimpleNamespace(hwnd=hwnd))


def put_back(hwnd, was_min, old):
    """After a turn in an alt's window: minimise it again if it was, and give focus back."""
    if was_min and plat.WIN:
        game.u32.ShowWindow(hwnd, 6)
    if old and old != hwnd and (not plat.WIN or game.u32.IsWindow(old)):
        game.force_foreground(old)


def _key(vk, up):
    if not plat.WIN:
        return game._key(vk, up)
    inp = game.IN(type=1, ki=game.KI(wVk=0, wScan=u32.MapVirtualKeyW(vk, 0),
                                      dwFlags=game.SCANCODE | (game.KEYUP if up else 0), time=0, dwExtraInfo=0))
    u32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def poke(hwnd, action='jump', busy=lambda: False, hold_s=HOLD_S):
    """Front the window, do the action, put focus back. False if skipped."""
    # ponytail: INPUT_LOCK blocks MMacro keys/clicks while the alt has focus (~1 s); busy() covers held actions
    with game.INPUT_LOCK:
        if busy() or game._down:
            return False
        old, was_min = game.foreground_hwnd(), iconic(hwnd)
        try:
            if not game.force_foreground(hwnd):
                return False
            time.sleep(SETTLE_S)
            for i, vk in enumerate(ACTIONS[action]):
                if i:
                    time.sleep(hold_s)
                if game.foreground_hwnd() != hwnd:
                    return False
                _key(vk, False)
                time.sleep(hold_s)
                _key(vk, True)
            time.sleep(SETTLE_S)
            return True
        finally:
            put_back(hwnd, was_min, old)


AFK = {'on': False, 'every': 0, 'since': 0.0, 'n': 0, 'last': {}, 'action': 'jump', 'pids': ()}   # last: pid -> when kept active
QUIET_S, QUIET_WAIT_S = 1.5, 120    # typing pause to wait for, max wait; no wait when a Roblox window is in front
AFK_LAST = AFK['last']     # the Accounts page shows when each alt was last kept active


def afk_opts(pid):
    """This alt's own Anti-AFK settings from the Accounts page, plus in_menu while it has not joined a server."""
    try:
        import multi_accounts
        uid = multi_accounts.account_of(pid)
        o = dict((game.load_settings().get('multi_afk_accounts') or {}).get(str(uid)) or {})
        o['in_menu'] = not (multi_accounts.RUN.get(uid) or {}).get('in', True)
        return o
    except Exception:
        return {}


def _fishing(pid):
    """The alt is fishing (its own clicks keep it active; a poke would land in its catch)."""
    try:
        import multi_accounts
        import multi_fish
        return multi_accounts.account_of(pid) in multi_fish.FISHING
    except Exception:
        return False


def _quiet(stop):
    """Wait for a typing pause, unless a Roblox window is in front. The focus swap never lands mid-word."""
    end = time.monotonic() + QUIET_WAIT_S
    while time.monotonic() < end and not stop():
        try:
            buf = ctypes.create_unicode_buffer(32)
            if plat.WIN:
                u32.GetClassNameW(game.foreground_hwnd(), buf, 32)
            if buf.value == 'WINDOWSCLIENT' or game.user_idle_s() >= QUIET_S:
                return
        except Exception:
            return
        time.sleep(0.3)


def afk_due(pids=None, main=None, now=None):
    """Alts whose Anti-AFK turn has come. A busy main loop (Auto fishing) asks this between fish."""
    if not AFK['on']:
        return []
    now = time.time() if now is None else now
    return [p for p in alts(AFK['pids'] if pids is None else pids, main)
            if now - AFK['last'].get(p, AFK['since']) >= AFK['every'] and now >= RETRY.get(p, 0) and not _fishing(p)]


def afk_now(busy=lambda: False):
    """The alts that are due, one after another, from the main loop between fish. [(pid, kept active)]"""
    out = []
    for pid in afk_due():
        _quiet(busy)
        if busy():
            break
        ok = afk_one(pid, AFK['action'], busy)
        if ok is False:
            RETRY[pid] = time.time() + RETRY_S       # no window or no focus: fishing goes on, try again later
        if ok is not None:
            out.append((pid, ok))
    return out


RETRY, RETRY_S = {}, 60


def afk_one(pid, action='jump', busy=lambda: False, opts=None):
    """One Anti-AFK action in this alt's window with its own settings. None when it is set to do nothing."""
    if _fishing(pid):
        AFK['last'][pid] = time.time()
        return None
    o = (opts or afk_opts)(pid)
    act = o.get('menu') if o.get('in_menu') and o.get('menu') else (o.get('action') or action)
    if o.get('alternate') and act in ACTIONS:
        act = list(ACTIONS)[AFK['n'] % len(ACTIONS)]
    if act not in ACTIONS:                  # 'off' or 'skip'
        AFK['last'][pid] = time.time()
        return None
    hold = min(5.0, max(0.05, float(o.get('hold_ms') or HOLD_S * 1000) / 1000))
    for hwnd in windows_of(pid)[:1]:
        if poke(hwnd, act, busy, hold):
            AFK['last'][pid] = time.time()
            return True
    return False


def afk_late(pids, now=None):
    """[(pid, minutes since the last action)] for alts Anti-AFK has not reached in time."""
    if not AFK['on']:
        return []
    now = time.time() if now is None else now
    late = AFK['every'] * 1.5 + 60
    return [(p, int((now - AFK['last'].get(p, AFK['since'])) // 60)) for p in _ids(pids)
            if now - AFK['last'].get(p, AFK['since']) > late]


def anti_afk(pids, halt, say=print, every_s=600, action='jump', busy=None, main=None, opts=None):
    """Thread body: every every_s, a short action on each alt window. pids: list or callable."""
    busy = busy or (lambda: False)
    AFK.update(on=True, every=every_s, since=time.time(), action=action, pids=pids)
    try:
        while not halt.is_set():
            for pid in alts(pids, main):
                while busy() and not halt.is_set():
                    halt.wait(0.5)
                if halt.is_set():
                    return
                if pid not in alts(pids, main):     # the wait can last hours: alt gone, its pid maybe the main's now
                    continue
                if time.time() - AFK['last'].get(pid, 0) < every_s / 2:     # the main loop did it between fish
                    continue
                _quiet(halt.is_set)
                ok = afk_one(pid, action, busy, opts)
                if ok is not None:
                    say('Anti-AFK: alt %d %s' % (pid, 'kept active' if ok else 'skipped'))
            AFK['n'] += 1
            halt.wait(every_s)
    finally:
        AFK['on'] = False


def trim(pids, threshold_mb=None):
    """Empty each process's working set. [(pid, mb_before, mb_after)] for the ones trimmed."""
    done = []
    for pid in _ids(pids) if plat.WIN else ():      # no RAM trim outside Windows
        try:
            p = psutil.Process(pid)
            before = p.memory_info().rss / 2 ** 20
            if threshold_mb is not None and before < threshold_mb:
                continue
            h = k32.OpenProcess(0x0100 | 0x0400 | 0x1000, False, pid)
            if not h:
                continue
            try:
                ok = psapi.EmptyWorkingSet(h)
            finally:
                k32.CloseHandle(h)
            if ok:
                done.append((pid, before, p.memory_info().rss / 2 ** 20))
        except psutil.Error:
            continue
    return done


def trim_loop(pids_fn, halt, every_s=15, threshold_mb=1024, say=None):
    """every_s and threshold_mb give way to the Accounts page settings, read each pass."""
    while not halt.is_set():
        cfg = game.load_settings()
        for pid, a, b in trim(pids_fn(), cfg.get('multi_trim_mb', threshold_mb) or None):
            if say:
                say('RAM: %d %.0f -> %.0f MB' % (pid, a, b))
        halt.wait(max(5, cfg.get('multi_trim_s', every_s)))


def ram_cap(pid, mb):
    """Hard RAM cap for one process until it closes. Past it, Windows pages out instead of growing."""
    if not plat.WIN:
        return False
    h = k32.OpenProcess(0x0100 | 0x0400, False, pid)        # SET_QUOTA | QUERY_INFORMATION
    if not h:
        return False
    try:
        # 0x4|0x2 = hard max on, hard min off
        return bool(k32.SetProcessWorkingSetSizeEx(h, 16 << 20, int(mb) << 20, 0x4 | 0x2))
    finally:
        k32.CloseHandle(h)


BELOW_NORMAL = 0x4000 if plat.WIN else 10        # a priority class on Windows, a nice value elsewhere


def low_cpu(runs):
    """Alt clients to below-normal CPU priority, so the main gets the CPU first. runs: [{'pid', 'at'}];
    a pid whose start time differs is another client now (maybe the main's) and is left alone."""
    done = []
    for r in runs:
        try:
            p = psutil.Process(r['pid'])
            if abs(p.create_time() - r['at']) <= 1 and p.nice() != BELOW_NORMAL:
                p.nice(BELOW_NORMAL)
                done.append(r['pid'])
        except (psutil.Error, KeyError):
            continue
    return done


def low_cpu_loop(runs_fn, halt, every_s=15):
    while not halt.is_set():
        low_cpu(runs_fn())
        halt.wait(every_s)


def grid(n, size, screen_w, gap=4):
    w, h = size
    cols = max(1, screen_w // (w + gap))
    return [((i % cols) * (w + gap), (i // cols) * (h + gap)) for i in range(n)]


def tile(pids, size=(800, 600), main=None):
    """Alt windows to size (client area), in a grid from the top left. Never activates them."""
    if not plat.WIN:
        return []
    hwnds = [h for p in alts(pids, main) for h in windows_of(p)[:1]]
    for hwnd, (x, y) in zip(hwnds, grid(len(hwnds), size, u32.GetSystemMetrics(0))):
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 4)
        o, c = wintypes.RECT(), wintypes.RECT()
        u32.GetWindowRect(hwnd, ctypes.byref(o))
        u32.GetClientRect(hwnd, ctypes.byref(c))
        dw, dh = (o.right - o.left) - c.right, (o.bottom - o.top) - c.bottom
        # 0x0414 = NOZORDER|NOACTIVATE|NOSENDCHANGING (skips Roblox's minimum size)
        u32.SetWindowPos(hwnd, 0, x, y, size[0] + dw, size[1] + dh, 0x0414)
    return hwnds


SETTINGS = os.path.join(os.getenv('LOCALAPPDATA') or '', 'Roblox', 'GlobalBasicSettings_13.xml') if plat.WIN else \
    os.path.join(plat.roblox_dir(), 'GlobalBasicSettings_13.xml')
LOW = {'FramerateCap': 30, 'GraphicsQualityLevel': 1, 'SavedQualityLevel': 1}


def low_values(text, values=LOW):
    for name, v in values.items():
        text = re.sub(r'(<(\w+) name="%s">)[^<]*(</\2>)' % name, r'\g<1>%s\3' % v, text)
    return text


def locked(path=SETTINGS):
    try:
        return not os.stat(path).st_mode & stat.S_IWRITE
    except OSError:
        return False


def lock(on, path=SETTINGS):
    """Read-only, so Roblox can't write its settings back over yours."""
    os.chmod(path, stat.S_IREAD if on else stat.S_IWRITE | stat.S_IREAD)


def low_graphics(on, path=SETTINGS, values=LOW):
    """Low FPS cap and graphics in Roblox's settings file (backup kept); off puts the backup back.
    Roblox started after this uses it, for every account on this Windows user. Keeps it locked."""
    bak = path + '.mmacro.bak'
    was = locked(path)
    if os.path.exists(path):
        lock(False, path)
    try:
        if not on:
            if os.path.exists(bak):
                os.replace(bak, path)
                return True
            return False
        if not os.path.exists(path):
            return False
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
        with open(path, encoding='utf-8', newline='') as f:
            text = f.read()
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(low_values(text, values))
        return True
    finally:
        if was and os.path.exists(path):
            lock(True, path)


WIN = os.getenv('SystemRoot') or r'C:\Windows'
HOSTS = os.path.join(WIN, 'System32', 'drivers', 'etc', 'hosts')
FIX_HOST = b'assetdelivery.roblox.com'
FIX_LINE = b'255.255.255.0 ' + FIX_HOST + b'  # MMacro merchant fix\r\n'


def _fix_line(line):
    return FIX_HOST in line.split(b'#', 1)[0].lower().split()[1:]


def merchant_fix_on(path=HOSTS):
    """True while the merchant fix line is in the hosts file, so a merchant visit shows in every account's log."""
    try:
        with open(path, 'rb') as f:
            return any(_fix_line(line) for line in f)
    except OSError:
        return False


def _as_admin(body, path):
    """Windows asks the player for admin; the file is written in place so it keeps its permissions."""
    if not plat.WIN:
        raise PermissionError('the merchant fix is ' + NA)
    new = os.path.join(game.APP_DIR, 'hosts.new')
    os.makedirs(game.APP_DIR, exist_ok=True)
    with open(new, 'wb') as f:
        f.write(body)
    sys32 = os.path.join(WIN, 'System32')
    args = '/c type "%s" > "%s" & "%s" /flushdns' % (new, path, os.path.join(sys32, 'ipconfig.exe'))
    if ctypes.windll.shell32.ShellExecuteW(None, 'runas', os.path.join(sys32, 'cmd.exe'), args, None, 0) <= 32:
        raise PermissionError('Windows did not allow the change')


def merchant_fix(on, path=HOSTS, admin=_as_admin):
    """Turns the merchant fix on or off (hosts file). True if it changed something."""
    if not plat.WIN and path == HOSTS:
        raise PermissionError('the merchant fix is ' + NA)
    if merchant_fix_on(path) == bool(on):
        return False
    with open(path, 'rb') as f:
        lines = f.read().splitlines(keepends=True)
    kept = [line for line in lines if not _fix_line(line)]
    if on:
        if kept and not kept[-1].endswith(b'\n'):
            kept[-1] += b'\r\n'
        kept.append(FIX_LINE)
    body = b''.join(kept)
    try:
        with open(path, 'r+b') as f:
            f.write(body)
            f.truncate()
    except PermissionError:
        admin(body, path)
    return True
