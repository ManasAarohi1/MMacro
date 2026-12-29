"""Background mode: Roblox runs in a second Windows session, shown in one window that holds only the game.
The outer MMacro (the user's session) keeps the window and hosts the view. A headless worker MMacro in the other
session launches Roblox, keeps it in front and runs the macro. They talk through small json files.
Session kinds: 'child' (Windows Pro child session, same account) or 'rdp:NAME' (Remote Desktop to this PC as
account NAME; needs RDPWrapKit or another multi-session setup)."""
import base64
import ctypes
import glob
import json
import ntpath
import os
import re
import stat
import subprocess
import sys
import threading
import time
from ctypes import wintypes

import plat

CLSID_RDP = '{A0C63C30-F08D-4AB4-907C-34905D770C7D}'
IID_DISPATCH = '{00020400-0000-0000-C000-000000000046}'
IID_RDP_EXT = '{302D8188-0052-4807-806A-362B628F9AC5}'
STOCK_DLL = r'%SystemRoot%\System32\termsrv.dll'
TS_KEY = r'SYSTEM\CurrentControlSet\Services\TermService\Parameters'
OUR_KEY = r'SOFTWARE\MMacro'                 # HKLM, admin only: keeps the ServiceDll we replaced
TSC_KEY = r'SYSTEM\CurrentControlSet\Control\Terminal Server'
SIZES = ('1280x720', '1600x900', '1920x1080')   # sizes the buttons are made for
LOCAL = plat.data_dir()
ROOT = (os.path.join(os.environ.get('ProgramData') or r'C:\ProgramData', 'MMacro', 'background') if plat.WIN
        else '/Users/Shared/MMacro/background' if plat.MAC else os.path.join(LOCAL, 'background'))
SNAPSHOT = os.path.join(LOCAL, 'background_settings.json')   # same account only: may hold a webhook link
BUILD = os.path.join(LOCAL, 'background_build.json')         # same account only: the MMacro a worker hands over to
DEFAULTS = {'bg_on': False, 'bg_swap': False, 'bg_ready': None, 'bg_refused': None, 'bg_size': SIZES[0], 'bg_rdp': False, 'bg_rdp_user': os.environ.get('USERNAME', ''), 'bg_second_on': False, 'bg_second_multi': False, 'bg_per_window': 4, 'bg_second': '',
            'bg_pw': '', 'bg_second_pw': '', 'bg_self': False}
WORKER = False                               # True in the headless copy inside the background session
ALTS = 'all'                                 # the alts this window plays: 'all', 'none', or window 1 / 2's share
STALE_S = 15.0


def _hwnd_first():
    """A window handle can be past 2**31, too big for ctypes' default int: say the first argument is a handle."""
    u = ctypes.windll.user32
    for name, n in (('ShowWindow', 2), ('MoveWindow', 6), ('InvalidateRect', 3), ('SetTimer', 4), ('GetClientRect', 2),
                    ('GetClassNameW', 3), ('GetWindowRect', 2), ('IsIconic', 1), ('IsWindowVisible', 1),
                    ('GetWindowTextLengthW', 1), ('PostMessageW', 4), ('SetForegroundWindow', 1), ('SetWindowPos', 7),
                    ('SetWindowLongW', 3), ('GetWindowLongW', 2), ('GetWindowThreadProcessId', 2)):
        f = getattr(u, name)
        if not getattr(f, 'argtypes', None):    # keep fuller lists set elsewhere
            f.argtypes = [wintypes.HWND] + [ctypes.c_void_p] * (n - 1)    # Windows wants every argument listed
    u.GetForegroundWindow.restype = wintypes.HWND   # compares equal to handles from callbacks


if plat.WIN:
    _hwnd_first()


def me():
    if plat.MAC:
        return 'shared'                      # the two accounts of bgmode_mac use one folder
    return re.sub(r'[^\w.-]', '_', os.environ.get('USERDOMAIN', '') + '.' + os.environ.get('USERNAME', ''))


def folder(user=None):
    return os.path.join(ROOT, user or me())


def read(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def ask(where):
    """want.json as a dict ({} once it is gone), or None when it could not be read just now (being rewritten)."""
    try:
        with open(os.path.join(where, 'want.json'), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def write(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = '%s.%d.%d.tmp' % (path, os.getpid(), threading.get_ident())     # two starts at once don't share a tmp file
    try:
        os.remove(tmp)                      # left by a crash, or a link another account put there
    except OSError:
        pass
    with open(tmp, 'x', encoding='utf-8') as f:     # new file only: never writes through a link
        json.dump(d, f)
    for i in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:             # antivirus or a reader holds it
            if i == 9:
                raise
            time.sleep(0.05)


def tag(target):
    return re.sub(r'[^\w.-]', '_', target)


def rdp_user(cfg):
    """The account for the main Remote Desktop window: the one picked, else this one (what the page shows)."""
    return (cfg.get('bg_rdp_user') or os.environ.get('USERNAME', '')).strip()


def uses_rdp(cfg):
    """Remote Desktop for the main window: picked, or RDPWrapKit is on this PC (nothing to set up), unless
    "Pause RDPWrapKit" chose Windows' own way."""
    if not plat.WIN:
        return False
    return cfg.get('bg_rdp') is True or (cfg.get('bg_swap') is not True and is_wrap(service_dll()))


def needs_password(cfg):
    """The account whose Windows password Start must ask for once (none saved, or Windows refuses it now), else None.
    Both ways need it: Remote Desktop signs in with it, and Windows' own second desktop asks for it after a PIN sign-in."""
    if not plat.WIN:
        return None
    if cfg.get('bg_on') is not True or cfg.get('bg_self') is True:     # "Sign in myself": Windows asks in the window
        return None
    name = rdp_user(cfg) if uses_rdp(cfg) else os.environ.get('USERNAME', '')
    pw = unprotect(cfg.get('bg_pw') or '')
    if not pw and not uses_rdp(cfg) and no_password(name):     # no password to save: Windows' own desktop asks in
        return None                                             # its window, where the PIN works
    return name if name and (not pw or password_ok(name, pw) is False) else None


def targets(cfg):
    """Sessions this account's Background mode shows, in window order."""
    if not plat.WIN:
        return ['screen' if plat.MAC else 'nested']
    first = 'rdp:' + rdp_user(cfg) if uses_rdp(cfg) else 'child'
    second = (cfg.get('bg_second') or '').strip() if cfg.get('bg_second_on') is True else ''
    return [first] + (['rdp:' + second] if second else [])


def size_of(cfg):
    s = cfg.get('bg_size') if cfg.get('bg_size') in SIZES else SIZES[0]
    w, h = s.split('x')
    return int(w), int(h)


def command(*args):
    """This MMacro started again with args: the exe itself, or python + run.py from source."""
    if getattr(sys, 'frozen', False):
        return [sys.executable] + list(args)
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py')] + list(args)


def build_id():
    """Which MMacro this is: how it starts a worker and, for the exe, when it was built (an update in place too)."""
    cmd = command('--bg-worker')
    try:
        return [cmd, round(os.path.getmtime(cmd[0])) if getattr(sys, 'frozen', False) else 0]
    except OSError:
        return [cmd, 0]


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(('_PYI_', '_MEIPASS'))}


def log(msg):
    """A background line in logs.txt from the window process, which has no logger of its own."""
    now = time.time()
    level, _, rest = msg.partition(' ')
    if level not in ('INFO', 'WARN', 'ERROR'):
        level, rest = 'INFO', msg
    line = '%s.%03d %-5s %-10s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now)), now % 1 * 1000, level,
                                        'background', rest)
    try:
        with open(os.path.join(plat.data_dir(), 'logs.txt'), 'a',
                  encoding='utf-8') as f:
            f.write(line)
    except OSError:
        pass


def start_facts(cfg, f):
    """One line on how this PC's Background mode is set up, for logs.txt."""
    if plat.MAC:
        return 'start_check route=screen_sharing sharing=%s worker_set_up=%s' % (f.get('sharing'), bool(f.get('worker')))
    if not plat.WIN:
        return 'start_check route=nested size=%dx%d server=%s roblox=%s' % (*size_of(cfg), f.get('server'), f.get('sober'))
    dll = 'rdpwrapkit' if is_wrap(f.get('dll')) else 'windows' if is_stock(f.get('dll')) else 'other'
    return ('start_check route=%s targets=%s size=%dx%d password=%s termsrv=%s child_sessions=%s one_per_user=%s '
            'hello_only=%s pin_sign_in=%s rdp_off=%s store_only=%s edition=%s riot=%s port=%s'
            % ('remote_desktop' if uses_rdp(cfg) else 'child', ','.join(targets(cfg)), *size_of(cfg),
               'saved' if cfg.get('bg_pw') else 'none', dll, f.get('child_on'), f.get('one_per_user'), f.get('hello_only'),
               f.get('pin'), f.get('rdp_off'), f.get('store_only'), f.get('edition') or '?', riot_open(), f.get('port')))


# ------------------------------------------------------------------ Windows facts
def session_of(pid):
    if not plat.WIN:
        return 0
    s = wintypes.DWORD()
    ok = ctypes.windll.kernel32.ProcessIdToSessionId(wintypes.DWORD(int(pid)), ctypes.byref(s))
    return s.value if ok else None


def cut_off():
    """No window shows this session any more: Roblox in here can't draw or take a click."""
    if not plat.WIN:
        return False
    w = ctypes.windll.wtsapi32
    w.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                              ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
    buf, n = ctypes.c_void_p(), wintypes.DWORD()
    if not w.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 8, ctypes.byref(buf), ctypes.byref(n)):   # WTSConnectState
        return False
    state = ctypes.cast(buf, ctypes.POINTER(ctypes.c_int)).contents.value
    w.WTSFreeMemory(buf)
    return state == 4                                               # WTSDisconnected


def _session_user(session):
    w = ctypes.windll.wtsapi32
    w.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                              ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
    buf, n = ctypes.c_void_p(), wintypes.DWORD()
    if not w.WTSQuerySessionInformationW(None, session, 5, ctypes.byref(buf), ctypes.byref(n)):   # WTSUserName
        return ''
    name = ctypes.wstring_at(buf.value) if buf.value else ''
    w.WTSFreeMemory(buf)
    return name


def signed_in(target):
    """Has Windows' sign-in in that window finished? A session at the sign-in screen has no account name yet."""
    try:
        if target == 'child':
            s = child_session()
            return s is not None and bool(_session_user(s))
        w, own = ctypes.windll.wtsapi32, session_of(os.getpid())

        class Info(ctypes.Structure):
            _fields_ = [('id', wintypes.DWORD), ('station', wintypes.LPWSTR), ('state', ctypes.c_int)]
        p, n = ctypes.POINTER(Info)(), wintypes.DWORD()
        w.WTSEnumerateSessionsW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                            ctypes.POINTER(ctypes.POINTER(Info)), ctypes.POINTER(wintypes.DWORD)]
        if not w.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(p), ctypes.byref(n)):
            return False
        try:
            ids = [p[i].id for i in range(n.value) if p[i].state == 0 and p[i].id != own]    # 0: active
        finally:
            w.WTSFreeMemory(p)
        name = target[4:]
        return any(u and (u.lower() == name.lower() or (is_me(name) and is_me(u))) for u in map(_session_user, ids))
    except (AttributeError, OSError, ValueError):
        return False                    # can't tell: keep Windows' sign-in in view


def shown(now, asks, signed, status, stuck):
    """Does the Background window show the session itself? Only while Windows asks to sign in, Roblox is up, or stuck."""
    return stuck or bool(status.get('roblox')) or (asks and now == 1 and not signed and not status)


def starting(status):
    """The window's line while connected and Roblox is not up yet."""
    if not status or status.get('running'):
        return 'Starting Roblox...'
    return ('Roblox did not open. The MMacro window says why' if status.get('why')
            else 'Roblox opens here once you press Start in MMacro')


def alive(pid, session):
    """Is pid still running in that session? Works across sessions of the same account."""
    try:
        return bool(pid) and session_of(pid) == session
    except (TypeError, ValueError, OSError):
        return False


def born(pid):
    """When that process started, or None. Readable across accounts, which its session is not."""
    try:
        import psutil
        return psutil.Process(int(pid)).create_time()
    except Exception:
        return None


def outer_alive(want):
    """The MMacro that wrote want.json is still open: same pid and same start (a reused pid has another)."""
    b = born(want.get('pid'))
    if b is None or abs(b - (want.get('born') or -9)) >= 2:
        return False
    s = session_of(want['pid'])                                     # None for another account's process
    return s is None or s == want.get('session')


def _sid_text(psid):
    a, k = ctypes.WinDLL('advapi32'), ctypes.WinDLL('kernel32')
    s = ctypes.c_void_p()
    if not psid or not a.ConvertSidToStringSidW(ctypes.c_void_p(psid), ctypes.byref(s)):
        return None
    k.LocalFree.argtypes = [ctypes.c_void_p]
    try:
        return ctypes.wstring_at(s.value)
    finally:
        k.LocalFree(s)


def my_sid():
    try:
        a, k = ctypes.WinDLL('advapi32'), ctypes.WinDLL('kernel32')
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        tok, buf, n = ctypes.c_void_p(), ctypes.create_string_buffer(256), wintypes.DWORD()
        if not a.OpenProcessToken(ctypes.c_void_p(k.GetCurrentProcess()), 8, ctypes.byref(tok)):    # TOKEN_QUERY
            return None
        try:
            ok = a.GetTokenInformation(tok, 1, buf, 256, ctypes.byref(n))                            # TokenUser
        finally:
            k.CloseHandle(tok)
        return _sid_text(ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]) if ok else None
    except (AttributeError, OSError):
        return None


def name_sid(name):
    try:
        sid, n, dom = ctypes.create_string_buffer(256), wintypes.DWORD(256), ctypes.create_unicode_buffer(256)
        dn, use = wintypes.DWORD(256), wintypes.DWORD()
        if not ctypes.WinDLL('advapi32').LookupAccountNameW(None, ctypes.c_wchar_p(name), sid, ctypes.byref(n), dom,
                                                            ctypes.byref(dn), ctypes.byref(use)):
            return None
        return _sid_text(ctypes.addressof(sid))
    except (AttributeError, OSError):
        return None


def is_me(name):
    """Is that account name this account, however it is written: name, PC\\name or the Microsoft account's mail?"""
    name = (name or '').strip()
    if not name:
        return False
    if plat.MAC:
        import getpass
        return name == getpass.getuser()
    if name.lower() in (os.environ.get('USERNAME', '').lower(), me().lower()):
        return True
    if name.lower().startswith('microsoftaccount\\'):       # drop the prefix: the mail is the name
        name = name.split('\\', 1)[1]
    s = name_sid(name)
    return bool(s) and s == my_sid()


ADMINS = ('S-1-5-32-544', 'S-1-5-18')                               # Administrators, SYSTEM


def owner_sid(path):
    """Windows' id of the account that made that file or folder, or None."""
    try:
        owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
        if ctypes.WinDLL('advapi32').GetNamedSecurityInfoW(ctypes.c_wchar_p(path), 1, 1, ctypes.byref(owner), None, None,
                                                           None, ctypes.byref(sd)):
            return None
        k = ctypes.WinDLL('kernel32')
        k.LocalFree.argtypes = [ctypes.c_void_p]
        try:
            return _sid_text(owner.value)
        finally:
            k.LocalFree(sd)
    except (AttributeError, OSError):
        return None


def mine_folder(path):
    """Was that file or folder made by this account or an admin? Any account may create things under ProgramData."""
    if not plat.WIN:
        return True
    try:
        if os.lstat(path).st_file_attributes & 0x400:      # a link: Windows would answer for the folder it leads to
            return False
    except (OSError, AttributeError):
        pass
    who = owner_sid(path)
    if who is None:
        return not os.path.lexists(path) and hasattr(ctypes, 'WinDLL')     # nothing there yet: this account makes it
    return who in (my_sid(),) + ADMINS


def lock_folder(cfg):
    """This account's folder: only it, admins and the account picked for the second window may open it, and what
    any other account left in it is removed. Raises OSError if Windows refuses."""
    path = folder()
    os.makedirs(path, exist_ok=True)
    second = [name_sid(t[4:]) for t in targets(cfg) if t.startswith('rdp:') and not is_me(t[4:])]
    sddl = 'D:P(A;OICI;FA;;;%s)(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OIIO;FA;;;CO)' % my_sid()
    # that account's MMacro may read what is wanted and add its status file, not change ours
    sddl += ''.join('(A;OICI;FR;;;%s)(A;;0x100002;;;%s)' % (s, s) for s in second if s)
    a, k = ctypes.WinDLL('advapi32'), ctypes.WinDLL('kernel32')
    sd, dacl, has, dflt = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.BOOL(), wintypes.BOOL()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(ctypes.c_wchar_p(sddl), 1, ctypes.byref(sd), None):
        raise OSError('Windows would not build the folder rule')
    k.LocalFree.argtypes = [ctypes.c_void_p]
    try:
        a.GetSecurityDescriptorDacl(sd, ctypes.byref(has), ctypes.byref(dacl), ctypes.byref(dflt))
        a.SetNamedSecurityInfoW.argtypes = [ctypes.c_wchar_p, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.c_void_p, ctypes.c_void_p]
        err = a.SetNamedSecurityInfoW(path, 1, 0x80000004, None, None, dacl, None)      # DACL, no inherited rules
    finally:
        k.LocalFree(sd)
    if err:
        raise OSError('Windows would not close %s to other accounts (error %d)' % (path, err))
    ok = set((my_sid(),) + ADMINS + tuple(s for s in second if s))
    for n in os.listdir(path):                                      # MMacro keeps plain files here, nothing else
        p = os.path.join(path, n)
        st = os.lstat(p)
        link = stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)    # symlink or junction
        folder_ = stat.S_ISDIR(st.st_mode)
        if not (link or folder_ or owner_sid(p) not in ok):
            continue
        try:
            if folder_ or os.path.isdir(p):
                os.rmdir(p)                                         # the link itself, never what it points at
            else:
                os.remove(p)
        except OSError as e:
            raise OSError('could not clear %s, which another account left in MMacro\'s folder: %s' % (p, e))


def sid_name(sid):
    """PC\\name of that Windows id, or None."""
    try:
        a, k = ctypes.WinDLL('advapi32'), ctypes.WinDLL('kernel32')
        p = ctypes.c_void_p()
        if not a.ConvertStringSidToSidW(ctypes.c_wchar_p(sid), ctypes.byref(p)):
            return None
        k.LocalFree.argtypes = [ctypes.c_void_p]
        try:
            name, dom = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
            n, dn, use = wintypes.DWORD(256), wintypes.DWORD(256), wintypes.DWORD()
            ok = a.LookupAccountSidW(None, p, name, ctypes.byref(n), dom, ctypes.byref(dn), ctypes.byref(use))
            return ntpath.join(dom.value, name.value) if ok else None
        finally:
            k.LocalFree(p)
    except (AttributeError, OSError, TypeError):
        return None


def theirs(where):
    """[folder, Windows id of its owner] if that folder and its want.json were both made by that one account."""
    who = owner_sid(where)
    if who and who != my_sid() and owner_sid(os.path.join(where, 'want.json')) == who:
        return [os.path.basename(where), who]
    return None


def asking():
    """[folder, owner's Windows id] of another account that picked this one for its second window and is not
    answered here yet, else None. The owner is who made the files, not what they claim."""
    if not plat.WIN:
        return None
    cfg = _cfg()
    for want_path in glob.glob(os.path.join(ROOT, '*', 'want.json')):
        where = os.path.dirname(want_path)
        got = theirs(where)
        if got is None or os.path.normcase(where) == os.path.normcase(folder()):
            continue
        if any(isinstance(t, str) and t.startswith('rdp:') and is_me(t[4:]) for t in read(want_path).get('targets', [])):
            if got not in (cfg.get('bg_ready'), cfg.get('bg_refused')):
                return got
    return None


def loopback():
    """Was this session opened from this PC itself? False for a Remote Desktop sign-in from another device."""
    try:
        w = ctypes.WinDLL('wtsapi32')
        buf, n = ctypes.c_void_p(), wintypes.DWORD()
        if not w.WTSQuerySessionInformationW(None, wintypes.DWORD(0xFFFFFFFF), 14, ctypes.byref(buf), ctypes.byref(n)):
            return True                                             # 14: WTSClientAddress, of this session
        w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        try:
            raw = ctypes.string_at(buf.value, min(n.value, 24))
        finally:
            w.WTSFreeMemory(buf)
        family = int.from_bytes(raw[:4], 'little')
        return not (family == 23 or (family == 2 and raw[6] != 127))   # IPv4 sits 2 bytes into the address
    except (AttributeError, OSError, IndexError):
        return True


def accounts():
    """Names of the Windows accounts on this PC that can sign in."""
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.accounts()
    class User(ctypes.Structure):                                   # USER_INFO_1
        _fields_ = [('name', wintypes.LPWSTR), ('pw', wintypes.LPWSTR), ('age', wintypes.DWORD), ('priv', wintypes.DWORD),
                    ('home', wintypes.LPWSTR), ('comment', wintypes.LPWSTR), ('flags', wintypes.DWORD),
                    ('script', wintypes.LPWSTR)]
    try:
        n = ctypes.WinDLL('netapi32')
        buf, got, total = ctypes.POINTER(User)(), wintypes.DWORD(), wintypes.DWORD()
        if n.NetUserEnum(None, 1, 2, ctypes.byref(buf), wintypes.DWORD(0xFFFFFFFF), ctypes.byref(got), ctypes.byref(total),
                         None):                                     # level 1, normal accounts, no size limit
            return []
        n.NetApiBufferFree.argtypes = [ctypes.c_void_p]
        try:
            return [buf[i].name for i in range(got.value) if not buf[i].flags & 2]      # 2: turned off (Guest...)
        finally:
            n.NetApiBufferFree(buf)
    except (AttributeError, OSError):
        return []


def child_session():
    s = wintypes.ULONG()
    try:
        return s.value if ctypes.windll.wtsapi32.WTSGetChildSessionId(ctypes.byref(s)) else None
    except (AttributeError, OSError):
        return None


def _reg(root, path, name):
    import winreg
    try:
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def rdp_port():
    """The port Remote Desktop listens on here: 3389 unless it was changed (RDPWrapKit's setup can)."""
    import winreg
    return _reg(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp',
                'PortNumber') or 3389


def service_dll():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, TS_KEY) as k:
            v, kind = winreg.QueryValueEx(k, 'ServiceDll')     # REG_EXPAND_SZ comes back unexpanded
            return v
    except OSError:
        return None


def is_stock(dll):
    return bool(dll) and ntpath.basename(dll).lower() == 'termsrv.dll'


def is_wrap(dll):
    return bool(dll) and ntpath.basename(dll).lower() == 'termwrap.dll'


def facts():
    """What decides which kind of session works here. Never raises."""
    if plat.LINUX:
        import bgmode_linux
        return bgmode_linux.facts()
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.facts()
    import winreg
    f = {'edition': '', 'child_on': None, 'dll': None, 'hello_only': False, 'pin': False, 'rdp_off': False,
         'one_per_user': True}
    try:
        f['edition'] = _reg(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'EditionID') or ''
        f['dll'] = service_dll()
        ts = r'SYSTEM\CurrentControlSet\Control\Terminal Server'
        f['rdp_off'] = _reg(winreg.HKEY_LOCAL_MACHINE, ts, 'fDenyTSConnections') == 1
        last = str(_reg(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\LogonUI',
                        'LastLoggedOnProvider')).upper()
        f['pin'] = last == '{D6886603-9D2F-4EB2-B667-1971041FA96B}'
        f['hello_only'] = (_reg(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device',
                                'DevicePasswordLessBuildVersion') == 2
                           and last != '{60B78E88-EAD8-445C-9CFD-0B87F74EA6CD}')    # last sign-in by password: it works
        f['one_per_user'] = _reg(winreg.HKEY_LOCAL_MACHINE, ts, 'fSingleSessionPerUser') != 0
        f['port'] = rdp_port()
        on = wintypes.BOOL()
        if ctypes.windll.wtsapi32.WTSIsChildSessionsEnabled(ctypes.byref(on)):
            f['child_on'] = bool(on.value)
        import game
        f['store_only'] = not (game.player_command('roblox') or game.player_command('roblox-player'))
    except Exception:
        pass
    return f


def problems(cfg, f=None):
    """[(fixable_by_admin, plain words)] standing between this PC and Background mode. Words for people who don't
    know Windows: no file names, no "session"."""
    if plat.MAC:
        import bgmode_mac
        return [(False, t) for t in bgmode_mac.problems(cfg, f)]
    if plat.LINUX:
        import bgmode_linux
        bad = bgmode_linux.why_not(f)
        return [(False, bad)] if bad else []
    f = facts() if f is None else f
    out, ts = [], targets(cfg)
    if 'child' in ts:
        if f['edition'].lower().startswith('core'):
            out.append((False, 'Background Mode needs Windows Pro, and this PC has Windows Home. It also works '
                               'with RDPWrapKit: install it from rdpwrapkit.cpdx4.space and keep Pause RDPWrapKit '
                               'off.'))
        else:
            if f['child_on'] is False:
                out.append((True, 'Turn on a Windows setting that allows a second, hidden desktop.'))
            if not is_stock(f['dll']):
                out.append((True, 'Pause RDPWrapKit while Background Mode runs.') if cfg.get('bg_swap') is True
                           else (False, 'Another program on this PC stops Background Mode from starting.'
                                 + (' It is in %s. Uninstall it or pause it.' % ntpath.dirname(os.path.expandvars(f['dll'])) if f['dll'] else '')))
    rdp = [t for t in ts if t.startswith('rdp:')]
    child_pw = 'child' in ts and cfg.get('bg_self') is not True       # Windows' own second desktop takes a PIN when it asks
    if f['hello_only'] and (child_pw or any(is_me(t[4:]) for t in rdp)):     # Remote Desktop only ever takes the password
        out.append((False, 'Windows only lets you sign in with a PIN or your face. Open Settings > Accounts > '
                           'Sign-in options and turn off "only allow Windows Hello sign-in" (on Windows 10: '
                           '"Require Windows Hello sign-in for Microsoft accounts"). Then sign out and sign back '
                           'in with your password.' + (' Or turn on Manual Sign-In: your PIN works there.'
                                                                  if child_pw else '')))
    if f.get('store_only'):
        out.append((False, 'Background Mode needs Roblox from roblox.com, not the Microsoft Store one. Install it '
                           'from roblox.com/download, then press Start again.'))
    if 'rdp:' in rdp:
        out.append((False, 'MMacro could not find your Windows account name. Sign out of Windows and back in, then '
                           'try again.'))
    if rdp:
        if f['rdp_off']:
            out.append((False, 'Remote Desktop is off. Turn it on in Settings > System > Remote Desktop.'))
        if not is_wrap(f['dll']) and not f['edition'].lower().startswith('server'):
            out.append((False, 'This needs RDPWrapKit. Install it from rdpwrapkit.cpdx4.space, or turn Second '
                               'Roblox Window off.'))
        if any(is_me(t[4:]) for t in rdp) and f['one_per_user']:
            out.append((True, 'Turn on a Windows setting that lets your account have a second desktop.'))
        for t in [t for t in rdp if t[4:] and t != ts[0]]:         # the main window's password is asked at Start
            if not unprotect(cfg.get('bg_pw' if t == ts[0] else 'bg_second_pw') or ''):
                out.append((False, 'Save the password for %s just below: your Microsoft account password (not your PIN).' % t[4:]))
    if 'child' in ts and rdp and not is_wrap(f['dll']):
        out.append((False, 'The second window needs RDPWrapKit too. Keep Pause RDPWrapKit off, or turn Second '
                           'Roblox Window off.'))
    return out


# ---- passwords (Windows' own per-account encryption)
class _Blob(ctypes.Structure):
    _fields_ = [('n', wintypes.DWORD), ('p', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, enc):
    c = ctypes.windll.crypt32
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    fn = c.CryptProtectData if enc else c.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):     # 1: never show a prompt
        raise OSError('Windows could not %s the password' % ('lock' if enc else 'open'))
    try:
        return ctypes.string_at(dst.p, dst.n)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.p)


_CHECKED = {}


def password_ok(name, text):
    """Does Windows take this password for that account? None when it can't tell (the account may not sign in here).
    Each answer is kept: the page asks every few seconds, and repeated wrong sign-ins can lock an account."""
    import hashlib
    key = (name.lower(), hashlib.sha256(text.encode('utf-8')).hexdigest())
    if key not in _CHECKED:
        _CHECKED[key] = _password_ok(name, text)
    return _CHECKED[key]


def _password_ok(name, text):
    err = _sign_in(name, text)
    return True if err == 0 else False if err == 1326 else None     # 1326: wrong name or password


def ask_password(name):
    """Windows' own password box for that account (nothing is kept). The password, or '' if closed."""
    c = ctypes.WinDLL('credui')

    class Info(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('owner', wintypes.HWND), ('text', wintypes.LPCWSTR),
                    ('caption', wintypes.LPCWSTR), ('banner', wintypes.HANDLE)]
    info = Info(ctypes.sizeof(Info), None, 'MMacro opens Roblox in its own window as %s. Type that Windows password '
                '(not the PIN). It is not saved.' % name, 'MMacro Background Mode', None)
    n = wintypes.DWORD()
    c.CredPackAuthenticationBufferW(0, name, '', None, ctypes.byref(n))
    pre = ctypes.create_string_buffer(n.value)
    c.CredPackAuthenticationBufferW(0, name, '', pre, ctypes.byref(n))
    error = 0
    for _ in range(3):
        pkg, out, size, keep = wintypes.ULONG(), ctypes.c_void_p(), wintypes.ULONG(), wintypes.BOOL()
        if c.CredUIPromptForWindowsCredentialsW(ctypes.byref(info), error, ctypes.byref(pkg), pre, n, ctypes.byref(out),
                                                ctypes.byref(size), ctypes.byref(keep), 0x21):   # generic, this account only
            return ''                                       # closed
        u, d, pw = (ctypes.create_unicode_buffer(257) for _ in range(3))
        lu, ld, lp = wintypes.DWORD(257), wintypes.DWORD(257), wintypes.DWORD(257)
        ok = c.CredUnPackAuthenticationBufferW(0, out, size, u, ctypes.byref(lu), d, ctypes.byref(ld), pw, ctypes.byref(lp))
        ctypes.memset(out, 0, size.value)
        ctypes.windll.ole32.CoTaskMemFree(out)
        text = pw.value if ok else ''
        ctypes.memset(pw, 0, ctypes.sizeof(pw))
        if text and password_ok(name, text) is not False:
            return text
        error = 1326                                        # Windows' "wrong password" line in the box
    return ''


def no_password(name):
    """True when that account has no Windows password: Windows opens no second desktop without one."""
    key = (name.lower(), None)
    if key not in _CHECKED:
        _CHECKED[key] = _sign_in(name, '') in (0, 1327)            # 1327: a blank password is refused
    return _CHECKED[key]


def _sign_in(name, text):
    """0 when Windows takes this name and password, else its error number."""
    name = (name or '').strip()
    if name.lower().startswith('microsoftaccount\\'):
        name = name.split('\\', 1)[1]
    user, dom = name.split('\\', 1)[::-1] if '\\' in name else (name, None if '@' in name else '.')
    a = ctypes.WinDLL('advapi32', use_last_error=True)
    tok = wintypes.HANDLE()
    if a.LogonUserW(user, dom, text, 3, 0, ctypes.byref(tok)):     # network logon, as Remote Desktop uses
        ctypes.windll.kernel32.CloseHandle(tok)
        return 0
    return ctypes.get_last_error()


def protect(text):
    return base64.b64encode(_dpapi(text.encode('utf-16-le'), True)).decode() if text else ''


def unprotect(blob):
    try:
        return _dpapi(base64.b64decode(blob), False).decode('utf-16-le') if blob else ''
    except Exception:
        return ''


# ------------------------------------------------------------------ admin step (runs elevated: --bg-admin on|off)
def admin(on):
    """The machine-wide switches, as admin. Only ever writes Windows' own termsrv.dll or the TermWrap.dll it
    replaced, which it keeps under HKLM (admins only), never a path from a user-writable file."""
    import winreg
    w = ctypes.windll.wtsapi32
    hk = winreg.HKEY_LOCAL_MACHINE
    cfg = {k: v for k, v in (a.split('=', 1) for a in sys.argv if '=' in a)}
    dll, saved = service_dll(), _reg(hk, OUR_KEY, 'ServiceDll')
    new = None
    if on:
        if cfg.get('child') == '1':
            w.WTSEnableChildSessions(True)
            if not is_stock(dll):
                if is_wrap(dll):
                    with winreg.CreateKeyEx(hk, OUR_KEY, 0, winreg.KEY_SET_VALUE) as k:
                        winreg.SetValueEx(k, 'ServiceDll', 0, winreg.REG_EXPAND_SZ, dll)
                    new = STOCK_DLL
        if cfg.get('two') == '1':
            if _reg(hk, OUR_KEY, 'OneSession') is None:             # keep the old value to restore later
                was = _reg(hk, TSC_KEY, 'fSingleSessionPerUser')
                with winreg.CreateKeyEx(hk, OUR_KEY, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, 'OneSession', 0, winreg.REG_DWORD, 1 if was is None else int(was))
            with winreg.OpenKey(hk, TSC_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, 'fSingleSessionPerUser', 0, winreg.REG_DWORD, 0)
    else:
        w.WTSEnableChildSessions(False)
        was = _reg(hk, OUR_KEY, 'OneSession')
        if was is not None:
            with winreg.OpenKey(hk, TSC_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, 'fSingleSessionPerUser', 0, winreg.REG_DWORD, int(was))
            with winreg.OpenKey(hk, OUR_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, 'OneSession')
        if is_wrap(saved) and os.path.isfile(os.path.expandvars(saved)) and is_stock(dll):
            new = saved
        if saved is not None:
            try:
                with winreg.OpenKey(hk, OUR_KEY, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, 'ServiceDll')
            except OSError:
                pass
    if new:
        with winreg.OpenKey(hk, TS_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, 'ServiceDll', 0, winreg.REG_EXPAND_SZ, new)
        net = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'net.exe')
        no_window = 0x08000000
        subprocess.call([net, 'stop', 'TermService', '/y'], creationflags=no_window)
        subprocess.call([net, 'start', 'TermService'], creationflags=no_window)
        subprocess.call([net, 'start', 'UmRdpService'], creationflags=no_window)
    return 0


def needs_admin(cfg, on, f=None):
    """The --bg-admin arguments this change needs, or None if nothing needs admin."""
    if not plat.WIN:
        return None
    f = facts() if f is None else f
    ts = targets(cfg)
    swap = cfg.get('bg_swap') is True                               # "Switch RDPWrapKit off": the file follows that
    if not on:                                                      # toggle, not Background mode going on and off
        import winreg
        two = _reg(winreg.HKEY_LOCAL_MACHINE, OUR_KEY, 'OneSession') is not None
        return ['off'] if (is_wrap(_saved_dll()) and not swap) or two else None
    child = 'child' in ts and (f['child_on'] is False or (swap and not is_stock(f['dll'])))
    two = any(t.startswith('rdp:') and is_me(t[4:]) for t in ts) and f['one_per_user']
    return ['on', 'child=%d' % child, 'two=%d' % two] if child or two else None


def _saved_dll():
    import winreg
    return _reg(winreg.HKEY_LOCAL_MACHINE, OUR_KEY, 'ServiceDll')


class _ExecInfo(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('fMask', ctypes.c_ulong), ('hwnd', wintypes.HWND),
                ('lpVerb', wintypes.LPCWSTR), ('lpFile', wintypes.LPCWSTR), ('lpParameters', wintypes.LPCWSTR),
                ('lpDirectory', wintypes.LPCWSTR), ('nShow', ctypes.c_int), ('hInstApp', wintypes.HINSTANCE),
                ('lpIDList', ctypes.c_void_p), ('lpClass', wintypes.LPCWSTR), ('hkeyClass', wintypes.HKEY),
                ('dwHotKey', wintypes.DWORD), ('hIcon', wintypes.HANDLE), ('hProcess', wintypes.HANDLE)]


def elevate(args, wait_s=120):
    """Run this MMacro as admin with args (Windows shows its own prompt). True once it finished, False if refused."""
    cmd = command('--bg-admin', *args)
    info = _ExecInfo(cbSize=ctypes.sizeof(_ExecInfo), fMask=0x40, lpVerb='runas', lpFile=cmd[0],
                     lpParameters=subprocess.list2cmdline(cmd[1:]), nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return False                                # the prompt was refused
    k = ctypes.windll.kernel32
    k.WaitForSingleObject(wintypes.HANDLE(info.hProcess), int(wait_s * 1000))
    k.CloseHandle(wintypes.HANDLE(info.hProcess))
    return True


# ------------------------------------------------------------------ outer side
def task():
    return 'MMacro Background ' + me()          # task names are shared by every account on the PC


TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><LogonTrigger><UserId>%(who)s</UserId></LogonTrigger>
%(more)s</Triggers>
<Principals><Principal id="Author"><UserId>%(who)s</UserId><LogonType>InteractiveToken</LogonType></Principal></Principals>
<Settings><MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><ExecutionTimeLimit>PT0S</ExecutionTimeLimit><Priority>4</Priority></Settings>
<Actions Context="Author"><Exec><Command>%(exe)s</Command><Arguments>%(args)s</Arguments></Exec></Actions>
</Task>"""
RECONNECT = '<SessionStateChangeTrigger><StateChange>RemoteConnect</StateChange><UserId>%s</UserId></SessionStateChangeTrigger>'


def arm(on=True):
    """The worker starts at every sign-in or reconnect of this account while Background mode is on (a sign-in task:
    the session skips startup apps, see quiet_startup) and leaves at once outside a background session. A session
    left signed in with no worker is joined again on reconnect, with no sign-in."""
    if not plat.WIN:
        return None
    import tempfile
    from xml.sax.saxutils import escape
    hide = {'creationflags': 0x08000000, 'capture_output': True}
    if not on:
        subprocess.run(['schtasks', '/delete', '/tn', task(), '/f'], **hide)
        return
    cmd = command('--bg-worker')
    who = ntpath.join(os.environ.get('USERDOMAIN', ''), os.environ.get('USERNAME', ''))
    for more in (RECONNECT % escape(who), ''):          # Windows refuses the reconnect part: sign-in alone, as before
        with tempfile.NamedTemporaryFile('w', suffix='.xml', delete=False, encoding='utf-16') as f:
            f.write(TASK_XML % {'who': escape(who), 'exe': escape(cmd[0]), 'more': more,
                                'args': escape(subprocess.list2cmdline(cmd[1:]))})
        try:
            r = subprocess.run(['schtasks', '/create', '/tn', task(), '/xml', f.name, '/f'], **hide)
        finally:
            os.remove(f.name)
        if not r.returncode:
            break
    if r.returncode:
        raise OSError('Windows would not add the sign-in task: %s' % (r.stderr or r.stdout).decode('mbcs', 'replace').strip())


def quiet_startup(session):
    """Once that session's sign-in has begun, tell Explorer its startup apps already ran, so only Roblox opens
    there. True when done. Marks made before the sign-in are wiped by it; Explorer checks them ~1 s and ~13 s in."""
    a = ctypes.windll.advapi32
    base = ntpath.join('Software', 'Microsoft', 'Windows', 'CurrentVersion', 'Explorer', 'SessionInfo', str(session), '')
    key = wintypes.HKEY()
    if a.RegOpenKeyExW(wintypes.HKEY(0x80000001), base + 'UserInitHasBeenRun', 0, 0x20019, ctypes.byref(key)):
        return False
    a.RegCloseKey(key)
    for name in ('RunStuffHasBeenRun', 'StartupHasBeenRun'):
        if not a.RegCreateKeyExW(wintypes.HKEY(0x80000001), base + name, 0, None, 1, 0x20006, None, ctypes.byref(key), None):
            a.RegCloseKey(key)                                      # 1: gone at sign-out; 0x20006: write access
    return True


def send(do, user=None):
    path = os.path.join(folder(user), 'cmd.json')
    n = read(path).get('n', 0) + 1
    write(path, {'n': n, 'do': do, 'at': time.time()})


_alts_lock = threading.Lock()


def alts_there(app):
    """The alts run in the Background window now: the Accounts page shows that MMacro's rows and its buttons go there."""
    return bool(app.bg_outer() and not app.running and targets(_cfg())[0] in statuses())


def alts(do, ids=()):
    """An Accounts page button for the MMacro in the Background window (Worker.alt_do). Its own file with the last
    minute's presses: none hides another, or a Start or Stop."""
    path, now = os.path.join(folder(), 'alt_cmd.json'), time.time()
    with _alts_lock:
        old = read(path) if mine_folder(path) else {}
        n = max(int(now * 1000), old.get('n', 0) + 1)
        write(path, {'n': n, 'cmds': [c for c in old.get('cmds', []) if now - c['at'] < 60] +
                                     [{'n': n, 'do': do, 'ids': list(ids), 'at': now}]})


def want_shot(user=None):
    """The Discord bot wants a picture: its own file, so a picture every few seconds never hides a Start or Stop."""
    write(os.path.join(folder(user), 'shot.json'), {'at': time.time()})


def statuses(user=None):
    """{target: worker status} for this account's windows, fresh ones only."""
    out = {}
    for p in glob.glob(os.path.join(folder(user), 'status-*.json')):
        d = read(p)
        t, at = d.get('target'), d.get('at', 0)
        if not isinstance(t, str) or type(at) not in (int, float) or os.path.basename(p) != 'status-%s.json' % tag(t):
            continue                                    # another account's window may only speak for itself
        if (t == 'child' or t[4:].lower() == os.environ.get('USERNAME', '').lower()) and not mine_folder(p):
            continue
        if t and -5 < time.time() - at < STALE_S:
            out[d['target']] = d
    return out


def hosts(user=None):
    if plat.LINUX:
        import bgmode_linux
        return bgmode_linux.hosts(folder(user))
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.hosts()
    out = {}
    for p in glob.glob(os.path.join(folder(user), 'host-*.json')):
        d = read(p)
        if d.get('target') and alive(d.get('pid'), d.get('session')) and _owns(d):
            out[d['target']] = d
    return out


def wait_connected(target, wait_s=180, halt=lambda: False, since=None):
    """The window's state once it shows the session ('connected'), has closed since `since`, or wait_s is up."""
    start, st = time.time(), ''
    path = os.path.join(folder(), 'host-%s.json' % tag(target))
    while time.time() < start + wait_s and not halt():
        h = hosts().get(target)
        if h is None:                                   # gone: its last words, if from this try
            h = read(path)
            h = h if h.get('at', 0) >= (since or start) and h.get('state', '').startswith('closed') else {}
        st = h.get('state', '')
        if st and st not in ('starting', 'connecting', 'closing') and not st.startswith('waiting'):
            break
        time.sleep(0.5)
    return st


def _owns(host):
    """Its window still belongs to its pid: Windows hands a closed window's pid to the next program."""
    if not host.get('hwnd'):
        return True                                                 # still starting, no window yet
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(host['hwnd']), ctypes.byref(pid))
    return pid.value == host.get('pid')


NO_WORKER_S = 60                # signed in this long with nothing from MMacro in there: say why


def no_worker(target, host=None, status=None):
    """With host + status: signed in a while with no MMacro? Without: the message for it."""
    if host is not None:
        return not status and bool(host.get('connected_at')) and time.time() - host['connected_at'] > NO_WORKER_S
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.NO_WORKER
    name = target[4:] if target.startswith('rdp:') else ''
    if name and not is_me(name):
        return ('Signed in, but MMacro is not open in %s yet. Sign in to %s once, open MMacro there and press Yes when it asks.' % (name, name))
    return ('MMacro did not start in the Roblox window. If Windows asks something there, answer it. If not, press Stop, then Start again.')


def summary(cfg):
    """What the outer UI shows: running, phase, a line per window."""
    st, hs = statuses(), hosts()
    lines, running, phase, wall, run = [], False, '', 0, {}
    for t in targets(cfg):
        name = t[4:] if t.startswith('rdp:') and t[4:] else 'Roblox window'
        s, h = st.get(t), hs.get(t)
        if s:
            running = running or bool(s.get('running'))
            run = run or (s if s.get('stats') else {})
            phase = phase or s.get('phase', '')
            wall = wall or s.get('run_wall', 0)
            lines.append('%s: %s%s' % (name, ('playing (%s)' % s['phase'] if s.get('phase') else 'playing') if s.get('running')
                                       else s.get('why') or 'ready, not running',
                                       ', %d alt%s open' % (s['alts'], '' if s['alts'] == 1 else 's') if s.get('alts') else ''))
        elif h and no_worker(t, h, s):
            lines.append('%s: %s' % (name, no_worker(t)))
        elif h and h.get('state') == 'connecting' and time.time() - h.get('opened', time.time()) > 90:
            lines.append('%s is still connecting. Sign in to %s once on this PC with its password (Switch user), '
                         'sign out, then press Stop and Start again.' % (name, name))
        elif h:
            lines.append('%s: %s' % (name, h.get('state', 'connecting')))
        else:
            lines.append('%s: window closed' % name)
    if hs and riot_open():
        lines.append(RIOT_SAYS)
    return {'running': running, 'phase': phase, 'run_wall': wall, 'lines': lines,
            'stats': run.get('stats'), 'pending': run.get('pending')}


RIOT = {'riotclientservices.exe', 'riot client.exe', 'valorant-win64-shipping.exe', 'leagueclient.exe',
        'league of legends.exe'}
RIOT_SAYS = ('A Riot game is open, and its anti-cheat can close Roblox in the Background window. Close the Riot game and the Riot Client while Background Mode runs.')
_riot = [0, False]


def riot_open():
    """A Riot game or the Riot Client is running (looked up at most every 10 s)."""
    if time.time() - _riot[0] > 10:
        import psutil
        _riot[:] = [time.time(), any((p.info['name'] or '').lower() in RIOT for p in psutil.process_iter(['name']))]
    return _riot[1]


def open_windows(cfg):
    """Start a host window for every target that has none; tell workers which sessions are wanted."""
    if plat.LINUX:
        import bgmode_linux
        return bgmode_linux.open_windows(cfg, folder())
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.open_windows(cfg, folder())
    ts = targets(cfg)
    if not mine_folder(folder()):
        raise OSError('another Windows account made the folder %s. Delete it and press Start again' % folder())
    lock_folder(cfg)
    write(BUILD, {'build': build_id()})
    path = os.path.join(folder(), 'want.json')
    old = read(path)                                                # same MMacro asking again (Show windows)
    at = old['at'] if old.get('pid') == os.getpid() and old.get('at') else time.time()   # keep the older Start time
    write(path, {'targets': ts, 'pid': os.getpid(), 'born': born(os.getpid()), 'session': session_of(os.getpid()), 'build': build_id(),
                 'user': me(), 'at': at, 'multi': cfg.get('bg_second_multi') is True})
    if any(t == 'child' or is_me(t[4:]) for t in ts):
        arm()
    up = hosts()
    w, h = size_of(cfg)
    for t in ts:
        if t not in up:
            subprocess.Popen(command('--bg-host', t, str(w), str(h)), env=clean_env(), close_fds=True)
        elif up[t].get('hwnd'):                                     # put away with X or minimised: bring it back
            ctypes.windll.user32.ShowWindow(up[t]['hwnd'], 4)       # not focused: a focused window moves your mouse


def close_all():
    """Background mode off: workers close Roblox and sign their session out, then the windows close."""
    try:
        os.remove(os.path.join(folder(), 'want.json'))
    except OSError:
        pass
    take_back()
    arm(False)
    if plat.LINUX:
        import bgmode_linux
        bgmode_linux.stop(folder())
    if plat.MAC:
        import bgmode_mac
        bgmode_mac.stop()


def take_back():
    """Remove the sign-ins lent to the second window."""
    if not plat.WIN:
        return None
    import bg_split
    bg_split.unlend(folder())


# COM: just enough to drive the Remote Desktop control
class _Guid(ctypes.Structure):
    _fields_ = [('a', ctypes.c_ulong), ('b', ctypes.c_ushort), ('c', ctypes.c_ushort), ('d', ctypes.c_ubyte * 8)]


def guid(text):
    g = _Guid()
    if ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)) < 0:
        raise ValueError(text)
    return g


class _VarU(ctypes.Union):
    _fields_ = [('l', ctypes.c_long), ('b', ctypes.c_short), ('p', ctypes.c_void_p), ('rec', ctypes.c_void_p * 2)]


class Variant(ctypes.Structure):
    _fields_ = [('vt', ctypes.c_ushort), ('r1', ctypes.c_ushort), ('r2', ctypes.c_ushort), ('r3', ctypes.c_ushort),
                ('u', _VarU)]


class _DispParams(ctypes.Structure):
    _fields_ = [('args', ctypes.POINTER(Variant)), ('named', ctypes.POINTER(ctypes.c_long)),
                ('n', ctypes.c_uint), ('n_named', ctypes.c_uint)]


HR = ctypes.c_long


def vcall(ptr, index, argtypes, *args):
    """Call slot `index` of a COM object's table; raises on a failed HRESULT."""
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    hr = ctypes.WINFUNCTYPE(HR, ctypes.c_void_p, *argtypes)(table[index])(ptr, *args)
    if hr < 0:
        raise OSError('COM call %d failed 0x%08X' % (index, hr & 0xFFFFFFFF))
    return hr


def query(ptr, iid):
    out = ctypes.c_void_p()
    vcall(ptr, 0, [ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(guid(iid)), ctypes.byref(out))
    return out.value


def bstr(text):
    f = ctypes.windll.oleaut32.SysAllocString
    f.restype, f.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p]
    return f(text)


def to_variant(v):
    x = Variant()
    if isinstance(v, bool):
        x.vt, x.u.b = 11, -1 if v else 0            # VT_BOOL
    elif isinstance(v, int):
        x.vt, x.u.l = 3, v                          # VT_I4
    else:
        x.vt, x.u.p = 8, bstr(str(v))              # VT_BSTR
    return x


def from_variant(x):
    if x.vt in (2, 3, 18, 19, 22, 23):              # whole numbers
        return x.u.l
    if x.vt == 11:
        return x.u.b != 0
    if x.vt == 9:
        return Dispatch(x.u.p)                      # keeps the reference VariantClear would drop
    if x.vt == 8:
        s = ctypes.wstring_at(x.u.p) if x.u.p else ''
        ctypes.windll.oleaut32.VariantClear(ctypes.byref(x))
        return s
    return None


class Dispatch:
    """Late-bound IDispatch: d.get('Connected'), d.set('Server', 'localhost'), d.call('Connect')."""

    def __init__(self, ptr):
        self.p = ptr

    def _id(self, name):
        n, out = ctypes.c_wchar_p(name), ctypes.c_long()
        vcall(self.p, 5, [ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_uint, ctypes.c_ulong,
                          ctypes.POINTER(ctypes.c_long)], ctypes.byref(_Guid()), ctypes.byref(n), 1, 0, ctypes.byref(out))
        return out.value

    def _invoke(self, name, flags, args):
        vs = (Variant * max(1, len(args)))(*[to_variant(a) for a in reversed(args)])
        put = ctypes.c_long(-3)                     # DISPID_PROPERTYPUT
        params = _DispParams(vs, ctypes.pointer(put) if flags == 4 else None, len(args), 1 if flags == 4 else 0)
        res = Variant()
        try:
            vcall(self.p, 6, [ctypes.c_long, ctypes.POINTER(_Guid), ctypes.c_ulong, ctypes.c_ushort,
                              ctypes.POINTER(_DispParams), ctypes.POINTER(Variant), ctypes.c_void_p, ctypes.c_void_p],
                  self._id(name), ctypes.byref(_Guid()), 0, flags, ctypes.byref(params), ctypes.byref(res), None, None)
        finally:
            for v in vs[:len(args)]:
                ctypes.windll.oleaut32.VariantClear(ctypes.byref(v))
        return from_variant(res)

    def get(self, name):
        return self._invoke(name, 3, [])            # DISPATCH_METHOD | DISPATCH_PROPERTYGET

    def set(self, name, v):
        self._invoke(name, 4, [v])

    def call(self, name, *args):
        return self._invoke(name, 1, list(args))


_NO_MOVE = []                    # kept alive: Windows calls it


def keep_mouse():
    """The Remote Desktop control moves your real mouse after the macro's whenever it is over the window: its
    SetCursorPos is swapped for one that does nothing. How many places were swapped (0: not loaded)."""
    k = ctypes.windll.kernel32
    k.GetModuleHandleW.restype = k.GetProcAddress.restype = ctypes.c_void_p
    k.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    base, real = k.GetModuleHandleW('mstscax.dll'), k.GetProcAddress(k.GetModuleHandleW('user32.dll'), b'SetCursorPos')
    if not base or not real:
        return 0
    pe = base + ctypes.c_uint32.from_address(base + 0x3C).value
    rva, size = ctypes.c_uint32.from_address(pe + 232).value, ctypes.c_uint32.from_address(pe + 236).value   # import address table
    n, old = 0, wintypes.DWORD()
    _NO_MOVE[:] = _NO_MOVE or [ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_int, ctypes.c_int)(lambda x, y: True)]
    for at in range(base + rva, base + rva + size, 8):
        slot = ctypes.c_void_p.from_address(at)
        if slot.value == real and k.VirtualProtect(ctypes.c_void_p(at), 8, 0x04, ctypes.byref(old)):
            slot.value = ctypes.cast(_NO_MOVE[0], ctypes.c_void_p).value
            k.VirtualProtect(ctypes.c_void_p(at), 8, old.value, ctypes.byref(old))
            n += 1
    return n


def set_extended(unk, name, value):
    """IMsRdpExtendedSettings::put_Property (slot 3 after IUnknown)."""
    ext = query(unk, IID_RDP_EXT)
    v = to_variant(value)
    vcall(ext, 3, [ctypes.c_void_p, ctypes.POINTER(Variant)], bstr(name), ctypes.byref(v))


# Host window, in its own process (--bg-host TARGET W H)
def roblox_exe():
    local = os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local')
    found = glob.glob(os.path.join(glob.escape(local), 'Roblox', 'Versions', '*', 'RobloxPlayerBeta.exe'))
    return max(found, key=os.path.getmtime) if found else None


CLOSED = {3: 'Windows ended the session', 516: 'Remote Desktop did not answer on this PC', 264: 'took too long',
          2055: 'Windows refused the password', 2308: 'the connection was lost'}


def why_closed(pid):
    """Remote Desktop's disconnect reason for this window, from the Windows log (the control only says 0)."""
    q = '*[System[EventID=1026 and Execution[@ProcessID=%d]]]' % pid
    try:
        out = subprocess.run(['wevtutil', 'qe', 'Microsoft-Windows-TerminalServices-RDPClient/Operational', '/q:' + q,
                              '/c:1', '/rd:true'], capture_output=True, text=True, timeout=5, creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"Name='Value'>(\d+)<", out)
    return int(m.group(1)) if m else None


def closed_words(code):
    return 'closed (reason %s%s)' % (code, ': ' + CLOSED[code] if code in CLOSED else '')


def fit_aspect(rect, edge, frame, w, h):
    """WM_SIZING: keep the client area at w:h. rect = [l, t, r, b], frame = (extra w, extra h)."""
    l, t, r, b = rect
    if edge in (3, 6):                              # top or bottom edge: height leads
        cw = round((b - t - frame[1]) * w / h)
        return [l, t, l + cw + frame[0], b]
    ch = round((r - l - frame[0]) * h / w)
    return [l, b - ch - frame[1], r, b] if edge in (4, 5) else [l, t, r, t + ch + frame[1]]   # 4/5: top corners


def host_main(target, w, h):
    """One window titled Roblox showing the whole background session; Background mode off closes it."""
    u, k = ctypes.windll.user32, ctypes.WinDLL('kernel32', use_last_error=True)
    mine = k.CreateMutexW(None, False, 'Local\\MMacroBgHost-' + tag(target))
    if ctypes.get_last_error() == 183:
        return 0                                    # this window is already open
    path = os.path.join(folder(), 'host-%s.json' % tag(target))
    state = {'target': target, 'pid': os.getpid(), 'session': session_of(os.getpid()), 'state': 'starting', 'at': time.time(),
             'opened': time.time()}
    started, logged = time.time(), ['']
    log('window_open target=%s size=%dx%d' % (target, w, h))
    def say(**kw):
        new = kw.get('state')
        if new and new != logged[0]:
            logged[0] = new
            bad = new.startswith(('closed', 'error'))
            log('%swindow state="%s" target=%s after_s=%.1f' % ('WARN ' if bad else '', new, target, time.time() - started))
        state.update(kw, at=time.time())
        try:
            write(path, state)
        except OSError:                 # MMacro is reading it this moment: the next tick writes it again
            pass
    say()
    u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))     # real pixels: the picture stays 1:1 at any display scale
    ctypes.windll.ole32.OleInitialize(None)
    atl = ctypes.WinDLL('atl')
    if not atl.AtlAxWinInit():
        say(state='error: no ActiveX host on this PC')
        return 1
    k.GetModuleHandleW.restype = wintypes.HMODULE
    hinst = k.GetModuleHandleW(None)
    atl.AtlAxGetControl.argtypes = [wintypes.HWND, ctypes.POINTER(ctypes.c_void_p)]
    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM)
    u.DefWindowProcW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
    u.DefWindowProcW.restype = ctypes.c_ssize_t
    box = {'ax': None, 'rdp': None, 'was': 0, 'frame': (0, 0), 'gone_at': None, 'shown': False, 'text': '', 'signed': False}

    mine = _cfg().get('bg_self') is True and targets(_cfg())[0] == target     # "Sign in myself": no password handed over
    asks = mine or (target == 'child' and not unprotect(_cfg().get('bg_pw') or ''))   # Windows asks for it
    g = ctypes.windll.gdi32
    u.BeginPaint.restype = ctypes.c_void_p
    u.BeginPaint.argtypes = u.EndPaint.argtypes = [wintypes.HWND, ctypes.c_void_p]
    u.DrawTextW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT), ctypes.c_uint]
    g.SetTextColor.argtypes, g.SetBkMode.argtypes = [ctypes.c_void_p, ctypes.c_uint], [ctypes.c_void_p, ctypes.c_int]

    def tick(hwnd):
        rdp = box['rdp']
        try:
            now = rdp.get('Connected')
        except OSError:
            now = 0
        if now == 1 and target == 'child' and state.get('child_session') is None and child_session() is not None:
            say(child_session=child_session())
            import threading                                    # it appears a moment before its sign-in begins
            threading.Thread(target=quiet, args=(state['child_session'], time.time() + (600 if asks else 60)),
                             daemon=True).start()               # typing the password can take a while
        if now == 1 and not box['signed']:
            box['signed'] = not asks or signed_in(target)
            if box['signed'] and asks:
                log('window signed_in target=%s after_s=%.1f' % (target, time.time() - started))
        if box['signed'] and not state.get('connected_at'):
            state['connected_at'] = time.time()                 # MMacro's wait in there starts once signed in
        if now:
            say(state='connected' if now == 1 else 'waiting for Windows password' if asks else 'connecting')
        elif box['was'] and box['gone_at'] is None:
            try:
                why = rdp.get('ExtendedDisconnectReason')
            except OSError:
                why = None
            box['why'], box['gone_at'] = why, time.time()        # Windows' own reason is logged a moment later
            say(state='closing')
        box['was'] = box['was'] or now
        st = read(os.path.join(folder(), 'status-%s.json' % tag(target)))
        if time.time() - st.get('at', 0) > 5:                   # an earlier run's file: no MMacro in there now
            st = {}
        stuck = now == 1 and no_worker(target, state, st)
        show = shown(now, asks, box['signed'], st, stuck)
        text = (no_worker(target) if stuck else starting(st)) if now == 1 else (
            ('Sign in here: your PIN or password works' if target == 'child' else
             'Sign in here: type your Windows password') if asks else 'Connecting...')
        if show != box['shown'] or text != box['text']:         # the session's own desktop only shows when stuck
            if not box['gone_at']:
                log('window_shows %s' % ('session' if show and not st.get('roblox') else 'roblox' if show else 'text="%s"' % text))
            box['shown'], box['text'] = show, text
            u.ShowWindow(box['ax'], 8 if show else 0)
            u.InvalidateRect(hwnd, None, True)
        want = ask(folder())
        if want and not outer_alive(want):                    # MMacro closed: the session (and Roblox) keep running
            leave(hwnd, 'MMacro closed')
        if (want is not None and target not in want.get('targets', [])) or (box['gone_at'] and time.time() - box['gone_at'] > 1):
            code = why_closed(os.getpid()) if box['gone_at'] else None     # logged just after the disconnect
            leave(hwnd, closed_words(code if code is not None else box['why']) if box['gone_at'] else 'window closed')

    def quiet(session, end):
        while not quiet_startup(session) and time.time() < end:
            time.sleep(0.05)
        state['quiet'] = time.time() < end

    def leave(hwnd, words):
        say(state=words)
        u.ShowWindow(hwnd, 0)
        try:
            if box['rdp'].get('Connected'):
                box['rdp'].call('Disconnect')                   # the session keeps running
        except OSError:
            pass
        os._exit(0)             # not DestroyWindow: taking the view apart under the password box hung it

    @WNDPROC
    def proc(hwnd, msg, wp, lp):
        if msg == 0x0005 and box['ax']:                         # WM_SIZE: the view fills the window
            u.MoveWindow(box['ax'], 0, 0, lp & 0xFFFF, (lp >> 16) & 0xFFFF, True)
        elif msg == 0x0214:                                     # WM_SIZING: keep the game's shape
            r = ctypes.cast(lp, ctypes.POINTER(wintypes.RECT)).contents
            r.left, r.top, r.right, r.bottom = fit_aspect([r.left, r.top, r.right, r.bottom], wp, box['frame'], w, h)
            return 1
        elif msg == 0x0113:                                     # WM_TIMER
            tick(hwnd)
            return 0
        elif msg == 0x000F and not box['shown']:                # WM_PAINT while covered: black with one line of text
            ps, rc = (ctypes.c_byte * 96)(), wintypes.RECT()
            dc = u.BeginPaint(hwnd, ps)
            u.GetClientRect(hwnd, ctypes.byref(rc))
            g.SetTextColor(dc, 0x00BBBBBB)
            g.SetBkMode(dc, 1)
            if box['text'].startswith('Signed'):
                rc.bottom //= 5                                 # above Windows' password box
            u.DrawTextW(dc, box['text'], -1, ctypes.byref(rc), 0x25)
            u.EndPaint(hwnd, ps)
            return 0
        elif msg == 0x0010:                                     # WM_CLOSE: X stops the run, hides the window.
            send('stop')                                        # Cutting the picture quits Roblox.
            u.ShowWindow(hwnd, 6)                               # Background mode off closes the window.
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)

    class WndClass(ctypes.Structure):
        _fields_ = [('style', ctypes.c_uint), ('proc', WNDPROC), ('cls', ctypes.c_int), ('wnd', ctypes.c_int),
                    ('inst', wintypes.HINSTANCE), ('icon', wintypes.HICON), ('cursor', wintypes.HANDLE),
                    ('bg', wintypes.HBRUSH), ('menu', wintypes.LPCWSTR), ('name', wintypes.LPCWSTR)]

    exe = roblox_exe()
    shell = ctypes.windll.shell32
    shell.ExtractIconW.restype = wintypes.HICON
    shell.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, ctypes.c_uint]
    icon = shell.ExtractIconW(hinst, exe, 0) if exe else None
    u.LoadCursorW.restype = wintypes.HANDLE
    wc = WndClass(0, proc, 0, 0, hinst, icon, u.LoadCursorW(None, ctypes.c_void_p(32512)), ctypes.windll.gdi32.GetStockObject(4), None,
                  'MMacroBackground')
    u.RegisterClassW(ctypes.byref(wc))
    style = 0x00CF0000                                          # WS_OVERLAPPEDWINDOW
    r = wintypes.RECT(0, 0, w, h)
    u.AdjustWindowRect(ctypes.byref(r), style, False)
    box['frame'] = (r.right - r.left - w, r.bottom - r.top - h)
    u.CreateWindowExW.restype = wintypes.HWND
    u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                  wintypes.HINSTANCE, ctypes.c_void_p]
    top = u.CreateWindowExW(0, 'MMacroBackground', 'Roblox', style | 0x02000000, 0x80000000, 0x80000000,
                            r.right - r.left, r.bottom - r.top, None, None, hinst, None)
    ax = u.CreateWindowExW(0, 'AtlAxWin', CLSID_RDP, 0x40000000 | 0x02000000, 0, 0, w, h, top, None, hinst, None)   # hidden until Roblox shows
    unk = ctypes.c_void_p()
    if not ax or atl.AtlAxGetControl(ax, ctypes.byref(unk)) < 0 or not unk.value:
        say(state='error: Remote Desktop control did not load')
        return 1
    box['ax'] = ax
    log('mouse_kept slots=%d' % keep_mouse())
    try:
        rdp = box['rdp'] = Dispatch(query(unk.value, IID_DISPATCH))
        adv = rdp.get('AdvancedSettings9')
        if target == 'child':
            old = child_session()
            if old is not None and target not in statuses():    # left over with no MMacro in it: sign it out, start fresh
                ctypes.windll.wtsapi32.WTSLogoffSession(None, old, True)
                say(state='starting', signed_out=old)
            set_extended(unk.value, 'ConnectToChildSession', True)
            rdp.set('Server', 'localhost')
            pw = unprotect(_cfg().get('bg_pw') or '')
            me = os.environ.get('USERNAME', '')
            if pw and not mine and password_ok(me, pw) is not False:                 # after a PIN sign-in Windows would
                rdp.set('UserName', me)                                             # ask for it in the window
                adv.set('ClearTextPassword', pw)
        else:
            rdp.set('Server', '127.0.0.2')                      # this PC; 127.0.0.1 is refused as "yourself"
            rdp.set('UserName', target[4:])
            adv.set('RDPPort', rdp_port())
            cfg = _cfg()
            first = targets(cfg)[0] == target
            pw = ask_password(target[4:]) if mine else unprotect(cfg.get('bg_pw' if first else 'bg_second_pw') or '')
            if mine and not pw:                             # with no password it never connects
                say(state='closed: the Windows password box was closed. Press Start to try again')
                return 1
            asks = False                                    # the password goes in now: no sign-in in here
            adv.set('ClearTextPassword', pw)
            adv.set('AuthenticationLevel', 0)                   # this PC's own certificate: no warning
        rdp.set('DesktopWidth', w)
        rdp.set('DesktopHeight', h)
        adv.set('EnableCredSspSupport', True)
        adv.set('SmartSizing', True)
        adv.set('GrabFocusOnConnect', False)        # focused, it moves your real mouse to where the macro clicks
        try:
            rdp.get('SecuredSettings3').set('KeyboardHookMode', 0)     # Alt+Tab and the Win key stay on this desktop
        except OSError:
            pass
        rdp.call('Connect')
    except OSError as e:
        say(state='error: %s' % e)
        return 1
    say(state='connecting', hwnd=top)
    u.ShowWindow(top, 4)                                    # SW_SHOWNOACTIVATE
    u.SetTimer(top, 1, 300, None)
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))
    return 0


def _cfg():
    return read(os.path.join(LOCAL, 'config.json'))


# worker side (inside the background session)
def find_target(wait_s=120):
    """(target, outer's folder) if this process runs in a background session someone asked for, else None.
    Waits a little for the session to sign in."""
    if plat.LINUX:
        import bgmode_linux
        return bgmode_linux.find_target()
    if plat.MAC:
        import bgmode_mac
        return bgmode_mac.find_target()
    mine = session_of(os.getpid())
    end = time.time() + wait_s
    while True:
        asked = own_asks = False
        is_own = lambda p: os.path.normcase(os.path.dirname(p)) == os.path.normcase(folder())
        others = _cfg().get('bg_ready')             # [folder, owner's Windows id] this account said Yes to
        for want_path in sorted(glob.glob(os.path.join(ROOT, '*', 'want.json')), key=lambda p: not is_own(p)):
            want = read(want_path)
            where, own = os.path.dirname(want_path), is_own(want_path)
            if (not (mine_folder(where) and mine_folder(want_path)) if own else own_asks or not others or theirs(where) != others):
                continue
            if want.get('session') == mine or not outer_alive(want):
                continue
            asked, own_asks = True, own_asks or own
            for t in want.get('targets', []):
                h = read(os.path.join(where, 'host-%s.json' % tag(t)))
                st = read(os.path.join(where, 'status-%s.json' % tag(t)))
                taken = time.time() - st.get('at', 0) < STALE_S and st.get('session') not in (None, mine)
                if t == 'child' and own and h.get('child_session') == mine:    # only this account's own folder
                    return t, where
                if t.startswith('rdp:') and is_me(t[4:]) and not taken and mine != h.get('child_session'):
                    if ctypes.windll.user32.GetSystemMetrics(0x1000) and loopback():     # RDP session, from this PC
                        return t, where
        if not asked or time.time() > end:
            return None
        time.sleep(2)


SHELL = ('Shell_TrayWnd', 'Progman', 'WorkerW')
_stuck = [0]


def tidy(roblox_hwnds):
    """Only Roblox shows: each Roblox window (the main's first, then alts') borderless and full screen, stacked; the rest minimised."""
    # ponytail: alts are stacked, so each look at one is a switch; a grid needs a session several windows big
    u = ctypes.windll.user32
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    for i, hwnd in enumerate(roblox_hwnds):
        style = u.GetWindowLongW(hwnd, -16)
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        if i and u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 4)                                    # SW_SHOWNOACTIVATE
        elif style & 0x00C40000 or (r.left, r.top, r.right, r.bottom) != (0, 0, sw, sh):
            u.SetWindowLongW(hwnd, -16, style & ~0x00C40000 & ~0x01000000)      # no title bar, frame or maximise
            u.SetWindowPos(hwnd, 0, 0, 0, sw, sh, 0x0060 | (0x0014 if i else 0))  # FRAMECHANGED | SHOWWINDOW; alts keep their z-order
    if u.GetForegroundWindow() in roblox_hwnds:                                  # a Roblox window is already in front: leave the pile alone
        return
    keep, roblox_hwnd = set(roblox_hwnds), roblox_hwnds[0]
    pids = set()
    for hwnd in roblox_hwnds:
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        pids.add(p.value)
    WNDENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(hwnd, cls, 64)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if (hwnd not in keep and pid.value != os.getpid() and u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd)
                and u.GetWindowTextLengthW(hwnd) and cls.value not in SHELL):
            u.ShowWindow(hwnd, 6)                                    # SW_MINIMIZE
        return True
    u.EnumWindows(WNDENUM(each), 0)
    front, cls = u.GetForegroundWindow(), ctypes.create_unicode_buffer(64)     # the front window, if the loop above missed it
    u.GetClassNameW(front, cls, 64)
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(front, ctypes.byref(pid))
    if not front or pid.value in pids or pid.value == os.getpid() or cls.value in SHELL:
        _stuck[0] = 0
    elif _stuck[0] == front:
        u.PostMessageW(front, 0x0010, 0, 0)                         # WM_CLOSE: minimised a second ago, still in front
    else:
        _stuck[0] = front
        u.ShowWindow(front, 6)


class Worker:
    """Runs in the headless MMacro: obeys the outer's start/stop, mirrors its status, keeps Roblox alone in front."""
    page_bad = False

    def __init__(self, app, target, where, m):
        self.app, self.target, self.where, self.m = app, target, where, m      # m: the app module
        self.same = os.path.basename(where) == me()
        self.status = os.path.join(where, 'status-%s.json' % tag(target))
        self.seen, self.showing, self.multi, self.was_showing = None, False, False, False
        self.build = build_id()                 # as started: an exe replaced since then is a newer MMacro
        self.stopping = False
        self.shot_at = time.time()
        self.alts_seen = int(self.shot_at * 1000)

    def on_tk(self, fn, *args):
        """Run on the window's thread, through the app's queue: a Tk timer set from this thread never fires in Tk 9."""
        self.app._set(call=lambda: fn(*args))

    def run(self):
        while True:
            want = ask(self.where)
            if want:
                self.multi = want.get('multi') is True
            if want is not None and self.target not in want.get('targets', []):
                self.on_tk(self.leave)
                return
            cmd_path = os.path.join(self.where, 'cmd.json')
            cmd = read(cmd_path) if want and (not self.same or mine_folder(cmd_path)) else {}
            if cmd.get('do') == 'start' and self.app.running and self.m.game.ABORT:
                pass                                                # still stopping: this Start is read again after
            elif cmd and cmd.get('n') != self.seen:
                if self.seen is not None or cmd.get('at', 0) >= want.get('at', 0):    # sent for this window, however
                    self.on_tk(self.obey, cmd.get('do'))                              # long the sign-in took
                self.seen = cmd.get('n')
            elif self.seen is None and not self.same and want and outer_alive(want):
                self.seen = 'auto'                                  # another account's own MMacro: start by itself
                self.on_tk(self.obey, 'start')
            self.alt_cmds(want)
            self.shot()
            self.outer_gone(want)
            self.window_gone()
            self.front()
            self.report()
            time.sleep(1.0)

    def outer_gone(self, want):
        """The MMacro that pressed Start was closed: the run stops once (Roblox stays open for the next Start)."""
        if want and self.app.running and not self.stopping and not outer_alive(want):
            self.stopping = True
            self.m.note('background', 'outer_closed action=stop')
            self.on_tk(self.app.stop, 'MMacro was closed in the main window')
        elif not self.app.running:
            self.stopping = False

    def window_gone(self):
        """The Background window closed: Roblox can't play in here, so the run stops instead of rejoining over and
        over. Start opens the window and starts again."""
        if self.app.running and not self.stopping and cut_off():
            self.stopping = True
            self.m.note('background', 'window_gone action=stop')
            self.on_tk(self.app.stop, 'The Background window closed: press Start')

    def obey(self, do):
        a = self.app
        if do == 'start' and not a.running and self.outdated():
            return
        if do == 'start' and not a.running:
            global ALTS
            if self.same:
                self.load_settings()
                a._reload_alts()                                    # changed since this MMacro opened
                cfg = _cfg()
                ALTS = 'all' if len(targets(cfg)) < 2 else 1 if cfg.get('bg_second_multi') is True else 'none'
            else:
                import bg_split
                ALTS = 2 if self.multi else 'none'
                a.alts = [x for x in a.alts if not x.get('lent')] + (bg_split.borrow(self.where, self.target) if self.multi else [])
            a.start()
        elif do == 'stop' and a.running:
            a.stop('Stop pressed in the main MMacro')
        elif do == 'stop_close':                                    # a pause that closes Roblox too
            close = self.same or bool(a.auto_reconnect.get())       # else nothing opens the second window's again
            if a.running or close:
                a.stop('Paused from Discord', close=close)
        elif do == 'rejoin' and a.running and a.auto_reconnect.get() and a.need_rejoin is None:
            a.need_rejoin = self.m.game.ASKED

    def alt_cmds(self, want):
        path = os.path.join(self.where, 'alt_cmd.json')
        cmds = read(path).get('cmds') if want and (not self.same or mine_folder(path)) else None
        for c in cmds if isinstance(cmds, list) else ():
            if isinstance(c, dict) and type(c.get('n')) is int and c['n'] > self.alts_seen:
                self.alts_seen = c['n']
                self.on_tk(self.alt_do, c.get('do'), c.get('ids'))

    def alt_do(self, do, ids):
        """An Accounts page button pressed in the main window, for the alts this window plays."""
        import multi_admin
        a, ma = self.app, self.m.multi_accounts
        say = lambda line: self.m.note('multi', line)
        try:
            if do == 'reload' and self.same:                        # alts added, removed, turned on or off there
                a._reload_alts()
                for x in a.alts:                                    # who plays the others was settled at Start
                    x.setdefault('away', ALTS == 1 and x.get('window') == 2)
            have = {str(x.get('user_id')) for x in a.alts if (not x.get('away') if self.same else x.get('lent'))}
            ids = [i for i in ids if isinstance(i, str) and i in have] if isinstance(ids, list) else []
            if do in ('start', 'restart') and ids:
                link = a.server_link or self.m.game.tidy_link(a.server.get())
                multi_admin.start(a, ids, link, do == 'restart', say)
            elif do == 'close':
                multi_admin.close(ids)
            elif do in ('show', 'hide'):
                multi_admin.show(ids, do == 'show')
            elif do in ('pause', 'resume'):
                ma.set_paused(do == 'pause')
            elif do == 'multi_fix':
                import multi_windows
                multi_windows.multi_start(True)
            elif do == 'close_all':
                self.m.multi_launch.close_all()
            elif do == 'reload':                                    # ids: turned on or cleared, so no longer held back
                for x in a.alts:
                    if str(x.get('user_id')) in ids:
                        ma.HELD.discard(str(x.get('user_id')))
                        ma.unflag(x)
        except Exception as e:                                      # type only: the text may hold a sign-in
            say('ERROR background_alts_failed do=%s type=%s' % (str(do)[:20], type(e).__name__))

    def alt_page(self):
        """What this window's alts are doing, for the main window's Accounts page. Never a sign-in or link."""
        try:
            from webui import live_accounts
            return live_accounts.page(self.app, not self.same)
        except Exception as e:
            if not self.page_bad:
                self.page_bad = True
                self.m.note('background', 'WARN alt_page_failed type=%s msg="%s"' % (type(e).__name__, e))
            return {}

    def shot(self):
        """The Discord bot asked for a picture (same Windows account only)."""
        path = os.path.join(self.where, 'shot.json')
        at = read(path).get('at', 0) if self.same and mine_folder(path) else 0
        if at > self.shot_at:
            self.shot_at = at
            threading.Thread(target=self.m.game.screenshot, args=('bot_shot.png',), daemon=True).start()

    def outdated(self):
        """Start came from another MMacro (updated, or the exe after the source): this window starts that one, which
        takes the Start over, and quits. Roblox stays open. True if it is handing over."""
        want = ask(self.where) or {}
        new = (read(BUILD) if plat.WIN else want).get('build')     # never a command from the folder other accounts reach
        if plat.MAC or not self.same or not new or new == self.build or os.environ.get('MMACRO_HANDOVER') == str(want.get('at')):
            return False
        self.m.note('background', 'worker_handover to="%s"' % new[0][0])
        try:
            subprocess.Popen(new[0], env=dict(clean_env(), MMACRO_HANDOVER=str(want.get('at'))), close_fds=True)
        except OSError as e:
            self.m.note('background', 'WARN worker_handover_failed msg="%s"' % e)
            return False
        os._exit(0)
        return True

    def load_settings(self):
        got = read(SNAPSHOT)
        if got:
            from webui import actions_profiles
            try:
                actions_profiles._apply(self.app, got, built_in=True)
            except Exception as e:                                  # start with what it has rather than not at all
                self.m.note('background', 'WARN settings_not_loaded type=%s msg="%s"' % (type(e).__name__, e))

    def front(self):
        self.showing = False
        if not plat.WIN:                    # alone in its display: nothing else can be in front
            try:
                self.showing = self.m.game.find_roblox_window() is not None
            except Exception:
                pass
            return
        try:
            w = self.m.game.find_roblox_window()
            if w is not None:
                all_ = [w.hwnd] + [h for h in self.m.multi_windows.alt_windows(self.app._alt_pids) if h != w.hwnd]
                tidy(all_)
                if ctypes.windll.user32.GetForegroundWindow() not in all_:
                    self.m.game.force_foreground(w.hwnd)
                self.showing = ctypes.windll.user32.GetForegroundWindow() in all_
            if self.showing != self.was_showing:
                self.m.note('background', '%sroblox_in_front=%s' % ('' if self.showing else 'WARN ', str(self.showing).lower()))
                self.was_showing = self.showing
        except Exception as e:
            self.m.note('background', 'WARN front_failed type=%s msg="%s"' % (type(e).__name__, e))

    def report(self):
        a, now = self.app, time.monotonic()
        st = getattr(a, 'stats', None) if a.running else None   # the main window's Stats page shows this run
        try:
            write(self.status, {'target': self.target, 'at': time.time(), 'running': bool(a.running),
                                'stats': st.summary(now) if st else None, 'pending': st.pending(now) if st else None,
                                'phase': getattr(a, 'phase_text', '') or '', 'run_wall': getattr(a, 'run_wall', 0) or 0,
                                'session': session_of(os.getpid()), 'roblox': self.showing,
                                'alts': len(self.m.multi_accounts.RUN), 'acc': self.alt_page(),
                                'why': '' if a.running else getattr(a, 'gave_up', '')})
        except OSError:
            pass

    def leave(self):
        """Background mode turned off: stop, close Roblox, sign this session out."""
        a = self.app
        self.m.note('background', 'leave target=%s' % self.target)
        if a.running:
            a.stop('Background Mode was turned off')
        if not self.same:
            try:
                arm()                                               # ready for the next time this account is opened
            except OSError as e:                                    # still close Roblox and sign out
                self.m.note('background', 'WARN not_armed msg="%s"' % e)
        try:
            for p in self.m.game.roblox_processes():
                p.kill()
        except Exception:
            pass
        try:
            os.remove(self.status)
        except OSError:
            pass
        if plat.WIN:
            ctypes.windll.user32.ExitWindowsEx(0, 0)                    # EWX_LOGOFF: this session only
        a.root.after(3000, lambda: os._exit(0))


def worker_main(m, app, found):
    """Called by app.main for --bg-worker once the App exists (root hidden, no web window)."""
    import threading
    m.note('background', 'worker_up target=%s session=%s' % (found[0], session_of(os.getpid())))
    w = Worker(app, found[0], found[1], m)
    threading.Thread(target=w.run, daemon=True).start()
    return w


class Quiet:
    """messagebox / simpledialog for the headless worker: nothing pops over Roblox, every message goes to the log."""

    def __init__(self, say):
        self.say = say

    def __getattr__(self, name):
        def box(title='', message='', *a, **kw):
            self.say('background', 'dialog kind=%s title="%s" msg="%s"' % (name, title, str(message).split('\n')[0]))
            return None if name.startswith(('show', 'askstring')) else False
        return box
