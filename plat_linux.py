"""Linux (Sober on X11 or XWayland) versions of game.py's Windows-only functions: same names, same results."""
import os
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace

import numpy as np
import psutil

__all__ = ['mkey', 'kb', '_layout', '_send', '_key', 'mask_win', '_lift_stuck', 'by_key', '_mouse', 'to_abs', 'cursor',
           'button', 'in_dpi', 'window_context', 'awareness', '_view', '_client', 'dpi', 'mine',
           'find_roblox_window', '_minimised', 'foreground_hwnd', 'user_idle_s', 'force_foreground', '_window_at',
           '_grab_rect', 'roblox_hung', 'roblox_elevated', 'roblox_processes', 'roblox_starting', 'window_title',
           'browser_windows', 'close_tab', 'player_command', 'open_link', 'type_char', '_clip_save', '_clip_set',
           'trim_memory', '_rects', '_fit', 'player_logs', 'demo']

ROBLOX_NAMES = ('sober',)        # in the process name or the window class
SOBER_RUN = ['flatpak', 'run', '--nosocket=wayland', '--socket=x11', 'org.vinegarhq.Sober']    # on X11: Wayland hides it from us
BROWSERS = ('chrome', 'chromium', 'firefox', 'brave', 'msedge', 'opera', 'vivaldi', 'librewolf', 'waterfox',
            'floorp', 'zen', 'thorium')
_local = threading.local()


def _d():
    """This thread's own connection to the screen (Xlib is not thread safe)."""
    if getattr(_local, 'd', None) is None:
        if not os.environ.get('DISPLAY'):
            raise RuntimeError('MMacro needs X11 or XWayland to see and click Roblox, and DISPLAY is not set. '
                               'Log in to an X11 session, or start MMacro from a terminal where XWayland is on.')
        from Xlib import display
        _local.d = display.Display()
    return _local.d


def _g():
    import game
    return game


def _prop(win, name, kind=0):
    try:
        d = _d()
        p = win.get_full_property(d.intern_atom(name), kind)
        return p.value if p else None
    except Exception:
        return None


def _text(value):
    if value is None:
        return ''
    return value.decode('utf-8', 'replace') if isinstance(value, bytes) else str(value)


def _tops():
    """Top-level windows, bottom to top."""
    d = _d()
    root = d.screen().root
    ids = _prop(root, '_NET_CLIENT_LIST_STACKING') or _prop(root, '_NET_CLIENT_LIST')
    if ids is not None and len(ids):
        return [d.create_resource_object('window', int(i)) for i in ids]
    return list(root.query_tree().children)         # no window manager


def _box(win):
    """left, top, width, height on screen."""
    g = win.get_geometry()
    p = win.translate_coords(_d().screen().root, 0, 0)
    return -p.x, -p.y, g.width, g.height


def _info(win):
    from Xlib import X
    try:
        x, y, w, h = _box(win)
        shown = win.get_attributes().map_state == X.IsViewable
        cls = win.get_wm_class() or ('', '')
        pid = _prop(win, '_NET_WM_PID')
        title = _text(_prop(win, '_NET_WM_NAME')) or _text(win.get_wm_name())
    except Exception:
        return None
    ours = any(n in c.lower() for n in ROBLOX_NAMES for c in cls)
    return SimpleNamespace(hwnd=win.id, pid=int(pid[0]) if pid is not None and len(pid) else 0, windowtext=title,
                           title=title, status='visible' if shown or _minimised(win.id) else 'invisible',
                           class_name='WINDOWSCLIENT' if ours else cls[-1], dim_win=(w, h), dim_client=(w, h),
                           coords_win=(x, x + w, y, y + h), coords_client=(x, x + w, y, y + h))


class _Windows:
    def get_all_windows(self):
        return [i for i in map(_info, _tops()) if i]


mkey = _Windows()


def _win(hwnd):
    return _d().create_resource_object('window', int(hwnd))


# ---------------------------------------------------------------- keys
KEYS = {0x08: 'BackSpace', 0x09: 'Tab', 0x0D: 'Return', 0x10: 'Shift_L', 0x11: 'Control_L', 0x12: 'Alt_L',
        0x1B: 'Escape', 0x20: 'space', 0x21: 'Prior', 0x22: 'Next', 0x23: 'End', 0x24: 'Home', 0x25: 'Left',
        0x26: 'Up', 0x27: 'Right', 0x28: 'Down', 0x2D: 'Insert', 0x2E: 'Delete', 0x5B: 'Super_L', 0x5C: 'Super_R',
        0xA0: 'Shift_L', 0xA1: 'Shift_R', 0xA2: 'Control_L', 0xA3: 'Control_R', 0xA4: 'Alt_L', 0xA5: 'Alt_R',
        0xBA: 'semicolon', 0xBB: 'equal', 0xBC: 'comma', 0xBD: 'minus', 0xBE: 'period', 0xBF: 'slash',
        0xC0: 'grave', 0xDB: 'bracketleft', 0xDC: 'backslash', 0xDD: 'bracketright', 0xDE: 'apostrophe'}


def _keycode(vk, sc=None):
    """Windows key code to an X keycode; a scan code is the same physical key on any layout."""
    from Xlib import XK
    if sc and sc < 0x80:
        return sc + 8
    if 0x70 <= vk <= 0x7B:
        name = 'F%d' % (vk - 0x6F)
    elif 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        name = chr(vk).lower()
    else:
        name = KEYS.get(vk)
    return _d().keysym_to_keycode(XK.string_to_keysym(name)) if name else 0


def _key(vk, up, sc=None):
    from Xlib import X
    from Xlib.ext import xtest
    code = _keycode(vk, sc)
    if not code:
        return False
    d = _d()
    xtest.fake_input(d, X.KeyRelease if up else X.KeyPress, code)
    d.sync()
    return True


def _send(vk, flags, sc=None):
    g = _g()
    if not flags & g.KEYUP:
        g.wait_for_front()
    with g.INPUT_LOCK:
        if not _key(vk, bool(flags & g.KEYUP), None if flags & 1 else sc):      # extended key: its scan code is another key's
            raise OSError('no key for code 0x%02X on this keyboard' % vk)


def _layout():
    return 0


def mask_win():
    pass


def _lift_stuck():
    try:
        held = _d().query_keymap()
        for vk in _g().STUCK_VK:
            code = _keycode(vk)
            if code and held[code // 8] & (1 << (code % 8)):
                _key(vk, True)
    except Exception:
        pass


def by_key(key):
    return key


class _Keys:
    """Stands in for pynput's keyboard: press, release, pressed and type, for characters and pynput keys."""

    def __init__(self):
        self.shifted = set()

    def _code(self, key):
        """(X keycode, needs Shift) for a character or a pynput key."""
        key = getattr(key, 'value', key)
        ch = key if isinstance(key, str) else getattr(key, 'char', None)
        sym = (ord(ch) if ord(ch) < 0x100 else 0x1000000 + ord(ch)) if ch else getattr(key, 'vk', 0)
        d = _d()
        codes = [c for c in d.keysym_to_keycodes(sym) if c[1] in (0, 1)]
        if codes:
            return min(codes, key=lambda c: c[1])
        spare = d.display.info.max_keycode          # no key makes it: put it on the last key
        d.change_keyboard_mapping(spare, [(sym, sym)])
        d.sync()
        return spare, 0

    def _fake(self, code, up):
        from Xlib import X
        from Xlib.ext import xtest
        xtest.fake_input(_d(), X.KeyRelease if up else X.KeyPress, code)
        _d().sync()

    def press(self, key):
        code, shift = self._code(key)
        if shift:
            self.shifted.add(code)
            _key(0xA0, False)
        self._fake(code, False)

    def release(self, key):
        code, _ = self._code(key)
        self._fake(code, True)
        if code in self.shifted:
            self.shifted.discard(code)
            _key(0xA0, True)

    def pressed(self, *keys):
        from contextlib import contextmanager

        @contextmanager
        def hold():
            for k in keys:
                self.press(k)
            try:
                yield
            finally:
                for k in reversed(keys):
                    self.release(k)
        return hold()

    def type(self, text):
        for ch in text:
            self.press(ch)
            self.release(ch)


kb = _Keys()


def type_char(ch, hold=0.03):
    g = _g()
    g.wait_for_front()
    with g.INPUT_LOCK:
        kb.press(ch)
        g.paced(hold)
        kb.release(ch)


# ---------------------------------------------------------------- mouse
BUTTONS = ((0x0002, 0x0004, 1), (0x0008, 0x0010, 3), (0x0020, 0x0040, 2))
_said_refused = False


def to_abs(x, y):
    return int(x), int(y)


def cursor():
    p = _d().screen().root.query_pointer()
    return p.root_x, p.root_y


def _mouse(flags, data=0, dx=0, dy=0):
    """One mouse event, with Windows' flags; positions are screen pixels. False if it could not be sent."""
    global _said_refused
    from Xlib import X
    from Xlib.ext import xtest
    try:
        d = _d()
        with _g().INPUT_LOCK:
            if flags & 0x0001:
                xtest.fake_input(d, X.MotionNotify, detail=0 if flags & 0x8000 else 1, x=int(dx), y=int(dy))
            for down, up, n in BUTTONS:
                if flags & down:
                    xtest.fake_input(d, X.ButtonPress, n)
                if flags & up:
                    xtest.fake_input(d, X.ButtonRelease, n)
            if flags & 0x1800:                       # wheel, sideways wheel
                if data >= 1 << 31:
                    data -= 1 << 32
                n = (4 if data > 0 else 5) + (2 if flags & 0x1000 else 0)
                for _ in range(max(1, abs(data) // 120)):
                    xtest.fake_input(d, X.ButtonPress, n)
                    xtest.fake_input(d, X.ButtonRelease, n)
            d.sync()
        return True
    except Exception as e:
        if not _said_refused:
            _said_refused = True
            print('WARN mouse_refused error="%s"' % e)
        return False


def button(name, down):
    g = _g()
    if down and name == 'left' and g.roll_in_way():      # never a click on a rolled aura's Equip or Delete
        return False
    return _mouse(g.BTN_DOWN[name] if down else g.BTN_UP[name])


# ---------------------------------------------------------------- windows
def in_dpi(context, f, *args):
    return f(*args)


def window_context(hwnd):
    return None


def awareness(hwnd=None):
    return 'x11'


def dpi(hwnd):
    return 1.0


def _view(hwnd):
    x, y, w, h = _box(_win(hwnd))
    return x, y, w, h, x, y, w


def _client(hwnd):
    return _box(_win(hwnd)), 1.0


def _rects(hwnd):
    _, _, w, h = _box(_win(hwnd))
    return (w, h), (w, h)


def mine(pid):
    return True


def _roblox_pids():
    out, alts = set(), _g()._alts('pid')
    for p in psutil.process_iter(['name']):
        try:
            name = (p.info['name'] or '').lower()
            if any(n in name for n in ROBLOX_NAMES) and p.pid != os.getpid() and p.pid not in alts:
                out.add(p.pid)
        except psutil.Error:
            continue
    return out


def roblox_processes():
    out = []
    for pid in _roblox_pids():
        try:
            out.append(psutil.Process(pid))
        except psutil.Error:
            pass
    return out


def roblox_starting():
    return bool(_roblox_pids())


def find_roblox_window():
    """The biggest Roblox window: by window class, else by process (a sandbox can hide the real pid)."""
    windows = [w for w in mkey.get_all_windows() if w.status == 'visible'
               and (min(w.dim_win) >= 200 or _minimised(w))]
    found = [w for w in windows if w.class_name == 'WINDOWSCLIENT']
    if not found:
        pids = _roblox_pids()
        found = [w for w in windows if w.pid in pids]
    return max(found, key=lambda w: w.dim_win[0] * w.dim_win[1]) if found else None


def _minimised(w):
    try:
        d = _d()
        state = _prop(_win(getattr(w, 'hwnd', w)), '_NET_WM_STATE') or []
        return d.intern_atom('_NET_WM_STATE_HIDDEN') in list(state)
    except Exception:
        return False


def _top_of(win, tops):
    """The top-level window that holds `win` (0 if none)."""
    ids = {t.id for t in tops}
    root = _d().screen().root.id
    try:
        while win and win.id != root:
            if win.id in ids:
                return win.id
            kids = {k.id for k in win.query_tree().children}        # a frame the window manager put round it
            if kids & ids:
                return (kids & ids).pop()
            win = win.query_tree().parent
    except Exception:
        pass
    return 0


def foreground_hwnd():
    try:
        d = _d()
        active = _prop(d.screen().root, '_NET_ACTIVE_WINDOW')
        if active is not None and len(active) and active[0]:
            return int(active[0])
        focus = d.get_input_focus().focus
        return _top_of(focus, _tops()) if hasattr(focus, 'id') else 0
    except Exception:
        return 0


def user_idle_s():
    try:
        return _d().screen().root.screensaver_query_info().idle / 1000.0
    except Exception:
        return 0.0


def force_foreground(hwnd):
    from Xlib import X, protocol
    try:
        d, win = _d(), _win(hwnd)
        root = d.screen().root
        win.map()
        event = protocol.event.ClientMessage(window=win, client_type=d.intern_atom('_NET_ACTIVE_WINDOW'),
                                             data=(32, [2, X.CurrentTime, 0, 0, 0]))
        root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
        if _prop(root, '_NET_SUPPORTING_WM_CHECK') is None:     # no window manager: do it ourselves
            win.configure(stack_mode=X.Above)
            win.set_input_focus(X.RevertToParent, X.CurrentTime)
            d.sync()
        for _ in range(10):
            if foreground_hwnd() == hwnd:
                return True
            time.sleep(0.03)
    except Exception:
        pass
    return foreground_hwnd() == hwnd


def _window_at(x, y):
    try:
        tops = _tops()
        for win in reversed(tops):
            from Xlib import X
            l, t, w, h = _box(win)
            if l <= x < l + w and t <= y < t + h and win.get_attributes().map_state == X.IsViewable:
                return win.id
    except Exception:
        pass
    return 0


def window_title(hwnd):
    try:
        win = _win(hwnd)
        return _text(_prop(win, '_NET_WM_NAME')) or _text(win.get_wm_name())
    except Exception:
        return ''


def roblox_hung():
    return False


def roblox_elevated():
    return False


def trim_memory():
    return False


def _monitor(x, y):
    """left, top, width, height of the monitor this point is on, or None."""
    try:
        from Xlib.ext import randr
        root = _d().screen().root
        res = randr.get_screen_resources(root)
        for crtc in res.crtcs:
            c = randr.get_crtc_info(root, crtc, res.config_timestamp)
            if c.width and c.x <= x < c.x + c.width and c.y <= y < c.y + c.height:
                return c.x, c.y, c.width, c.height
    except Exception:
        pass
    return None


def tk_one_monitor():
    """X11 counts all monitors as one wide screen: Tk windows use the first monitor, as on Windows."""
    import tkinter
    m = _monitor(0, 0)
    if m:
        tkinter.Misc.winfo_screenwidth = lambda self: m[2]
        tkinter.Misc.winfo_screenheight = lambda self: m[3]


def _fit(hwnd, say):
    import points
    g = _g()
    known = points.sizes()
    (cw, ch), _ = _rects(hwnd)
    if points.stored(cw, ch):
        return True
    if cw <= 0 or ch <= 0:
        return False
    from Xlib import X, protocol
    d, win = _d(), _win(hwnd)
    root = d.screen().root
    area = _prop(root, '_NET_WORKAREA')                 # the desktop without its panels
    x, y, rw, rh = [int(v) for v in area[:4]] if area is not None and len(area) >= 4 else _box(root)
    wx, wy = _box(win)[:2]
    mx, my, mw, mh = _monitor(wx + cw // 2, wy + ch // 2) or (x, y, rw, rh)
    x2, y2 = min(x + rw, mx + mw), min(y + rh, my + mh)     # only the monitor Roblox is on, not all of them as one
    x, y = max(x, mx), max(y, my)
    rw, rh = x2 - x, y2 - y
    edge = _prop(win, '_NET_FRAME_EXTENTS')             # the window's frame: left, right, top, bottom
    fl, fr, ft, fb = [int(v) for v in edge[:4]] if edge is not None and len(edge) >= 4 else (0, 0, 0, 0)
    to = g.fit_size(known, rw, rh, fl + fr, ft + fb)
    if to is None:
        say('WARN window_no_fit room=%dx%d size=%dx%d fallback=scaled' % (rw, rh, cw, ch))
        return False
    atom = d.intern_atom
    unmax = protocol.event.ClientMessage(window=win, client_type=atom('_NET_WM_STATE'), data=(32, [
        0, atom('_NET_WM_STATE_MAXIMIZED_VERT'), atom('_NET_WM_STATE_MAXIMIZED_HORZ'), 2, 0]))     # maximised can't be sized
    root.send_event(unmax, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    win.configure(x=x + (rw - to[0] - fl - fr) // 2, y=y + (rh - to[1] - ft - fb) // 2, width=to[0], height=to[1])
    d.sync()
    for _ in range(20):
        time.sleep(0.1)
        if _rects(hwnd)[0] == to:
            say('window_resized from=%dx%d to=%dx%d' % (cw, ch, to[0], to[1]))
            return True
    say('ERROR window_resize_failed from=%dx%d to=%dx%d wait_s=2' % (cw, ch, to[0], to[1]))
    return False


# ---------------------------------------------------------------- screen
_no_root = False


def _read(win, area, box, out):
    """Copy the part of box (screen pixels) that lies in win (area = its left, top, width, height) into out."""
    from Xlib import X
    l, t = max(area[0], box[0]), max(area[1], box[1])
    r, b = min(area[0] + area[2], box[2]), min(area[1] + area[3], box[3])
    if r > l and b > t:
        raw = win.get_image(l - area[0], t - area[1], r - l, b - t, X.ZPixmap, 0xFFFFFFFF).data
        px = np.frombuffer(raw, np.uint8).reshape(b - t, r - l, 4)
        out[t - box[1]:b - box[1], l - box[0]:r - box[0]] = px[..., 2::-1]
    return out


def _grab_rect(box):
    """A screen rectangle as RGB; parts off the screen come back black."""
    global _no_root
    from Xlib.error import XError
    screen = _d().screen()
    out = np.zeros((box[3] - box[1], box[2] - box[0], 3), np.uint8)
    if not _no_root:
        try:
            return _read(screen.root, (0, 0, screen.width_in_pixels, screen.height_in_pixels), box, out)
        except XError:
            _no_root = True             # Wayland and gamescope keep the whole screen from us
    w = _g()._window[1]                 # so read Roblox's own window: what is on top of it is not seen
    if w is None:
        raise OSError('no Roblox window to read')
    win = _win(w.hwnd)
    return _read(win, _box(win), box, out)


# ---------------------------------------------------------------- browser and links
def browser_windows():
    pids = set()
    for p in psutil.process_iter(['name']):
        try:
            if (p.info['name'] or '').lower().startswith(BROWSERS):
                pids.add(p.pid)
        except psutil.Error:
            continue
    return {w.hwnd: w.windowtext for w in mkey.get_all_windows() if w.pid in pids and w.status == 'visible'}


def close_tab(hwnd):
    g = _g()
    if not hwnd or hwnd not in browser_windows() or not force_foreground(hwnd):
        return 0
    time.sleep(0.3)
    closed, page = 0, None
    for _ in range(1 + g.MORE_TABS):
        title = window_title(hwnd)
        if foreground_hwnd() != hwnd or 'roblox' not in title.lower() or (page is not None and title != page):
            break
        page = title
        with kb.pressed(g.Key.ctrl):
            kb.press('w')
            kb.release('w')
        closed += 1
        time.sleep(0.4)
    return closed


def player_command(scheme):
    return ' '.join(SOBER_RUN) + ' %1' if shutil.which('flatpak') else None


def open_link(target, say=lambda m: None):
    """Open roblox:// links with Sober, anything else the normal way."""
    scheme = target.split(':', 1)[0].lower()
    if scheme in ('roblox', 'roblox-player') and shutil.which('flatpak'):
        if target.startswith('roblox://placeId='):      # Sober only opens its home page for the short form
            target = 'roblox://experiences/start?' + target[len('roblox://'):]
        try:
            subprocess.Popen(SOBER_RUN + ['--', target], close_fds=True, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            say('link_opened exe=sober')
            return
        except OSError as e:
            say('WARN desktop_start_failed fallback=xdg-open error="%s"' % e)
    subprocess.Popen(['xdg-open', target], close_fds=True, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- clipboard
CLIP_TOOLS = ((['xclip', '-selection', 'clipboard', '-o'], ['xclip', '-selection', 'clipboard', '-i']),
              (['xsel', '-b', '-o'], ['xsel', '-b', '-i']),
              (['wl-paste', '-n'], ['wl-copy']))


def _clip_tool():
    return next((t for t in CLIP_TOOLS if shutil.which(t[0][0])), None)


def _clip_save():
    """The clipboard's text as [('text', bytes)], or None if it can't be read."""
    tool = _clip_tool()
    if not tool:
        return None
    try:
        out = subprocess.run(tool[0], capture_output=True, timeout=1)
        return [('text', out.stdout)] if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return None


def _clip_set(items):
    tool = _clip_tool()
    if not tool:
        return False
    data = b''
    for fmt, value in items:
        if fmt == 13:
            data = value.decode('utf-16-le').rstrip('\0').encode()
        elif fmt == 'text':
            data = value
    try:
        p = subprocess.Popen(tool[1], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.stdin.write(data)
        p.stdin.close()
        return p.wait(0.8) == 0             # exits once a helper holds the text; with no screen it fails
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------- log
def player_logs(log_dir=None):
    """Game logs, newest first."""
    g = _g()
    found, alts = [], g._alts('log')
    for d in g.log_dirs(log_dir or g.LOG_DIR):
        try:
            with os.scandir(d) as entries:
                found += [(e.stat().st_mtime, e.path) for e in entries if e.name.endswith('.log')]
        except OSError:
            continue
    return [p for _, p in sorted(found, reverse=True) if p not in alts]


def demo():
    w = find_roblox_window()
    print('  Roblox window: %s' % (w and (w.windowtext, _client(w.hwnd)[0])))
    print('  mouse at %s, window in front %s, idle %.1f s' % (cursor(), foreground_hwnd(), user_idle_s()))
