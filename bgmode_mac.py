"""Background mode on macOS. Not yet tried on a real Mac.
Roblox and a headless MMacro run in a second account of this Mac, shown in a Screen Sharing window, so the real mouse
and keyboard stay free. Screen Sharing will not connect to its own Mac, so MMacro goes through a local port. The second
account's password is typed into Apple's sign-in window; MMacro never sees it. install_worker() writes a LaunchAgent
once, and the user runs it while signed in to that account."""
import getpass
import os
import plistlib
import socket
import subprocess
import threading
import time
from urllib.parse import quote

import bgmode

TARGET = 'screen'
LABEL = 'com.mmacro.bgworker'
VNC = 5900                                   # Screen Sharing's own port
RELAY = None
README = 'port/README_mac_background.md'


class Relay:
    """Passes every connection on 127.0.0.1:port on to Screen Sharing on this Mac."""

    def __init__(self, to=VNC, ports=range(5901, 5911)):
        self.to, self.socks, self.first, self.closed, self.server = to, set(), 0, False, None
        for p in ports:
            try:
                self.server = socket.create_server(('127.0.0.1', p))
                break
            except OSError:
                pass
        if not self.server:
            raise OSError('no free port for the Screen Sharing window')
        self.server.settimeout(0.5)          # so stop() ends accept()
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self.accept, daemon=True)
        self.thread.start()

    def accept(self):
        while not self.closed:
            try:
                a = self.server.accept()[0]
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                a.settimeout(None)
                b = socket.create_connection(('127.0.0.1', self.to), 5)
                b.settimeout(None)
            except OSError:
                a.close()
                continue
            self.first = self.first or time.time()
            self.socks |= {a, b}
            for src, dst in ((a, b), (b, a)):
                threading.Thread(target=self.pump, args=(src, dst), daemon=True).start()
        self.server.close()

    def pump(self, src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        self.drop(src, dst)

    def drop(self, *socks):
        for s in socks:
            self.socks.discard(s)
            try:
                s.shutdown(socket.SHUT_RDWR)             # wakes the other direction's recv
            except OSError:
                pass
            s.close()

    def stop(self):
        self.closed = True
        self.drop(*list(self.socks))
        self.thread.join(2)


def port_open(port):
    try:
        socket.create_connection(('127.0.0.1', port), 1).close()
        return True
    except OSError:
        return False


def marker():
    return os.path.join(bgmode.folder(), 'worker.json')


def facts():
    return {'sharing': port_open(VNC), 'worker': bgmode.read(marker()).get('user', '')}


def accounts():
    """The other accounts on this Mac."""
    try:
        return sorted(n for n in os.listdir('/Users') if not n.startswith('.') and os.path.isdir('/Users/' + n)
                      and n not in ('Shared', 'Guest', getpass.getuser()))
    except OSError:
        return []


def problems(cfg, f=None):
    """Plain words on everything missing, [] when Background mode can start."""
    f = f or facts()
    name, out = bgmode.rdp_user(cfg), []
    if not name or name == getpass.getuser():
        out.append('Background mode on a Mac plays in a second account of this Mac. Make one in System Settings > '
                   'Users & Groups, then pick it in Background mode\'s account list.')
    if not f.get('sharing'):
        out.append('Turn on Screen Sharing: System Settings > General > Sharing > Screen Sharing, then press Start again.')
    if name and name != getpass.getuser() and f.get('worker') != name:
        out.append('One step is still missing in the account %s: sign in to it, open the MMacro folder there and '
                   'double-click "Set up Background (second account).command" (port/setup_mac_background.command). '
                   'Having MMacro and Roblox in that account is not enough without it. Then come back here and '
                   'press Start again. More in %s.' % (name, README))
    return out


NO_WORKER = ('MMacro is not running in the second account. Sign in in the Screen Sharing window and allow Python under '
             'Accessibility and Screen Recording there; if that is done, do the one-time setup again (%s).' % README)


def share(where):
    """The folder both accounts read and write."""
    # ponytail: any account here can add files (not replace ours), so any can start or stop the macro. No secrets here:
    # settings and webhook links stay in each account's own folder.
    for d in (os.path.dirname(bgmode.ROOT), bgmode.ROOT, where):
        os.makedirs(d, exist_ok=True)
        try:
            os.chmod(d, 0o1777)
        except OSError:                      # the other account made it
            pass


def agent_path():
    return os.path.join(os.path.expanduser('~'), 'Library', 'LaunchAgents', LABEL + '.plist')


def agent():
    """Starts the worker at sign-in, and again when the shared folder changes (Start pressed)."""
    cmd = bgmode.command('--bg-worker')
    return {'Label': LABEL, 'ProgramArguments': cmd, 'RunAtLoad': True, 'LimitLoadToSessionType': 'Aqua',
            'WatchPaths': [bgmode.folder()], 'ProcessType': 'Interactive',
            'WorkingDirectory': os.path.dirname(os.path.abspath(bgmode.__file__))}


def _launchctl(*args):
    try:
        subprocess.run(['launchctl'] + list(args), capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass


def install_worker():
    """Run once while signed in to the second account. Returns the file written."""
    share(bgmode.folder())
    path = agent_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        plistlib.dump(agent(), f)
    _launchctl('bootout', 'gui/%d/%s' % (os.getuid(), LABEL))
    _launchctl('bootstrap', 'gui/%d' % os.getuid(), path)
    bgmode.write(marker(), {'user': getpass.getuser(), 'at': time.time()})
    print('MMacro Background mode is set up for the account %s.' % getpass.getuser())
    return path


def remove_worker():
    _launchctl('bootout', 'gui/%d/%s' % (os.getuid(), LABEL))
    for p in [agent_path()] + ([marker()] if bgmode.read(marker()).get('user') == getpass.getuser() else []):
        try:
            os.remove(p)
        except OSError:
            pass


def hosts():
    """The Screen Sharing window counts as connected once MMacro in the second account answers through it."""
    r = RELAY
    if not r:
        return {}
    ok = r.socks and bgmode.statuses().get(TARGET)
    return {TARGET: {'target': TARGET, 'pid': os.getpid(), 'connected_at': r.first,
                     'state': 'connected' if ok else 'waiting for you to sign in in the Screen Sharing window'}}


def open_windows(cfg, where):
    """Start pressed in the main account: say what is wanted, then open Screen Sharing on the second account."""
    global RELAY
    bad = problems(cfg)
    if bad:
        raise OSError(bad[0])
    share(where)
    old = bgmode.read(os.path.join(where, 'want.json'))
    at = old['at'] if old.get('pid') == os.getpid() and old.get('at') else time.time()
    bgmode.write(os.path.join(where, 'want.json'),
                 {'targets': [TARGET], 'pid': os.getpid(), 'born': bgmode.born(os.getpid()), 'session': 0,
                  'build': bgmode.build_id(), 'user': bgmode.me(), 'at': at, 'multi': False,
                  'account': bgmode.rdp_user(cfg)})
    RELAY = RELAY or Relay()
    subprocess.Popen(['open', '-a', 'Screen Sharing'] if RELAY.socks else
                     ['open', 'vnc://%s@localhost:%d' % (quote(bgmode.rdp_user(cfg)), RELAY.port)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop():
    """Background mode off here: close the Screen Sharing window. The worker leaves by itself once want.json is gone."""
    global RELAY
    if not RELAY:
        return
    RELAY.stop()
    RELAY = None
    try:
        subprocess.Popen(['osascript', '-e', 'quit app "Screen Sharing"'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def find_target():
    """(target, shared folder) when the main account pressed Start for this account, else None."""
    where = bgmode.folder()
    want = bgmode.read(os.path.join(where, 'want.json'))
    ok = TARGET in want.get('targets', []) and want.get('account') == getpass.getuser() and bgmode.outer_alive(want)
    return (TARGET, where) if ok else None
