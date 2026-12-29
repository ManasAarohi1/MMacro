"""Alt accounts fish too: every window gets a quick look in turn, and the one that bit is reeled."""
import time
from types import SimpleNamespace

import fishing
import game
import multi_accounts
import multi_scope
import multi_sol
import multi_tools

LOOK_S = 0.05               # one bite look per window per turn
MIN_H = 600                 # smallest Roblox height the screen reads are checked at
REST_S = 30.0               # an alt whose step failed (no focus, walk cut) waits this long
AWAY_S = 2.0                # a window unlooked at longer than this: that time isn't "no bite"
GATHER_S = 300.0            # at most this long walking everyone to the spot before all cast
KEEP = ((fishing, 'peak'), (fishing, 'dipped'), (fishing, 'bugged'), (game, 'align_fails'), (game, 'after_align'))
FRESH = (0, False, False, 0, None)
ON = False
FISHING = set()             # alt user ids fishing now: the CPU saver leaves them at full speed
SAID = {'fish': ''}
EACH = {}                   # alt name -> its part of SAID, for its row on the page
SWAP_S = 0.05               # wait after a switch while reels take turns
SWAP_MAX_S = 0.12           # switches slower than this on average: one catch at a time, turns lose fish
BITE_EVERY_S = 0.1          # bite looks at the other windows while one reels
SWAP = {'cost': 0.0, 'reels': 0}


def front():
    """The window being worked on comes forward (and is drawn) before a key, click or read."""
    w = game.roblox_window()
    if w is None or game.foreground_hwnd() == w.hwnd:
        return
    t = time.perf_counter()
    ok = game.force_foreground(w.hwnd)
    wait = SWAP_S if SWAP['reels'] else max(0.1, 2 / fishing.FPS) if fishing.FPS else 0.1
    SWAP['cost'] = 0.8 * SWAP['cost'] + 0.2 * (time.perf_counter() - t + wait if ok else 1.0)
    if ok:
        time.sleep(wait)


def covered(spots):
    w = game.roblox_window()
    return w is None or any(at is not None and game._window_at(*at) != w.hwnd for at in spots)


def _first(name, wants):
    real = getattr(game, name)

    def f(*a, **k):
        if ON and wants(*a):
            front()
        return real(*a, **k)
    setattr(game, name, f)


# ponytail: windows take focus by turns only while alts fish; the main alone keeps it anyway
_first('_send', lambda vk, flags, sc=None: not flags & game.KEYUP)
_first('_mouse', lambda flags, *a: any(flags & v for v in game.BTN_DOWN.values()))


def uncover():
    """Another window over this one's fishing icon or middle: bring this one forward, or its reads see the other."""
    w = game.roblox_window()
    if w is None:
        return
    x0, y0, cw, ch = game.client_rect(w)
    if covered([fishing.fcentre('fishingMinigameIcon'), (x0 + cw // 2, y0 + ch // 2)]):
        front()


def bar_spots():
    b = fishing.fbox('fishingMinigameBarOuter')
    return [fishing.fcentre('fishingMinigameIcon')] + ([] if b is None else [(b[0] + 2, b[1] + 2), (b[2] - 2, b[3] - 2)])


def why_not(row, name, hwnds):
    """Why an alt can't fish now, or ''."""
    if not hwnds:
        return 'its window is not open'
    if not row or name in row['menu']:
        return 'it is not in a server yet'
    if multi_tools.iconic(hwnds[0]):
        return 'minimised'
    (_, _, cw, ch), s = game._client(hwnds[0])
    if ch / s < MIN_H:
        return 'its window is too small (%dx%d, it must be %d tall)' % (cw / s, ch / s, MIN_H)
    return ''


class Pool:
    """One Fisher per alt window, each with its own spot in the fishing and camera code."""

    def __init__(self, make, say, held=lambda name: False, main=None):
        self.make, self.say, self.held = make, say, held    # make(name, uid) -> Fisher; held(name): no rejoin now
        self.alts = {}                      # uid -> {'key', 'w', 'f', 'g', 'name', 'rest', 'seen'}
        self.main_seen = None
        self.main = main
        self.me = self.cur = {'w': None, 'g': None, 'f': main, 'name': 'main', 'rest': 0.0, 'r': None, 'look': 0.0}
        fishing.SIDE = self.side if main else None
        SWAP['reels'] = 0
        self.gather = time.monotonic() + GATHER_S       # walk everyone to the spot first; 0 once fishing
        if main:
            main.wait_cast = True

    def gathered(self, ready, coming=0):
        """Every account at the spot (or GATHER_S gone): all of them cast. Words for the page while walking."""
        if not self.gather:
            return ''
        now = time.monotonic()
        alts = [self.alts.get(uid) for uid, _, _, _ in ready]
        there = [a for a in alts if a and a['f'] and a['f'].at_spot]
        stuck = [a for a in alts if a and a not in there and now < a['rest']]     # a failing alt doesn't hold all up
        main_there = self.main is None or self.main.at_spot
        if main_there and not coming and len(there) + len(stuck) == len(alts) or now > self.gather:
            self.gather = 0
            for f in ([self.main] if self.main else []) + [a['f'] for a in self.alts.values() if a['f']]:
                f.wait_cast, f.recast = False, f.recast or (f.at_spot and not f.line_out)
            self.say('alts_gathered at_spot=%d of=%d then=fish_all' % (len(there) + main_there, len(alts) + 1))
            return ''
        return 'Walking to the fishing spot, %d of %d are there%s; ' % (len(there) + main_there, len(alts) + 1,
                                                                   ', %d alts are still joining' % coming if coming else '')

    def credit(self, f, seen):
        """Time away from this window (others walking, selling, a merchant) is added to its cast: not a missed bite."""
        if seen is not None and f.cast_at is not None and time.monotonic() - seen > AWAY_S:
            f.cast_at += time.monotonic() - seen

    def main_step(self, f):
        """Before the main's own step."""
        self.credit(f, self.main_seen)
        self.drop(self.me)
        uncover()

    def ready(self, names):
        where = {n: r for r in multi_scope.servers() for n in r['accounts']}
        out, words, coming = [], [], 0
        for uid, run in list(multi_accounts.RUN.items()):
            name = names.get(uid, uid)
            hwnds = multi_tools.windows_of(run['pid'])[:1] if game._same_client(run) else []
            why = why_not(where.get(name), name, hwnds)
            if why:
                words.append('%s: %s' % (name, why))
                EACH[name] = 'Not fishing: %s' % why
                coming += why in ('its window is not open', 'it is not in a server yet')     # still starting or joining
            else:
                out.append((uid, name, run, hwnds[0]))
        return out, words, coming

    def park(self, uid, wait):
        """wait: this alt lands its fish and doesn't cast again until its items are used. True once its line is in."""
        f = (self.alts.get(uid) or {}).get('f')
        if f is None or uid not in FISHING:         # FISHING leaves out a minimised one
            return True
        if f.pause and not wait:
            f.recast = f.at_spot and not f.line_out
        f.pause = wait
        return not (f.at_spot and f.line_out)

    def turn(self, busy, catching, names):
        """One look at each alt that can fish, acting on any that needs it; one walk to the spot per turn."""
        global FISHING
        self.main_seen = time.monotonic()
        EACH.clear()
        ready, words, coming = self.ready(names)
        FISHING = {uid for uid, _, _, _ in ready}
        for uid in set(self.alts) - set(multi_accounts.RUN):
            del self.alts[uid]
        walked = False
        for uid, name, run, hwnd in ready:
            key = (run['pid'], run.get('at'))
            a = self.alts.get(uid)
            if a is None or a['key'] != key:            # a new client: a new start at the spawn
                a = self.alts[uid] = {'key': key, 'w': SimpleNamespace(hwnd=hwnd, pid=run['pid']), 'f': None,
                                      'g': list(FRESH), 'name': name, 'rest': 0.0, 'seen': None, 'r': None,
                                      'look': 0.0}
            a['w'].hwnd = hwnd
            walks = not (a['f'] and a['f'].at_spot)
            if not game.ABORT and not catching() and time.monotonic() >= a['rest'] and not (walks and walked):
                walked = self.step(uid, a, busy, catching) and walks or walked
            words.append('%s: %d caught' % (name, a['f'].caught if a['f'] else 0))
            EACH[name] = '%d fish' % (a['f'].caught if a['f'] else 0)
        SAID['fish'] = self.gathered(ready, coming) + '; '.join(words)
        if self.gather:
            time.sleep(0.5)                 # nobody is fishing yet: no need to spin

    def step(self, uid, a, busy, catching):
        """One step of this alt in its own window. True if it was stepped."""
        back = self.cur
        self.drop(a)
        self.use(a)
        try:
            if a['f'] is None:
                a['f'] = self.make(a['name'], uid)
                a['f'].wait_cast = bool(self.gather)
            f = a['f']
            halt = catching if f.at_spot and f.line_out else busy
            if halt():                                  # the main needs the screen: only a catch is finished
                return False
            if f.rejoin:
                if self.held(a['name']):                # a rejoin would lose the biome: wait it out
                    return False
                self.say('WARN alt_fish_rejoin why="%s" alt="%s"' % (f.rejoin, a['name']))
                multi_accounts.kill(uid)                # the alt manager starts it again
                f.rejoin = False
                return True
            self.credit(f, a['seen'])
            uncover()
            if not f.step(halt, LOOK_S) and not halt():
                a['rest'] = time.monotonic() + REST_S
            a['seen'] = time.monotonic()
            return True
        except Exception as e:
            self.say('ERROR alt_fishing_failed type=%s msg="%s" alt="%s"' % (type(e).__name__, e, a['name']))
            if a['f']:
                a['f'].lost()
            a['rest'] = time.monotonic() + REST_S
            return True
        finally:
            self.use(back)

    def use(self, a):
        """Work on this window: its spot in the fishing and camera code, its window for reads and input."""
        if a is self.cur:
            return
        self.cur['g'] = [getattr(m, n) for m, n in KEEP]
        if a['g'] is not None:
            for (m, n), v in zip(KEEP, a['g']):
                setattr(m, n, v)
        multi_sol._here.w = a['w']
        self.cur = a

    def side(self, halt, start):
        """While one window reels: a turn for every other reel, and a bite look where a line is out.
        True while another window still reels."""
        back, now = self.cur, time.perf_counter()
        try:
            for uid, a in [(None, self.me)] + list(self.alts.items()):
                f = a['f']
                if a is back or f is None:
                    continue
                if a['r'] is not None:
                    if now < a['r'].at:
                        continue
                    self.use(a)
                    if covered(bar_spots()):
                        front()
                    if not a['r'].tick():
                        f.side, a['r'] = (a['r'].result,), None
                elif (start and SWAP['cost'] <= SWAP_MAX_S and f.at_spot and f.line_out and not f.side
                      and not f.pause and now >= a['look'] and time.monotonic() >= a['rest'] and
                      (a is self.me or uid in FISHING)):
                    a['look'] = now + BITE_EVERY_S
                    self.use(a)
                    if not covered(bar_spots()) and fishing.bite_look(f.idle):
                        a['r'] = fishing.Reel(halt, glide=False)
        finally:
            self.use(back)
        if self.count() and covered(bar_spots()):
            front()                     # another window's click came over this one's bar
        return SWAP['reels'] > 0

    def count(self):
        SWAP['reels'] = sum(a['r'] is not None for a in [self.me] + list(self.alts.values()))
        return SWAP['reels']

    def drop(self, a):
        """A window stepped on its own: a reel of it left over from a stop is dropped."""
        a['r'] = None
        self.count()

