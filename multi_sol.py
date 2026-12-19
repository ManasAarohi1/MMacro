# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Alt accounts: Strange Controller + Biome Randomizer in each alt window, and merchants read from alt chat."""
import sys
import threading
import re
import time
from types import SimpleNamespace

import game
import multi_accounts
import multi_scope
import multi_tools

CHECK_S = 5.0
REST_POLL_S = 0.2           # the main rests ~1.5 s at a time
IDLE_S = 2.0                # a pause in your typing first
CHAT_EVERY_S = 4.0          # one alt's chat read per turn
CHAT = (0, 40, 460, 330)    # chat box, client top-left origin (left, top, right, bottom), unscaled
GONE_S = 120.0              # an arrival line gone this long: the next is a new visit
DUE = {}                    # (user_id, item) -> next use (monotonic); kept across runs
SAID = {'items': '', 'chat': ''}

_here = threading.local()


def _pin(name, alt):
    real = getattr(game, name)

    def f(*a, **k):
        w = getattr(_here, 'w', None)
        return real(*a, **k) if w is None else alt(w)
    setattr(game, name, f)


def _focus(w):
    if not game.force_foreground(w.hwnd):
        raise RuntimeError('alt window would not come forward')
    return w


# ponytail: only the alt-items thread sees the alt as "the Roblox window"; the rest see the main's
_pin('find_roblox_window', lambda w: w)
_pin('roblox_window', lambda w: w)
_pin('focus_roblox', _focus)


def _names(app):
    return {str(a.get('user_id')): a.get('name') or str(a.get('user_id')) for a in list(app.alts)}


def biome_of(name):
    return next((r['biome'] for r in multi_scope.servers() if name in r['accounts']), None) or ''


def server_of(name):
    return next((r['server'] for r in multi_scope.servers() if name in r['accounts']), None)


def use_items(hwnd, pid, terms, held, busy, say):
    """Front the alt window, use the items there, put focus back. False if skipped."""
    with game.INPUT_LOCK:
        if busy() or game._down or game.ABORT:
            return False
        old, was_min = game.foreground_hwnd(), multi_tools.iconic(hwnd)
        _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
        try:
            return game.item_pass(say=say, terms=terms, held=held)
        finally:
            _here.w = None
            multi_tools.put_back(hwnd, was_min, old)


def items_turn(app, halt, say, skip=()):
    """Each alt that's due and not in a held biome gets its items, one at a time, while the main rests."""
    A = sys.modules[type(app).__module__]
    busy = lambda: (app.running and not app.resting) or game.user_idle_s() < IDLE_S
    names = _names(app)
    for uid, run in list(multi_accounts.RUN.items()):
        name = names.get(uid, uid)
        now = time.monotonic()
        terms = tuple(t for t in (game.BR, game.SC) if now >= DUE.get((uid, t), 0.0))
        held = lambda: A.rune_biome(biome_of(name), app.hold_biomes)
        if uid in skip or not terms or held() or game.ABORT:
            continue
        hwnds = multi_tools.windows_of(run['pid'])[:1]
        if not hwnds:
            continue
        while busy() and not halt.is_set():
            halt.wait(REST_POLL_S)
        if halt.is_set():
            return
        try:
            got = use_items(hwnds[0], run['pid'], terms, held, busy, say)
        except Exception as e:
            got = None
            say('ERROR alt_items_failed name="%s" type=%s msg="%s"' % (name, type(e).__name__, e))
        if got is False:
            continue
        done, cut = time.monotonic(), held()
        for t in terms:
            if got and t in got:
                DUE[(uid, t)] = done + A.ITEM_EVERY_S[t] + A.ITEM_SPARE_S
            elif not cut:                       # held ones stay due: used once the biome ends
                DUE[(uid, t)] = done + A.ITEM_RETRY_S
        SAID['items'] = '%s: %s' % (name, ' and '.join(got) if got else 'nothing used')
        say('alt_items name="%s" used=%s' % (name, list(got or [])))


def items_loop(app, halt, say, skip=()):
    while not halt.wait(CHECK_S):
        try:
            items_turn(app, halt, say, skip)
        except Exception as e:
            say('ERROR alt_items_failed type=%s msg="%s"' % (type(e).__name__, e))


PLAY_EVERY_S = 5.0
PLAY_GAP_S = 20.0               # after a Play click, the next look at that alt
_play_on = threading.Event()


def play_seen(hwnd, pid):
    """Play's centre on this alt's title screen, or None. Reads only: the window must show, not covered."""
    if multi_tools.iconic(hwnd):
        return None
    _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
    try:
        box = game.client_box(game.PLAY_BOX)
        if game._window_at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2) != hwnd:
            return None
        return game.find_play()
    finally:
        _here.w = None


def press_play(hwnd, pid, at, busy):
    """Front the alt, click Play, put focus back. False if skipped."""
    with game.INPUT_LOCK:
        if busy() or game._down or game.ABORT:
            return False
        old = game.foreground_hwnd()
        _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
        try:
            return bool(game.click(*at))
        finally:
            _here.w = None
            multi_tools.put_back(hwnd, False, old)


def play_turn(app, due, say):
    """Each alt showing its title screen gets Play clicked, while the main rests (or isn't running)."""
    busy = lambda: (app.running and not app.resting) or game.user_idle_s() < IDLE_S
    names = _names(app)
    for uid, run in list(multi_accounts.RUN.items()):
        if time.monotonic() < due.get(uid, 0.0) or not game._same_client(run):
            continue
        for hwnd in multi_tools.windows_of(run['pid'])[:1]:
            at = play_seen(hwnd, run['pid'])
            if at is None or busy():
                continue
            ok = press_play(hwnd, run['pid'], at, busy)
            due[uid] = time.monotonic() + PLAY_GAP_S
            say('alt_play_pressed name="%s" ok=%s' % (names.get(uid, uid), str(ok).lower()))


def play_loop(app, say):
    due = {}
    while True:
        time.sleep(PLAY_EVERY_S)
        try:
            play_turn(app, due, say)
        except Exception as e:
            say('ERROR alt_play_failed type=%s at=%s' % (type(e).__name__, multi_accounts.where(e)))


def play_watch(app):
    """Starts the Play watcher once: alts started before Start get past the title screen too."""
    if not _play_on.is_set():
        _play_on.set()
        A = sys.modules[type(app).__module__]
        threading.Thread(target=play_loop, args=(app, lambda m: A.note('multi', m)), daemon=True).start()


def chat_lines(hwnd):
    """Text lines in an alt's chat; None when the window is minimised or something covers its chat."""
    if multi_tools.iconic(hwnd):
        return None
    (x0, y0, cw, ch), s = game._client(hwnd)
    l, t, r, b = (int(v * s) for v in CHAT)
    box = (x0 + l, y0 + t, x0 + min(r, cw), y0 + min(b, ch))
    if box[2] <= box[0] or box[3] <= box[1] or game._window_at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2) != hwnd:
        return None
    img = game.grab(box)
    ink = (img.max(-1) > 200)[::2, ::2]                     # chat text is bright (white or a merchant colour)
    last = _INK.get(hwnd)
    if last is not None and last[0].shape == ink.shape and (last[0] != ink).mean() < 0.002:
        return last[1]                                      # no new line since last read: skip OCR
    import merchant
    lines = merchant.read_lines(img)
    _INK[hwnd] = ink, lines
    return lines


_INK = {}                       # hwnd: (white pixels, lines read) of the last chat read


BOTTOM = 3                      # chat lines read as new: the newest few
_ARRIVED = re.compile(r'(?<![a-z])(mari|jester|rin)\W*(?:has\W*)?ar+iv')   # reads sometimes drop the spaces


def arrival(lines):
    """The merchant a chat line says arrived, else None."""
    for text in list(lines) + [' '.join(lines)]:
        text = text.lower().replace('1', 'i').replace('|', 'i')
        m = _ARRIVED.search(text)
        if m:
            return m.group(1).capitalize()
    return None


def arrivals(lines, bottom=BOTTOM):
    """Every merchant (or boss) named in the last `bottom` lines; an old line further up is not a new visit."""
    tail = lines[-bottom:] if bottom else lines
    found = []
    for i, line in enumerate(tail):
        name = arrival([line, ' '.join(tail[i:i + 2])])          # a line can wrap onto the next
        if name and name not in found:
            found.append(name)
    return found


def chat_turn(app, st, say):
    """Read one alt's chat (round robin) and pass on a merchant that just arrived there."""
    runs = list(multi_accounts.RUN.items())
    if not runs:
        return
    uid, run = runs[st['turn'] % len(runs)]
    st['turn'] += 1
    for hwnd in multi_tools.windows_of(run['pid'])[:1]:
        lines = chat_lines(hwnd)
        if lines is None:
            continue
        name, now = _names(app).get(uid, uid), time.time()
        SAID['chat'] = '%s: %s' % (name, ' | '.join(lines[-BOTTOM:]) or 'chat empty')
        first = uid not in st['ready']          # lines already there at the first read are old
        st['ready'].add(uid)
        for who in arrivals(lines, bottom=0 if first else BOTTOM):
            fresh = now - st['seen'].get((uid, who), -1e18) > GONE_S
            st['seen'][(uid, who)] = now
            if fresh and not first:
                say('alt_chat_merchant name="%s" merchant="%s"' % (name, who))
                app._alt_event('merchant', name, server_of(name), who)


def chat_loop(app, halt, say):
    st = {'turn': 0, 'seen': {}, 'ready': set()}
    while not halt.wait(CHAT_EVERY_S):
        try:
            chat_turn(app, st, say)
        except Exception as e:
            say('ERROR alt_chat_failed type=%s msg="%s"' % (type(e).__name__, e))


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    cfg = game.load_settings()
    out = []
    play_watch(app)
    if cfg.get('multi_sol_items'):
        out.append((items_loop, (app, halt, say, set(cfg.get('multi_sol_skip') or ()))))
    if cfg.get('multi_sol_chat'):
        out.append((chat_loop, (app, halt, say)))
    return out
