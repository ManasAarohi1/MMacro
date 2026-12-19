# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Alt clients: paused for part of every cycle to save CPU, left free during biomes and merchants,
and the Edge WebView2 helpers they start closed."""
import atexit
import ctypes
import os
import threading
import time
from ctypes import wintypes

import psutil

import game
import plat
import multi_accounts
import multi_fish
import multi_scope
import multi_tools

CYCLE_S = 0.1               # one pause + run cycle
PLAN_S = 1.0                # who and how much: rechecked this often
EDGE_S = 5.0
MERCHANT_HOLD_S = 180.0
EDGE = 'msedgewebview2.exe'
DEFAULTS = {'multi_cpu_on': False, 'multi_cpu_game_pct': 50, 'multi_cpu_menu_pct': 80, 'multi_cpu_min_fps': 10,
            'multi_cpu_exempt': [], 'multi_cpu_wait_name': True, 'multi_cpu_hold_biome': True,
            'multi_cpu_hold_merchant': True, 'multi_cpu_edge': False}
STATE = {'status': ''}

if plat.WIN:
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    nt = ctypes.WinDLL('ntdll')
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    nt.NtSuspendProcess.argtypes = nt.NtResumeProcess.argtypes = [wintypes.HANDLE]

_lock = threading.Lock()
_frozen = set()
_closing = False
_named = set()              # (pid, start time) whose log has shown the account's name


def _nt(fn, pid):
    h = k32.OpenProcess(0x0800, False, pid)         # PROCESS_SUSPEND_RESUME
    if not h:
        return False
    try:
        return fn(h) == 0
    finally:
        k32.CloseHandle(h)


def _ps(what, pid):
    try:
        getattr(psutil.Process(pid), what)()
        return True
    except psutil.Error:
        return False


def suspend(pid):
    return _nt(nt.NtSuspendProcess, pid) if plat.WIN else _ps('suspend', pid)


def resume(pid):
    return _nt(nt.NtResumeProcess, pid) if plat.WIN else _ps('resume', pid)


def resume_all():
    with _lock:
        for pid in list(_frozen):
            resume(pid)
        _frozen.clear()


def _quit():
    global _closing
    with _lock:
        _closing = True
    resume_all()


atexit.register(_quit)


def cycle(targets, wait):
    """One CYCLE_S: every target paused, each let go after its percent of the cycle. All running on return."""
    try:
        with _lock:
            for pid in targets:
                if not _closing and pid not in _frozen and suspend(pid):
                    _frozen.add(pid)
        t0 = time.monotonic()
        for pid, pct in sorted(targets.items(), key=lambda kv: kv[1]):
            wait(t0 + CYCLE_S * pct / 100 - time.monotonic())
            with _lock:
                if pid in _frozen:
                    resume(pid)
                    _frozen.discard(pid)
        wait(t0 + CYCLE_S - time.monotonic())
    finally:
        resume_all()


def pct_of(cfg, key):
    pct = max(0, min(95, int(cfg.get(key, DEFAULTS[key]) or 0)))
    fps = max(0, min(60, int(cfg.get('multi_cpu_min_fps', DEFAULTS['multi_cpu_min_fps']) or 0)))
    return min(pct, 100 - fps * 100 // 60) if fps else pct      # a 60 FPS window keeps at least `fps`


def _has_name(run, name):
    key = (run['pid'], run.get('at'))
    if key in _named:
        return True
    try:
        with open(run.get('log') or '', 'rb') as f:
            data = f.read(8 << 20)      # ponytail: rereads up to 8 MB a second until seen, the name comes early
    except OSError:
        return False
    if name and name.lower().encode() in data.lower():
        _named.add(key)
        return True
    return False


def _event(row, cfg, now):
    if cfg.get('multi_cpu_hold_biome', True) and row.get('biome') not in (None, 'NORMAL'):
        return True
    return bool(cfg.get('multi_cpu_hold_merchant', True)) and any(now - t < MERCHANT_HOLD_S for t in row.get('merchants', {}).values())


def plan(alts, cfg, now=None):
    """({pid: percent paused}, {pid: start time} of alts in a server, words for the page)."""
    now = time.time() if now is None else now
    names = {str(a.get('user_id')): a.get('name') for a in list(alts)}
    where = {n: r for r in multi_scope.servers() for n in r['accounts']}
    exempt = {str(u) for u in cfg.get('multi_cpu_exempt') or []} | multi_fish.FISHING     # a paused alt misses its reel
    main = multi_tools.main_pid()
    out, ingame, waiting, held = {}, {}, 0, 0
    runs = [(uid, r) for uid, r in list(multi_accounts.RUN.items()) if r['pid'] != main and game._same_client(r)]
    for uid, run in runs:
        name = names.get(uid) or uid
        row = where.get(name)
        menu = not row or name in row['menu']
        if not menu:
            ingame[run['pid']] = run['at']
        if uid in exempt:
            continue
        if cfg.get('multi_cpu_wait_name', True) and not _has_name(run, names.get(uid)):
            waiting += 1
        elif row and _event(row, cfg, now):
            held += 1
        else:
            pct = pct_of(cfg, 'multi_cpu_menu_pct' if menu else 'multi_cpu_game_pct')
            if pct:
                out[run['pid']] = pct
    words = 'Limiting %d of %d alts' % (len(out), len(runs))
    if waiting:
        words += ', %d waiting for their name in the log' % waiting
    if held:
        words += ', %d at full speed for a biome or merchant' % held
    return out, ingame, words


def close_edge(clients):
    """WebView2 helpers started under these clients ({pid: start time}) closed. Never MMacro's or any other app's."""
    done = 0
    for p in psutil.process_iter(['name', 'create_time']):
        if (p.info['name'] or '').lower() != EDGE:
            continue
        try:
            chain = [q.pid for q in p.parents()]
        except psutil.Error:
            continue
        if os.getpid() in chain or not any(c in clients and p.info['create_time'] >= clients[c] - 1 for c in chain):
            continue
        try:
            p.kill()
            done += 1
        except psutil.Error:
            pass
    return done


def loop(app, halt, say):
    """Thread body until the run ends. Reads the settings every second, so they change live."""
    for r in list(multi_accounts.RUN.values()):     # a client left paused when MMacro was killed mid-cycle
        if game._same_client(r):
            resume(r['pid'])
    wait = lambda s: halt.wait(max(0.0, s))
    targets, next_plan, next_edge, closed = {}, 0.0, 0.0, 0
    try:
        while not halt.is_set():
            if time.monotonic() >= next_plan:
                next_plan = time.monotonic() + PLAN_S
                cfg = game.load_settings()
                try:
                    targets, ingame, words = plan(app.alts, cfg)
                except Exception as e:
                    targets, ingame, words = {}, {}, 'Stopped after an error'
                    say('ERROR cpu_plan_failed type=%s msg="%s"' % (type(e).__name__, e))
                if not cfg.get('multi_cpu_on'):
                    targets, words = {}, 'Off'
                if cfg.get('multi_cpu_edge') and time.monotonic() >= next_edge:
                    next_edge = time.monotonic() + EDGE_S
                    closed += close_edge(ingame)
                STATE['status'] = words + (', %d web helpers closed' % closed if closed else '')
            if targets:
                cycle(targets, wait)
            else:
                wait(0.5)
    finally:
        resume_all()
        STATE['status'] = ''


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    return [(loop, (app, halt, say))]
