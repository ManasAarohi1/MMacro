"""Which system MMacro runs on, its folders, and the swap that gives game.py that system's input and screen code."""
import ctypes
import os
import sys

try:
    import winreg  # noqa: F401
except ImportError:
    pass

WIN = hasattr(ctypes, 'windll')
MAC = not WIN and sys.platform == 'darwin'
LINUX = not WIN and not MAC
HOME = os.path.expanduser('~')
SOBER = os.path.join(HOME, '.var', 'app', 'org.vinegarhq.Sober')


def data_dir():
    """Where MMacro keeps settings, logs and clips."""
    if WIN:
        return os.path.join(os.getenv('LOCALAPPDATA') or HOME, 'MMacro')
    if MAC:
        return os.path.join(HOME, 'Library', 'Application Support', 'MMacro')
    return os.path.join(os.getenv('XDG_DATA_HOME') or os.path.join(HOME, '.local', 'share'), 'MMacro')


def roblox_dir():
    """Roblox's own data folder."""
    if WIN:
        return os.path.join(os.getenv('LOCALAPPDATA') or HOME, 'Roblox')
    if MAC:
        return os.path.join(HOME, 'Library', 'Roblox')
    return os.path.join(SOBER, 'data', 'sober', 'appData')


def roblox_logs():
    if WIN:
        return os.path.join(roblox_dir(), 'logs')
    if MAC:
        return os.path.join(HOME, 'Library', 'Logs', 'Roblox')
    return os.path.join(SOBER, 'data', 'sober', 'sober_logs')


def take_over(names):
    """Swap game.py's Windows-only functions for this system's (same names, same results)."""
    if WIN:
        return
    import importlib
    mod = importlib.import_module('plat_mac' if MAC else 'plat_linux')
    names.update({k: getattr(mod, k) for k in list(mod.__all__) + list(getattr(mod, 'EXTRA', ()))})


def open_path(path):
    """Show a folder or file in the system's file manager."""
    if WIN:
        return os.startfile(path)
    import subprocess
    subprocess.Popen(['open' if MAC else 'xdg-open', path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


_held, _keys = set(), None
# Left and right codes, as Windows reports a held Shift, Ctrl or Alt
_NAMED = {'shift': 0xA0, 'shift_r': 0xA1, 'ctrl': 0xA2, 'ctrl_r': 0xA3, 'alt': 0xA4, 'alt_r': 0xA5, 'alt_gr': 0xA5,
          'cmd': 0x5B, 'cmd_r': 0x5C, 'esc': 0x1B, 'space': 0x20, 'enter': 0x0D, 'tab': 0x09, 'backspace': 0x08,
          'home': 0x24, 'end': 0x23, 'insert': 0x2D, 'delete': 0x2E, 'page_up': 0x21, 'page_down': 0x22,
          'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27, 'pause': 0x13, 'print_screen': 0x2C,
          'scroll_lock': 0x91}
_OEM = dict(zip(";=,-./`[\\]'", (0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF, 0xC0, 0xDB, 0xDC, 0xDD, 0xDE)))


def _vk(key):
    name = getattr(key, 'name', None)
    if name:
        if name[0] == 'f' and name[1:].isdigit():
            return 0x6F + int(name[1:])
        return _NAMED.get(name) or _NAMED.get(name.split('_')[0])
    ch = getattr(key, 'char', None)
    if ch and len(ch) == 1 and ch.isascii() and ch.isalnum():
        return ord(ch.upper())
    return _OEM.get(ch)                 # ponytail: a US keyboard's signs; Shift+digit is not read


def _seen(key, down):
    vk = _vk(key)
    if down:
        _held.add(vk)
    elif vk in _held:
        _held.discard(vk)
    else:
        _held.clear()                   # let go under another name (Shift went up first): clear all, or a key stays held


def key_down(vk):
    """True while the key with this Windows key code is held."""
    global _keys
    if WIN:
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
    if MAC:                                             # asked, not listened for: a key listener thread crashes on a Mac
        import plat_mac
        return plat_mac.key_down(vk)
    if _keys is None:
        try:
            from pynput import keyboard
            _keys = keyboard.Listener(on_press=lambda k: _seen(k, True), on_release=lambda k: _seen(k, False))
            _keys.daemon = True
            _keys.start()
        except Exception:
            _keys = False                               # no keyboard access: hotkeys stay off
    return vk in _held


_awake = None


def keep_awake(on):
    """Stop the PC sleeping while the macro runs."""
    global _awake
    if WIN:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if on else 0x80000000)
        return
    if _awake is not None:
        _awake.kill()
        _awake = None
    if on:
        import atexit
        import shutil
        import subprocess
        cmd = ['caffeinate', '-dimsu'] if MAC else ['systemd-inhibit', '--what=idle:sleep', '--who=MMacro',
                                                    '--why=macro running', 'sleep', 'infinity']
        if shutil.which(cmd[0]):
            try:
                _awake = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                atexit.register(_awake.kill)
            except OSError:
                pass


def is_roblox(name):
    """True if a process name is the Roblox player."""
    name = (name or '').lower()
    if WIN:
        return name == 'robloxplayerbeta.exe'
    return name in ('robloxplayer', 'robloxplayerbeta') or 'sober' in name


_locks = {}


def lock(name):
    """Take a lock only one MMacro can hold (non-Windows). False if another copy has it."""
    import fcntl
    os.makedirs(data_dir(), exist_ok=True)
    f = open(os.path.join(data_dir(), name + '.lock'), 'w')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _locks[name] = f
    return True


def message(title, text):
    """A plain error box before the app's own windows exist."""
    if WIN:
        return ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    print('%s: %s' % (title, text), file=sys.stderr)
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(title, text)
        root.destroy()
    except Exception:
        pass
