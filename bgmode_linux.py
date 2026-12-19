"""Background mode on Linux: Roblox runs in a nested display, shown as one window on the desktop.
The game keeps focus and its own pointer there, so the real mouse and keyboard stay free.
On Wayland the display is Xwayland, else gamescope if installed, else Xephyr."""
import os
import shlex
import shutil
import signal
import subprocess
import time

import plat

TARGET = 'nested'
PROCS = {}                                   # pid: Popen for each process this MMacro started


def server():
    kinds = (['Xwayland'] if os.environ.get('WAYLAND_DISPLAY') else []) + ['gamescope', 'Xephyr']
    return next((s for s in kinds if shutil.which(s)), None)


def facts():
    return {'server': server(), 'sober': bool(shutil.which('flatpak')) and os.path.isdir(plat.SOBER)}


def why_not(f=None):
    """Plain words on what is missing, '' when Background mode can start."""
    f = f or facts()
    if not f['server']:
        return ('Background mode needs gamescope or Xephyr (a Wayland desktop uses its own Xwayland). Install one '
                'with your package manager (for example: sudo apt install xserver-xephyr), then press Start again.')
    if not f['sober']:
        return 'Background mode needs Sober (Roblox for Linux). Install it from sober.vinegarhq.org, then press Start again.'
    return ''


def available():
    return not why_not()


def host_file(where):
    return os.path.join(where, 'host-%s.json' % TARGET)


def running(pid, born=None):
    """True if the process is still running: one this MMacro started, or one started at `born` by an earlier MMacro.
    A pid alone is not enough, since it can belong to another program by now."""
    if pid in PROCS:
        return PROCS[pid].poll() is None
    import bgmode
    b = bgmode.born(pid)
    return None not in (b, born) and abs(b - born) < 2


def up(d):
    """The pids of a host file that still run."""
    born = d.get('born') or {}
    return [p for p in d.get('pids', []) if running(p, born.get(str(p)))]


def free_display():
    return next(n for n in range(90, 200) if not os.path.exists('/tmp/.X11-unix/X%d' % n))


def _has(tool, flag):
    """[flag] if this build of the tool knows it (a window frame needs an Xwayland built for it)."""
    try:
        out = subprocess.run([tool, '-help'], capture_output=True, text=True, timeout=5)
        return [flag] if flag in out.stdout + out.stderr else []
    except (OSError, subprocess.SubprocessError):
        return []


def key_file(where, n):
    """A new key for display n, in a file only this user can read. A display started without one lets every user of
    this PC watch it and press keys in it."""
    path = os.path.join(where, 'xauth')
    part = lambda b: len(b).to_bytes(2, 'big') + b
    key, num = os.urandom(16), str(n).encode()
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
        for family, host in ((256, os.uname().nodename.encode()), (65535, b'')):    # this PC by name, and by any name
            f.write(family.to_bytes(2, 'big') + part(host) + part(num) + part(b'MIT-MAGIC-COOKIE-1') + part(key))
    return path


def spawn(cmd, env):
    p = subprocess.Popen(cmd, env=env, start_new_session=True, close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    PROCS[p.pid] = p
    return p.pid


def start(where, size, inner, kind=None, wait_s=15):
    """Open the nested display at size ('1280x720') and run every command of inner in it, then write the host file.
    Returns the display (':90'), or '' for gamescope, which picks its own."""
    import bgmode
    stop(where)
    kind = kind or server()
    w, h = size.split('x')
    env = dict(bgmode.clean_env(), MMACRO_BG=where)
    if kind == 'gamescope':                  # ponytail: one command only, so a shell starts the rest. Not tried live.
        line = ' & '.join(shlex.join(c) for c in inner[:-1] + [['exec'] + inner[-1]])
        pids, disp = [spawn(['gamescope', '-W', w, '-H', h, '-w', w, '-h', h, '--', 'sh', '-c', line], env)], ''
        time.sleep(2)
    else:
        n = free_display()
        disp = ':%d' % n
        os.makedirs(where, exist_ok=True)
        key = key_file(where, n)
        cmd = {'Xephyr': ['Xephyr', disp, '-screen', size, '-no-host-grab', '-br', '-title', 'MMacro Roblox'],
               'Xwayland': ['Xwayland', disp, '-geometry', size] + _has('Xwayland', '-decorate'),
               'Xvfb': ['Xvfb', disp, '-screen', '0', size + 'x24']}[kind]
        pids = [spawn(cmd + ['-auth', key], env)]
        end = time.time() + wait_s
        while not os.path.exists('/tmp/.X11-unix/X%d' % n) and running(pids[0]) and time.time() < end:
            time.sleep(0.1)
        env = dict(env, DISPLAY=disp, XAUTHORITY=key)
        env.pop('WAYLAND_DISPLAY', None)     # draw in the nested display, not on the desktop
        if os.path.exists('/tmp/.X11-unix/X%d' % n) and running(pids[0]):
            pids += [spawn(c, env) for c in inner]
    ok = running(pids[0]) and (kind == 'gamescope' or len(pids) > 1)
    bgmode.write(host_file(where), {'target': TARGET, 'pid': pids[0], 'pids': pids, 'display': disp, 'kind': kind,
                                    'born': {str(p): bgmode.born(p) for p in pids},
                                    'state': 'connected' if ok else 'the Roblox window could not open',
                                    'connected_at': time.time()})
    if not ok:
        stop(where)
        raise OSError('%s did not start' % kind)
    return disp


def stop(where):
    """Close the nested display and everything started in it."""
    import bgmode
    d = bgmode.read(host_file(where))
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in reversed(up(d)):
            try:
                os.killpg(pid, sig)
            except OSError:
                pass
        end = time.time() + 3
        while up(d) and time.time() < end:
            time.sleep(0.1)
    for pid in d.get('pids', []):
        PROCS.pop(pid, None)
    try:
        os.remove(host_file(where))
    except OSError:
        pass


def hosts(where):
    import bgmode
    d = bgmode.read(host_file(where))
    return {TARGET: d} if d.get('target') and d.get('pids') and up(d) == d['pids'] else {}   # the worker is a host too


def open_windows(cfg, where):
    """Start from the outer MMacro: bring up the nested display with the worker in it. The worker opens Roblox."""
    import bgmode
    bad = why_not()
    if bad:
        raise OSError(bad)
    old = bgmode.read(os.path.join(where, 'want.json'))
    at = old['at'] if old.get('pid') == os.getpid() and old.get('at') else time.time()
    bgmode.write(os.path.join(where, 'want.json'),
                 {'targets': [TARGET], 'pid': os.getpid(), 'born': bgmode.born(os.getpid()), 'session': 0,
                  'build': bgmode.build_id(), 'user': bgmode.me(), 'at': at, 'multi': False})
    if not hosts(where):
        start(where, '%dx%d' % bgmode.size_of(cfg), [bgmode.command('--bg-worker')])


def find_target():
    """(target, folder) in the worker started by start(), else None."""
    where = os.environ.get('MMACRO_BG')
    return (TARGET, where) if where and os.path.isdir(where) else None
