# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account actions (from M.J.JARAM): per-alt rows of clicks, keys, text and waits on a timer."""
import ctypes
import re
import threading
import time
from ctypes import wintypes

import game
import plat
import multi_accounts
import multi_scope
import multi_tools

ROWS_MAX, STEPS_MAX, NAMES_MAX, NAME_LEN, TEXT_LEN = 20, 30, 50, 40, 200
EVERY_MAX = 1440
ROW_MS_MAX = 20000                  # max time a row holds an alt in front
RETRY_S = 30                        # pixel miss or no window: retry soon
TICK_S = 2.0
SETTLE_S = 0.15
HOTKEYS = {'F6': 0x75, 'F7': 0x76, 'PAUSE': 0x13, 'SCROLL': 0x91}       # F1/F2 are Start/Stop
HOTKEY_NAMES = (('F6', 'F6'), ('F7', 'F7'), ('PAUSE', 'Pause'), ('SCROLL', 'Scroll Lock'))
KEYS = dict({c: ord(c.upper()) for c in 'abcdefghijklmnopqrstuvwxyz0123456789'},
            space=0x20, enter=0x0D, esc=0x1B, tab=0x09, backspace=0x08, shift=0xA0, ctrl=0xA2, **{'/': 0xBF},
            up=0x26, down=0x28, left=0x25, right=0x27)
EXTENDED = (0x25, 0x26, 0x27, 0x28)
_COLOUR = re.compile(r'#[0-9a-fA-F]{6}$')

PAUSED = False
LAST = {}                           # row name -> what happened last
PICK = {}


def _num(v, lo, hi, what, whole=True):
    ok = (int,) if whole else (int, float)
    if isinstance(v, bool) or not isinstance(v, ok) or not lo <= v <= hi:
        raise ValueError('%s must be %s from %s to %s' % (what, 'a whole number' if whole else 'a number', lo, hi))
    return v


def _text(v, what, most=NAME_LEN, empty=False):
    if not isinstance(v, str) or len(v) > most or (not empty and not v.strip()) \
            or any(ord(c) < 32 or ord(c) > 0xFFFF for c in v):
        raise ValueError('%s: %d characters at most' % (what, most))
    return v.strip() if not empty else v


def _names(v, what):
    if not isinstance(v, list) or len(v) > NAMES_MAX:
        raise ValueError('%s: %d names at most' % (what, NAMES_MAX))
    return [_text(x, what) for x in v]


def _only(d, keys, what):
    if not isinstance(d, dict) or not set(d) <= set(keys):
        raise ValueError('%s: unknown fields' % what)


def _step(s):
    _only(s, ('do', 'x', 'y', 'key', 'ms', 'text'), 'step')
    do = s.get('do')
    if do == 'click':
        return {'do': do, 'x': _num(s.get('x'), 0, 1, 'Click X', False), 'y': _num(s.get('y'), 0, 1, 'Click Y', False)}
    if do == 'key':
        if s.get('key') not in KEYS:
            raise ValueError('Key must be one of: %s' % ' '.join(KEYS))
        return {'do': do, 'key': s['key'], 'ms': _num(s.get('ms', 50), 0, 5000, 'Key hold time')}
    if do == 'type':
        text = _text(s.get('text'), 'Text', TEXT_LEN, True)
        if not text:
            raise ValueError('Text is empty')
        return {'do': do, 'text': text}
    if do == 'wait':
        return {'do': do, 'ms': _num(s.get('ms'), 0, 10000, 'Wait time')}
    raise ValueError('A step is click, key, type or wait')


def _ms(steps):
    return sum(s.get('ms', 0) + 20 * len(s.get('text', '')) for s in steps)


def clean(rows):
    """Rows from the page or config.json, checked; ValueError says what is wrong."""
    if not isinstance(rows, list) or len(rows) > ROWS_MAX:
        raise ValueError('At most %d actions' % ROWS_MAX)
    out, seen = [], set()
    for r in rows:
        _only(r, ('name', 'on', 'accounts', 'every', 'biomes', 'not_biomes', 'pixel', 'steps'), 'row')
        name = _text(r.get('name'), 'Action name')
        if name.lower() in seen:
            raise ValueError('Two actions are called %s' % name)
        seen.add(name.lower())
        if not isinstance(r.get('on', False), bool):
            raise ValueError('%s: on must be true or false' % name)
        acc = r.get('accounts', 'all')
        steps = r.get('steps')
        if not isinstance(steps, list) or not 1 <= len(steps) <= STEPS_MAX:
            raise ValueError('%s: needs 1 to %d steps' % (name, STEPS_MAX))
        steps = [_step(s) for s in steps]
        if _ms(steps) > ROW_MS_MAX:
            raise ValueError('%s takes too long. All its steps together can take %d s at most' % (name, ROW_MS_MAX // 1000))
        px = r.get('pixel')
        if px is not None:
            _only(px, ('x', 'y', 'colour', 'tol'), 'pixel')
            if not isinstance(px.get('colour'), str) or not _COLOUR.match(px['colour']):
                raise ValueError('%s: the colour must look like #12ab9f' % name)
            px = {'x': _num(px.get('x'), 0, 1, 'Colour Check x', False), 'y': _num(px.get('y'), 0, 1, 'Colour Check y', False),
                  'colour': px['colour'].lower(), 'tol': _num(px.get('tol', 20), 0, 255, 'Tolerance')}
        out.append({'name': name, 'on': r.get('on', False), 'steps': steps, 'pixel': px,
                    'accounts': 'all' if acc == 'all' else _names(acc, 'Alts'),
                    'every': _num(r.get('every', 10), 1, EVERY_MAX, 'Repeat Every'),
                    'biomes': [b.upper() for b in _names(r.get('biomes', []), 'Only in Biomes')],
                    'not_biomes': [b.upper() for b in _names(r.get('not_biomes', []), 'Not in Biomes')]})
    return out


def rows(cfg=None):
    try:
        return clean((cfg or game.load_settings()).get('multi_actions', []))
    except ValueError:
        return []


def presets(cfg=None):
    p = (cfg or game.load_settings()).get('multi_actions_presets')
    return p if isinstance(p, dict) else {}


def biome_ok(row, biome):
    """Unknown biome never passes a biome condition."""
    if not row['biomes'] and not row['not_biomes']:
        return True
    return bool(biome) and (not row['biomes'] or biome in row['biomes']) and biome not in row['not_biomes']


def targets(app, row=None):
    """[(alt name, pid)] running now (never the main), only the row's accounts when given."""
    names = {str(a.get('user_id')): a.get('name') or str(a.get('user_id')) for a in list(app.alts)}
    runs = [(names.get(uid, uid), r['pid']) for uid, r in list(multi_accounts.RUN.items())]
    ok = set(multi_tools.alts([p for _, p in runs]))
    return [(n, p) for n, p in runs if p in ok and (row is None or row['accounts'] == 'all' or n in row['accounts'])]


def biomes():
    """Alt name -> biome its server is in now."""
    return {n: s['biome'] for s in multi_scope.servers() for n in s['accounts']}


def _key(vk, up):
    if not plat.WIN:
        return game._key(vk, up)
    flags = game.SCANCODE | (game.KEYUP if up else 0) | (1 if vk in EXTENDED else 0)
    inp = game.IN(type=1, ki=game.KI(wVk=0, wScan=game.u32.MapVirtualKeyW(vk, 0), dwFlags=flags, time=0, dwExtraInfo=0))
    game.u32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def _at(rect, x, y):
    return int(rect[0] + x * max(0, rect[2] - 1)), int(rect[1] + y * max(0, rect[3] - 1))


def colour_at(x, y):
    return '#%02x%02x%02x' % tuple(int(c) for c in game.grab((x, y, x + 1, y + 1))[0, 0][:3])


def matches(got, want, tol):
    return all(abs(int(got[i:i + 2], 16) - int(want[i:i + 2], 16)) <= tol for i in (1, 3, 5))


def run(row, hwnd, busy=lambda: False, stop=lambda: False):
    """Front the alt, check the pixel, do the steps, put focus and the pointer back.
    'ran', or why not: busy, focus, pixel, stopped."""
    # ponytail: INPUT_LOCK blocks MMacro's own keys/clicks during a row; the player's mouse isn't locked
    with game.INPUT_LOCK:
        if busy() or game._down:
            return 'busy'
        old, was_min, mouse = game.foreground_hwnd(), multi_tools.iconic(hwnd), game.cursor()
        try:
            if not game.force_foreground(hwnd):
                return 'focus'
            time.sleep(SETTLE_S)
            rect = game._client(hwnd)[0]
            px = row.get('pixel')
            if px and not matches(colour_at(*_at(rect, px['x'], px['y'])), px['colour'], px['tol']):
                return 'pixel'
            for s in row['steps']:
                if stop() or PAUSED:
                    return 'stopped'
                if game.foreground_hwnd() != hwnd:
                    return 'focus'
                if s['do'] == 'click':
                    game.move_to(*_at(rect, s['x'], s['y']), settle=0.05)
                    game.button('left', True)
                    time.sleep(0.03)
                    game.button('left', False)
                elif s['do'] == 'key':
                    vk = KEYS[s['key']]
                    _key(vk, False)
                    try:
                        time.sleep(s['ms'] / 1000)
                    finally:
                        _key(vk, True)
                elif s['do'] == 'type':
                    game.kb.type(s['text'])
                else:
                    time.sleep(s['ms'] / 1000)
                time.sleep(0.05)
            return 'ran'
        finally:
            multi_tools.put_back(hwnd, was_min, old)
            game.move_to(*mouse, settle=0)


def _once(row, name, pid, busy, stop, say):
    for hwnd in multi_tools.windows_of(pid)[:1]:
        why = run(row, hwnd, busy, stop)
        LAST[row['name']] = '%s %s %s' % (time.strftime('%H:%M'), name, 'ran' if why == 'ran' else 'skipped: ' + why)
        say('Actions: %s on %s %s' % (row['name'], name, why))
        return why
    return 'window'


def loop(app, halt, say, busy=None, now=time.time):
    """Thread body: each row on each of its alts every row['every'] minutes, while the main rests."""
    busy = busy or (lambda: app.running and not app.resting)
    due = {}
    while not halt.wait(TICK_S):
        tick(app, due, busy, halt.is_set, say, now())


def tick(app, due, busy, stop, say, t):
    cfg = game.load_settings()
    if PAUSED or not cfg.get('multi_actions_on'):
        return
    where = None
    for row in rows(cfg):
        if not row['on']:
            continue
        for name, pid in targets(app, row):
            key = (row['name'], name)
            if stop() or PAUSED or busy() or t < due.get(key, 0):
                continue
            where = biomes() if where is None else where
            if not biome_ok(row, where.get(name)):
                continue
            why = _once(row, name, pid, busy, stop, say)
            if why == 'ran':
                due[key] = t + 60 * row['every']
            elif why != 'busy':
                due[key] = t + RETRY_S


def test(app, name, say, busy=None):
    """Run one saved row now on its alts, timer and biome ignored. Waits up to 2 min for the main to rest."""
    row = next((r for r in rows() if r['name'] == name), None)
    if row is None:
        raise ValueError('Save the action first')
    alts = targets(app, row)
    if not alts:
        raise ValueError('None of its alts are open')
    busy = busy or (lambda: app.running and not app.resting)

    def go():
        end = time.time() + 120
        for n, pid in alts:
            while busy() and time.time() < end:
                time.sleep(0.5)
            _once(row, n, pid, busy, lambda: False, say)
    threading.Thread(target=go, daemon=True).start()
    return len(alts)


def pick(delay=3.0):
    """After `delay`: the pointer's spot as fractions of the window under it, and its colour."""
    def go():
        time.sleep(delay)
        x, y = game.cursor()
        if plat.WIN:
            hwnd = game.in_dpi(game.REAL, lambda: game.u32.GetAncestor(game.u32.WindowFromPoint(wintypes.POINT(x, y)), 2))
        else:
            hwnd = game._window_at(x, y)
        if not hwnd:
            return PICK.update(x=None, y=None, colour=None, at=time.time())
        rx, ry, w, h = game._client(hwnd)[0]
        if w > 1 and h > 1 and rx <= x < rx + w and ry <= y < ry + h:
            PICK.update(x=round((x - rx) / (w - 1), 4), y=round((y - ry) / (h - 1), 4), colour=colour_at(x, y), at=time.time())
        else:
            PICK.update(x=None, y=None, colour=None, at=time.time())
    threading.Thread(target=go, daemon=True).start()


def hotkey(halt, say, poll_s=0.03):
    """The pause key flips PAUSED. Polled like F1/F2: a keyboard hook can freeze Alt+Tab."""
    global PAUSED
    was, vk, n = False, None, 0
    if plat.WIN:
        state = ctypes.windll.user32.GetAsyncKeyState
    else:
        down = getattr(plat, 'key_down', None)
        if not down:
            return              # no key reading on this system: pause from the page
        state = lambda k: 0x8000 if down(k) else 0
    while not halt.wait(poll_s):
        if n % 100 == 0:
            vk = HOTKEYS.get(game.load_settings().get('multi_actions_key', 'F6'), 0x75)
        n += 1
        held = bool(state(vk) & 0x8000)
        if held and not was:
            PAUSED = not PAUSED
            say('Actions %s (hotkey)' % ('paused' if PAUSED else 'resumed'))
        was = held


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    return [(loop, (app, halt, say)), (hotkey, (halt, say))]
