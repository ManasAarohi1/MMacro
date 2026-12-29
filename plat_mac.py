"""macOS versions of game.py's Windows-only functions: same names, arguments and results. Sizes are in points, never Retina pixels."""
import functools
import os
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np
import psutil

import plat

try:
    import objc
    import Quartz as Q
except ImportError:         # not a Mac: the file still imports, nothing in it can run
    objc = Q = None

__all__ = [
    '_send', '_key', '_mouse', 'button', 'cursor', 'to_abs', '_layout', 'by_key', 'tap', '_lift_stuck', 'mask_win',
    'in_dpi', 'window_context', 'awareness', '_view', '_client', 'dpi', 'mine', 'find_roblox_window', '_minimised',
    'foreground_hwnd', 'user_idle_s', 'force_foreground', '_window_at', '_grab_rect', 'roblox_hung',
    'roblox_elevated', 'roblox_processes', 'window_title', 'browser_windows', 'close_tab', 'player_command',
    'open_link', 'type_char', '_type_keys', '_clip_save', '_clip_set', 'paste_term', '_rects', '_fit', '_sent',
    'demo',
]
# Windows-style names for game.py to take if it wants
EXTRA = ['Key', 'kb', 'mkey', 'CLIENT_EXES']

KEYUP = 0x0002
TITLE_BAR = 28              # points; none when full screen
ROBLOX = {'roblox', 'robloxplayer'}
CLIENT_EXES = ROBLOX        # what "Close all" and Background mode's Start look for
BROWSERS = {'safari', 'google chrome', 'firefox', 'arc', 'brave browser', 'microsoft edge', 'opera', 'vivaldi',
            'chromium', 'zen', 'zen browser', 'librewolf', 'waterfox', 'floorp', 'orion'}

# Windows key code -> Mac key code
_LETTERS = dict(zip('ASDFHGZXCV', range(10)), B=11, Q=12, W=13, E=14, R=15, Y=16, T=17, O=31, U=32, I=34, P=35,
                L=37, J=38, K=40, N=45, M=46)
_DIGITS = {'1': 18, '2': 19, '3': 20, '4': 21, '6': 22, '5': 23, '9': 25, '7': 26, '8': 28, '0': 29}
CMD, SHIFT, CTRL, ALT = 55, 56, 59, 58
KEYCODE = {ord(c): k for c, k in list(_LETTERS.items()) + list(_DIGITS.items())}
KEYCODE.update({
    0x08: 51, 0x09: 48, 0x0D: 36, 0x1B: 53, 0x20: 49, 0x2E: 117,
    0x21: 116, 0x22: 121, 0x23: 119, 0x24: 115, 0x25: 123, 0x26: 126, 0x27: 124, 0x28: 125,
    0x10: SHIFT, 0xA0: SHIFT, 0xA1: 60, 0x11: CTRL, 0xA2: CTRL, 0xA3: 62, 0x12: ALT, 0xA4: ALT, 0xA5: 61,
    0x5B: CMD, 0x5C: 54,
    0x70: 122, 0x71: 120, 0x72: 99, 0x73: 118, 0x74: 96, 0x75: 97, 0x76: 98, 0x77: 100, 0x78: 101, 0x79: 109,
    0x7A: 103, 0x7B: 111,
    0xBA: 41, 0xBB: 24, 0xBC: 43, 0xBD: 27, 0xBE: 47, 0xBF: 44, 0xC0: 50, 0xDB: 33, 0xDC: 42, 0xDD: 30, 0xDE: 39,
})
MOD_MASK = {SHIFT: 0x20000, 60: 0x20000, CTRL: 0x40000, 62: 0x40000, ALT: 0x80000, 61: 0x80000,
            CMD: 0x100000, 54: 0x100000}
NAMED = {'enter': 36, 'esc': 53, 'tab': 48, 'space': 49, ' ': 49, 'backspace': 51, 'delete': 117, 'shift': SHIFT,
         'ctrl': CTRL, 'alt': ALT, 'cmd': CMD, 'left': 123, 'right': 124, 'down': 125, 'up': 126, 'home': 115,
         'end': 119, 'page_up': 116, 'page_down': 121, '\\': 42, '/': 44, 'f1': 122, 'f2': 120, 'f3': 99, 'f4': 118,
         'f5': 96, 'f6': 97, 'f7': 98, 'f8': 100, 'f9': 101, 'f10': 109, 'f11': 103, 'f12': 111}

MOVE_ABS = 0x0001 | 0x8000 | 0x4000
BTN_DOWN = {'left': 0x0002, 'right': 0x0008, 'middle': 0x0020}
BTN_UP = {'left': 0x0004, 'right': 0x0010, 'middle': 0x0040}
# name -> (button number, down event, up event, drag event)
_BTN = {'left': (0, 1, 2, 6), 'right': (1, 3, 4, 7), 'middle': (2, 25, 26, 27)}
_held_mods, _held_btns = set(), []
_tap = None                 # a list while _sent() records mouse events instead of sending them


def _g():
    return sys.modules.get('game') or __import__('game')


def _pooled(f):
    """Mac calls made off the main thread leak memory unless they run inside a pool."""
    @functools.wraps(f)
    def run(*a, **k):
        if objc is None:
            return f(*a, **k)
        with objc.autorelease_pool():
            return f(*a, **k)
    return run


def permissions():
    """What macOS still has to allow, in plain words (empty = all good)."""
    out = []
    try:
        from ApplicationServices import AXIsProcessTrusted
        if not AXIsProcessTrusted():
            out.append('MMacro cannot press keys or click yet: allow it in System Settings > Privacy & Security > '
                       'Accessibility, then start it again')
    except Exception:
        pass
    try:
        if not Q.CGPreflightScreenCaptureAccess():
            Q.CGRequestScreenCaptureAccess()
            out.append('MMacro cannot see the screen yet: allow it in System Settings > Privacy & Security > '
                       'Screen Recording, then start it again')
    except Exception:
        pass
    return out


# ---- keys

def _code(key):
    """Mac key code for a name, a letter, or a key object."""
    name = getattr(key, 'name', None) or (key if isinstance(key, str) else None)
    if name is not None:
        if name.lower() in NAMED:
            return NAMED[name.lower()]
        if len(name) == 1:              # a sign's Windows code is not its character's number
            return KEYCODE.get(ord(name.upper()) if name.isalnum() else plat._OEM.get(name))
        return None
    code = getattr(key, 'mac', None)
    return code if code is not None else KEYCODE.get(getattr(key, 'vk', None))


@_pooled
def _post_key(code, up):
    if code is None:
        return
    if code in MOD_MASK:
        (_held_mods.discard if up else _held_mods.add)(code)
    flags = 0
    for m in _held_mods:
        flags |= MOD_MASK[m]
    e = Q.CGEventCreateKeyboardEvent(None, code, not up)
    if e is None:
        raise OSError('macOS refused a key press. Allow MMacro under Accessibility')
    Q.CGEventSetFlags(e, flags)
    with _g().INPUT_LOCK:
        Q.CGEventPost(Q.kCGHIDEventTap, e)


def _send(vk, flags, sc=None):
    if not flags & KEYUP:
        _g().wait_for_front()
    code = KEYCODE.get(vk)
    if code is None:
        print('WARN key_unknown vk=0x%02X' % vk)
        return
    _post_key(code, bool(flags & KEYUP))


def _key(vk, up):
    _post_key(KEYCODE.get(vk), up)


def tap(key, hold=None, gap=None):
    g = _g()
    code = _code(key)
    g.wait_for_front()
    with g.INPUT_LOCK:
        _post_key(code, False)
        g.paced(0.03 if hold is None else hold)
        _post_key(code, True)
    g.paced(g.STEP_DELAY if gap is None else gap)


def by_key(key):
    return key


def _layout():
    return 0


def mask_win():
    pass


@_pooled
def _lift_stuck():
    for vk in _g().STUCK_VK:
        code = KEYCODE.get(vk)
        try:
            if code is not None and Q.CGEventSourceKeyState(0, code):      # 0: held by anyone, our own presses too
                _post_key(code, True)
        except Exception:
            pass
    _held_mods.clear()


@_pooled
def key_down(vk):
    """True while the key with this Windows key code is held. Asked each time: a key listener thread crashes on a Mac."""
    code = KEYCODE.get(vk)
    return code is not None and bool(Q.CGEventSourceKeyState(0, code))


@_pooled
def type_char(ch, hold=0.03):
    """Type one character as text, whatever keyboard layout is on."""
    g = _g()
    g.wait_for_front()
    for down in (True, False):
        e = Q.CGEventCreateKeyboardEvent(None, 0, down)
        Q.CGEventKeyboardSetUnicodeString(e, len(ch), ch)
        Q.CGEventSetFlags(e, 0)
        Q.CGEventPost(Q.kCGHIDEventTap, e)
        g.paced(hold)


def _combo(letter):
    """Cmd + a letter."""
    g = _g()
    _send(0x5B, 0)
    try:
        g.tap(letter, hold=0.01, gap=0.01)
    finally:
        _send(0x5B, KEYUP)


def _type_keys(term, clear=True):
    g = _g()
    if clear:
        _combo('a')
        g.tap(Key.backspace, hold=0.01, gap=0.01)
    if clear:
        g.wipe(g.CLEAR_TAPS)
    for ch in term:
        g.type_char(ch, 0.06)                   # a slow game loses letters typed faster
        g.paced(2 * g.STEP_DELAY)


# ponytail: only the clipboard's text is kept and put back; a copied picture or file is lost after a paste
def _clip_save():
    """The clipboard as [('text', bytes)], or None if it couldn't be read."""
    try:
        return [('text', subprocess.run(['pbpaste'], capture_output=True, timeout=2).stdout)]
    except Exception:
        return None


def _clip_set(items):
    try:
        data = next((d for f, d in items if f == 'text'), b'')
        return subprocess.run(['pbcopy'], input=data, timeout=2).returncode == 0
    except Exception:
        return False


def paste_term(term, clear=True):
    """Clear the focused box and paste `term`, restoring the clipboard; typed if the clipboard can't be had."""
    g = _g()
    saved = g._clip_try(_clip_save)
    if saved is None or not g._clip_try(_clip_set, [('text', term.encode('utf-8'))]):
        return g._type_keys(term, clear)
    try:
        if clear:
            _combo('a')
            g.wipe(g.PASTE_CLEAR + 1, 0.005)
        _combo('v')
        g.held(g.PASTE_READ_S)
    finally:
        g._clip_try(_clip_set, saved)


# ---- mouse

@_pooled
def cursor():
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return int(round(p.x)), int(round(p.y))


def to_abs(x, y):
    """Screen points go to _mouse as they are."""
    return int(round(x)), int(round(y))


def _signed(n):
    n &= 0xFFFFFFFF
    return n - (1 << 32) if n & 0x80000000 else n


@_pooled
def _mouse(flags, data=0, dx=0, dy=0):
    """One mouse event (Windows flags). False if macOS refused it."""
    if _tap is not None:
        _tap.append((flags, dx, dy, data & 0xFFFFFFFF))
        return True
    events = []
    if flags & 0x0800:                                  # wheel: 120 a notch, minus = down
        events.append(Q.CGEventCreateScrollWheelEvent(None, 1, 1, int(_signed(data) / 120)))    # 1 = by lines
    else:
        if flags & 0x8000:
            at, rel = (dx, dy), None
        elif flags & 0x0001:
            x, y = cursor()
            at, rel = (x + dx, y + dy), (dx, dy)
        else:
            at, rel = cursor(), None
        if flags & 0x0001:
            kind, num = (_BTN[_held_btns[-1]][3], _BTN[_held_btns[-1]][0]) if _held_btns else (5, 0)
            e = Q.CGEventCreateMouseEvent(None, kind, at, num)
            if e is not None and rel:                   # camera drags are read from these
                Q.CGEventSetIntegerValueField(e, 4, int(rel[0]))
                Q.CGEventSetIntegerValueField(e, 5, int(rel[1]))
            events.append(e)
        for name, (num, down, up, _) in _BTN.items():
            for bit, kind in ((BTN_DOWN[name], down), (BTN_UP[name], up)):
                if flags & bit:
                    e = Q.CGEventCreateMouseEvent(None, kind, at, num)
                    if e is not None:
                        Q.CGEventSetIntegerValueField(e, 1, 1)
                    events.append(e)
                    if kind == down:
                        _held_btns.append(name)
                    elif name in _held_btns:
                        _held_btns.remove(name)
    g = _g()
    if not events or any(e is None for e in events):
        if not g._said_refused:
            g._said_refused = True
            print('WARN mouse_refused reason="macOS would not make the event; is Accessibility allowed?"')
        return False
    with g.INPUT_LOCK:
        for e in events:
            Q.CGEventPost(Q.kCGHIDEventTap, e)
    return True


def button(name, down):
    """Press or release a mouse button; presses carry the position, releases don't (camera drags)."""
    g = _g()
    if down and name == 'left' and g.roll_in_way():      # never a click on a rolled aura's Equip or Delete
        return False
    if not down:
        return g._mouse(BTN_UP[name])
    dx, dy = to_abs(*g.cursor())
    return g._mouse(MOVE_ABS | BTN_DOWN[name], dx=dx, dy=dy)


def _sent(fn):
    """Every mouse event the call makes, as (flags, dx, dy, data)."""
    global _tap
    _tap = out = []
    try:
        fn()
    finally:
        _tap = None
    return out


def demo():
    g = _g()
    events = _sent(lambda: g.button('left', True))
    assert events and events[0][0] == MOVE_ABS | BTN_DOWN['left'], events
    print('  a press carries the position it happens at')
    events = _sent(lambda: g.button('right', False))
    assert [e[0] for e in events] == [BTN_UP['right']], events
    print('  a release carries no position (it would undo a camera drag)')


# ---- scale: macOS already gives points, so these do nothing

def in_dpi(context, f, *args):
    return f(*args)


def window_context(hwnd):
    return None


def awareness(hwnd=None):
    return 'points'


def dpi(hwnd):
    return 1.0


# ---- windows

class Win:
    """One window on screen; hwnd is its macOS window number."""
    status, class_name = 'visible', 'WINDOWSCLIENT'

    def __init__(self, d):
        b = d.get('kCGWindowBounds') or {}
        self.hwnd = int(d.get('kCGWindowNumber') or 0)
        self.pid = int(d.get('kCGWindowOwnerPID') or 0)
        self.owner = str(d.get('kCGWindowOwnerName') or '')
        self.windowtext = str(d.get('kCGWindowName') or '') or self.owner
        self.layer = int(d.get('kCGWindowLayer') or 0)
        self.rect = tuple(int(round(b.get(k, 0))) for k in ('X', 'Y', 'Width', 'Height'))
        self.coords_win = (self.rect[0], self.rect[1], self.rect[0] + self.rect[2], self.rect[1] + self.rect[3])
        self.dim_win = self.rect[2:]


WINDOWS_S = 0.25            # the list is slow to fetch
_wins = (0.0, [])
_wins_lock = threading.Lock()


@_pooled
def _windows(fresh=False):
    """Normal windows on screen, front first."""
    global _wins
    with _wins_lock:
        if fresh or time.monotonic() - _wins[0] > WINDOWS_S:
            raw = Q.CGWindowListCopyWindowInfo(
                Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID) or []
            wins = [Win(d) for d in raw]
            _wins = (time.monotonic(), [w for w in wins if w.layer == 0 and w.hwnd])
        return _wins[1]


def _win(hwnd, fresh=False):
    return next((w for w in _windows(fresh) if w.hwnd == hwnd), None)


def _screens():
    try:
        err, ids, n = Q.CGGetActiveDisplayList(16, None, None)
        rects = [Q.CGDisplayBounds(i) for i in list(ids)[:n]]
    except Exception:
        rects = [Q.CGDisplayBounds(Q.CGMainDisplayID())]
    return [(int(r.origin.x), int(r.origin.y), int(r.size.width), int(r.size.height)) for r in rects]


def _room(screen):
    """The part of a display a window may use: below the menu bar (taller beside a notch), clear of the Dock."""
    sx, sy, sw, sh = screen
    try:
        from AppKit import NSScreen
        tall = NSScreen.screens()[0].frame().size.height        # AppKit counts up from the main display's bottom
        for s in NSScreen.screens():
            f, v = s.frame(), s.visibleFrame()
            if (int(f.origin.x), int(tall - f.origin.y - f.size.height)) == (sx, sy):
                return (int(v.origin.x), int(tall - v.origin.y - v.size.height), int(v.size.width), int(v.size.height))
    except Exception:
        pass
    top = 25 if (sx, sy) == (0, 0) else 0           # menu bar
    return sx, sy + top, sw, sh - top


def _full(w):
    """Full screen: the window covers a whole display, so it has no title bar."""
    return any(w.rect == s for s in _screens())


def _view(hwnd):
    """Client x, y, w, h on screen, then window left, top, width."""
    w = _win(hwnd)
    if w is None:
        return 0, 0, 0, 0, 0, 0, 0
    x, y, ww, wh = w.rect
    bar = 0 if _full(w) else TITLE_BAR
    return x, y + bar, ww, max(0, wh - bar), x, y, ww


def _client(hwnd):
    return _view(hwnd)[:4], 1.0


def _rects(hwnd):
    """(client w, h), (window w, h)."""
    v, w = _view(hwnd), _win(hwnd)
    return (v[2], v[3]), (w.dim_win if w else (0, 0))


def mine(pid):
    """Is this pid ours (not another account's)?"""
    try:
        return psutil.Process(int(pid)).uids().real == os.getuid()
    except Exception:
        return False


def roblox_processes():
    out, alts = [], _g()._alts('pid')
    for p in psutil.process_iter(['name']):
        try:
            if (p.info['name'] or '').lower() in ROBLOX and p.pid != os.getpid() and p.pid not in alts and mine(p.pid):
                out.append(p)
        except psutil.Error:
            continue
    return out


def find_roblox_window():
    alts = _g()._alts('pid')
    found = [w for w in _windows(fresh=True) if w.owner.lower() in ROBLOX and w.pid not in alts
             and min(w.dim_win) >= 200]
    return max(found, key=lambda w: w.dim_win[0] * w.dim_win[1]) if found else None


def _minimised(w):
    return False            # a minimised window isn't in the list at all


def _as_roblox(w):
    """A window's number; any Roblox window counts as the game window."""
    if w is None:
        return 0
    known = _g()._window[1]
    return known.hwnd if known is not None and known.pid == w.pid else w.hwnd


def foreground_hwnd():
    wins = _windows()
    return _as_roblox(wins[0]) if wins else 0


def _window_at(x, y):
    """The window under a screen point (0 if none)."""
    for w in _windows():
        l, t, r, b = w.coords_win
        if l <= x < r and t <= y < b:
            return _as_roblox(w)
    return 0


@_pooled
def force_foreground(hwnd):
    """Bring a window's program to the front."""
    w = _win(hwnd, fresh=True)
    if w is None:
        return False
    for ask in (_activate, _ax_front):              # newer macOS may ignore the first from a program not in front
        try:
            ask(w.pid)
        except Exception as e:
            print('WARN bring_forward_failed way=%s type=%s msg="%s"' % (ask.__name__, type(e).__name__, e))
            continue
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            front = _windows(fresh=True)
            if front and front[0].pid == w.pid:
                return True
            time.sleep(0.05)
    return False


def _activate(pid):
    from AppKit import NSRunningApplication
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app.isHidden():
        app.unhide()
    app.activateWithOptions_(2)                     # ignoring other apps


def _ax_front(pid):
    """Through Accessibility, which MMacro is allowed already."""
    import ApplicationServices as A
    A.AXUIElementSetAttributeValue(A.AXUIElementCreateApplication(pid), 'AXFrontmost', True)


@_pooled
def user_idle_s():
    """Seconds since the last key or mouse input on this Mac."""
    try:
        return float(Q.CGEventSourceSecondsSinceLastEventType(1, 0xFFFFFFFF))
    except Exception:
        return 0.0


def roblox_hung():
    return False            # ponytail: no simple "not responding" check here; the log going quiet still catches it


def roblox_elevated():
    return False


def window_title(hwnd):
    w = _win(hwnd, fresh=True)
    return w.windowtext if w else ''


def browser_windows():
    """{hwnd: title} of every visible browser window."""
    return {w.hwnd: w.windowtext for w in _windows(fresh=True) if w.owner.lower() in BROWSERS}


def close_tab(hwnd):
    """Cmd+W our page and any copies of it behind it. Returns how many tabs closed."""
    g = _g()
    if not hwnd or hwnd not in browser_windows() or not force_foreground(hwnd):
        return 0
    time.sleep(0.3)
    closed, page = 0, None
    for _ in range(1 + g.MORE_TABS):
        title, front = window_title(hwnd), _windows(fresh=True)
        if not front or front[0].hwnd != hwnd or 'roblox' not in title.lower() or (page is not None and title != page):
            break
        page = title
        with g.INPUT_LOCK:
            _post_key(CMD, False)
            _post_key(KEYCODE[ord('W')], False)
            _post_key(KEYCODE[ord('W')], True)
            _post_key(CMD, True)
        closed += 1
        time.sleep(0.4)
    return closed


def player_command(scheme):
    return None


ROBLOX_APP = 'com.roblox.RobloxPlayer'


def open_link(target, say=lambda m: None):
    """Open a roblox:// or web link the normal Mac way. With alts open, a roblox link starts a new Roblox itself:
    a launcher such as AppleBlox closes every Roblox first, and a running Roblox would take the link."""
    cmd = ['open', target]
    if target.split(':', 1)[0].lower() in ('roblox', 'roblox-player') and _g()._alts('pid'):
        cmd = ['open', '-n', '-b', ROBLOX_APP, target]
    subprocess.Popen(cmd, close_fds=True)
    say('link_opened exe=open')


# ---- screen

def _srgb(img, pw, ph):
    """The picture's pixels as RGB in sRGB, the colours Windows would show."""
    buf = bytearray(pw * ph * 4)
    space = Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB)
    ctx = Q.CGBitmapContextCreate(buf, pw, ph, 8, pw * 4, space, Q.kCGImageAlphaNoneSkipLast)
    if ctx is None:
        raise OSError('no drawing context')
    Q.CGContextDrawImage(ctx, Q.CGRectMake(0, 0, pw, ph), img)
    del ctx
    return np.frombuffer(buf, np.uint8).reshape(ph, pw, 4)[..., :3]


def _points(rgb, w, h):
    """Retina picture to point size by keeping every k-th pixel (averaging would blur thin lines)."""
    k = max(1, round(rgb.shape[1] / max(1, w)))
    out = rgb[::k, ::k][:h, :w]
    if out.shape[:2] != (h, w):
        raise OSError('grab came back %dx%d, wanted %dx%d' % (out.shape[1], out.shape[0], w, h))
    return np.ascontiguousarray(out)


@_pooled
def _grab_rect(box):
    """Grab just this rectangle (screen points) as RGB, one pixel per point."""
    w, h = box[2] - box[0], box[3] - box[1]
    make = getattr(Q, 'CGWindowListCreateImage', None)
    img = make(Q.CGRectMake(box[0], box[1], w, h), Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID,
               Q.kCGWindowImageDefault) if make else None
    if img is None:
        return _grab_slow(box)
    return _points(_srgb(img, Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)), w, h)


def _grab_slow(box):
    """The same through the screencapture tool, for a macOS without the quick way. Colours are not put into sRGB."""
    from PIL import Image
    w, h = box[2] - box[0], box[3] - box[1]
    path = os.path.join(tempfile.gettempdir(), 'mmacro-grab-%d-%d.png' % (os.getpid(), threading.get_ident()))
    try:
        subprocess.run(['screencapture', '-x', '-R', '%d,%d,%d,%d' % (box[0], box[1], w, h), '-t', 'png', path],
                       check=True, timeout=5)
        with Image.open(path) as im:
            return _points(np.asarray(im.convert('RGB')), w, h)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ---- window size

def _resize(pid, x, y, w, h):
    """Move and size a program's front window. Needs Accessibility."""
    import ApplicationServices as A
    app = A.AXUIElementCreateApplication(pid)
    err, wins = A.AXUIElementCopyAttributeValue(app, 'AXWindows', None)
    if err or not wins:
        return False
    A.AXUIElementSetAttributeValue(wins[0], 'AXPosition', A.AXValueCreate(A.kAXValueCGPointType, Q.CGPointMake(x, y)))
    return not A.AXUIElementSetAttributeValue(wins[0], 'AXSize', A.AXValueCreate(A.kAXValueCGSizeType,
                                                                                 Q.CGSizeMake(w, h)))


@_pooled
def _fit(hwnd, say):
    import points
    g = _g()
    known = points.sizes()
    (cw, ch), (ww, wh) = _rects(hwnd)
    if points.stored(cw, ch):
        return True
    w = _win(hwnd)
    if w is None or cw <= 0 or ch <= 0:
        return False
    if _full(w):
        say('Roblox is full screen at %dx%d, a size the buttons are not made for: leave full screen (the green '
            'button or Ctrl+Cmd+F) and MMacro sizes the window' % (cw, ch))
        return False
    cx, cy = w.rect[0] + ww // 2, w.rect[1] + wh // 2
    sx, sy, sw, sh = next((s for s in _screens() if s[0] <= cx < s[0] + s[2] and s[1] <= cy < s[1] + s[3]),
                          _screens()[0])
    rx, ry, rw, rh = _room((sx, sy, sw, sh))
    to = g.fit_size(known, rw, rh, ww - cw, wh - ch)
    if to is None:
        say('WARN window_no_fit room=%dx%d size=%dx%d fallback=scaled' % (rw, rh, cw, ch))
        return False
    ow, oh = to[0] + ww - cw, to[1] + wh - ch
    try:
        _resize(w.pid, rx + (rw - ow) // 2, ry, ow, oh)
    except Exception as e:
        say('WARN window_resize_failed type=%s msg="%s"' % (type(e).__name__, e))
        return False
    for _ in range(20):
        time.sleep(0.1)
        _windows(fresh=True)
        if _rects(hwnd)[0] == tuple(to):
            say('window_resized from=%dx%d to=%dx%d' % (cw, ch, to[0], to[1]))
            return True
    say('ERROR window_resize_failed from=%dx%d to=%dx%d wait_s=2' % (cw, ch, to[0], to[1]))
    return False


# ---- stand-ins for the Windows key and window helpers

class _K:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return 'Key.%s' % self.name


class Key:
    pass


for _n in NAMED:
    if _n.isidentifier():
        setattr(Key, _n, _K(_n))
Key.cmd_l = Key.cmd
Key.ctrl_l, Key.shift_l, Key.alt_l = Key.ctrl, Key.shift, Key.alt


class _Keyboard:
    def press(self, key):
        _post_key(_code(key), False)

    def release(self, key):
        _post_key(_code(key), True)

    def pressed(self, key):
        import contextlib

        @contextlib.contextmanager
        def hold():
            self.press(key)
            try:
                yield
            finally:
                self.release(key)
        return hold()

    def type(self, text):
        for ch in text:
            type_char(ch)


class _Windows:
    def get_all_windows(self):
        return _windows(fresh=True)


kb, mkey = _Keyboard(), _Windows()
