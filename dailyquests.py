"""Daily Quests: open the window from its side button, read the quests, claim the finished ones, shut it."""
import re

import crafter
import game
import questboard

SHAPE = 1.823                       # the window's width / height; it is centred, at most half the client wide
LIST_TOP, LIST_H = 0.117, 0.828     # the quest list, share of the window height
ROWS = (0.225, 0.445, 0.615, 0.785)  # row middles, share of the list ("Good job today" takes the first or second)
ROW_X = 0.65                        # list middle, share of the window width
CLAIM = (0.15, 0.936)               # Claim Rewards under the left panel
last_rows = []                      # what the list read on the last visit, for the log
COUNT = re.compile(r'(\d[\d,]*)\s*/\s*(\d[\d,]*)')
NOT_QUESTS = ('daily quest', 'refresh in', 'good job', 'complete all')


def quests(rows):
    """[(name, done, goal)] from the list's text rows (text, x, y): each n / m under its quest's name."""
    names = [(t, y) for t, _, y in rows if not COUNT.search(t) and re.search('[a-z]{3}', t.lower())
             and not any(game.fold(w) in game.fold(t) for w in NOT_QUESTS)]
    out = []
    for t, _, y in rows:
        m = COUNT.search(t)
        above = [n for n in names if n[1] < y]
        if m and above:
            name = max(above, key=lambda n: n[1])[0]
            if all(name != o[0] for o in out):
                goal = int(m.group(2).replace(',', ''))
                said = goal_in(name)                    # "Use 5 ..." with 0/5 misread as 0/50: the smaller one
                if said:
                    goal = min(goal, said)
                out.append((name, int(m.group(1).replace(',', '')), goal))
    return out


def goal_in(name):
    """The number in a quest name ("Use 10 Lucky Potion" -> 10), also when 10 reads as "iO", 5 as "S" or the space
    after it is lost; None if there is none. A tier like II is not one."""
    m = re.search(r'\d[\d,oO]*|[iIl|][oO0]+(?![a-z])|\bS\b', name)
    return int(m.group().replace(',', '').translate(str.maketrans('oOiIl|S', '0011115'))) or None if m else None


def task(name):
    """What MMacro does for a quest: ('use', potion), ('craft', potion) or ('wait', potion) (picked up while
    playing, looked at again soon); None = it gets done by playing (fishing, rolling, time, biomes) or MMacro
    can't do it."""
    f = game.fold(name)
    on = lambda *words: all(game.fold(w) in f for w in words)
    potion = 'Lucky Potion' if on('lucky') else 'Speed Potion' if on('speed') else None
    if potion and f.startswith(game.fold('use')):
        return 'use', potion
    if potion and f.startswith(game.fold('collect')):
        return 'wait', potion                       # the Auto collector picks them up: looked at again soon
    if on('obby'):
        return 'obby', None
    if on('craft', 'fortune'):
        return 'craft', 'Fortune Potion II'
    if on('craft', 'haste'):
        return 'craft', 'Haste Potion I'
    return None


def window():
    """(left, top, width, height) of the Daily Quests window on screen."""
    l, t, r, b = game.client_box((0, 0, 1, 1))
    w = min(0.5 * (r - l), 0.55 * (b - t) * SHAPE)
    h = w / SHAPE
    return l + (r - l - w) / 2, t + (b - t - h) / 2, w, h


def at(fx, fy):
    l, t, w, h = window()
    return int(l + fx * w), int(t + fy * h)


def up():
    """Is the Daily Quests window open? (its title reads)"""
    l, t, w, h = window()
    title = ' '.join(x for x, _, _ in crafter._read((l, t, l + w, t + 0.08 * h)))
    return game.fuzzy_has(title, 'daily quests')


def done_share(y):
    """How full the progress bar under the quest name at screen y is (1.0 when its tick shows). The count
    text covers the bar's middle, so a fill that reaches the right part counts the middle as full."""
    l, t, w, h = window()
    r = 0.012 * w
    tick = game.grab((int(l + 0.948 * w - r), int(y - 0.005 * h - r), int(l + 0.948 * w + r), int(y - 0.005 * h + r)))
    if (tick.max(axis=2) > 150).mean() > 0.08:
        return 1.0
    bar = game.grab((int(l + 0.34 * w), int(y + 0.047 * h), int(l + 0.96 * w), int(y + 0.055 * h) + 1)).max(axis=2)
    lit = (bar > 60).mean(axis=0) > 0.5
    n = len(lit)
    right = lit[int(0.55 * n):]
    return (0.55 * n + right.sum() if right.any() else lit[:int(0.45 * n)].sum()) / n


def button():
    b = questboard.quests_box(2)
    return None if b is None else questboard.mid(b)


def visit(halt, say):
    """Open the window, read the quests, pick each and press Claim Rewards (a quest not done yet ignores it),
    shut it. [(name, done, goal)] as read before claiming, or None if the window never opened."""
    global last_rows
    b = button()
    if b is None or halt():
        return None
    shown = False
    for _ in range(2):                                  # a click lost to lag: click once more
        game.click(*b, park=False)
        game.paced(1.5)
        shown = up()
        if shown or halt():
            break
    if not shown:
        say('WARN daily_quests_not_open')
        return None
    l, t, w, h = window()
    rows = crafter._read((l + 0.305 * w, t + LIST_TOP * h, l + 0.995 * w, t + 0.95 * h))
    last_rows = [x for x, _, _ in rows]
    found = quests(rows)
    for name, _, y in rows:                             # counts too small to read: the bar under the name
        if task(name) and all(name != q[0] for q in found):
            kind, item = task(name)                     # no number read: a goal too low would stop short of it
            goal = goal_in(name) or (1 if kind == 'craft' else 10 if item == 'Lucky Potion' else 5)
            found.append((name, round(done_share(y) * goal), goal))
    say('daily_quests_open quests="%s" rows="%s"' % (
        ' | '.join('%s %d/%d' % q for q in found), ' | '.join(last_rows)))
    for f in ROWS:
        if halt():
            break
        game.click(*at(ROW_X, LIST_TOP + LIST_H * f), park=False)
        game.paced(0.4)
        game.click(*at(*CLAIM), park=False)
        game.paced(1.0)                                 # a claim in flight ignores the next pick
    for _ in range(2):                                  # the side button shuts it again
        game.click(*b, park=False)
        game.paced(0.8)
        if not up():
            break
    else:
        say('WARN daily_quests_still_open')
    return found
