"""Grail of Resonance: the timed walk from spawn (after the Collection camera squaring), look up, offer."""
import ctypes, time
import game, fishing, crafter

# ends pressed into the Grail's base (one hop up its step), so a short or long walk stops in the same spot
# the step before the river is walked into first, then hopped, so a slow or fast walk can't jump early
# walk over the bridge to the step past it, then wall corners up to the pier top
# past the bridge: up the slope into the wall that lines it up, then straight to the first ladder
ROUTE = 'h45 3.00 []; h0 2.65 []; s 0.05 []; h270 0.80 []; s 0.05 []; h90 0.60 []; s 0.05 []; h180 0.07 []; s 0.05 []; h0 6.95 [0.0]; s 0.05 []; h90 1.60 []; s 0.05 []; h0 1.40 []; h45 0.08 []; h0 2.60 []; h45 0.64 [0.0,0.1,0.2,0.3,0.4,0.5]; s 0.05 []; h0 2.25 [0.0,0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.3,1.4,1.5,1.6,1.7,1.8,1.9,2.0,2.1]; s 0.05 []; h270 0.50 []; s 0.05 []; h0 1.65 [0.0,0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.3,1.4,1.5]; s 0.15 []; h90 0.43 [0.0]; h45 2.00 []; h135 1.31 []; s 0.29 [0.16]; h270 0.25 []; h180 0.31 []; s 0.25 [0.19]; s 0.24 [0.0]; h135 0.20 []; s 0.40 []; s 0.24 [0.0]; h90 0.50 []; s 0.40 []; s 0.11 [0.03]; h180 0.47 []; s 0.61 []; h90 2.80 [0.0,0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.3,1.4]; h0 0.35 []; s 0.30 []; h270 0.50 []; h0 0.30 []; s 0.18 [0.0]; h45 0.30 []; s 0.40 []; s 0.20 [0.0]; h45 0.29 []; s 0.41 []; s 0.13 [0.0]; h90 0.60 []; s 0.40 []; s 0.22 [0.0]; h90 0.16 []; h0 0.40 []; s 0.24 []; s 0.19 [0.0,0.08]; h45 0.45 []; s 0.40 []; s 0.18 [0.0]; h0 0.30 []; s 0.40 []; s 0.20 [0.0]; h45 0.25 []; s 0.40 []; h0 0.32 [0.0]; s 0.47 []; h0 0.79 [0.0]; s 0.30 []; h90 0.64 []; s 0.12 []; h270 0.35 []; h180 0.21 []; h180 0.19 []; s 0.60 []; s 0.22 [0.1]; h180 0.15 [0.07]; s 0.38 []; s 0.22 []; h45 0.54 [0.13,0.43,0.51,0.48]; h90 0.34 [0.14]; h90 0.27 []; s 0.02 []; h135 0.21 [0.16,0.19]; h45 0.54 [0.0,0.12]; s 0.92 []; h0 0.87 [0.0,0.1,0.2,0.3,0.4,0.5]; s 0.30 []; h270 1.03 [0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9]; h315 0.62 []; s 0.30 []; h180 0.14 []; h270 0.26 []; h0 0.20 []; s 0.15 []; h270 0.42 []; h0 0.89 []; h90 2.20 []; h0 0.14 []; h90 0.10 []; h90 0.60 [0.0]'    # live 2026-12-02: 1.00 overshot the Grail

KEYS = {0: 's', 45: 'sa', 90: 'a', 135: 'wa', 180: 'w', 225: 'wd', 270: 'd', 315: 'sd'}
FLICK = 0.067       # in-between headings: the two neighbour key sets, half each
TAP = 0.05


def legs_of(text, k=1.0):
    """k = time scale (no VIP walks slower, 1.25)."""
    out = []
    for leg in text.split(';'):
        leg = leg.strip()
        head, rest = leg.split(' ', 1)
        secs, taps = rest.split('[')
        taps = [float(x) for x in taps.strip(' ]').split(',') if x.strip()]
        out.append((None if head == 's' else float(head[1:]), float(secs) * k, [d * k for d in taps]))
    return out


def events(legs):
    """[(t, 'down'|'up', key)] for the legs; keys that stay held across a joint are not re-pressed."""
    ev, jumps, t = [], [], 0.0
    for h, secs, taps in legs:
        if h is None:
            spans = [(t, t + secs, '')]
        elif h % 45 == 0:
            spans = [(t, t + secs, KEYS[int(h) % 360])]
        else:
            lo, spans, s = int(h // 45) * 45, [], t
            while s < t + secs - 1e-9:
                for k in (KEYS[lo % 360], KEYS[(lo + 45) % 360]):
                    e = min(s + FLICK / 2, t + secs)
                    if e > s:
                        spans.append((s, e, k))
                    s = e
        for s, e, k in spans:
            ev += [(s, 'set', k)]
        jumps += [[t + d, t + d + TAP] for d in taps]
        t += secs
    ev.append((t, 'set', ''))
    # taps under 0.25 s apart are one held press: held Space jumps again on each landing, and a short tap can be
    # missed on a slow PC
    merged, last = [], -1.0
    for s, e in sorted(jumps):
        if merged and s - last < 0.25:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
        last = s
    ev += [(s, 'down', ' ') for s, e in merged] + [(e, 'up', ' ') for s, e in merged]
    out, held = [], set()
    for tm, how, k in sorted(ev, key=lambda e: e[0]):
        if how != 'set':
            out.append((tm, how, k))
            continue
        want = set(k)
        out += [(tm, 'up', c) for c in sorted(held - want)] + [(tm, 'down', c) for c in sorted(want - held)]
        held = want
    return sorted(out, key=lambda e: (e[0], e[1] == 'down')), t


# squashed item name ('a' reads as 'o') -> biome it can be offered in
BIOME_OF = {'windessence': 'windy', 'icicle': 'snowy', 'roinybottle': 'rainy', 'hourgloss': 'sandstorm',
            'eternolflome': 'hell', 'pieceofstor': 'starfall', 'curruptoine': 'corruption', 'feotherviol': 'heaven',
            'null': 'null'}


def squash(s):
    return s.lower().replace(' ', '').replace('a', 'o')


def item_for(task):
    """The (squashed) item a Resonance task line asks for, or None."""
    return next((item for item in BIOME_OF if game.fuzzy_has(task, item)), None)


# "Resonance of <word>" -> biome; the title alone is enough
TITLE_BIOME = {'wind': 'windy', 'frost': 'snowy', 'sea': 'rainy', 'sand': 'sandstorm', 'flame': 'hell',
               'star': 'starfall', 'corruption': 'corruption', 'darkness': 'null'}


def biome_for(title, task=''):
    """The biome a Resonance quest can be done in: from its title, else its task line. None if unread."""
    word = game.fold(title).split('of')[-1]
    for key, biome in TITLE_BIOME.items():
        if word.startswith(game.fold(key)):
            return biome
    return BIOME_OF.get(item_for(task))


def biome_is(now, biome):
    """Is the biome the logs report (e.g. 'SAND STORM') the one wanted?"""
    return bool(biome) and squash(now or '') == squash(biome)


def current_biome():
    """The last biome named in Roblox's newest log ('' if none): a run started mid-biome hasn't seen it start."""
    try:
        with open(game.newest_log(), encoding='utf-8', errors='ignore') as f:
            lines = f.read().splitlines()[-4000:]
    except Exception:
        return ''
    found = [b for b in map(game.biome_from_line, lines) if b]
    return found[-1] if found else ''


def play(ev, halt):
    """Every key against one start time (no drift), 1 ms timer while walking."""
    winmm = ctypes.windll.winmm
    winmm.timeBeginPeriod(1)
    start = time.perf_counter()
    try:
        for t, how, k in ev:
            end = start + t
            while True:
                left = end - time.perf_counter()
                if left <= 0:
                    break
                if halt():
                    return False
                if left > 0.003:
                    time.sleep(left - 0.002)
            (game.down if how == 'down' else game.up)(k)
        return True
    finally:
        game.release_all(focus=False)
        winmm.timeEndPeriod(1)


def drag(dy, n):
    x0, y0, x1, y1 = game.client_box((0, 0, 1, 1))
    game.glide((x0 + x1) // 2, (y0 + y1) // 2)
    game.button('right', True)
    try:
        for _ in range(n):
            game._mouse(0x0001, dy=dy)
            time.sleep(0.02)
    finally:
        game.button('right', False)
    game.paced(0.6)


def look_up():
    """Camera straight up as soon as the walk ends (the mouse only moves down), so a small miss on the path still
    shows the Offer prompt. The prompt text, or ''."""
    drag(50, 30)
    for _ in range(4):
        seen = prompt()
        if seen:
            return seen
        game.paced(0.5)
    return ''


def prompt():
    """The Offer prompt's text (e.g. 'x1 Hour Glass required Offer'), '' if not in sight."""
    text = ' '.join(r[0] for r in crafter._read(game.client_box((0.15, 0.15, 0.85, 0.85))))
    return text if game.fuzzy_has(text, 'required') else ''


def same_biome(seen, item):
    """The prompt names `item`, or another item of the same biome (screen reads mangle names)."""
    if game.fuzzy_has(seen, item) or game.fuzzy_has(squash(seen), item):
        return True
    asked = next((k for k in BIOME_OF if game.fuzzy_has(squash(seen), k)), None)
    return asked is not None and BIOME_OF.get(asked) == BIOME_OF.get(item)


def offer(halt, say, item='', tries=2, vip=True):
    """Walk to the Grail and offer. True once the prompt (naming `item`, if given) was seen and E pressed."""
    ev, _ = events(legs_of(ROUTE, 1.0 if vip else 1.25))
    for go in range(1, tries + 1):
        if halt() or not (fishing.respawn(halt) and game.align_camera(halt)):
            return False
        game.paced(0.5)
        if not play(ev, halt):
            return False
        game.paced(0.8)
        seen = look_up()
        if halt():                                      # e.g. the biome ended while looking
            return False
        if seen and (not item or same_biome(seen, item)):
            game.tap('e')
            game.paced(2.0)
            say('grail_offered prompt="%s"' % seen)
            return True
        say('WARN grail_no_prompt seen="%s" want="%s" attempt=%d/%d' % (seen, item or '', go, tries))
    return False


if __name__ == '__main__':
    assert biome_for('', 'Offer Hour Glass to the Grail of Resonance.') == 'sandstorm'
    assert biome_for('Resononceofwind') == 'windy' and biome_for('Resonance of Flame') == 'hell'
    assert biome_for('Resonance of Darkness') == 'null' and biome_for('Resonance of Star') == 'starfall'
    assert biome_for('', 'Offer Wind essence to the Grail') == 'windy'
    assert biome_for('', 'Roll Stormal.') is None
    assert biome_is('SAND STORM', 'sandstorm') and not biome_is('NORMAL', 'windy')
    assert item_for('Offer Hour Glass to the Grail') == 'hourgloss' and item_for('OfferHourGlosstotheGroil') == 'hourgloss'
    assert item_for('Offer Wind Esence to the Grail') == 'windessence' and item_for('Offer Strange Potion') is None
    ev, total = events(legs_of(ROUTE))
    assert 60 < total < 75 and ev == sorted(ev, key=lambda e: (e[0], e[1] == 'down')), total
    assert abs(events(legs_of(ROUTE, 1.25))[1] - total * 1.25) < 1e-6
    print('ok', round(total, 1))
