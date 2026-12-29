# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Alt accounts: Strange Controller, Biome Randomizer and your own list of items in each alt window."""
import re
import sys
import threading
import time
from types import SimpleNamespace

import game
import multi_accounts
import multi_scope
import multi_tools
import potions

CHECK_S = 5.0
REST_POLL_S = 0.2           # the main rests ~1.5 s at a time
IDLE_S = 2.0                # a pause in your typing first
DUE = {}                    # (user_id, item) -> next use (monotonic); kept across runs
SAID = {'items': ''}
DUE_LOOK_S, _look_at = 1.0, 0.0
RULES_MAX, AMOUNT_MAX, EVERY_MIN, EVERY_MAX = 20, potions.MAX_USES, 5, 1440
USED, RETRY = {}, {}        # (user_id, rule id, item) -> last use / no try before (monotonic); kept across runs
OWN_SWITCH = {'strangecontroller': 'Strange Controller', 'biomerandomizer': 'Biome Randomizer'}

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


def _item(v):
    """The item name as typed, checked. A known potion gets its own spelling, so its tier is checked by colour too."""
    name = ' '.join(v.replace('\u2019', "'").split()) if isinstance(v, str) else ''
    if not name:
        raise ValueError('Type the name of an item')
    if len(name) > 40 or not re.fullmatch(r"[A-Za-z0-9 '.,:!&()+%#/-]+", name) or not re.search('[A-Za-z]', name):
        raise ValueError('Type the item name as in the Inventory, 40 letters or less, no special symbols')
    flat = re.sub('[^a-z0-9]', '', name.lower())
    for k, label in OWN_SWITCH.items():
        if k in flat or game.name_is(name, label):
            raise ValueError('%s has its own switch above this list. Use that instead' % label)
    if 'biomeselector' in flat or game.name_is(name, 'Biome Selector'):
        raise ValueError('Biome Selector cannot be used here, because it asks you to pick a biome')
    return next((p for p in potions.POTIONS if p.lower() == name.lower()), name)


def _whole(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError('%s must be a whole number from %d to %d' % (what, lo, hi))
    return v


def _list(v, what):
    if not isinstance(v, list) or len(v) > 200 or not all(isinstance(x, str) and 0 < len(x) <= 40 for x in v):
        raise ValueError('%s must be a list, with each one in quotes' % what)
    return v


def clean(rules):
    """The Other Items list from the page or config.json, checked; ValueError says what is wrong."""
    if not isinstance(rules, list):
        raise ValueError('The items must be a list')
    if len(rules) > RULES_MAX:
        raise ValueError('At most %d items' % RULES_MAX)
    out = []
    for r in rules:
        if not isinstance(r, dict) or not set(r) <= {'id', 'item', 'amount', 'every', 'only', 'accounts', 'on'}:
            raise ValueError('An item in the list has something MMacro does not know')
        item, on = _item(r.get('item')), r.get('on', True)
        rid = r.get('id', item)
        if not isinstance(rid, str) or not 0 < len(rid) <= 40 or rid in [o['id'] for o in out]:
            raise ValueError('Each item in the list needs its own id')
        if not isinstance(on, bool):
            raise ValueError('%s must be on or off' % item)
        out.append({'id': rid, 'item': item, 'on': on, 'amount': _whole(r.get('amount', 1), 1, AMOUNT_MAX, 'Amount'),
                    'every': _whole(r.get('every', 30), EVERY_MIN, EVERY_MAX, 'Repeat Every'),
                    'only': [b.upper() for b in _list(r.get('only', []), 'Only in These Biomes')],
                    'accounts': _list(r.get('accounts', []), 'Alt IDs')})
    return out


def rules_for(uid):
    """The Other Items this alt uses."""
    try:
        rules = clean(game.load_settings().get('multi_items') or [])
    except ValueError:
        return []
    return [r for r in rules if r['on'] and (not r['accounts'] or uid in r['accounts'])]


def _key(uid, r):
    return uid, r['id'], r['item']


def rule_due(uid, r):
    """When the rule may run next (monotonic). A new repeat time counts at once."""
    k = _key(uid, r)
    return max(RETRY.get(k, 0.0), USED[k] + 60 * r['every'] if k in USED else 0.0)


def rule_fits(A, app, r, biome):
    """A biome picked in the rule wins over the ones kept from SC and BR; an unknown biome never fits a list."""
    return bool(A.rune_biome(biome, r['only'])) if r['only'] else not A.rune_biome(biome, app.hold_biomes)


def use_rules(uid, rules, fits, say, retry_s):
    """Use each rule's item in the alt that is in front. fits(rule): asked again right before Use.
    Returns what happened, in words. A rule cut short by Stop, its biome ending or its removal stays due."""
    did, missing = [], []
    end = time.monotonic() + game.ITEM_PASS_S * game.LIMIT
    late = lambda: time.monotonic() > end
    front = game.steady_front()
    for r in rules:
        if game.stopped() or late():
            break
        ok = lambda: any(_key(uid, x) == _key(uid, r) and fits(x) for x in rules_for(uid))
        cut = lambda: game.stopped() or not ok()
        if cut():
            continue
        RETRY[_key(uid, r)] = time.monotonic() + retry_s
        try:
            n = potions.use(r['item'], r['amount'], lambda: cut() or late(), say) if front else 0
        except Exception as e:                  # the other items still get their turn
            n, front = 0, game.steady_front()
            say('ERROR alt_item_failed item="%s" type=%s msg="%s"' % (r['item'], type(e).__name__, e))
        if n:
            USED[_key(uid, r)] = time.monotonic()
            del RETRY[_key(uid, r)]
            did.append('%s x%d' % (r['item'], n))
        elif cut():
            del RETRY[_key(uid, r)]
        elif front and game._searched is None and game.inventory_shown():
            missing.append('%s was not found in the Inventory' % r['item'])
        else:
            missing.append('%s could not be used' % r['item'])
    try:
        game.leave_inventory()
    except Exception as e:                      # what was used still counts
        say('WARN alt_inventory_left_open type=%s msg="%s"' % (type(e).__name__, e))
    return did, missing


def use_items(hwnd, pid, terms, held, busy, say, more=None):
    """Front the alt window, use the items there, then more() for the rest, put focus back. False if skipped."""
    with game.INPUT_LOCK:
        if busy() or game._down or game.ABORT:
            return False
        old, was_min = game.foreground_hwnd(), multi_tools.iconic(hwnd)
        _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
        cut, game.INTERRUPT = game.INTERRUPT, None      # held and the rules look for a merchant here: this Inventory gets shut
        try:
            import multi_fish
            if multi_fish.ON and game.take_foreground(tries=2):
                multi_fish.fishing.catch_shut()             # a card its last run left covers the Inventory
            got = game.item_pass(say=say, terms=terms, held=held) if terms else []
            if more and not game.stopped():
                more()
            return got
        finally:
            _here.w, game.INTERRUPT = None, cut
            multi_tools.put_back(hwnd, was_min, old)


def _urgent(app):
    """The main needs its window: a merchant came or a biome's potions are due."""
    return app.running and (app.merchant_due is not None or app.pop_due is not None)


def _held(A, app, name):
    return 'main account needed' if _urgent(app) else A.rune_biome(biome_of(name), app.hold_biomes)


def _fits(A, app, r, name):
    return not _urgent(app) and rule_fits(A, app, r, biome_of(name))


def due_now(app, uid, name, wanted):
    """(SC and BR, rules) this alt can use now."""
    A, now = sys.modules[type(app).__module__], time.monotonic()
    return (() if _held(A, app, name) else tuple(t for t in wanted(uid) if now >= DUE.get((uid, t), 0.0)),
            [r for r in rules_for(uid) if now >= rule_due(uid, r) and _fits(A, app, r, name)])


def items_due(app, pool):
    """Between fish: alts with something due whose own line is in. One still fishing lands its fish and then waits.
    None: not looked now."""
    global _look_at
    if time.monotonic() < _look_at or multi_tools.typing():
        return None
    _look_at, out, names = time.monotonic() + DUE_LOOK_S, [], _names(app)
    for uid, run in list(multi_accounts.RUN.items()):
        due = uid not in PLAY and any(due_now(app, uid, names.get(uid, uid), items_for))      # PLAY: still on its title screen
        due = due and bool(multi_tools.windows_of(run['pid']))
        if (pool.park(uid, due) if pool else True) and due:
            out.append(uid)
    return out


def items_now(app, uids, busy, say, pool=None):
    """The visits from the main loop between fish. Empties uids. An alt that cast since the look is left for later."""
    skip = set(multi_accounts.RUN) - {u for u in uids if not pool or pool.park(u, True)}
    uids.clear()
    items_turn(app, None, say, skip, items_for, lambda: busy() or multi_tools.typing())


def items_turn(app, halt, say, skip=(), wanted=lambda uid: (game.BR, game.SC), busy=None):
    """Each alt that's due and not in a held biome gets its items, one at a time, while the main rests.
    wanted(uid): the items switched on for it. busy: from the main loop between fish, which never rests; True ends the turn."""
    A = sys.modules[type(app).__module__]
    fishing, busy = busy is not None, busy or (lambda: (app.running and not app.resting) or game.user_idle_s() < IDLE_S)
    names = _names(app)
    for uid, run in list(multi_accounts.RUN.items()):
        name = names.get(uid, uid)
        held = lambda: _held(A, app, name)
        fits = lambda r: _fits(A, app, r, name)
        due = lambda: due_now(app, uid, name, wanted)
        if uid in skip or game.ABORT or not any(due()):
            continue
        hwnds = multi_tools.windows_of(run['pid'])[:1]
        if not hwnds:
            continue
        while busy() and not (halt and halt.is_set()):
            if fishing:
                return
            halt.wait(REST_POLL_S)
        if halt and halt.is_set():
            return
        terms, rules = due()                    # again: the wait can last hours
        if not terms and not rules:
            continue
        did, missing = [], []

        def more():
            for a, b in zip((did, missing), use_rules(uid, rules, fits, say, A.ITEM_RETRY_S)):
                a += b
        try:
            got = use_items(hwnds[0], run['pid'], terms, held, busy, say, more if rules else None)
        except Exception as e:
            got = None
            for r in rules:                     # not at once again, whichever one it was
                RETRY[_key(uid, r)] = time.monotonic() + A.ITEM_RETRY_S
            say('ERROR alt_items_failed name="%s" type=%s msg="%s"' % (name, type(e).__name__, e))
        if got is False:
            continue
        done, cut = time.monotonic(), held()
        for t in terms:
            if got and t in got:
                DUE[(uid, t)] = done + A.ITEM_EVERY_S[t] + A.ITEM_SPARE_S
            elif not cut:                       # held ones stay due: used once the biome ends
                DUE[(uid, t)] = done + A.ITEM_RETRY_S
        did = [t.title() for t in got or ()] + did
        if terms or did or missing:
            SAID['items'] = '%s: %s' % (name, '. '.join([', '.join(did) + (' used' if did else 'nothing used')] + missing))
        say('alt_items name="%s" used=%s missed=%d' % (name, did, len(missing)))


def items_for(uid):
    """The items this alt uses: each has its own switch, and its own list of alts left out. The keys before the split
    (one switch and one list for both) count until the new ones are saved."""
    cfg = game.load_settings()
    return tuple(t for t, k in ((game.BR, 'br'), (game.SC, 'sc'))
                 if cfg.get('multi_sol_' + k, cfg.get('multi_sol_items'))
                 and uid not in (cfg.get('multi_sol_skip_' + k, cfg.get('multi_sol_skip')) or ()))


def items_loop(app, halt, say, skip=()):
    while not halt.wait(CHECK_S):
        try:
            items_turn(app, halt, say, skip, items_for)
        except Exception as e:
            say('ERROR alt_items_failed type=%s msg="%s"' % (type(e).__name__, e))


PLAY_EVERY_S = 5.0
PLAY_GAP_S = 20.0               # between two looks at an alt from the fishing, doubled each time up to PLAY_MAX_S
PLAY_MAX_S = 300.0
PLAY_DRAW_S = 0.3               # a window just brought forward is drawn by then
PLAY = {}                       # user_id: {'due', 'n' looks, 'covered' at the last look}
_play_on = threading.Event()


def play_seen(hwnd, pid):
    """Play's centre on this alt's title screen, None when it isn't there or the window is minimised, False when covered."""
    if multi_tools.iconic(hwnd):
        return None
    was = getattr(_here, 'w', None)
    _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
    try:
        box = game.client_box(game.PLAY_BOX)
        if game._window_at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2) != hwnd:
            return False
        return game.find_play()
    finally:
        _here.w = was


def press_play(hwnd, pid, at, busy):
    """Front the alt, click Play (looked for once it is in front if at is None), put focus back.
    False if skipped, None if Play isn't there."""
    with game.INPUT_LOCK:
        if busy() or game._down or game.ABORT:
            return False
        old = game.foreground_hwnd()
        _here.w = SimpleNamespace(hwnd=hwnd, pid=pid)
        try:
            if at is None:
                if not game.force_foreground(hwnd):
                    return False
                time.sleep(PLAY_DRAW_S)
                at = play_seen(hwnd, pid)
                if not at:
                    return None
            return bool(game.click(*at))
        finally:
            _here.w = None
            multi_tools.put_back(hwnd, False, old)


def _play_rec(uid):
    return PLAY.setdefault(uid, {'due': time.monotonic() + PLAY_GAP_S, 'n': 0, 'covered': False})


def play_due():
    """Alts in a server but not playing yet (menu or title screen) whose gap is over. Cheap: asked every pass."""
    out = []
    for uid, run in list(multi_accounts.RUN.items()):
        if not run.get('in', True) or run.get('play') and not run.get('menu'):
            PLAY.pop(uid, None)
        elif time.monotonic() >= _play_rec(uid)['due']:
            out.append(uid)
    return out


def play_now(busy, say=lambda m: None, names={}):
    """One due alt from the main loop between fish: Play clicked if it shows. A covered window comes forward only
    when the look before found it covered; a minimised one never."""
    for uid in play_due()[:1]:
        rec, run = _play_rec(uid), multi_accounts.RUN.get(uid)
        rec['due'] = time.monotonic() + PLAY_GAP_S
        if run is None or busy() or multi_tools.typing() or not game._same_client(run):
            return
        rec['due'] = time.monotonic() + min(PLAY_MAX_S, PLAY_GAP_S * 2 ** min(rec['n'], 9))
        rec['n'] += 1
        for hwnd in multi_tools.windows_of(run['pid'])[:1]:
            was, at = rec['covered'], play_seen(hwnd, run['pid'])
            rec['covered'] = at is False
            if at or at is False and was:
                ok = press_play(hwnd, run['pid'], at or None, busy)
                say('alt_play_pressed name="%s" result=%s' % (names.get(uid, "?"), {True: 'clicked', False: 'skipped', None: 'no_play_button'}[ok]))


def play_turn(app, say):
    """Each alt showing its title screen gets Play clicked, while the main rests (or isn't running)."""
    busy = lambda: (app.running and not app.resting) or game.user_idle_s() < IDLE_S
    names = _names(app)
    if not multi_accounts.KEEPING or multi_accounts.PAUSED:         # nobody else reads which ones are playing by now
        multi_accounts.look()
    for uid, run in list(multi_accounts.RUN.items()):
        if time.monotonic() < CLICKED.get(uid, 0.0) or not game._same_client(run):
            continue
        for hwnd in multi_tools.windows_of(run['pid'])[:1]:
            at = play_seen(hwnd, run['pid'])
            if uid in PLAY:
                PLAY[uid]['covered'] = at is False
            if not at or busy():
                continue
            ok = press_play(hwnd, run['pid'], at, busy)
            CLICKED[uid] = time.monotonic() + PLAY_GAP_S
            say('alt_play_pressed name="%s" ok=%s' % (names.get(uid, uid), str(ok).lower()))
    if not busy():
        play_now(busy, say, names)              # one behind another window comes forward for its turn


CLICKED = {}                    # user_id: next look after a click


def play_loop(app, say):
    while True:
        time.sleep(PLAY_EVERY_S)
        try:
            play_turn(app, say)
        except Exception as e:
            say('ERROR alt_play_failed type=%s at=%s' % (type(e).__name__, multi_accounts.where(e)))


def play_watch(app):
    """Starts the Play watcher once: alts started before Start get past the title screen too."""
    if not _play_on.is_set():
        _play_on.set()
        A = sys.modules[type(app).__module__]
        threading.Thread(target=play_loop, args=(app, lambda m: A.note('multi', m)), daemon=True).start()


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    play_watch(app)
    return [(items_loop, (app, halt, say))]
