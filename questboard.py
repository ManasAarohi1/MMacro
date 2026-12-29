"""Quest Board: claim finished papers, accept the picked kinds, dismiss the rest."""
import os, re, time
import cv2
import game, fishing, crafter, points, grail

def legs(k, *steps):
    """Walk events for legs (keys, secs[, 'jump']), 0.1 s apart; k scales the time. Camera squared: S east,
    W west, A south, D north."""
    ev, t = [], 0.0
    for st in steps:
        ev += [(t, 'down', c) for c in st[0]]
        if len(st) > 2:
            ev += [(t, 'down', ' '), (t + 0.15, 'up', ' ')]
        t += st[1] * k
        ev += [(t, 'up', c) for c in st[0]]
        t += 0.1
    return sorted(ev, key=lambda e: e[0])


# Each walk leans into a wall to fix its spot (the spawn pad is narrow), backs off, then jumps the step.
# Board: line up north, into the step's face, over it, on until the board itself stops it.
BOARD = (('d', 1.1), ('s', 4.4), ('w', 0.15), ('s', 2.4, 'jump'))
# Jake: south to his counter's row, into the step, over it, east until his counter stops it.
JAKE = (('a', 1.55), ('s', 5.0), ('w', 0.15), ('s', 3.3, 'jump'))
# Lime: west into the beach fence (fixes the spot), step off it, south down the beach, west to his bench.
LIME = (('w', 5.5), ('s', 0.1), ('d', 3.55), ('w', 1.7))
TO_BOARD, TO_BOARD_FREE = legs(1.0, *BOARD), legs(1.25, *BOARD)

KINDS = {'aura': 'Aura Hunt', 'biome': 'Biome Breakthrough', 'meditation': 'Meditation', 'fishing': 'Fishing',
         'delivery': 'Delivery (Lime, Stella, Jake)', 'resonance': 'Resonance (Grail)', 'player': 'Player Hunt'}
QUESTS = (     # for the Quests to dismiss box: board titles, then their tasks
    'Player Hunt', 'Basic Hunt', 'Epic Hunt', 'Unique Hunt', 'Legendary Hunt', 'Mythic Hunt',
    'Windy Breakthrough', 'Snowy Breakthrough', 'Rainy Breakthrough', 'Sandstorm Breakthrough', 'Hell Breakthrough',
    'Starfall Breakthrough', 'Corruption Breakthrough', 'Null Breakthrough', 'Heaven Breakthrough', 'Finding a person',
    'A symbol of luck',
    'Resonance of Wind', 'Resonance of Frost', 'Resonance of Sea', 'Resonance of Sand', 'Resonance of Flame',
    'Resonance of Star', 'Resonance of Darkness', 'Resonance of Corruption', 'Meditation I', 'Meditation II',
    'Delivery I', 'Delivery II', 'Delivery III', 'Delivery IV', 'Delivery V',
    'River Angler', 'Minnow Rookie', 'Deep-Sea Hunter', 'Legendary Fisher',
    'Kill Players', 'Find and talk to Jester', 'Collect clovers',
    'Give Lucky Potions and Speed Potions to Lime', 'Give Eternal Flame to Stella', 'Give Strange Potion I to Mari',
    'Give Potion of Bound to Lime', 'Give Warp Potion to Jake',
    'Catch common fish', 'Fish up pieces of trash', 'Catch uncommon fish', 'Catch rare fish',
)
OPEN_S = 4.0


MAX_ACTIVE = 3      # most board quests taken at once
BREAK_BIOMES = ('WINDY', 'RAINY', 'SNOWY', 'SAND STORM', 'HELL', 'STARFALL', 'CORRUPTION', 'NULL', 'HEAVEN')
RES_BIOMES = BREAK_BIOMES     # Resonance quests' biomes (grail.BIOME_OF)
TITLE = (0.02, 0.04, 0.98, 0.15)
last_done = {'claim': [], 'accept': [], 'dismiss': []}     # titles from the last visit, for the webhook
CLAIM_SHOT = os.path.join(game.APP_DIR, 'claim_missed.png')
last_shot = None    # PNG: the board after a claim, or the end of a Player Hunt
last_hunt = {'servers': 0, 'progress': None, 'back': True}  # last Player Hunt: servers joined, (kills, goal), home again
TASK_WORDS = ('give', 'roll', 'catch', 'kill', 'offer', 'collect', 'play the game', 'find and', 'fish', 'talk', 'discover')
OTHER = ('symbol', 'clover')
NPCS = {'lime': 'Lime', 'stella': 'Stella', 'jake': 'Jake', 'mari': 'Mari'}


def has(text, *words):
    return any(game.fuzzy_has(text, w) for w in words)


def task_line(s):
    """A quest's task line (it starts with a doing word), not its title."""
    f = game.fold(s)
    return s.lstrip().startswith('-') or any(game.fuzzy_has(f[:len(game.fold(w)) + 1], w) for w in TASK_WORDS)


def npc(objects):
    """Who a delivery goes to, from its task line."""
    return next((name for key, name in NPCS.items() if has(objects, key)), None)


def kind(title, objects=''):
    """Which kind a paper is. 'other' = one MMacro can't do; None = unread (left alone).
    'mari' and 'jester' need a merchant visit; 'player' and 'resonance' have their own runs."""
    t, o = title, objects
    if has(t, 'breakthrough'):      # the title decides: a task or reward line naming fish or play time is no Fishing/Meditation
        return 'biome'
    if has(t, 'player') or has(o, 'kill'):
        return 'player'
    if has(t, 'delivery'):
        return 'mari' if npc(objects) == 'Mari' else 'delivery'
    if has(t, 'finding') or has(o, 'jester'):
        return 'jester'
    if has(t, 'resonance') or has(o, 'offer'):
        return 'resonance'
    if has(t + ' ' + o, *OTHER):
        return 'other'
    if has(t, 'angler', 'rookie', 'hunter', 'fisher') or has(o, 'fish', 'trash'):
        return 'fishing'
    if has(t, 'meditation') or has(o, 'play the game'):
        return 'meditation'
    if has(t, 'breakthrough') or has(o, 'biome'):
        return 'biome'
    if has(t, 'hunt'):
        return 'aura'
    return None


ROMAN = ('I', 'II', 'III', 'IV', 'V')


def skip_list(text):
    """The user's 'Quests to dismiss' box: comma-separated phrases."""
    return [p.strip() for p in (text or '').split(',') if p.strip()]


def listed(title, objects, skip):
    """A paper on the user's dismiss list: every word of one phrase is a whole word on it (e.g. 'Jake Warp Potion').
    Words under 3 letters are left out, except numerals (Delivery V is not Delivery IV); 5+ letters may be a near read."""
    toks = lambda text: [game.fold(t) for t in re.split(r'[^A-Za-z0-9|!]+', text) if t]     # | or ! is a read I
    seen, lines = toks(title + ' ' + objects), (toks(title), toks(objects))
    def run(ws):                        # a phrase with a numeral: word for word in the title or the task
        if any(line[i:i + len(ws)] == ws for line in lines for i in range(len(line))):
            return True
        p = ''.join(ws)                 # words read run together: the numeral must not go on (I is not II or IV)
        return len(ws) > 1 and any(m.end() == len(t) or t[m.end()] not in 'iv'
                   for t in (game.fold(title), game.fold(objects)) for m in re.finditer(re.escape(p), t))

    def on(w):
        w = game.fold(w)
        return w in seen or len(w) >= 5 and any(game.fuzzy_same(w, t, 0.85) for t in seen)
    for p in skip:
        if any(w.upper() in ROMAN for w in p.split()):
            if run(toks(p)):
                return True
            continue
        words = [w for w in p.split() if len(game.fold(w)) >= 3]
        if words and all(on(w) for w in words):
            return True
        if len(words) > 1 and all(game.fold(w) in game.fold(title + ' ' + objects) for w in words):     # the phrase read run together
            return True
    return False


def panel(fx0, fy0, fx1, fy1):
    """Screen box inside the board's right-hand panel, in panel fractions (it keeps a 0.623 shape)."""
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    cw, ch = x1 - x0, y1 - y0
    w = min(0.2 * cw, 0.623 * 0.6 * ch)
    h = w / 0.623
    left, top = x0 + 0.98 * cw - w, y0 + 0.5 * ch - h / 2
    return int(left + fx0 * w), int(top + fy0 * h), int(left + fx1 * w), int(top + fy1 * h)


def mid(box):
    return (box[0] + box[2]) // 2, (box[1] + box[3]) // 2


ACCEPT = (0.06, 0.915, 0.47, 0.975)          # Claim Rewards sits here too once accepted
DISMISS = (0.53, 0.915, 0.94, 0.975)


def text(box):
    return ' '.join(r[0] for r in crafter._read(box))


def title_text(box):
    """The paper's title: it starts at the left edge; on small windows the player list's rows (name, Rolls) reach
    into the right of the band and are left out."""
    rows = crafter._read(box)
    mid_x = box[0] + 0.56 * (box[2] - box[0])
    return ' '.join(r[0] for r in rows if r[1] < mid_x) or ' '.join(r[0] for r in rows)


def paper():
    """(title, objects, buttons) of the shown paper; tries again while it's still sliding in."""
    got = '', '', ''
    for _ in range(3):
        got = title_text(panel(*TITLE)), text(panel(0.05, 0.31, 0.95, 0.6)), text(panel(0.04, 0.9, 0.96, 0.99))
        if got[0] and has(got[2], 'dismiss'):     # Dismiss is always there
            return got
        game.paced(0.5)
    return got


def same(a, b):
    """Same quest title, read off two screens."""
    return game.fuzzy_same(a, b)


NAME_WORDS = ('Player', 'Hunt', 'Hunter', 'Legendary', 'Fisher', 'Deep-Sea', 'River', 'Angler', 'Rookie', 'Unique',
              'Resonance', 'of', 'Flame', 'Wind', 'Frost', 'Sea', 'Sand', 'Star', 'Darkness', 'Corruption',
              'Breakthrough', 'Meditation', 'Delivery', 'Finding', 'a', 'person', 'symbol', 'luck', 'I', 'II', 'III',
              'Hell', 'Starfall', 'Windy', 'Snowy', 'Rainy', 'Sandstorm', 'Null', 'Basic', 'Epic', 'Mythic', 'Minnow')
KNOWN = {game.fold(w): w for w in NAME_WORDS}


def _word(w):
    """One read word put right: a known word's look-alike, or two run together ('RoinyBreokthrough')."""
    if re.search(r'\d', w):
        return w
    f = game.fold(w)
    if f in KNOWN:
        return KNOWN[f]
    for i in range(2, len(f) - 1):
        if f[:i] in KNOWN and f[i:] in KNOWN and len(KNOWN[f[:i]]) > 1 and len(KNOWN[f[i:]]) > 1:
            return KNOWN[f[:i]] + ' ' + KNOWN[f[i:]]
    return w


def clean(title):
    """Put right the read words that look like known quest words ('Ployer Hunt #1' -> 'Player Hunt #1')."""
    return ' '.join(_word(w.rstrip('.,!?:;"')) or w for w in (title or '').split())


def is_open():
    return has(text(panel(0.05, 0.2, 0.95, 0.33)), 'bject')


def quests_box(steps=1):
    """A side button `steps` below Inventory: 1 = Quests, 2 = Daily Quests."""
    c, i = points.box('mainInterfaceCollection'), points.box('mainInterfaceInventory')
    if c is None or i is None:
        return None
    d = (i[1] - c[1]) * steps
    return i[0], i[1] + d, i[2], i[3] + d


def badge(steps=1):
    """Is the red count dot on that side button? (on Quests: a quest finished, or one was just accepted)"""
    b = quests_box(steps)
    if b is None:
        return False
    s = b[2] - b[0]
    a = game.grab((b[2] - s * 3 // 10, b[1] - s // 8, b[2] + s // 8, b[1] + s * 3 // 10)).astype(int)
    r, g, bl = a[..., 0], a[..., 1], a[..., 2]
    return int(((r > 200) & (g < 140) & (bl < 150) & (r - g > 90)).sum()) >= max(6, s * s // 600)


def ticked(y):
    """Is the tick box at the right end of a Quests menu row (screen y) ticked? An empty one is just its frame."""
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    cx, r = x0 + 0.7355 * (x1 - x0), 0.006 * (x1 - x0)
    a = game.grab((int(cx - r), int(y - r), int(cx + r), int(y + r))).astype(int)
    return (a.min(axis=2) > 200).mean() > 0.08


def menu_rows(halt):
    """The Quests menu's right-hand rows (text, x, y), top to bottom (opening it clears the dot too). None if
    it never read."""
    b = quests_box()
    if b is None or halt():
        return None
    x0, _, x1, _ = game.client_box((0, 0, 1, 1))
    look = lambda: sorted((r for r in crafter._read(game.client_box((0.25, 0.25, 0.75, 0.75)))
                           if r[1] > x0 + 0.42 * (x1 - x0)), key=lambda r: r[2])
    up = lambda rows: any(has(r[0], 'quest') for r in rows)
    rows, seen = [], set()
    for _ in range(2):                                  # a click lost to lag: the menu isn't up, click once more
        game.click(*mid(b), park=False)
        game.paced(1.5)
        rows = look()
        if up(rows) or halt():
            break
    shown = up(rows)
    if shown:                                           # board quests sit under the story ones: read the list from the top down
        wheel(-12)
        view = look()
        rows = [r + (ticked(r[2]),) for r in view]
        down = 0                                        # how far the list has moved up so far
        for _ in range(8):
            if halt():
                break
            wheel(2)
            view = look()
            was = down
            rows, down = joined(rows, [r + (ticked(r[2]),) for r in view if not header(r[0])], was)
            if down - was < 5:                          # the end of the list
                break
        seen = {r[0] for r in view}
    # still open = its own rows still read (the board shows 'quest' too); else a second click reopens it
    still = lambda now: sum(r[0] in seen for r in now) >= max(1, len(seen) // 2)
    for _ in range(2):                                  # shut it, and make sure it is (a late open shows here too)
        if not shown or halt():
            break
        game.click(*mid(b), park=False)
        game.paced(0.8)
        shown = still(look())
    if not up(rows):
        return None
    return rows


LIST_AT = (0.58, 0.55)      # middle of the Quests menu's list


def wheel(notches):
    """Scroll the Quests menu's list; down for a positive count."""
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    x, y = int(x0 + LIST_AT[0] * (x1 - x0)), int(y0 + LIST_AT[1] * (y1 - y0))
    game.glide(x, y)                                    # Roblox scrolls only what it has seen the mouse over
    game.move_to(x + 3, y + 3)
    for _ in range(abs(notches)):
        game._mouse(0x0800, data=-120 if notches > 0 else 120)
        game.paced(0.05)
    game.paced(0.6)


def header(t):
    return game.fuzzy_same(t, 'Quests')


def joined(rows, more, was):
    """`rows` with a read taken after scrolling down joined on, y kept as if the list were one long page. `was`: how
    far it had moved before. Each read's half-cut line at the edge is garbage, so they join in the middle of what
    both show. Returns (rows, how far it has moved now)."""
    old = [r for r in rows if not header(r[0])]
    if not old or not more:
        return rows, was
    gaps = [a[2] - b[2] for a in old for b in more if game.fuzzy_same(a[0], b[0], 0.9) and not fraction(a[0])]
    gaps = [g for g in gaps if g > was - 5]
    if not gaps:                                        # nothing in common: all of it is new
        down = old[-1][2] - more[0][2] + 10
        return rows + [(t, x, y + down, k) for t, x, y, k in more], down
    down = max(gaps, key=lambda g: sum(abs(g - h) < 5 for h in gaps))
    cut = (more[0][2] + down + old[-1][2]) / 2
    return ([r for r in rows if r[2] < cut] + [(t, x, y + down, k) for t, x, y, k in more if y + down >= cut]), down


def menu(halt):
    """(taken, finished titles, open [(title, task line)]) for board quests, read off the Quests menu.
    None if it never read."""
    global last_rows
    rows = menu_rows(halt)
    if rows is None:
        return None
    last_rows = [r[0] for r in rows]
    titles = [t for t, _ in quests(rows) if kind(t[0]) is not None]     # names MMacro can't read are left out
    names = [game.fold(clean(t[0])) for t in titles]
    titles = [t for i, t in enumerate(titles) if names[i] not in names[:i]]     # read twice while scrolling (I and II are two quests)
    done = [r[0] for r in titles if r[3] or full(rows, r)]
    task = lambda r: next((s[0] for s in under(rows, r) if task_line(s[0])), '')
    open_ = [(r[0], task(r)) for r in titles if r[0] not in done]
    return len(titles), done, open_


def fraction(text):
    """(have, goal) from a progress read like '2 / 5', '0-/-5', 'O / 5' or '3 I 5', else None."""
    t = re.sub(r'(?<![A-Za-z])[oOQD](?![A-Za-z])', '0', text or '')         # a lone 0 reads as a letter
    m = re.search(r'(\d+)\D{0,3}[/|\\]\D{0,3}(\d+)', t) or re.search(r'(\d+) [lIi1] (\d+)', t)
    return (int(m.group(1)), int(m.group(2))) if m and int(m.group(1)) <= int(m.group(2)) else None


def quests(rows):
    """The menu split into quests: [(title row, the rows under it)]. Task lines (and their wrapped ends and bars)
    go under the title above them. Names MMacro doesn't know split the same way (kind None)."""
    out, in_task = [], False
    for r in rows:
        if fraction(r[0]):
            in_task = False
        elif task_line(r[0]):
            in_task = True
        elif (not in_task or kind(r[0]) not in (None, 'other') and not game.fold(r[0]).endswith('resononce')) and not (out and not out[-1][1] and kind(out[-1][0][0]) is not None):
            in_task = False                             # a known name ends the task above, even if its count misread
            out.append((r, []))
            continue
        if out:
            out[-1][1].append(r)
    return out


def under(rows, top):
    """Menu rows that belong to title row `top`, down to the next quest's name."""
    return next((kids for t, kids in quests(rows) if t == top), [])


def full(rows, top):
    """Every progress bar under the title reads full ('5 / 5')."""
    got = [f for f in (fraction(r[0]) for r in under(rows, top)) if f]
    return bool(got) and all(a >= b for a, b in got)


def hunt_progress(halt):
    """Player Hunt's (kills, goal) off the Quests menu: the first 'n / m' under its own title, found by name
    wherever it sits among the others. Its tick counts as all kills done ((0, 0) if no count read). None unread."""
    rows = menu_rows(halt) or []
    top = next((t for t, _ in quests(rows) if kind(t[0]) == 'player'), None)
    if top is None:
        return None
    f = next((f for f in (fraction(r[0]) for r in under(rows, top)) if f), None)
    if top[3]:
        return (f[1], f[1]) if f else (0, 0)
    return f


def done_by(p):
    return bool(p) and p[0] >= p[1]


def clear_badge(halt):
    """Open and shut Quests: opening it clears the dot."""
    b = quests_box()
    if b is None:
        return
    for _ in range(2):
        if halt():
            return
        game.click(*mid(b), park=False)
        game.paced(1.0)


def next_paper():
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    game.click(int(x0 + 0.709 * (x1 - x0)), (y0 + y1) // 2, park=False)     # the > arrow
    game.paced(1.0)


def claim_lit():
    """Is the Claim button lit? Lit text is bright; a greyed Claim's text is dim."""
    a = game.grab(panel(*ACCEPT)).astype(int)
    m = a.max(axis=2)
    return ((m > 200) & (m - a.min(axis=2) > 100)).mean() > 0.02


def press(box, title, say, what):
    """Click Accept/Claim or Dismiss; True once it took: an accepted paper shows Claim, claimed or dismissed
    papers leave."""
    game.click(*mid(panel(*box)), park=False)
    game.paced(2.0)                                     # its notice covers the buttons for a moment
    t, _, b = paper()
    ok = same(t, title) and has(b, 'claim') if what == 'accept' else bool(t) and not same(t, title)
    say(('quest_%s title="%s"' if ok else 'WARN quest_%s_no_change title="%s"') % (what, title))
    if not ok and what == 'claim' and not os.path.exists(CLAIM_SHOT):
        try:                                            # first miss only: a picture to tune the lit check
            cv2.imwrite(CLAIM_SHOT, cv2.cvtColor(game._grab_window(), cv2.COLOR_RGB2BGR))
        except Exception:
            pass
    return ok


def breaks_in(title, biomes):
    """Is this Breakthrough paper for one of the picked `biomes`? None picked = any."""
    t = grail.squash(clean(title))
    return not biomes or any(_key(b) and _key(b) in t for b in biomes)


def res_wanted(title, task=''):
    """A Resonance quest for a biome picked on the Items page (quest_res_biomes; none picked = any). An unread
    biome counts as unpicked once any are picked."""
    picks = game.load_settings().get('quest_res_biomes') or []
    b = grail.biome_for(title, task)
    return not picks or any(grail.biome_is(p, b) for p in picks)


def _key(biome):
    return grail.squash((biome or '').upper().replace('(EVENT)', ''))


def board(halt, picked, say, taken, finished, drop=(), look=False, dismiss=False, skip=(), biomes=()):
    """Page the open board as far as needed: claim the `finished` titles, dismiss the taken `drop` ones
    (deliveries that didn't go through), then, while a slot is free, take picked papers and dismiss unpicked ones
    (`dismiss` off: page past them). `look`: page round once for lit Claims even with every slot taken (the menu
    may not show a finished quest). Returns (claimed, accepted, dismissed, active)."""
    claimed = accepted = dismissed = 0
    active, finished, drop, missed = taken, list(finished), list(drop), set()
    first = None                                        # first paper seen since the last change: back to it = done
    for _ in range(12):
        if halt() or (not finished and not drop and not look and active >= MAX_ACTIVE):
            break
        title, objects, buttons = paper()
        if not title:
            break
        mine = [f for f in finished if same(f, title)]
        gone = [f for f in drop if same(f, title)]
        k = kind(title, objects)
        lit = has(buttons, 'claim') and title not in missed and claim_lit()     # a greyed Claim reads too: go by its colour
        if skip and not lit and not mine and listed(title, objects, skip):
            if press(DISMISS, title, say, 'dismiss_listed'):
                dismissed += 1
                active -= not has(buttons, 'accept')    # a taken one frees its slot
                if gone:
                    drop.remove(gone[0])
                last_done['dismiss'].append(clean(title))
                first = None
                continue
        elif gone and not has(buttons, 'accept') and not lit:                     # a lit Claim = it went through after all
            drop.remove(gone[0])
            if press(DISMISS, title, say, 'dismiss_failed_delivery'):
                dismissed += 1
                active -= 1
                last_done['dismiss'].append(clean(title))
                first = None
                continue
        elif mine or lit:
            if mine:
                finished.remove(mine[0])                # Claim didn't take: don't loop on it
            if gone:
                drop.remove(gone[0])
            if not press(ACCEPT, title, say, 'claim'):
                missed.add(title)                       # not again this visit
            else:
                claimed += 1
                last_done['claim'].append(clean(title))
                active -= 1
                first = None
                continue
        elif has(buttons, 'accept') and active < MAX_ACTIVE and title not in missed:
            if k in picked and (k != 'biome' or breaks_in(title, biomes)) and (k != 'resonance' or res_wanted(title, objects)):
                # only if the read paper is still on show: a late slide-in would take the Accept meant for the last
                now = paper()
                if not same(now[0], title):
                    pass
                elif skip and listed(now[0], now[1], skip):     # its task line read in full this time
                    if press(DISMISS, title, say, 'dismiss_listed'):
                        dismissed += 1
                        last_done['dismiss'].append(clean(title))
                        first = None
                        continue
                elif press(ACCEPT, title, say, 'accept'):
                    accepted += 1
                    last_done['accept'].append(clean(title))
                    active += 1
                else:
                    missed.add(title)                   # the board refused it: not again this visit
            elif k is not None and dismiss:
                if press(DISMISS, title, say, 'dismiss'):
                    dismissed += 1
                    last_done['dismiss'].append(clean(title))
                    first = None
                    continue
        if first is None:
            first = title
        elif same(first, title):
            break                                       # been all the way round
        next_paper()
    return claimed, accepted, dismissed, active


TURN_S = 1.5        # Left arrow held this long ~ half a turn


def turn_round(secs=None):
    """Swing the camera with the Left arrow held (mouse sensitivity can't change it): 1.5 s ~ 180 degrees, 0.75 s ~ 90."""
    game._send(0x25, 0x1, 0x4B)
    try:
        time.sleep(TURN_S if secs is None else secs)
    finally:
        game._send(0x25, game.KEYUP | 0x1, 0x4B)


def view():
    """The screen, small and grey, to tell whether the camera moved."""
    return game.grab(game.client_box((0.1, 0.15, 0.9, 0.85)))[::16, ::16].astype(float).mean(axis=2)


def turn_once(secs, say):
    """One camera turn that really happens: Roblox drops an arrow press now and then, so if the view barely
    changed the turn is pressed again (at most twice more)."""
    before = view()
    for go in range(3):
        turn_round(secs)
        game.paced(0.5)
        moved = abs(view() - before).mean()
        say('turn_view_change=%.1f attempt=%d' % (moved, go + 1))
        if moved > 5:            # still ~2, a half turn ~7.6
            return True
        say('WARN turn_dropped attempt=%d/3' % (go + 1))
    return False


def squared(halt, fresh=False):
    """Reset + Collection camera squaring, without the daily-rewards check (that waits for the next normal
    squaring). `fresh`: still on the spawn pad (joined, no walk since): no reset."""
    later, game.after_align = game.after_align, None
    try:
        return (fresh or fishing.respawn(halt)) and game.align_camera(halt)
    finally:
        if game.after_align is None:
            game.after_align = later


TALK_MAX_S = 20.0   # the whole talk, choices included
GIVE_WORDS = ('give', 'deliver', 'brought', 'hand')
BYE_WORDS = ('bye', 'leave', 'nevermind', 'later')

# who -> (legs or None for the cauldron walk, camera turn after); a None route = no walk known yet
# Jake: from the board, north onto the block's north face, then north and east into his shop's west wall
TO_NPC = {'Jake': (BOARD + (('a', 1.45), ('s', 0.45), ('d', 0.7), ('a', 1.45), ('s', 0.7)), 1.5),
          'Lime': (LIME, 0.0),
          'Stella': ('cauldron', 0.0)}


def dialogue():
    """(what the open talk box says, its choice rows (text, x, y)); ('', []) with none open."""
    cb = points.box('dialogueChoicesFrame')
    if cb is None:
        return '', []
    h = (cb[2] - cb[0]) / 3.031                         # the box keeps this shape; choices are its bottom strip
    said = text((cb[0], int(cb[1] - 0.83 * h), cb[2], int(cb[1] - 0.08 * h)))
    # a "Player will automatically rejoin." line can lie over the choices
    return said, [r for r in (crafter._read(cb) if said else []) if not game.fuzzy_has(r[0], 'automatically rejoin')]


def pick(rows):
    """The choice that hands the item over: one that says so, else a lone choice that isn't a goodbye."""
    rows = [r for r in rows if len(game.fold(r[0])) >= 3]
    give = next((r for r in rows if has(r[0], *GIVE_WORDS)), None)
    return give or (rows[0] if len(rows) == 1 and not has(rows[0][0], 'shop', *BYE_WORDS) else None)


def _failed(who, step, seen, say, how='failed'):
    """Log a delivery that clearly failed ('failed') or may have gone through ('given'); returns `how`."""
    game.screenshot('delivery_fail.png')                # newest only
    say('WARN delivery_%s npc=%s step=%s seen="%s"' % ('failed' if how == 'failed' else 'unsure', who, step,
                                                       (seen or '')[:160].replace('"', "'")))
    return how


def talk(who, halt, say):
    """E, then play the talk out: skip its lines, pick the hand-over choice. The delivery only counts once the
    talk has ended, so it never resets mid-line. Returns 'done' (ticked in the Quests menu), 'given' (may have
    gone through: the NPC talked on past the hand-over), 'failed' (clearly not: no talk, or the hand-over choice
    kept coming back), None on halt."""
    # "Click to skip." shows the whole time the box is up; too small to read here on small windows
    up = lambda s: has(s, 'skip') or bool(points.talk_up())
    talking = lambda: (lambda s: s if up(s) else '')(dialogue()[0])
    said = ''
    for _ in range(2):                                  # E once more if no talk opened
        game.tap('e')
        said = crafter._until(talking, 3.0, halt)
        if said or halt():
            break
    say('delivery_tried npc=%s' % who)
    if not said:
        if not halt():
            return _failed(who, 'prompt', dialogue()[0], say)  # walked off the spot, or no E prompt there
        return None
    seen, last, tried, gone = said, None, {}, 0
    end = time.monotonic() + TALK_MAX_S * game.LIMIT
    while not halt():
        said, rows = dialogue()
        gone = 0 if up(said) else gone + 1
        if gone >= 2:
            break                                       # talk over (twice: one bad read isn't the end)
        if gone:
            game.paced(0.3)
            continue
        seen = said
        bye = next((r for r in rows if has(r[0], *BYE_WORDS)), None)
        if time.monotonic() > end:
            _failed(who, 'dialogue', 'never ended: ' + seen, say, 'given')
            if bye:
                game.click(int(bye[1]), int(bye[2]), park=False)
            return 'given'
        steady, last = game.fuzzy_same(said, last, 0.9), said      # the small print reads a little differently each time
        at = pick(rows) if rows and steady else None    # choices show once the last line stops typing
        if rows and steady and ((at is None and len(rows) > 1) or (at and tried.get(at[0], 0) >= 2)):
            # the hand-over picked twice and back again = item missing; anything else (a thank-you) may be done
            how = 'failed' if at is not None else 'given'
            _failed(who, 'dialogue', '%s | choices: %s' % (seen, ' / '.join(r[0] for r in rows)), say, how)
            if bye:
                game.click(int(bye[1]), int(bye[2]), park=False)
            return how
        if at:
            tried[at[0]] = tried.get(at[0], 0) + 1
            say('delivery_choice npc=%s picked="%s" of="%s"' % (who, at[0], ' / '.join(r[0] for r in rows)))
            game.click(int(at[1]), int(at[2]), park=False)
            game.paced(1.0)
        else:
            points.click('dialogueSkipDialogue', 0.3)
            if steady:                                  # a lone "..." choice ends the talk; screen reading can't see it
                points.click('dialogueChoice[1 of 1]', 0.3)
    if halt():
        return None
    game.paced(1.0)
    got = menu(halt)
    if got is not None and any(kind(t) == 'delivery' for t in got[1]):
        say('delivery_done npc=%s' % who)
        return 'done'
    if got is None:
        say('WARN delivery_unchecked npc=%s' % who)
        return 'given'
    return _failed(who, 'give', seen, say, 'given')     # talk ended, not ticked: the menu's tick can be missed


def deliver(who, halt, vip, say, abyssal=False):
    """Walk to `who`, talk and hand the item over. Leaves by resetting. talk()'s 'done' / 'given' / 'failed',
    or False if the walk is unknown or was cut. `abyssal`: Abyssal Hunter is on, the walk is 1.5x as fast."""
    route, turn = TO_NPC.get(who, (None, 0.0))
    if route is None:
        say('WARN delivery_skipped npc=%s reason=no_walk' % who)
        return False
    if not squared(halt):
        return False
    game.paced(0.5)
    if route == 'cauldron':
        import craftpath
        events = craftpath.STELLA if vip else craftpath.slow(craftpath.STELLA)
    else:
        events = legs(2 / 3 if abyssal else 1.0 if vip else 1.25, *route)
    if not fishing.walk(events, halt):
        return False
    game.paced(0.5)
    if turn:
        turn_once(turn, say)
    how = talk(who, halt, say)
    if halt():
        return False
    fishing.respawn(halt)
    return how or 'failed'


PUBLIC = 'https://www.roblox.com/games/15532962292'
SKILL_VK = (0x51, 0x45, 0x46, 0x56, 0x52, 0x54, 0x5A, 0x58)     # Q E F V R T Z X: every key an aura skill binds
HUNT_MIN = 30       # in all, then back to the private server
SERVER_MIN = 5      # per public server: no kill in that time = hop to another
HUNT_LOOK_S = 30


def _row(rows, *words):
    return next((r for r in rows if has(r[0], *words)), None)


def pvp_on(halt, say):
    """Menu -> Settings -> Miscellaneous: tick PVP Mode if it's empty, then shut Settings. True once it's ticked."""
    c, i = points.box('mainInterfaceCollection'), points.box('mainInterfaceInventory')
    if c is None or i is None or halt():
        return False
    d = i[1] - c[1]
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    w, h = x1 - x0, y1 - y0
    centre = game.client_box((0.25, 0.2, 0.75, 0.75))
    game.click((i[0] + i[2]) // 2, (i[1] + i[3]) // 2 + 3 * d, park=False)      # Menu: 3 below Inventory
    game.paced(1.2)
    row = _row(crafter._read(centre), 'settings')
    if row is None:
        say('WARN pvp_no_settings')
        return False
    game.click(int(row[1]), int(row[2]), park=False)
    game.paced(1.2)
    rows = crafter._read(centre)
    title, tab = _row(rows, 'settings'), _row(rows, 'miscellaneous', 'miscel')
    if tab:
        game.click(int(tab[1]), int(tab[2]), park=False)
        game.paced(1.0)
    pvp = _row(crafter._read(centre), 'pvp mode', 'pvp')
    ok = False
    if pvp:
        # ponytail: tick box spot measured at 2560x1440 (panel scales with height); recheck on odd sizes
        bx, by, r = int(x0 + w / 2 - 0.0278 * h), int(pvp[2]), int(0.0105 * h)
        tick = lambda: (game.grab((bx - r, by - r, bx + r, by + r)).astype(int).min(axis=2) > 200).mean() > 0.08
        ok = tick()
        if not ok and not halt():
            game.click(bx, by, park=False)
            game.paced(0.8)
            ok = tick()
            say('pvp_turned_on ok=%s' % ok)
    say('pvp_check pvp=%s on=%s' % (bool(pvp), ok))
    if title:                                              # Settings' X: right end of its title bar
        game.click(int(x0 + w / 2 + 0.335 * h), int(title[2]), park=False)
        game.paced(0.6)
    return ok


IN_PUBLIC = False   # in a public server for a hunt: no biome webhooks


def kills(p):
    return ' (%d of %d kills)' % p if p and p[1] else ''


def hunt_players(halt, aura, private, say, minutes=HUNT_MIN, news=lambda title, detail: None):
    """Player Hunt on a public server, aura on, skill keys pressed while the camera sweeps round.
    Stops when the Quests menu shows it done, or on a quest dot the menu can't explain (the board is checked).
    Hops to another public server after SERVER_MIN with no kill; gives up after `minutes`. Then back to the
    private server unless stopped.
    Returns 'done', 'dot', 'timeout', 'stopped' or 'join_failed'."""
    global IN_PUBLIC, last_shot
    import equip
    why, end, worn = 'stopped', time.monotonic() + minutes * 60, False
    last_hunt.update(servers=0, progress=None, back=not private)
    IN_PUBLIC = True
    try:
        while not halt():
            if time.monotonic() >= end:
                why = 'timeout'
                break
            if not game.rejoin(PUBLIC, say=say, stop=halt, frozen='server switch'):
                why = 'stopped' if halt() else 'join_failed'
                say('WARN hunt_join_failed')
                break
            game.paced(3.0)
            if aura and not worn:
                worn = equip.equip(aura, halt, say) or say('WARN hunt_aura_not_equipped aura="%s"' % aura)
            pvp_on(halt, say)
            had = hunt_progress(halt)
            last_hunt['servers'] += 1
            last_hunt['progress'] = had or last_hunt['progress']
            say('hunt_server progress=%s' % (had,))
            if last_hunt['servers'] == 1:
                news('Player Hunt started', 'Joined a public server%s%s' % (
                    ', wearing %s' % aura if aura and worn else ', %s could not be put on' % aura if aura else '',
                    kills(had)))
            if done_by(had):
                why = 'done'
                break
            hop, look = time.monotonic() + SERVER_MIN * 60, time.monotonic() + HUNT_LOOK_S
            while not halt() and time.monotonic() < end:
                for vk in SKILL_VK:
                    game._send(vk, 0)
                    time.sleep(0.03)
                    game._send(vk, game.KEYUP)
                    time.sleep(0.05)
                turn_round(0.15)                        # a full turn every few seconds
                if time.monotonic() >= look:
                    look = time.monotonic() + HUNT_LOOK_S
                    got = menu(halt) if badge() else None
                    if got and any(kind(t) == 'player' for t in got[1]):
                        why = 'done'
                        break
                    if got and not got[1]:
                        # ponytail: a dot the menu can't explain is likely this hunt; the board tells. Costs a trip if not.
                        why = 'dot'
                        break
                if time.monotonic() >= hop:             # every SERVER_MIN, dot or not: done? then stay or hop
                    now = hunt_progress(halt)
                    last_hunt['progress'] = now or last_hunt['progress']
                    if done_by(now):
                        why = 'done'
                        break
                    if now and had and now[0] > had[0]:     # kills here: stay another round
                        say('hunt_stays progress=%s' % (now,))
                        news('Player Hunt: staying', 'Got kills in this server%s' % kills(now))
                        had, hop = now, time.monotonic() + SERVER_MIN * 60
                        continue
                    say('hunt_hops progress=%s' % (now,))
                    news('Player Hunt: new server', 'No kills here in %d minutes%s, trying another public server'
                         % (SERVER_MIN, kills(now)))
                    break
            if why in ('done', 'dot'):
                break
    finally:
        game.release_all()
        say('hunt_end reason=%s' % why)
        last_shot = game.shot_png()                     # before leaving the public server
        try:
            for go in range(1, 4) if private else ():
                if halt():                              # Stop: no more server switches
                    break
                try:                                    # a failed rejoin left the run in the public server
                    if game.rejoin(private, say=say, stop=halt, frozen='back to the private server',
                                   browser=bool(game.load_settings().get('rejoin_browser'))):
                        last_hunt['back'] = True
                        break
                except Exception as e:
                    say('WARN hunt_rejoin_error type=%s msg="%s"' % (type(e).__name__, e))
                say('WARN hunt_private_rejoin_failed attempt=%d/3' % go)
        finally:
            IN_PUBLIC = False       # only once back in the private server
    return why


last_rows = []      # the Quests menu's last read lines
owed = False        # a board look still owed: the board didn't open, or waited for a Grail offer
WAITING = set()     # biomes the open Resonance quests can be offered in
last_open = []      # open quests from the last menu that read
OFFERED = set()     # biomes offered in since the board last opened: their quest waits there to be claimed


def waits_for(now):
    """Is `now` (the biome the player is in) one an open Resonance quest can be offered in?"""
    return any(grail.biome_is(now, b) for b in WAITING)


def _waiting(open_, picked):
    global WAITING, last_open
    last_open = list(open_)
    WAITING = {b for b in (grail.biome_for(t, task) for t, task in open_
                           if kind(t, task) == 'resonance' and res_wanted(t, task)) if b and not was_offered(b)} \
        if 'resonance' in picked else set()


def was_offered(biome):
    return grail.squash(biome or '') in OFFERED


def offered(biome):
    """An offer went in: never again for that quest until the board has had the chance to claim it."""
    global WAITING
    OFFERED.add(grail.squash(biome))
    WAITING = {b for b in WAITING if not was_offered(b)}


def visit(halt, picked, vip, say, drop=(), look=False, dismiss=False, skip=(), biomes=(), fresh=False):
    """Walk to the board and work it. Returns (board()'s counts or None if it never opened, open quests
    [(title, task line)] read after). Stays put when nothing is finished or to drop and every slot is taken,
    unless `look` (a quest dot, or a hunt or delivery just ended: the menu can miss a finished quest).
    `biomes`: the Breakthrough papers taken (none = any). `fresh`: on the spawn pad already, so no reset first."""
    global last_shot, owed
    route = TO_BOARD if vip else TO_BOARD_FREE
    last_shot = None
    for v in last_done.values():
        del v[:]
    look = look or owed or bool(OFFERED) or badge()     # the menu read below clears the dot
    if not fresh and not fishing.respawn(halt):         # reset before the read: at the spot the Fishing window covers the menu
        return None, []
    read = menu(halt)
    taken, finished, open_ = read or (0, [], [])
    if read is not None:
        _waiting(open_, picked)
    say('quest_menu active=%d finished="%s" look=%s' % (taken, ', '.join(finished), look))
    if read is not None and not taken:                  # what it saw, for reports of quests never done
        say('DEBUG quest_menu_rows rows="%s"' % ' | '.join(last_rows)[:400])
    if not finished and not drop and not look and taken >= MAX_ACTIVE:
        return (0, 0, 0, taken), open_
    owed = True
    if WAITING and waits_for(grail.current_biome()):    # the Grail first: a short biome ends during a board visit
        say('quest_board_later reason=resonance_biome')
        return None, last_open                          # a menu that didn't read this time still names the quest
    got = None
    for go in (1, 2):                                   # a walk that went off course is walked once more
        if halt() or not squared(halt, go == 1):        # the first walk starts on the spawn pad already
            return None, open_
        game.paced(0.5)                                 # straight after Collection shuts the first key is lost
        if not fishing.walk(route, halt):
            return None, open_
        game.paced(0.5)
        turn_once(TURN_S, say)                          # walked in backwards: the board is behind the camera
        for _ in range(2):
            game.tap('e')
            if crafter._until(is_open, OPEN_S, halt):
                got = board(halt, picked, say, taken, finished, drop, look, dismiss, skip, biomes)
                break
        if got is not None:
            break
        game.screenshot('quest_board_missed.png')
        say('WARN quest_board_missed attempt=%d/2' % go)
    owed = got is None
    if got is not None:
        OFFERED.clear()
    if got is not None or is_open():
        if got and got[0]:
            last_shot = game.shot_png()
        x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
        game.click((x0 + x1) // 2, int(y0 + 0.87 * (y1 - y0)), park=False)
        game.paced(1.0)
    after = menu(halt)                                  # also clears the dot an accept leaves
    if after is not None:
        _waiting(after[2], picked)
    if got and after:                                   # the menu's own count, not a sum on a misread start
        got = got[:3] + (after[0],)
    elif got:
        got = got[:3] + (max(0, got[3]),)
    return got, (after[2] if after else open_)


if __name__ == '__main__':
    assert kind('River Angler', 'Cotch 5 common fish.') == 'fishing'
    assert kind('Deep-Sea Hunter', 'Catch 5 uncommon fish') == 'fishing'
    assert kind('Legendory F Fisher') == 'fishing'
    assert kind('Unique Hunt', 'RollStormol.') == 'aura'
    assert kind('Unique Hunt') == 'aura'
    assert kind('Player Hunt #1', 'Kill 5 Players.') == 'player'
    assert kind('HellE Breokthrough', 'Rollobiome Ouro') == 'biome'
    assert kind('Meditation I', 'Play the game for 10 minutes.') == 'meditation'
    assert kind('Delivery Il', 'GiveEternolFlometoStello.') == 'delivery'
    assert npc('GiveEternolFlometoStello.') == 'Stella' and npc('Give Warp Potion to Jake.') == 'Jake'
    assert kind('Delivery III', 'Give Strange Potion I to Mari.') == 'mari'
    assert kind('Finding a person', 'Find and talk to Jester.') == 'jester'
    assert kind('Resonance of Wind') == 'resonance'
    assert kind('A symbol of luck #1', 'Collect 3 clovers.') == 'other'
    last = legs(1.0, *BOARD)[-1]
    assert fraction('0-/-5') == (0, 5) and fraction('2 / 5') == (2, 5) and fraction('1001/100') is None
    assert fraction('O / 5') == (0, 5) and fraction('3 I 5') == (3, 5) and fraction('5|5') == (5, 5)
    assert fraction('Kill 5 Players.') is None and fraction('Ployer Hunt #1') is None
    assert clean('Ployer Hunt #1') == 'Player Hunt #1' and clean('Legendory Fisher') == 'Legendary Fisher'
    assert clean('Deep-Seo Hunter') == 'Deep-Sea Hunter' and clean('Resononce of Flome') == 'Resonance of Flame'
    assert clean('Delivery Il') == 'Delivery II' and clean('HellE Breokthrough') == 'HellE Breakthrough'
    assert clean('RoinyBreokthrough') == 'Rainy Breakthrough' and clean('Roiny Breokthrough!') == 'Rainy Breakthrough'
    assert kind('Resononce of Flome') == 'resonance' and kind('Deep-Seo Hunter') == 'fishing'
    assert same('Ployer Hunt #1', 'Player Hunt #1') and npc('Give Worp Potion to Joke.') == 'Jake'
    rows = [('Ployer Hunt #1', 0, 10, False), ('Kill 5 Players.', 0, 20, False), ('5 / 5', 0, 30, False),
            ('Meditation I', 0, 40, False), ('Play the game for 10 minutes.', 0, 50, False), ('3 / 10', 0, 60, False)]
    assert full(rows, rows[0]) and not full(rows, rows[3]) and [r[0] for r in under(rows, rows[0])] == [
        'Kill 5 Players.', '5 / 5']
    assert len(legs(1.0, *BOARD)) == 10 and last[1:] == ('up', 's') and abs(last[0] - 8.35) < 1e-9, last
    assert kind('') is None and kind('xq7') is None
    assert task_line('Cotch 5 common fish.') and task_line('Ploy the gome for 10 minutes.') and not task_line('Ployer Hunt #1')
    assert not task_line('Finding a person') and kind('Cloim Rewords') is None
    row = lambda t: (t, 0, 0)
    assert pick([row('Shop'), row('Give Strange Potion'), row('Bye')])[0] == 'Give Strange Potion'
    assert pick([row('Delivor')]) and pick([row('...')]) is None and pick([row('Continue')])[0] == 'Continue'
    assert pick([row('Shop'), row('Stage')]) is None and pick([row('Goodbye')]) is None and pick([]) is None
    print('ok')
