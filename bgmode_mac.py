"""Background mode on macOS. Not yet tried on a real Mac.
Roblox and a headless MMacro run in a second account of this Mac, shown in a Screen Sharing window, so the real mouse
and keyboard stay free. Screen Sharing will not connect to its own Mac, so MMacro goes through a local port. The second
account's password is typed into Apple's sign-in window; MMacro never sees it. install_worker() writes a LaunchAgent
once, and the user runs it while signed in to that account."""
import errno
import getpass
import os
import plistlib
import pwd
import socket
import stat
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


def hold6(port):
    """Takes the port on ::1 too, answering nothing there. "localhost" can mean that address, and another account's
    program waiting on it would get the sign-in meant for Screen Sharing. None where there is no IPv6."""
    try:
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    except OSError:
        return None
    try:
        s.bind(('::1', port))
    except OSError as e:
        s.close()
        if e.errno == errno.EADDRINUSE:
            raise
        return None
    return s


class Relay:
    """Passes every connection on 127.0.0.1:port on to Screen Sharing on this Mac."""

    def __init__(self, to=VNC, ports=range(5901, 5911)):
        self.to, self.socks, self.first, self.closed, self.server, self.held = to, set(), 0, False, None, None
        for p in ports:
            try:
                self.server = socket.create_server(('127.0.0.1', p))
                self.held = hold6(self.server.getsockname()[1])
                break
            except OSError:
                if self.server:
                    self.server.close()
                    self.server = None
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
        if self.held:
            self.held.close()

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


ACL = ('list,add_file,search,add_subdirectory,delete_child,read,write,append,delete,readattr,writeattr,readextattr,'
       'writeextattr,readsecurity,file_inherit,directory_inherit')


def uid(name):
    try:
        return pwd.getpwnam(name).pw_uid
    except (KeyError, TypeError):
        return None


def main_account():
    """The account that owns the MMacro folder. It can already change the code the second account runs, so it is the
    one the second account takes orders from."""
    return os.stat(os.path.dirname(os.path.abspath(bgmode.__file__))).st_uid


def safe(where, other):
    """That folder is only this account's and the other's: a real folder, owned by one of the two, open to no one else,
    in folders no third account can swap it out of (owned by the system or the two, sticky where all may write)."""
    ok = (os.getuid(), uid(other))
    try:
        st = os.lstat(where)
        for d in (os.path.dirname(where), os.path.dirname(os.path.dirname(where))):
            up = os.lstat(d)
            if not stat.S_ISDIR(up.st_mode) or up.st_uid not in ok + (0,) or (up.st_mode & 0o002 and not up.st_mode & stat.S_ISVTX):
                return False
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and st.st_uid in ok and not st.st_mode & 0o077


def _acl(where, other):
    try:
        subprocess.run(['chmod', '-N', where], capture_output=True, timeout=20)
        ok = subprocess.run(['chmod', '+a', 'user:%s allow %s' % (other, ACL), where], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        raise OSError('could not let the account %s into %s: %s' % (other, where, e))
    if ok.returncode:
        raise OSError('could not let the account %s into %s' % (other, where))


def share(where, other):
    """The folder the two accounts talk through: only this account and `other` can open it. Its parents are open to
    all, with the sticky bit, so each account can make it but none can move another's."""
    for d in (os.path.dirname(bgmode.ROOT), bgmode.ROOT):
        try:
            if not os.path.lexists(d):       # only a folder made here: one already there may hold someone's own files
                os.makedirs(d)
                os.chmod(d, 0o1777)
        except OSError:
            pass
    try:
        os.mkdir(where, 0o700)
    except FileExistsError:
        pass
    if os.lstat(where).st_uid == os.getuid():
        os.chmod(where, 0o700)
        _acl(where, other)
    if not safe(where, other):
        raise OSError('%s, or a folder above it, was made by another account of this Mac. Delete it, then try again.' % where)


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
    main = main_account()
    if main == os.getuid():
        raise OSError('The MMacro folder belongs to this account. Put it where both accounts can open it, made by '
                      'your main account (see %s), and run this again.' % README)
    share(bgmode.folder(), pwd.getpwuid(main).pw_name)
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
    share(where, bgmode.rdp_user(cfg))
    old = bgmode.read(os.path.join(where, 'want.json'))
    at = old['at'] if old.get('pid') == os.getpid() and old.get('at') else time.time()
    bgmode.write(os.path.join(where, 'want.json'),
                 {'targets': [TARGET], 'pid': os.getpid(), 'born': bgmode.born(os.getpid()), 'session': 0,
                  'build': bgmode.build_id(), 'user': bgmode.me(), 'at': at, 'multi': False,
                  'account': bgmode.rdp_user(cfg)})
    RELAY = RELAY or Relay()
    subprocess.Popen(['open', '-a', 'Screen Sharing'] if RELAY.socks else
                     ['open', 'vnc://%s@localhost:%d' % (quote(bgmode.rdp_user(cfg), safe=''), RELAY.port)],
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
    where, main = bgmode.folder(), main_account()
    path = os.path.join(where, 'want.json')
    try:
        mine = safe(where, pwd.getpwuid(main).pw_name) and os.lstat(path).st_uid == main and not os.path.islink(path)
    except (OSError, KeyError):
        mine = False
    want = bgmode.read(path) if mine else {}
    ok = TARGET in want.get('targets', []) and want.get('account') == getpass.getuser() and bgmode.outer_alive(want)
    return (TARGET, where) if ok else None
