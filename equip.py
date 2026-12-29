"""Keep one aura equipped through Aura Storage; the Equip/Unequip button wins over the log."""
import difflib
import re
import time

import cv2
import numpy as np

import clipper
import game
import labels
import merchant
import points

TRIES = 3
EQUIP_WAIT_S = 10.0     # after Equip; never press twice
CELLS = ['auraStorageAuraCell[1,%d]' % c for c in range(1, 9)] + ['auraStorageAuraCell[2,%d]' % c for c in range(1, 9)]
REGULAR = 'auraStorageAuraRegularTab'
NAME_AREA = ('auraStorageAuraSelectedPreview', 'auraStorageAuraInfoPanel')

norm = clipper.norm


def resolve(text):
    """The aura `text` means: exact, only one containing it, else closest. None if nothing is close."""
    want = norm(text)
    if not want:
        return None
    names = clipper.names()
    exact = [n for n in names if norm(n) == want]
    if exact:
        return exact[0]
    inside = [n for n in names if want in norm(n)]
    if len(inside) == 1 and len(want) >= 3:
        return inside[0]
    close = difflib.get_close_matches(want, [norm(n) for n in names], n=1, cutoff=0.8)
    return next(n for n in names if norm(n) == close[0]) if close else None


def search_terms(name):
    """Exact search (symbols the label doesn't show left out), then a loose one."""
    parts = [re.sub(r'\s+', ' ', re.sub(r'[^\x20-\x7e]+', ' ', p)).strip() for p in name.split('_')]
    # a part of only symbols gets no ' : ' or end anchor; the label still shows them
    plain = ' : '.join(p for p in parts if p) or name
    inner = ' : '.join(re.sub(r'(?<=[\x21-\x7e])\s*[^\x20-\x7e]+\s*(?=[\x21-\x7e])', '\0', p.strip(' ' + ''.join(
        c for c in p if not ' ' <= c <= '~'))) for p in name.split('_') if re.sub(r'[^\x20-\x7e]+', '', p).strip())
    term = game.exact(inner or plain).replace('\0', '.*')     # a symbol inside the name: anything there
    if any(parts):
        term = term[1 if not parts[0] else 0:len(term) - (not parts[-1])]
    return term, loose_term(plain if not (parts[0] and parts[-1]) else name.replace('_', ' : '))


def loose_term(name):
    """The name without symbols if that still matches, else its longest word."""
    for keep in (r'[^\x20-\x7e]+', r'[^A-Za-z0-9 ]+'):
        plain = re.sub(r'\s+', ' ', re.sub(keep, ' ', name)).strip()
        if len(plain) >= 3 and plain.lower() in name.lower():
            return re.sub(r'[\^$()%.\[\]*+?-]', '.', plain)
    words = re.findall(r'[A-Za-z0-9]+', name)
    return max(words, key=len) if words else ''


def read(rgb, small=40):
    """OCR lines, upscaled 3x when small."""
    return [t for t, _, _ in read_rows(rgb, small)]


def read_rows(rgb, small=40):
    """OCR lines as (text, top, bottom), in rgb's pixels."""
    if rgb is None or rgb.size == 0:
        return []
    k = 3 if rgb.shape[0] < small else 1
    if k > 1:
        rgb = cv2.resize(rgb, (rgb.shape[1] * k, rgb.shape[0] * k), interpolation=cv2.INTER_CUBIC)
    result, _ = merchant.reader()(np.ascontiguousarray(rgb[..., ::-1]), use_cls=False)
    return [(t, min(p[1] for p in box) / k, max(p[1] for p in box) / k) for box, t, _ in result or []]


def button():
    """'equip', 'unequip' or None if unsure; never press on None."""
    rgb = points.grab('auraStorageAuraEquipButton')
    if rgb is None or rgb.size == 0:
        return None
    seen = labels.equip_button(rgb)                     # by look first, OCR only if unsure
    if seen and lettering(rgb) in (seen, None):
        return seen
    words, ink = norm(' '.join(read(rgb))), lettering(rgb)
    if 'nequip' in words or 'unequ' in words:
        return 'unequip'
    if re.fullmatch(r'equip', words):
        return None if ink == 'unequip' else 'equip'     # a red "Equip" is a misread Unequip
    return ink


def lettering(rgb):
    """Green text 'equip', red 'unequip', else None."""
    px = rgb.reshape(-1, 3).astype(int)
    lit = px.max(-1)
    text = px[lit > np.median(lit) + 40]                # text is brighter than the fill
    if len(text) < 0.02 * len(px):
        return None
    r, g, b = text.mean(0)
    if g > r + 40:
        return 'equip'
    if r > g + 40 and r > b + 20:
        return 'unequip'
    return None


def shown():
    """The aura the left panel names, or None."""
    boxes = [points.box(n) for n in NAME_AREA]
    if None in boxes:
        return None
    area = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    rows = read_rows(game.grab(area), small=200)
    lines = [t for t, _, _ in rows]
    keys = {fold(n): n for n in clipper.names() if fold(n)}
    p = boxes[0]
    mid = p[1] - area[1] + 0.4 * (p[3] - p[1])      # centre of a one-line name
    rows = [r for r in rows if (r[1] + r[2]) / 2 < p[3] - area[1] and odds_of(r[0]) is None]
    # long names wrap: try line pairs, near misses too
    pairs = [(a[0] + b[0], a[1], b[2], 2) for i, a in enumerate(rows) for b in rows[i + 1:]]
    for tries in (pairs, [r + (1,) for r in rows]):
        tries = [(fold(t), mid - (top + bot) / 2 > 0.25 * (bot - top) / n) for t, top, bot, n in tries if fold(t)]
        for line, high in tries:
            if line in keys:
                return odds_check(keys[line], lines, high)
        for line, high in tries:
            close = difflib.get_close_matches(line, list(keys), n=1, cutoff=0.8)
            if close:
                return odds_check(keys[close[0]], lines, high)
    for t, _, _ in rows:                        # other text on screen can join in
        inside = [k for k in keys if len(k) >= 4 and k in fold(t)]
        if inside:                              # may be a misread longer name: odds decide
            return odds_check(keys[max(inside, key=len)], lines, True)
    return None


def odds_check(name, lines, high=False):
    """`name`, unless it may be the start of a longer name; the "1 in N" line decides."""
    table = clipper.table()
    longer = [k for k in table if k != norm(name) and k.startswith(norm(name))]
    if not longer:
        return name
    odds = next((odds_of(t) for t in lines if odds_of(t) is not None), None)
    if odds is None:
        return None if high else name
    if odds == table[norm(name)][0]:
        return name
    match = [k for k in longer if table[k][0] == odds]
    if len(match) == 1:
        return next(n for n in clipper.names() if norm(n) == match[0])
    return None if match else name             # an odds number that fits no longer name: a misread


def odds_of(line):
    """N from a "1 in N" line, else None."""
    hit = re.fullmatch(r'[1il|t]?(?:[il1|]n|m)([0-9o][0-9o,.]*)', re.sub(r'\s', '', line.lower()))
    return int(re.sub(r'[^0-9]', '', hit.group(1).replace('o', '0'))) if hit else None


def fold(text):
    """norm with o and a merged: OCR reads a as o."""
    return norm(text).replace('o', 'a')


def nap(seconds, halt):
    end = time.perf_counter() + seconds * game.PACE
    while time.perf_counter() < end:
        if halt():
            return False
        time.sleep(0.02)
    return not halt()


def find(aura, halt, say, skip=()):
    """Click searched cells (minus `skip`) until the panel names `aura`; the cell or None."""
    if halt() or not points.click(REGULAR, 0.2):
        return None
    word = max(re.findall(r'[A-Za-z0-9]{3,}', aura), key=len, default='')      # last try: its label may lack the symbols
    for term in dict.fromkeys(t for t in (*search_terms(aura), word) if t):
        if not points.click('auraStorageAuraSearchContent', 0.15):
            return None
        game.type_term(term)
        if not nap(0.5, halt):
            return None
        last = ''
        for cell in CELLS:                      # copies and variants share a name
            if cell in skip:
                continue
            if halt() or not points.click(cell, 0.2):
                return None
            now = shown()
            if now is not None and norm(now) == norm(aura):
                return cell
            # ponytail: nothing new named means past the last result; each read takes ~15 s on a slow PC
            if now is None or norm(now) == last:
                break
            last = norm(now)
    return None


def shut():
    """Close Aura Storage, or click its X anyway."""
    if not game.close_inventory():
        points.click('auraStorageAuraCloseButton', 0.2)
        game.rest()


def equip(aura, halt, say=print, logged=lambda since: False, other=lambda since: None):
    """Equip `aura` through Aura Storage; True once it is on."""
    if game.take_foreground() is None:
        return False
    wrong = set()
    for go in range(1, TRIES + 1):
        if halt():
            return False
        if not game.open_by_click('aura_storage', halt):
            if halt():
                return False
            shut()                              # side button toggles: may be open anyway
            say('WARN aura_storage_open_failed attempt=%d/%d' % (go, TRIES))
            continue
        cell = find(aura, halt, say, wrong)
        if cell is None:
            shut()
            if halt():
                return False
            say('WARN aura_not_found aura="%s" attempt=%d/%d' % (aura, go, TRIES))
            continue
        state = button()
        for _ in range(2):                      # right after joining the button can draw late
            if state is not None or not nap(1.0, halt):
                break
            state = button()
        now = shown()                           # a cell click can land late
        if now is not None and norm(now) != norm(aura):
            wrong.add(cell)
            shut()
            say('WARN aura_cell_mismatch cell=%s aura="%s" seen="%s" reason=late_click attempt=%d/%d'
                % (cell, aura, now, go, TRIES))
            continue
        if state == 'unequip':
            say('equip_already aura="%s" via=button' % aura)
            shut()
            return True
        if state is None and game.shut_daily():   # Daily Rewards can pop over it after joining
            say('WARN left_open_closed what="Daily Rewards"')
            state = button()
        if state is None:
            on = logged(0.0)
            say('WARN equip_button_unreadable aura="%s" log_equipped=%s pressed=false hint="odd window shape, press F11"'
                % (aura, 'true' if on else 'false'))
            shut()
            return on
        since = time.time()
        if not points.click('auraStorageAuraEquipButton', 0.1):
            shut()
            return False
        end, how = time.perf_counter() + EQUIP_WAIT_S * game.LIMIT, None
        while time.perf_counter() < end and not halt():
            if button() == 'unequip':
                how = 'button'
            elif logged(since):
                how = 'log'
            if how:
                break
            time.sleep(0.2)
        if how and nap(1.0, halt) and other(since):
            say('WARN equip_wrong_aura aura="%s" seen="%s" via=log attempt=%d/%d' % (aura, other(since), go, TRIES))
            wrong.add(cell)
            shut()
            continue
        now = shown() if how else None          # panel names what really went on
        if now is not None and norm(now) != norm(aura):
            say('WARN equip_wrong_aura aura="%s" seen="%s" via=panel reason=late_click attempt=%d/%d'
                % (aura, now, go, TRIES))
            wrong.add(cell)
            shut()
            continue
        if how:
            say('equip_done aura="%s" via=%s' % (aura, how))
            shut()
            return True
        if halt():
            return False
        # never press again: the same button takes it off
        say('WARN equip_pending aura="%s" recheck=later' % aura)
        shut()
        return False
    if not halt():
        say('ERROR equip_failed aura="%s" attempts=%d' % (aura, TRIES))
    return False

def unequip(aura, halt, say=print):
    """Take `aura` off through Aura Storage (its button reads Unequip while worn); True once it is off."""
    if game.take_foreground() is None or not game.open_by_click('aura_storage', halt):
        return False
    cell = find(aura, halt, say)
    state = button() if cell is not None else None
    if state != 'unequip':
        shut()
        return state == 'equip'             # found and not worn: already off
    ok = points.click('auraStorageAuraEquipButton', 0.1)
    end = time.perf_counter() + EQUIP_WAIT_S * game.LIMIT
    while ok and time.perf_counter() < end and not halt() and button() != 'equip':
        time.sleep(0.2)
    off = button() == 'equip'
    say('unequip_%s aura="%s"' % ('done' if off else 'unsure', aura))
    shut()
    return off
