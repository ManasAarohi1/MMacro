"""Auto fishing: cast, wait for the bite, reel by the bar colour, close the catch, repeat."""
import difflib
import json
import os
import re
import time

import numpy as np

import game
import labels
import memmatch
import merchant
import points

# VIP: spawn -> Flarg, then shop -> fishing spot
TO_SHOP = [(0.0, 'down', 'w'), (0.7, 'down', 'a'), (5.2, 'up', 'w'), (5.2, 'up', 'a'), (5.3, 'down', 'w'),
           (6.4, 'up', 'w'), (6.7, 'down', 's'), (6.9, 'up', 's'), (7.1, 'down', ' '), (7.125, 'down', 'w'),
           (8.325, 'up', ' '), (8.525, 'up', 'w'), (8.825, 'down', 'e'), (9.125, 'up', 'e')]
TO_SPOT = [(0.0, 'down', 'a'), (3.0, 'up', 'a'), (3.0, 'down', 'w'), (5.3, 'up', 'w')]
# same two walks without VIP
TO_SHOP_FREE = [(0.0, 'down', 'w'), (0.875, 'down', 'a'), (6.725, 'up', 'w'), (6.725, 'up', 'a'), (6.825, 'down', 'w'),
                (8.2, 'up', 'w'), (8.5, 'down', 's'), (8.75, 'up', 's'), (8.95, 'down', ' '), (8.975, 'down', 'w'),
                (10.175, 'up', ' '), (10.725, 'up', 'w'), (11.025, 'down', 'e'), (11.325, 'up', 'e')]
TO_SPOT_FREE = [(0.0, 'down', 'a'), (3.75, 'up', 'a'), (3.75, 'down', 'w'), (6.625, 'up', 'w')]
ARRIVE_LOOK_S = 0.1     # how often the walk to the spot looks for the Fish button
ARRIVE_FROM = 0.8       # looks only in the walk's last fifth: the Fish button also flashes up on the way
ZOOM_OUT_S = 1.5         # zoomed in, the bobber is lost
ZOOM_TOPUP_S = 0.3
BITE_WHITE = 200         # lit ~245 (~230 over RDP), dark under 40
BITE_CAP = 244           # so a tinted bite still counts
BITE_POLL_S = 0.05       # stays lit through the whole catch
DRY_CASTS = 2            # casts doing nothing = full bag
REEL_S = 9.0
THIN = 20 / 405          # 20 px of a 405 px bar
RUN_TOL = 20             # zone drifts ~15, fill is ~100 off
LOST_S = 1.5             # bar colour gone: click slow
NEXT_PX = 6
FILL_MIN = 130           # fill >= ~166, empty bar <= ~102. ponytail: a very bright HDR screen can pass it
NO_BITE_S = 30.0
FISH_BUTTON_S = 3.0         # after a catch the Fish button is back by then; else the failsafe, not a 30 s wait
REEL_MIN_S = 1.0
BAR_SHOWS_S = 1.5
GONE_LOOKS = 3          # misses in a row = reel over
CLOSE_WAIT_S = 0.2
X_SHOWS_S = 2.5          # X shows ~1.9 s after the reel
SEE_CAST_S = 2.0
LOST_RUN = 5            # "got away" streak = catch window unseen
SEE_CATCH_S = 5.0
SEE_SHUT_S = 1.5
TRIES = 3
TALK_WAIT_S = 2.0
SHOP_TRIPS = 3           # then fish without selling
ALIGN_REJOIN = 3
SELL_CLOSE_S = 1.0
SELL_MAX = 100           # each Sell All clears one kind of fish
SHOW_S = 0.2             # longest re-check of an empty-looking slot at 1x speed (3 tries)
CONFIRM_S = (1.5, 1.5, 3.0)     # for Sell Confirm to show, each try
SELL_HOVER_S = 0.05      # a sale's first clicks are quick, a retry goes at the normal speed
SELL_TRAVEL_S = 0.05
SELL_LOOK_S = 0.02
SELL_DONE_S = 3.0        # for a sale to go through: the shop is dimmed and takes no clicks till then
SELL_STALL_S = 120.0     # a sell step stuck this long: leave the shop, fish on
BUY_TAB = 'fishingShopBuyTab'
BUY_GRID = 'fishingShopBuyPageFrame'
PRODUCT_NAME = 'fishingShopBuyProductName'      # the same spot on the Sell page
SELLS_FOR = 'sellsFor'                          # "Sells for N": under the name, over Sell All
PURCHASE = 'fishingShopBuyPurchaseButton'
HEADER = 'fishingShopBuyConfirmHeader'          # "Confirm Purchase"
SELL_YES = 'fishingShopSellConfirmSellButton'   # Sell Confirm's "Sell" button
AMOUNT_BOX = 'fishingShopBuyConfirmAmountBox'
AMOUNT_TEXT = 'fishingShopBuyConfirmAmountLabel'   # "250 / 1,000" or "[ Sold Out ]"
CONFIRM = 'fishingShopBuyConfirmButton'
PRICE = CONFIRM                                 # the price is written on Confirm
POPUP_X = 'fishingShopBuyConfirmCloseButton'
FISH_POINTS = 'fishingShopCurrencyText'
SLOT = 'fishingShopBuyItem[1,1]'
BUY_WAIT_S = 5.0
SHOP_ITEMS = ["Lucky Potion", "Speed Potion", "Wind essence", "Icicle", "Rainy Bottle", "Haste Potion III",
              "Fortune Potion III", "Gladiator Potion", "Eternal Flame", "Curruptaine", "Hour Glass", "NULL?",
              "Potion of Bound", "Warp Potion", "Heavenly Potion"]
MAX_BUY = 1000          # most of one item in one go: more is bought in batches
MOST_WANTED = 1000000   # biggest amount the list takes
DAILY = {'Potion of Bound': 2, 'Warp Potion': 1, 'Heavenly Potion': 1}   # daily limit per item, always
SCROLLS = 4             # wheel steps down the Buy grid looking for an item
NO_POINTS_S = 1800.0    # can't afford it: look again this much later
RETRY_S = 600.0         # a buy that went wrong
last_buy = {}           # what the last buy() saw: 'why' (bought, sold_out, no_points) and 'restock' seconds
PRICES_FILE = os.path.join(game.APP_DIR, 'shop_prices.json')
known = {'points': None, 'prices': {}}   # fish points and each price as last read at Flarg; buys that can't
                                         # be paid are skipped before walking there
try:
    with open(PRICES_FILE, encoding='utf-8') as _f:
        known['prices'] = {k: float(v) for k, v in json.load(_f).items()}
except (OSError, ValueError, AttributeError, TypeError):
    pass


def _number(text, loose=False):
    """The number in a price or the fish points ("5,500", "12.3k"), or None. "5.500" is a comma read as a dot.
    One without its commas ("5500") only counts when `loose`."""
    m = re.search(r'(\d[\d,.]*)([kmb]?)', text)
    if not m:
        return None
    digits, unit = m.groups()
    if not unit:
        digits = re.sub(r'\.(?=\d{3}(?!\d))', ',', digits)
    if not re.fullmatch(r'\d{1,3}(,\d{3})*|\d{1,3}\.\d+', digits) and not (loose and digits.isdigit()):
        return None
    return float(digits.replace(',', '')) * {'': 1, 'k': 1e3, 'm': 1e6, 'b': 1e9}[unit]


def learn_prices(grid):
    """Read each price on the Buy grid, keyed by the name above it."""
    b = points.box(SLOT)
    if not b:
        return
    w, h = b[2] - b[0], b[3] - b[1]
    new = {}
    for name, x, y in grid:
        if not re.search(r'[a-z]{3}', name) or 'soldout' in name:
            continue
        for text, px, py in grid:
            if re.fullmatch(r'\d[\d,.]*[kmb]?', text) and 0.15 * h < py - y < 0.4 * h and abs(px - x) < 0.6 * w:
                price = _number(text, loose=True)
                if price:
                    new[name] = price
                break
    if new and any(known['prices'].get(k) != v for k, v in new.items()):
        known['prices'].update(new)
        try:
            os.makedirs(game.APP_DIR, exist_ok=True)
            with open(PRICES_FILE, 'w', encoding='utf-8') as f:
                json.dump(known['prices'], f)
        except OSError:
            pass


def _grid():
    grid = _lines(BUY_GRID)
    learn_prices(grid)
    return grid


def saw_points(value):
    if value is not None:
        known['points'] = value


def affords(item, amount=1):
    """Can the last fish points read pay for `amount` of `item`? None until both points and price were read."""
    unit, have = known['prices'].get(re.sub(r'[^a-z0-9]', '', item.lower())), known['points']
    if unit is None or have is None:
        return None
    return have >= unit * max(1, amount or 1)


FPS = 0                 # Roblox's frame cap from the settings, 0 = none


def press(key, hold=0.05):
    game.down(key)
    time.sleep(max(hold, 2 / FPS) if FPS else hold)     # a tap inside one frame can be missed
    game.up(key)


def snap(route, fps):
    """Key times on the frame grid, each key held a frame or more: at a capped FPS holds last as planned."""
    if not fps:
        return route
    out, down = [], {}
    for t, how, key in route:
        f = round(t * fps)
        if how == 'up':
            f = max(f, down.get(key, f - 1) + 1)
        else:
            down[key] = f
        out.append((f / fps, how, key))
    return sorted(out, key=lambda e: e[0])


def nap(seconds, halt):
    end = time.perf_counter() + seconds * game.PACE
    while time.perf_counter() < end:
        if halt():
            return False
        time.sleep(0.01)
    return not halt()


def walk(route, halt, arrived=None):
    """Hold the keys on time. With `arrived`, let go once it's true twice in a row near the end: returns 'arrived'."""
    held, last, seen = set(), 0.0, 0
    route = snap(route, FPS)
    look = time.perf_counter() + ARRIVE_FROM * max((e[0] for e in route), default=0)
    try:
        for t, how, key in route:
            end = time.perf_counter() + t - last
            while time.perf_counter() < end:
                if halt():
                    return False
                if arrived and held and look <= time.perf_counter() < end - 0.15:     # a look never delays a key
                    look = time.perf_counter() + ARRIVE_LOOK_S
                    seen = seen + 1 if arrived() else 0
                    if seen >= 2:
                        return 'arrived' if not halt() else False
                time.sleep(0.005)
            if how == 'down':
                game.down(key)
                held.add(key)
            else:
                game.up(key)
                held.discard(key)
            last = t
        return not halt()
    finally:
        for key in held:
            game.up(key)


RESPAWNED_S = 3.0           # clicks ignored a bit after respawn


def respawn(halt):
    if halt() or game.take_foreground() is None:        # halted: no Esc, or its menu stays open
        return False
    try:
        for key, wait in (('esc', 1.25), ('r', 0.75)):      # once begun only Stop cuts it: the menu would stay up
            press(key)
            if not nap(wait, lambda: game.ABORT):
                return False
        press('enter')
        if not nap(RESPAWNED_S, halt):
            return False
        points.skip_talk(halt=halt)         # a talk box outlives the reset and blocks what comes next
    except game.NotFocused:                 # another window came in front
        return False
    return not halt()


def pixel(xy):
    return tuple(int(v) for v in kept((xy[0], xy[1], xy[0] + 1, xy[1] + 1))[0, 0])


def bad_colour(c):
    """White bite flash, dark backdrop, or the grey fade-in: not a real bar colour."""
    return min(c) >= 245 or max(c) < 100 or max(c) - min(c) < 30


def lowest(rgb):
    """Darkest channel of each pixel (min over a 3-long axis is slow in numpy)."""
    return np.minimum(np.minimum(rgb[..., 0], rgb[..., 1]), rgb[..., 2])


def majority(mask):
    """3x3 majority vote: the see-through bar gets speckled, straight edges survive."""
    h, w = mask.shape
    p = np.pad(mask, 1, mode='edge').astype(np.uint8)
    return sum(p[y:y + h, x:x + w] for y in range(3) for x in range(3)) >= 5


def run_span(rgb, colour):
    """(width, left x) of the longest run of the bar colour on any row, or None if it's not there."""
    near = np.ones(rgb.shape[:2], bool)
    for i in range(3):
        near &= np.abs(rgb[..., i].astype(np.int16) - colour[i]) <= RUN_TOL
    run = majority(near)
    if run.sum() < 6:
        return None
    row, edge = np.nonzero(np.diff(np.pad(run, ((0, 0), (1, 1))).astype(np.int8), axis=1))
    row, start, width = row[::2], edge[::2], edge[1::2] - edge[::2]
    best = width == width.max()
    row, start = row[best], start[best]
    return int(width.max()), int(start[np.r_[True, row[1:] != row[:-1]]].max())    # each row's first longest run


def run_width(rgb, colour):
    span = run_span(rgb, colour)
    return None if span is None else span[0]


def left_of(rgb, x):
    """Just left of a run: the fill (bright) or the empty bar (dark)? None at the bar's left end."""
    if x < NEXT_PX + 2:
        return None
    side = rgb[:, x - NEXT_PX - 2:x - 2].reshape(-1, 3).astype(int)
    return 'fill' if side.max(axis=1).mean() >= FILL_MIN else 'empty'


def bar_rows(bar):
    """The bar between its two light outline lines, looked for a few px around the box; the box itself if unseen."""
    pad = max(4, (bar[3] - bar[1]) // 2)
    img = game.grab((bar[0], bar[1] - pad, bar[2], bar[3] + pad))
    if img is None or img.size == 0:
        return bar
    on = np.flatnonzero((lowest(img) >= 110).mean(axis=1) >= 0.9)
    if on.size < 2 or on[-1] - on[0] < 0.6 * (bar[3] - bar[1]) or on[-1] - on[0] > 1.5 * (bar[3] - bar[1]):
        return bar
    top = bar[1] - pad
    return bar[0], top + int(on[0]) + 1, bar[2], top + int(on[-1])


def sample_look(bar):
    """One look at the zone colour: the most common colour in a full-height block where the zone starts, or None."""
    w = bar[2] - bar[0]
    x0, x1 = bar[0] + w * 186 // 405, bar[0] + w * 206 // 405
    px = game.grab((x0, bar[1], x1, bar[3])).reshape(-1, 3).astype(int)
    hi, lo = np.maximum(np.maximum(px[:, 0], px[:, 1]), px[:, 2]), lowest(px)
    px = px[(lo < 200) & (hi >= 100) & (hi - lo >= 30)]          # no text, backdrop or grey fade-in
    if len(px) < 20:
        return None
    q = px // 12                                                 # 0..21: one number per bucket, same order
    _, which, count = np.unique(q[:, 0] * 484 + q[:, 1] * 22 + q[:, 2], return_inverse=True, return_counts=True)
    return tuple(int(v) for v in px[which.ravel() == count.argmax()].mean(axis=0))


def agree(c, last):
    return c is not None and last is not None and max(abs(a - b) for a, b in zip(c, last)) <= 8


def sample(bar, halt):
    """The zone colour, once two looks agree."""
    last = None
    for _ in range(60):
        c = sample_look(bar)
        if agree(c, last):
            return c
        if halt():
            break
        last = c
        time.sleep(0.02)
    return last


def fast_click():
    game.button('left', True)
    time.sleep(0.01)
    game.button('left', False)


def cast(halt, zoom=ZOOM_OUT_S, full_check=True):
    if game.take_foreground() is None:
        return False
    game.down('o')
    try:
        if not nap(zoom, halt):
            return False
    finally:
        game.up('o')
    points.leave_dialogue(tries=2, skip=True)               # a leftover dialogue covers Fish
    if wait_state(lambda st: st is not None, 1.0, halt) is None:
        return 'gone' if not halt() else False              # no fishing window: not at the spot
    for go in range(1, TRIES + 1):
        if window_state() in ('catch', 'failed'):          # a late catch window covers Fish
            fclick('fishingMinigameResultCloseButton')
        if not fclick('fishingMinigameFishButton', 0.1):
            return False
        st = wait_state(lambda st: st not in ('fish', 'catch', 'failed'), SEE_CAST_S, halt)
        if st not in ('fish', 'catch', 'failed'):
            return not halt()
        if go == 1 and st == 'fish' and full_check and bag_full():
            return 'full'
        print('WARN cast_not_taken attempt=%d/%d' % (go, TRIES))
        fclick('fishingMinigameResultCloseButton')  # a centred window can leave Fish dead unseen
    return not halt()


def bag_full():
    """The red 'Cannot Fish / not enough inventory space' note, bottom right."""
    w = game.roblox_window()
    if w is None:
        return False
    x0, y0, cw, ch = game.client_rect(w)
    img = game.grab((x0 + cw // 2, y0 + ch // 2, x0 + cw, y0 + ch))
    a = img.astype(int)
    red = (a[..., 0] >= 200) & (a[..., 0] > a[..., 1] + 90) & (a[..., 0] > a[..., 2] + 90)
    if red.sum() < 40:
        return False
    ys, xs = np.nonzero(red)
    crop = img[max(0, ys.min() - 10):ys.max() + 10, max(0, xs.min() - 10):xs.max() + 10]
    if labels.cannot_fish(crop, cw, ch) is False:       # cheap no; a yes is read, other red notes look alike
        return False
    try:
        text = ''.join(merchant.read_lines(crop))
    except Exception:
        return False
    return game.fuzzy_has(text, 'cannot fish') or game.fuzzy_has(text, 'inventory space')


def icon_level():
    icon = fcentre('fishingMinigameIcon')
    return 0 if icon is None else min(pixel(icon))


def cutoff(idle):
    return min(BITE_CAP, max(BITE_WHITE, idle + 30))


def bite_look(idle=0, icon=None):
    """One look: the icon lit after being dark since the cast, or the catch bar up."""
    global peak, dipped
    icon = icon or fcentre('fishingMinigameIcon')
    if icon is None:
        return False
    up = catch_with((icon[0], icon[1], icon[0] + 1, icon[1] + 1), True)
    level = min(pixel(icon))
    peak = max(peak, level)
    if level < cutoff(idle):
        dipped = True
    elif dipped:
        return True
    return bool(up)     # some sizes only flash the icon


def bitten(within, halt, idle=0):
    """True once a bite shows within `within` s."""
    icon = fcentre('fishingMinigameIcon')
    if icon is None:
        return False
    end = time.perf_counter() + within
    while time.perf_counter() < end and not halt():
        if bite_look(idle, icon):
            return True
        time.sleep(BITE_POLL_S)
    return False


peak = 0
dipped = False


def _share(rgb, colour):
    a = rgb.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    if colour == 'blue':
        hit = (b >= 140) & (b > r + 30) & (b > g + 30)
    elif colour == 'red':
        hit = (r >= 140) & (r > g + 50) & (r > b + 20)
    elif colour == 'text':          # white or any bright colour
        hi, lo = a.max(axis=2), a.min(axis=2)
        hit = (lo >= 225) | ((hi >= 180) & (hi - lo >= 90))
    elif colour == 'dark':
        hit = a.max(axis=2) <= 120
    else:
        hit = a.min(axis=2) >= 225
    return float(hit.mean())


bugged = False      # window sometimes centred, buttons higher


def _shift(on):
    """Vertical offset of the bugged (centred) window, or 0."""
    if not on:
        return 0
    w, root = game.roblox_window(), points.box('fishingMinigamePromptWindowRoot')
    if w is None or root is None:
        return 0
    _, y0, _, ch = game.client_rect(w)
    return round(y0 + ch / 2 - (root[1] + root[3]) / 2)


def fbox(name, on=None):
    b, dy = points.box(name), _shift(bugged if on is None else on)
    return None if b is None else (b[0], b[1] + dy, b[2], b[3] + dy)


def fcentre(name):
    c = points.centre(name)
    dy = 0 if name.startswith('fishingMinigameResult') else _shift(bugged)     # the catch window never moves
    return None if c is None else (c[0], c[1] + dy)


def fclick(name, settle=0.3):
    """Click where the button is now. The catch X also clicks the bugged window's X."""
    if name != 'fishingMinigameResultCloseButton':
        c = fcentre(name)
        if c is None or not game.click(*c, park=False):
            return False
        game.paced(settle)
        return True
    if not points.click(name, 0):
        return False
    root, w = fbox('fishingMinigamePromptWindowRoot', True), game.roblox_window()
    if root is not None and w is not None:
        k = game.client_rect(w)[3] / 1080
        game.click(round(root[2] - 8 * k), round(root[1] + 9 * k), park=False, settle=0)
    game.paced(settle)
    return True


def _button_state(on):
    btn = fbox('fishingMinigameFishButton', on)
    if btn is None:
        return None
    rgb = game.grab(btn)
    if _share(rgb, 'dark') < 0.6:               # the button is dark inside; blue snow or sky is not
        return None
    blue, red = _share(rgb, 'blue'), _share(rgb, 'red')
    if blue >= 0.02 and red < 0.005:
        return 'fish'
    if red >= 0.02 and blue < 0.005:
        return 'line'
    return None


def _centred_edge():
    """The centred window has a white top edge over a dark body; a blue aura or sea has neither."""
    root = fbox('fishingMinigamePromptWindowRoot', True)
    if root is None:
        return False
    cut = (root[2] - root[0]) // 10
    rows = game.grab((root[0] + cut, root[1] - 4, root[2] - cut, root[1] + 8))
    light = (rows.min(axis=2) >= 120).mean(axis=1)
    return len(light) == 12 and light[:7].max() >= 0.9 and light[7:].max() <= 0.3


def x_up():
    """The catch window's X shows, on its dark body (not a white sky)."""
    x = points.box('fishingMinigameResultCloseIcon')
    shot = game.grab(x) if x else None
    # thin and soft white in small windows: 200, not the usual 225
    return shot is not None and (shot.min(axis=2) >= 200).mean() >= 0.03 and _share(shot, 'dark') >= 0.5


def result_state():
    """'catch' or 'failed' while the catch window is up, else None."""
    head = points.box('fishingMinigameResultHeaderLabel')
    if head and x_up():
        top = game.grab(head)
        if _share(top, 'red') >= 0.05:
            return 'failed'
        if _share(top, 'text') >= 0.03 or (top.min(axis=2) >= 130).mean() >= 0.12:  # colour varies by fish, junk is grey
            return 'catch'
    return None


def window_state():
    """'catch', 'failed', 'fish', 'line' or None if unsure; the button seen in the centred spot sets `bugged`."""
    global bugged
    st = result_state()
    if st:
        return st
    for on in (False, True):                     # normal spot first, odd reads don't stick
        st = _button_state(on)
        if st is not None and (not on or _centred_edge()):
            if on != bugged:
                bugged = on
                print('window_moved centred=%s' % ('true' if on else 'false'))
            return st
    return None


def on_spot():
    return window_state() == 'fish'


def wait_state(want, seconds, halt):
    """Wait for a state (or a test on one); returns the last seen. None counts only after 3 looks in a row."""
    test = want if callable(want) else (lambda st: st == want)
    end, st, blank = time.perf_counter() + seconds * game.LIMIT, None, 0
    while time.perf_counter() < end and not halt():
        st = window_state()
        blank = blank + 1 if st is None else 0
        if test(st) and (st is not None or blank >= 3):
            return st
        time.sleep(0.1)
    return st


_also = _shot = None     # extra box the next catch bar look grabs too, and the grab kept for kept()


def catch_with(also, new=False):
    """catch_bar_up, grabbing box `also` in the same screen copy for kept()."""
    global _also, _shot
    _also, _shot = also, None
    try:
        return catch_bar_up(new)
    finally:
        _also = None


def kept(box):
    """The box as the last catch bar look grabbed it, or a fresh grab."""
    global _shot
    shot, _shot = _shot, None
    return shot[1] if shot is not None and shot[0] == box else game.grab(box)


def catch_bar_up(new=False):
    """Catch bar showing (a long light outline line)? None if unknown. `new` also wants it still empty inside."""
    global _shot
    b = fbox('fishingMinigameCatchBarOuter')
    if b is None:
        return None
    pad = max(3, b[3] - b[1])                                # windowed Roblox draws it a few px off
    box, also = (b[0], b[1] - pad, b[2], b[3] + pad), _also
    if also is None:
        v = game.grab(box)
    else:
        u = min(box[0], also[0]), min(box[1], also[1]), max(box[2], also[2]), max(box[3], also[3])
        img = game.grab(u)
        cut = lambda k: img[k[1] - u[1]:k[3] - u[1], k[0] - u[0]:k[2] - u[0]]
        v, _shot = cut(box), (also, cut(also))
    v = lowest(v).astype(int)
    on = np.flatnonzero((v >= 120).mean(axis=1) >= 0.9)
    if not on.size:
        return False
    rows = v[on[0]:on[-1] + 1].mean(axis=1)
    return not new or bool(rows.min() < rows.max() - 40)     # darker inside than its lines


STALE_S = 1.0      # a reel not looked at this long is given up
CLICK_GAP_S = 0.0  # least gap between two clicks in one window while reels take turns
SIDE = None        # called between looks while reeling: other windows' reels take turns


class Reel:
    """One catch, a look at a time: tick() until False, then `result` = clicks (None: no bar came)."""

    def __init__(self, halt, glide=True):
        self.halt, self.result, self.at, self.glide = halt, 0, 0.0, glide
        self.bar, self.park = fbox('fishingMinigameBarOuter'), fcentre('fishingMinigameFishButton')
        self.phase = None if self.bar is None or self.park is None else 'bar'
        if self.phase and glide:
            game.glide(*self.park)
        self.end = time.perf_counter() + BAR_SHOWS_S
        self.colour = self.last = None
        self.looks = self.clicks = self.held = 0
        self.start = self.stop = None

    def click(self):
        if game._roll_seen[1]:              # a rolled aura waits: reel well above its buttons (a click counts anywhere)
            l, t, r, b = game.client_box((0.0, 0.0, 1.0, 1.0))
            self.park = (l + r) // 2, int(t + 0.3 * (b - t))
        x, y = game.cursor()
        if abs(x - self.park[0]) + abs(y - self.park[1]) > 30:      # another window's reel moved it
            game.move_to(*self.park, settle=0)
        fast_click()
        self.clicks += 1

    def tick(self):
        now = time.perf_counter()
        if self.phase is None or self.halt() or not self.glide and self.at and now - self.at > STALE_S:   # left by a stop
            self.result = self.clicks if self.phase in ('reel', 'sample') else self.result
            return False
        if self.phase == 'bar':
            if catch_bar_up(True):
                self.phase, self.bar = 'sample', bar_rows(self.bar)
            elif now < self.end:
                self.at = time.perf_counter() + 0.02
                return True
            elif not self.glide or wait_state(lambda st: st is not None, 1.0, self.halt) in ('line', 'fish'):
                self.phase, self.result = None, None     # no bar: a click would hit Exit
                return False
            else:
                self.phase, self.bar = 'sample', bar_rows(self.bar)
        if self.phase == 'sample':
            c = sample_look(self.bar)
            self.looks += 1
            if not agree(c, self.last) and self.looks < 60:
                self.last, self.at = c, time.perf_counter() + 0.02
                return True
            self.colour = c
            self.bar = bar_rows(self.bar)
            self.thin = max(3, round(THIN * (self.bar[2] - self.bar[0])))
            self.start = time.perf_counter()
            self.end, self.seen, self.gone, self.missing, self.plain = self.start + REEL_S, False, 0, None, False
            self.phase = 'reel'
        return self.look()

    def look(self):
        now = self.stop = time.perf_counter()
        if now >= self.end:
            self.result, self.phase = self.clicks, None
            return False
        good = self.colour is not None and not bad_colour(self.colour)
        up = catch_with(self.bar) if good else catch_bar_up()
        self.seen = self.seen or bool(up)
        self.gone = self.gone + 1 if self.seen and up is False else 0
        if self.gone >= GONE_LOOKS and now - self.start >= REEL_MIN_S:
            self.result, self.phase = self.clicks, None          # don't click the catch window
            return False
        self.at = time.perf_counter() + 0.01
        if not good:
            self.click()
            self.at = time.perf_counter() + 0.15
            return True
        img = kept(self.bar)
        span = run_span(img, self.colour)
        width = None if span is None else span[0]
        self.missing = None if width is not None else self.missing or time.perf_counter()
        if self.missing and time.perf_counter() - self.missing >= LOST_S:
            self.click()
            self.at = time.perf_counter() + 0.15
            return True
        side = None if width is None or width < self.thin else left_of(img, span[1])  # a stray few px: clicked anyway
        if side == 'empty':
            self.plain = True                    # a late look took the zone without the fill under it
        elif side == 'fill' and self.plain:
            c = np.median(img[:, span[1] - NEXT_PX - 2:span[1] - 2].reshape(-1, 3), axis=0)
            if not bad_colour(c):
                self.colour, self.plain = tuple(int(v) for v in c), False     # the fill is in the zone now
        if width is None or width < self.thin or side == 'empty':
            self.click()
        else:
            self.held += 1
        self.at = time.perf_counter() + 0.01
        return True

    def info(self):
        """How the reel went, for the log: seconds, zone colour, looks with no click."""
        if self.start is None or self.stop is None:
            return ' bar_unread=true'
        return ' reel_s=%.1f colour=%s no_click_looks=%d' % (self.stop - self.start, self.colour, self.held)


LAST = None        # the last reel(), for the failed-catch log line


def reel(halt):
    """Click while the bar colour is thin or gone, until the catch bar goes. Returns the click count."""
    global LAST
    r = LAST = Reel(halt)
    while r.tick():
        if SIDE:
            SIDE(halt, True)
        time.sleep(max(0.0, r.at - time.perf_counter()))
    while SIDE and SIDE(halt, False) and not halt():    # finish the other windows' reels, start no new ones
        time.sleep(0.005)
    return r.result


def close_catch(halt):
    """Shut the catch window once its X shows: 'caught', 'lost', 'failed', or False if stopped."""
    if not nap(CLOSE_WAIT_S, halt):
        return False
    x = points.centre('fishingMinigameResultCloseButton')
    if x is not None:
        game.glide(*x)
    start, st = time.perf_counter(), None
    while not halt():
        st = window_state()                       # only 'catch' once the X is drawn
        waited = time.perf_counter() - start
        if st in ('catch', 'failed') or waited > SEE_CATCH_S * game.LIMIT:
            break                                 # slow PCs draw it late
        if st is None and waited > X_SHOWS_S * game.LIMIT:
            break                                 # unreadable: assume the X is up
        time.sleep(0.05)
    if halt():
        return False
    up = st in ('catch', 'failed') or x_up()    # a pale title over a blue or red world reads as Fish or Exit
    if st in ('fish', 'line') and not up:
        return 'lost'
    seen = x is not None and up
    if seen and not game.click(*x, park=False, settle=0.05, travel=0):
        return False
    if st == 'failed':
        return (seen or fclick('fishingMinigameResultCloseButton', 0.1)) and not halt() and 'failed'
    if seen:
        return not halt() and 'caught'          # still up: the cast shuts it
    for go in range(1, TRIES + 1):
        if not fclick('fishingMinigameResultCloseButton', 0.1):
            return False
        if wait_state(lambda st: st != 'catch', SEE_SHUT_S, halt) != 'catch':
            return not halt() and 'caught'
        print('WARN catch_window_still_up attempt=%d/%d' % (go, TRIES))
    return not halt() and 'caught'


def talked(halt):
    """Wait for Flarg's choices to show, pressing E once more if not. False if he never answers."""
    for go in range(2):
        if go:
            press('e')
        for _ in range(2):
            if halt():
                return False
            points.click('dialogueSkipDialogue', 0.05)
        end = time.perf_counter() + TALK_WAIT_S * game.LIMIT
        while time.perf_counter() < end:
            if halt():
                return False
            if points.choice('green') or points.choice('red'):
                return True
            time.sleep(0.1)
    return False


def shop_open():
    """The fish points box is up: near-black with cyan digits (only the shop draws it). A look, not a read."""
    img = points.grab(FISH_POINTS)
    if img is None or not img.size:
        return False
    a = img.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    cyan = ((b - r > 60) & (g - r > 40) & (b > 110)).mean()        # dimmed under Sell Confirm too
    return bool(cyan >= 0.03 and (a.max(-1) < 60).mean() >= 0.6)


def shop_lit():
    """The shop at full brightness: dimmed, it takes no clicks. Dimmed digits stay under 175."""
    img = points.grab(FISH_POINTS)
    return img is not None and img.size > 0 and float((img.max(-1) >= 180).mean()) >= 0.01


def slot_has_fish():
    """The Sell page's first slot holds a fish (33 and up). An empty bag draws no slot there: up to 14, an aura behind."""
    img = points.grab('fishingShopSellItem[1,1]')
    return img is not None and img.size > 0 and float(img.astype(float).std()) > 20


def sells_for():
    """N from "Sells for N" (0 with nothing picked), or None unread. Only the number counts: the words change with the language."""
    nums = re.findall(r'\d[\d,.]*', _text(SELLS_FOR))
    return int(re.sub(r'\D', '', nums[-1])) if nums else None


def sell_click(name, go=0):
    if go:
        return points.click(name, 0.1)
    return points.click(name, 0, hover=SELL_HOVER_S * game.LIMIT, travel=SELL_TRAVEL_S)


def to_sell(halt):
    """Click the first slot: True if the slot shows a fish, False if empty, None on Stop or a failed click.
    Empty is re-read for 3 tries or SHOW_S, as a click can be lost."""
    end, go = time.perf_counter() + SHOW_S * game.LIMIT, 0
    while go < 3 or time.perf_counter() < end:
        catch_shut()
        if halt() or not sell_click('fishingShopSellItem[1,1]', go):
            return None
        if slot_has_fish():
            return True
        go += 1
        if not nap(0.2, halt):
            return None
    return False


LOOKED = [None, None]    # Sell Confirm's last look: green and other bright shares, for the log


def confirm_shown():
    """Sell Confirm's green Sell button on screen: enough green, little else bright (its label: up to 0.044 seen)."""
    img = points.grab(SELL_YES)
    if img is None or not img.size:
        LOOKED[:] = [None, None]
        return False
    a = img.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    green = (g >= 140) & (g > r + 50) & (g > b + 50)
    other = ((a.max(-1) >= 140) & ~green).mean()
    LOOKED[:] = [green.mean(), other]
    if green.mean() < 0.015:                # some windows draw it at 0.019
        return False
    return other < 0.06 or (other < 0.25 and result_state() is not None)    # a catch window's frame over it


def catch_shut():
    """A catch window left up sits over the shop and Sell Confirm, Sell included: shut it. True if one was up."""
    if not result_state():
        return False
    print('WARN catch_window_over_shop then=close')
    points.click('fishingMinigameResultCloseButton', 0.3)
    return True


def shown():
    catch_shut()
    return confirm_shown()


def confirm_spots():
    """Sell Confirm's X (top right) and Cancel, placed from its Sell button: the window scales as one."""
    b = points.box(SELL_YES)
    if b is None:
        return []
    bw = b[2] - b[0]
    w = bw / 0.47 / 0.95
    h = w / 2.423
    top = b[1] - 0.7 * h
    return [(round(b[0] + 0.895 * w + 0.075 * h), round(top + 0.075 * h)),
            (round((b[0] + b[2]) / 2 + 0.53 / 0.47 * bw), round((b[1] + b[3]) / 2))]


def confirm_off(halt):
    """Shut Sell Confirm without selling: X, then Cancel. True once gone, None on Stop."""
    for x, y in confirm_spots():
        catch_shut()
        if halt() or not game.click(x, y, park=False):
            return None
        game.paced(0.1)
        gone = _until(lambda: not shown(), SELL_CLOSE_S, halt)
        if gone is None:
            return None
        if gone:
            return True
    return not shown()


def answer(halt, say):
    """Press Sell till Sell Confirm shuts, 3 presses at most. True once shut, None if still up, False on Stop or a
    failed click."""
    for go in range(3):
        if go:
            say('WARN sell_confirm_again')
        catch_shut()
        if halt() or not sell_click(SELL_YES, go):
            return False
        shut = _until(lambda: not shown(), SELL_CLOSE_S, halt, SELL_LOOK_S)
        if shut is None:
            return False
        if shut:
            _until(shop_lit, SELL_DONE_S, halt, SELL_LOOK_S)
            nap(0.05, halt)                     # it looks bright just before it takes clicks
            return True
    return None


def sell_all(halt, say=print):
    """True once sold, None when it can't be (stop selling), False on Stop or a failed click."""
    stuck = 0
    for go, wait in enumerate(CONFIRM_S):       # no Sell Confirm, or it won't take Sell: retry from the fish
        for name in (['fishingShopSellItem[1,1]'] if go else []) + ['fishingShopSellAllButton']:
            catch_shut()
            if halt() or not sell_click(name, go):
                return False
        seen = _until(shown, wait, halt, SELL_LOOK_S)
        if seen is None:
            return False
        if not seen:
            say('sell_click_missed try=%d' % (go + 1))
            continue
        sold = answer(halt, say)
        if sold is not None:
            return sold
        stuck += 1
        last = stuck > 1 or go == len(CONFIRM_S) - 1
        say('WARN sell_confirm_stuck presses=3 then=close next=%s' % ('stop_selling' if last else 'sell_again'))
        if confirm_off(halt) is None:
            return False
        if last:
            return None
    say('WARN sell_confirm_missing tries=3 green=%s other=%s next=stop_selling'
        % tuple('-' if v is None else '%.3f' % v for v in LOOKED))     # what the last look saw, for reports
    return None


def leave_shop(halt, say):
    """Sell Confirm off, Close till the shop is gone, then Flarg's dialogue. False if the shop stays up."""
    gone = False
    for go in range(3):                                     # a lost Close leaves the shop over Fish
        if go == 1 or shown():                              # an unseen Sell Confirm blocks Close too
            if confirm_off(halt) is None:
                return False
        if halt() or not points.click('fishingShopCloseButton', 0.2) or not nap(0.4, halt):
            return False
        gone = bool(_until(lambda: not shop_open(), 1.0, halt))
        if gone:
            break
        say('WARN shop_close_again')
    points.leave_dialogue(skip=True)                         # dialogue outlives the shop
    return gone


def sell(halt, times=1, say=print, every=True, alive=lambda: None):
    """Sells the fish at Captain Flarg, a Sell All per kind till the bag is empty (Sell all off: `times` at most).
    Returns the Sell Alls done, or False. A step stuck for SELL_STALL_S leaves the shop, the fishing goes on."""
    end = [0.0]
    fresh = lambda: end.__setitem__(0, time.perf_counter() + SELL_STALL_S * game.LIMIT)
    stop = lambda: halt() or time.perf_counter() > end[0]
    step, done, seen = 'sell_choice', 0, []
    fresh()

    def shop_up():
        return shop_open()

    def visit():
        nonlocal step, done
        if not points.click('dialogueChoice[1 of 1]', 0.4):      # middle choice is Sell Fish
            return False
        if points.leave_dialogue() and not nap(0.3, stop):     # dialogue covers the shop until Leave
            return False
        step = 'shop_open'
        up = _until(shop_up, 3.0, stop)
        if up is None:                                         # still drawing: an empty-looking bag
            return False
        if _popup():                                            # a Confirm Purchase left up covers the shop
            say('WARN left_open_closed what="Confirm Purchase"')
            _tap(POPUP_X, 0.3)
        before = _steady_points(stop)
        step = 'sell_tab'
        if stop() or not points.click('fishingShopSellTab', 0.1):
            return False
        for go in range(2):                                     # Sell Alls but no points: once more
            n = 0
            while n < (SELL_MAX if every else max(1, times)):
                step = 'pick_fish'
                left = to_sell(stop)
                if left is None:
                    return False
                if not left:
                    if not done:
                        say('sell_bag_empty shop_seen=%s points=%s' % (str(bool(up)).lower(), before))
                    break
                fresh()
                step = 'sell_all'
                sold = sell_all(stop, say)
                if sold is None:
                    break
                if not sold:
                    return False
                n += 1
                done += 1
                fresh()
                alive()
            if not n:
                break
            after = _steady_points(stop)
            saw_points(after)
            say('sell_points before=%s after=%s sell_alls=%d' % (before, after, n))
            # ponytail: a big total shows rounded (12.3k), so a small sale can read +0; costs one empty look
            if before is None or after is None or after > before:
                break
            say('WARN sell_no_points sell_alls=%d next=%s' % (n, 'carry_on' if go else 'sell_again'))
        return True

    ok = visit()
    if halt():
        return False
    if not ok:
        say('WARN sell_step_failed step=%s why=%s then=leave_shop' % (step, 'timeout' if stop() else 'no_click'))
    if not leave_shop(halt, say) and halt():
        return False
    return done if ok or done else False


def _tap(name, settle=0.3):
    return points.click(name, settle)


def _box(area):
    if area != SELLS_FOR:
        return points.box(area)
    a, b = points.box(PRODUCT_NAME), points.box('fishingShopSellAllButton')
    return None if a is None or b is None else (a[0], a[3], b[2], b[1])


def _lines(area):
    """OCR of part of the shop as (squashed text, x, y) on screen."""
    box = _box(area)
    if box is None:
        return []
    l, t = box[0] - 8, box[1] - 8
    img = np.pad(game.grab(box), ((8, 8), (8, 8), (0, 0)), mode='edge')     # text touching the edge reads in pieces
    try:
        result, _ = merchant.reader()(np.ascontiguousarray(img[..., ::-1]), use_cls=False)
    except Exception:
        return []
    return [(re.sub(r'[^a-z0-9/.,]', '', q[1].lower()), l + (q[0][0][0] + q[0][2][0]) / 2,
             t + (q[0][0][1] + q[0][2][1]) / 2) for q in result or []]


def _text(area):
    return ''.join(q[0] for q in _lines(area))


def _like(seen, want):
    return want in seen or difflib.SequenceMatcher(None, seen, want).ratio() >= 0.8


def _points(area=FISH_POINTS):
    """Fish points from the shop's top bar (or a price), or None. Skips a number caught while it counts up."""
    return _number(_text(area))


STEADY_S = 4.0              # the points count up for a few seconds after opening or a sale


def _steady_points(halt):
    """Fish points read the same twice in a row once they stop counting up, or None."""
    last, end = None, time.perf_counter() + STEADY_S * game.LIMIT
    while time.perf_counter() < end:
        p = _points()
        if p is not None and p == last:
            return p
        last = p
        if not nap(0.25, halt):
            return None
    return None


def _until(seen, seconds, halt, gap=0.2):
    end = time.perf_counter() + seconds * game.LIMIT
    while time.perf_counter() < end:
        if seen():
            return True
        if not nap(gap, halt):
            return None
    return seen()


def _amount():
    """(typed, most) from the "250 / 1,000" line, or (0, None). Only the line with the slash: prices of the grid
    behind the window show through."""
    lines = [q[0] for q in _lines(AMOUNT_TEXT)]
    for t in [t for t in lines if '/' in t] or [''.join(lines)]:
        m = re.match(r'(\d[\d,]*)/(\d[\d,]*)?', t)
        if m:
            return tuple(int(g.replace(',', '')) if g else None for g in m.groups())
    return 0, None


def _popup():
    """Is the Confirm Purchase window up? The text reader often reads its title as "Confirm Purchose"."""
    return 'confirm' in _text(HEADER)


def _shut(halt, popup=False):
    """Shut the Confirm Purchase window (if asked or seen), the shop, then Flarg's dialogue."""
    if popup or _popup():
        _tap(POPUP_X, 0.3)
    closed = points.click('fishingShopCloseButton', 0.2)
    if nap(0.4, halt):
        points.leave_dialogue(skip=True)
    return closed


def shop_wanted(cfg):
    """The saved auto-buy list as {item: amount or None}, empty when it is off."""
    items = cfg.get('fish_shop') if cfg.get('fish_shop_on') else None
    if not isinstance(items, dict):
        return {}
    return {str(n): DAILY.get(n) or (min(q, MOST_WANTED) if type(q) is int and q > 0 else None) for n, q in items.items()}


def restock_left():
    """Seconds until the shop restocks, from the timer left of the fish points, or None."""
    b = points.box(FISH_POINTS)
    if b is None:
        return None
    w = b[2] - b[0]
    img = game.grab((round(b[0] - 2.6 * w), b[1], round(b[0] - 1.1 * w), b[3]))
    try:
        result, _ = merchant.reader()(np.ascontiguousarray(img[..., ::-1]), use_cls=False)
    except Exception:
        return None
    t = re.sub(r'[^0-9hms]', '', ''.join(q[1] for q in result or []).lower().replace('o', '0'))
    m = re.search(r'(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$', t)
    if not t or not m or not any(m.groups()):
        return None
    h, mi, s = (int(g or 0) for g in m.groups())
    return h * 3600 + mi * 60 + s


def _wheel(notches):
    """Scroll the Buy grid; down for a positive count."""
    at = points.centre(BUY_GRID)
    if at is None:
        return False
    game.glide(*at)                     # Roblox scrolls only what it has seen the mouse over
    game.move_to(at[0] + 3, at[1] + 3)
    if not nap(0.3, lambda: False):
        return False
    for _ in range(abs(notches)):
        game._mouse(0x0800, data=-120 if notches > 0 else 120)
        game.paced(0.08)
    return nap(0.4, lambda: False)


def buy(halt, item='Lucky Potion', amount=250, say=print):
    """Buy `amount` of `item` (None: all there are, as many as the points pay for) at Flarg, his choices showing:
    how many, 0 if sold out or unaffordable, None if pressed but the fish points didn't go down, or False.
    last_buy says why and when the shop restocks."""
    want = re.sub(r'[^a-z0-9]', '', item.lower())
    last_buy.clear()
    if not points.click('dialogueChoice[1 of 1]', 0.4):
        return False
    if points.leave_dialogue() and not nap(0.3, halt):
        return False
    if _until(shop_open, 3.0, halt) is None:                # shop drawn, or the Buy click is lost
        return False
    last_buy['restock'] = restock_left()
    grid, hits = [], []
    for go in range(3):                                     # retry a Buy click that came too early
        if halt() or not _tap(BUY_TAB, 0.5):
            return False
        if _popup():                                        # left up earlier, covers the grid
            _tap(POPUP_X, 0.3)
        grid = _grid()
        hits = [q for q in grid if _like(q[0], want)]
        for step in ([-4 * SCROLLS] + [3] * SCROLLS) if grid and not hits else []:
            if halt() or not _wheel(step):
                return False
            grid = _grid()
            hits = [q for q in grid if _like(q[0], want)]
            if hits:
                break
        if hits:
            break
        say('buy_tab_retry go=%d' % (go + 1))
    if not hits:
        say('WARN buy_item_missing item="%s" read=[%s]' % (item, ','.join(q[0] for q in grid)))
        _shut(halt)
        return False
    _, x, y = hits[0]
    w, h = (lambda b: (b[2] - b[0], b[3] - b[1]) if b else (0, 0))(points.box(SLOT))
    if any('soldout' in q[0] and abs(q[1] - x) < w / 2 and -h / 2 < q[2] - y < h / 4
           for q in grid):
        say('buy_sold_out item="%s" at=grid' % item)
        last_buy['why'] = 'sold_out'
        return 0 if _shut(halt) else False
    if halt() or not game.click(int(x), int(y), park=False):
        return False
    game.paced(0.4)
    if not _like(_text(PRODUCT_NAME), want):
        say('WARN buy_pick_failed item="%s"' % item)
        _shut(halt)
        return False
    for go in range(2):                                     # retry a lost click
        if halt() or not _tap(PURCHASE, 0.5):
            return False
        opened = _until(_popup, 1.5, halt)
        if opened is None:
            return False
        if opened:
            break
    else:
        say('WARN buy_no_confirm item="%s" maybe=sold_out' % item)
        last_buy['why'] = 'sold_out'
        return 0 if _shut(halt) else False
    if 'soldout' in _text(AMOUNT_TEXT):
        say('buy_sold_out item="%s" at=confirm' % item)
        last_buy['why'] = 'sold_out'
        return 0 if _shut(halt, True) else False
    shown, most = _amount()                                 # "1 / 1,000": the box starts at 1
    unit = _points(PRICE) if shown == 1 else None           # so the price is for one
    sure = bool(unit) and not unit % 1                      # "4.50": prices are whole, so a misread
    shelf = next((known['prices'][q[0]] for q in hits if q[0] in known['prices']), known['prices'].get(want))
    if shelf and (not sure or '%d' % unit == '6%d' % shelf):    # unread, or the sign before it read as a 6
        unit = shelf
    before = _steady_points(halt)
    saw_points(before)
    have = known['points'] if before is None else before
    if unit:
        known['prices'][want] = unit
    if amount is None:                                      # all: the stock, as many as the points pay for
        amount = min(most or 1, MAX_BUY)
        if unit and have is not None:
            amount = min(amount, int(have // unit))
    if most is not None and amount > most:
        say('WARN buy_amount_capped allowed=%d want=%d' % (most, amount))
        amount = most
    n = amount
    need = unit * n if unit else n                          # every item costs 1+ points each
    least = need if sure else n                             # a shelf price can be too high: a paid buy still counts
    if n < 1 or have is not None and need > have:
        say('WARN buy_no_points n=%d item="%s" cost=%d points=%d' % (n, item, need, have or 0))
        last_buy['why'] = 'no_points'
        return 0 if _shut(halt, True) else False            # pressing it now leaves the button dead
    if n != 1:                                              # only a different amount needs typing
        for go in range(2):                                 # retry a lost click or key
            if halt() or not _tap(AMOUNT_BOX, 0.2):
                return False
            game.type_term(str(int(n)))
            press('enter')                                  # the box takes the amount on Enter
            nap(0.3, halt)
            shown = _amount()[0]
            if most is not None and shown > most:           # "2501/1,000": the last digit is the misread /
                shown //= 10
            if shown != n:                                  # the line lags: the box itself shows what was typed
                typed = re.sub(r'[^0-9]', '', _text(AMOUNT_BOX))
                shown = int(typed) if typed else shown
            if shown == n:
                break
        if shown != n:                                      # never a buy of the wrong amount
            say('WARN buy_amount_wrong shown=%d want=%d' % (shown, n))
            _shut(halt, True)
            return False
    if halt() or not _tap(CONFIRM, 0.3):
        return False
    stop = lambda: game.ABORT                               # pressed: wait for the answer, or the buy repeats
    # ponytail: half the price, the points bar rounds big numbers (12.3k)
    paid = lambda: before is not None and before - (_points() or before) >= least / 2
    if _until(lambda: paid() or not _popup(), BUY_WAIT_S, stop) is None:
        return False
    done = _until(paid, 1.5, stop) if before is not None else not _popup()     # points redraw a bit after
    if done is None or stop():
        return False
    after = _steady_points(stop) if not done else _points()
    if not done and before is not None and (after is None or after > before + least / 2):   # can't go up: misread
        say('WARN buy_points_unsure item="%s" points_before=%d points_after=%s' % (
            item, before, '?' if after is None else '%d' % after))
        done = True
    if not done:                                            # None: the points didn't go down, not bought
        say('WARN buy_unconfirmed item="%s" points_before=%s points_after=%s' % (
            item, '?' if before is None else '%d' % before, '?' if after is None else '%d' % after))
        _shut(halt)
        return None
    last_buy['why'] = 'bought'
    left = None if have is None else have - need
    if before is None:                                      # the bar may still show the old points
        saw_points(min((p for p in (after, left) if p is not None), default=None))
    else:
        saw_points(after if after is not None and after <= before else left)
    say('bought n=%d item="%s" points_before=%s points_after=%s' % (
        n, item, '?' if before is None else '%d' % before, '?' if after is None else '%d' % after))
    _shut(halt)
    return n


class Fisher:
    """One fishing session: get to the spot, catch, and step through a failsafe when nothing bites."""
    wait_cast = False               # at the spot, but no cast till every account is there
    side = ()                       # (clicks,) of a catch reeled while another window reeled
    slow_down = None                # slow_down(halt): your kept Abyssal Hunter comes off, the walks are timed without it
    cast_turn = None                # with alts: cast_turn(claim) = s until this account may cast

    def __init__(self, vip=True, sell_every=0, sell_amount=10, sell_all=True, full_check=True, say=print, report=None):
        self.shop_route, self.spot_route = (TO_SHOP, TO_SPOT) if vip else (TO_SHOP_FREE, TO_SPOT_FREE)
        self.sell_every = max(0, int(sell_every or 0))
        self.sell_amount = max(1, int(sell_amount or 1))
        self.sell_all = sell_all
        self.full_check = full_check
        global bugged
        bugged = False
        self.say = say
        self.report = report        # failsafe steps go to the webhook
        self.at_spot = False
        self.cast_at = None
        self.idle = 0
        self.stage = 0
        self.caught = self.since_sell = 0
        self.lost_run = 0
        self.zoomed = False
        self.hold = False           # merchant: land the fish, then stop casting
        self.pause = False          # SC/BR: land the fish, then wait uncast
        self.line_out = False
        self.recast = False         # screen used elsewhere: recast
        self.dry = 0
        self.after_sell = False
        self.rejoin = False
        self.to_buy = None          # (item, amount)
        self.bought = None
        self.shop_list = lambda: {}     # auto-buy at Flarg: {item: amount, None = all}, once per restock
        self.shop_next = {}         # {item: monotonic time to look again}
        self.shop_trip_at = -RETRY_S
        self.cut = lambda: ''       # why to stop the walk ('' = keep walking)
        self.alive = lambda: None   # each Sell All: a long sell trip is not a stall
        self.unbarred = None        # cast already logged as lit with no bar

    def cast(self, halt, zoom=None):
        global peak, dipped
        self.recast = False         # a second cast would hit Exit and cancel this one
        if self.cast_turn and self.cast_turn(True) > 0:
            self.recast, self.line_out = True, False        # another account just cast: this one waits its turn
            return not halt()
        if zoom is None:
            zoom = ZOOM_TOPUP_S if self.zoomed else ZOOM_OUT_S
        done = cast(halt, zoom, self.full_check)
        if done == 'full':
            return self.full_bag()
        if done == 'gone':                      # step() steps forward, then walks again
            self.say('WARN cast_no_fish_menu')
            self.line_out, self.cast_at = False, time.monotonic()
            return not halt()
        self.after_sell = False
        ok = done and nap(0.5, halt)
        self.zoomed = self.zoomed or bool(ok)
        self.line_out = bool(ok)
        if ok:
            self.lost_walks = 0
        self.cast_at, self.idle, peak, dipped = time.monotonic(), icon_level(), 0, False
        return ok

    def full_bag(self, why=None):
        """Sell, or rejoin if it's still full on the first cast after selling. why: not seen as full, just stuck."""
        self.line_out = self.at_spot = False
        if self.after_sell:
            self.rejoin = '%s right after selling' % (why or 'inventory still full')
            self.failsafe('%s: rejoining' % self.rejoin)
        else:
            self.failsafe('%s: selling' % (why or 'inventory full'), send=bool(why))     # a full bag is the usual sell
        self.since_sell = 0
        return True

    def failsafe(self, what, send=True):
        self.say('WARN failsafe msg="%s"' % what)
        if self.report and send:
            self.report(what[:1].upper() + what[1:])
        catch_shut()                                          # a catch window over the shop hides its buttons
        if confirm_shown() and confirm_off(lambda: game.ABORT):  # and Sell Confirm blocks Close
            self.say('WARN left_open_closed what="Sell Confirm"')
        points.click('fishingShopCloseButton', 0.2)          # a leftover shop covers all
        for name, shut in (('Memory Match', memmatch.shut_board), ('Daily Rewards', game.shut_daily),
                           ('NPC dialogue', lambda: points.leave_dialogue(skip=True)),
                           ('NPC talk', lambda: points.skip_talk(self.say))):
            try:                                            # and these, if left open
                if shut():
                    self.say('WARN left_open_closed what="%s"' % name)
            except Exception:
                pass

    def lost(self):
        """We got moved (rejoin, merchant teleport): walk back before casting."""
        self.at_spot = self.line_out = self.zoomed = False
        self.hold = False

    def reel_in(self, halt):
        """Press Exit, only if it's showing (the same spot is Fish otherwise)."""
        if window_state() == 'line':
            fclick('fishingMinigameFishButton', 0.2)
        self.line_out = False
        return not halt()

    def to_spot(self, halt, selling=True):
        """Spawn -> Flarg (buy what's asked for, then sell unless `selling` is False) -> fishing spot, then cast."""
        speed = next((n for n, r in (('vip', TO_SPOT), ('normal', TO_SPOT_FREE))
                      if r is self.spot_route), 'own')       # which walk timing, for reports
        self.say('walk_to_spot flarg=%s speed=%s' % ('sell' if selling else 'buy', speed))
        self.zoomed = False                     # zoom out again at the spot
        fclick('fishingMinigameResultCloseButton', 0.2)   # a catch left for the next cast would cover the shop
        if self.slow_down and self.shop_route in (TO_SHOP, TO_SHOP_FREE):
            self.slow_down(halt)                # an imported path keeps the aura it was made with
        for trip in range(1, SHOP_TRIPS + 1):
            if not respawn(halt) or not game.align_camera(halt):
                if game.align_fails >= ALIGN_REJOIN and not halt():
                    self.rejoin = 'Collection would not open or shut %d times in a row' % game.align_fails
                    self.failsafe('%s: rejoining' % self.rejoin)
                return False
            if not walk(self.shop_route, lambda: halt() or bool(self.cut())) or not nap(0.3, halt):
                if self.cut() and not halt():
                    self.say('walk_cut why="%s"' % self.cut())
                return False
            if talked(halt) or self.closer(halt):
                again = False                       # his choices are gone after a buy: talk again
                if self.to_buy:
                    if not self.buy_now(halt):
                        return False
                    again = True
                for item in self.shop_due():
                    if again and not self.talk_again(halt, 'buy'):
                        break
                    if not self.shop_buy(halt, item):
                        return False
                    again = True
                if selling and again and not self.talk_again(halt, 'sell'):
                    selling = False
                if selling:
                    sold = sell(halt, self.sell_amount, self.say, self.sell_all, self.alive)
                    if sold is not False:          # 0 = bag was already empty
                        self.say('sell_done sell_alls=%d caught_since=%d' % (sold, self.since_sell))
                        self.since_sell = 0
                    elif halt():
                        return False
                    else:
                        self.say('WARN sell_failed retry_after=%d' % self.sell_every if self.sell_every
                                 else 'WARN sell_failed')
                        self.since_sell = 0
                break
            if halt():
                return False
            self.say('WARN flarg_no_dialogue attempt=%d/%d next=%s' % (
                trip, SHOP_TRIPS, 'walk_again' if trip < SHOP_TRIPS else 'fish_without_selling'))
            points.skip_talk(self.say)          # a talk left up eats E
            if trip == SHOP_TRIPS and selling:
                self.since_sell = 0             # retry after the next batch, not every fish
        if not nap(0.2, halt):
            return False
        if self.slow_down and self.spot_route in (TO_SPOT, TO_SPOT_FREE):
            self.slow_down(halt)                # still on after an imported path to Flarg
        walked = walk(self.spot_route, halt, on_spot)
        if not walked:
            return False
        if walked == 'arrived':
            self.say('walk_stopped why=fish_menu')
        self.at_spot = self.after_sell = True
        self.nudged = False
        if self.wait_cast:                      # the other accounts are still walking
            return True
        if not self.cast(halt):
            self.at_spot = False
            return False
        return True

    def closer(self, halt):
        """Flarg didn't answer: from a camera zoomed far out his prompt can stay away. Zoom in (not right into first person) and press E again."""
        if halt() or game.take_foreground() is None:
            return False
        for key, hold in (('i', ZOOM_OUT_S), ('o', ZOOM_TOPUP_S)):
            game.down(key)
            try:
                if not nap(hold, halt):
                    return False
            finally:
                game.up(key)
        press('e')
        ok = nap(0.3, halt) and talked(halt)
        self.say('flarg_zoomed_in answered=%s' % str(bool(ok)).lower())
        return ok

    def buy_here(self, halt):
        """Talk to Flarg again (we're beside him) and buy. False only on Stop."""
        press('e')
        if not nap(0.3, halt) or not talked(halt):
            self.say('WARN flarg_no_choices for=buy retry=next_trip')
            return not halt()
        return self.buy_now(halt)

    def buy_now(self, halt):
        """Buy what's asked for, his choices showing. False only on Stop."""
        item, amount = self.to_buy
        got = buy(halt, item, amount, self.say)
        if got is None and not halt():                      # points didn't go down: once more
            press('e')
            got = buy(halt, item, amount, self.say) if nap(0.3, halt) and talked(halt) else None
        if halt():
            return False
        self.to_buy = None              # one go per ask, bought or not
        if got is None:
            got, self.rejoin = False, 'fish points did not go down after buying %s twice' % item
            self.failsafe('%s: rejoining' % self.rejoin)
        self.bought = got
        if got is False:
            self.say('ERROR buy_failed item="%s"' % item)
        return not self.rejoin

    def talk_again(self, halt, why):
        press('e')
        if nap(0.3, halt) and talked(halt):
            return True
        if not halt():
            self.say('WARN flarg_no_choices for=%s retry=next_trip' % why)
        return False

    def shop_trip(self):
        """An auto-buy item is due: off to Flarg after this catch (at most once per RETRY_S)."""
        if not self.shop_due() or time.monotonic() - self.shop_trip_at < RETRY_S:
            return False
        self.shop_trip_at = time.monotonic()
        return True

    def shop_due(self):
        """Auto-buy items whose restock (or retry) time has come."""
        now, wants = time.monotonic(), self.shop_list()
        return [n for n in wants if self.shop_next.get(n, 0) <= now and affords(n, wants[n]) is not False]

    def shop_buy(self, halt, item):
        """One auto-buy item, his choices showing; it waits for the next restock once bought or sold out.
        False only on Stop."""
        want = self.shop_list().get(item)           # None: all there are
        got, total = None, 0
        while True:                                 # over MAX_BUY: one batch per shop visit, talking again between
            batch = None if want is None else min(want - total, MAX_BUY)
            got = buy(halt, item, batch, self.say)
            if halt():
                return False
            if type(got) is not int or got < 1:
                break
            total += got
            if want is None or total >= want or not self.talk_again(halt, 'buy'):
                break
        if total and want is not None and total < want:
            self.say('shop_auto_short item="%s" bought=%d wanted=%d' % (item, total, want))
        got = total or got
        why, left = last_buy.get('why'), last_buy.get('restock')
        wait = (left + 60 if left else 3600) if why in ('bought', 'sold_out') else \
            NO_POINTS_S if why == 'no_points' or got is None else RETRY_S     # None: pressed, the shop said no
        self.shop_next[item] = time.monotonic() + wait
        self.say('shop_auto item="%s" got=%s why=%s next_s=%d' % (item, got, why or 'failed', wait))
        return True

    def buy_trip(self, halt, item='Lucky Potion', amount=250):
        """Reset, walk to Flarg, buy (no selling, the fish count carries on), back to the spot and cast."""
        self.to_buy = (item, amount)
        self.at_spot = self.line_out = False
        try:
            return self.to_spot(halt, selling=False)
        finally:
            self.to_buy = None

    def foiled(self, halt, how):
        self.say('WARN catch_failed %s' % how)
        self.line_out = False
        return True if self.pause or self.hold else self.cast(halt)

    def step(self, halt, wait=8.0):
        """Wait up to `wait` s for a bite and land it. False if stopped."""
        if self.rejoin:                 # the app rejoins first
            return not halt()
        if not self.at_spot:
            return self.to_spot(halt)
        if (self.pause or self.hold or self.wait_cast) and not self.line_out:
            return not halt()
        if self.recast:
            if self.cast_turn and self.cast_turn(False) > 0:
                return not halt()
            self.recast = False
            fclick('fishingMinigameResultCloseButton', 0.1)
            return self.cast(halt)
        if self.side or bitten(wait, halt, self.idle):
            mine = not self.side
            clicks, self.side = self.side[0] if self.side else reel(halt), ()
            if clicks is None:
                if time.monotonic() - self.cast_at < NO_BITE_S:
                    if self.cast_at != self.unbarred:       # once per cast, not every look
                        self.unbarred = self.cast_at
                        self.say('WARN bite_no_bar peak=%d needs=%d' % (peak, cutoff(self.idle)))
                    return not halt()
                self.say('WARN bite_no_bar_timeout wait_s=%d' % NO_BITE_S)
                return self.no_bite(halt)
            landed = close_catch(halt)
            if halt() or not landed:
                return False
            self.stage = self.dry = 0
            if landed == 'failed':
                return self.foiled(halt, 'reel_clicks=%d%s' % (clicks, LAST.info() if mine and LAST else ''))
            self.lost_run = self.lost_run + 1 if landed == 'lost' else 0
            if landed == 'lost' and self.lost_run >= LOST_RUN:
                if self.lost_run == LOST_RUN:
                    self.say('WARN catch_window_unseen lost_run=%d reels_count_as_catch=true' % LOST_RUN)
                fclick('fishingMinigameResultCloseButton', 0.1)
                landed = 'caught'
            if landed == 'lost' and window_state() == 'line':
                self.say('WARN catch_window_missing reel_clicks=%d line_out=true' % clicks)
                return True                         # casting now would press Exit
            if landed == 'lost':
                self.say('WARN catch_lost reel_clicks=%d' % clicks)
                self.line_out = False
                return True if self.pause or self.hold else self.cast(halt)
            self.caught += 1
            self.since_sell += 1
            self.say('catch n=%d reel_clicks=%d%s' % (
                self.caught, clicks, ' bag=%d/%d' % (self.since_sell, self.sell_every) if self.sell_every else ''))
            if self.hold or (self.sell_every and self.since_sell >= self.sell_every) or self.shop_trip():
                self.at_spot = self.line_out = False
                return True
            if self.pause:
                self.line_out = False
                self.say('cast_paused until=sc_br')
                return True
            if not self.fish_button(halt):
                return self.no_bite(halt, 'no Fish button %d s after the catch' % FISH_BUTTON_S)
            return self.cast(halt)
        if halt():
            return False
        st = window_state()
        if st == 'failed':
            fclick('fishingMinigameResultCloseButton', 0.1)
            return self.foiled(halt, 'when=before_reel')
        if st == 'catch':                       # catch window came late
            fclick('fishingMinigameResultCloseButton', 0.1)
            self.caught += 1
            self.since_sell += 1
            self.say('catch n=%d late=true' % self.caught)
            self.line_out = False
            return True if self.pause or self.hold else self.cast(halt)
        if points.dialogue_up():                # an NPC talk covers the Fishing window
            self.say('WARN dialogue_over_fishing then=leave')
            points.leave_dialogue(skip=True)
            return not halt() if self.line_out or self.pause or self.hold else self.cast(halt)
        if st == 'fish' and nap(0.3, halt) and window_state() == 'fish':
            if self.pause or self.hold:
                self.line_out = False
                return True
            self.dry += 1
            if self.dry > DRY_CASTS:
                self.dry = 0
                return self.full_bag(None if bag_full() else 'the line would not go out %d times' % (DRY_CASTS + 1))
            self.say('WARN line_not_out dry=%d/%d' % (self.dry, DRY_CASTS))
            return self.cast(halt)
        if st is None and not self.line_out and self.no_menu(halt):     # line out: wait for the fish, no step or reset
            if getattr(self, 'nudged', False):          # once per walk: the second time, walk again
                self.say('WARN fish_menu_missing then=walk_to_spot')
                self.lost_walks = getattr(self, 'lost_walks', 0) + 1
                if self.lost_walks >= 2:                # twice off the spot: walking at the other speed
                    self.lost_walks = 0
                    vip = self.spot_route is TO_SPOT
                    self.shop_route, self.spot_route = (TO_SHOP_FREE, TO_SPOT_FREE) if vip else (TO_SHOP, TO_SPOT)
                    self.say('WARN spot_missed_twice then=%s_walks hint="check the VIP setting"' % ('no_vip' if vip else 'vip'))
                    if self.report:
                        self.report('Missed the fishing spot twice: walking at %s speed now. Check the VIP switch '
                                    '(on only if you own the VIP pass; VIP+ alone does not walk faster)'
                                    % ('normal' if vip else 'VIP'))
                self.at_spot = self.line_out = False
                return not halt()
            self.nudged = True
            self.say('WARN fish_menu_missing then=w_200ms')
            press('w', 0.2)                             # nudged off the pad: a step brings the menu back
            if not nap(0.5, halt):
                return False
            if window_state() == 'fish':
                return self.cast(halt)
            return not halt()
        if time.monotonic() - self.cast_at < NO_BITE_S:
            return not halt()
        return self.no_bite(halt)

    def no_menu(self, halt):
        """No fishing window at all on three looks in a row (a moment's blank is just a redraw)."""
        for _ in range(3):
            if window_state() is not None or not nap(0.15, halt):
                return False
        return True

    def fish_button(self, halt):
        """The Fish button back within FISH_BUTTON_S of shutting the catch window (its X pressed again if still up)."""
        st = wait_state('fish', FISH_BUTTON_S / 2, halt)
        if st in ('catch', 'failed'):
            fclick('fishingMinigameResultCloseButton', 0.1)
        if st != 'fish':
            st = wait_state('fish', FISH_BUTTON_S / 2, halt)
        return st == 'fish' or halt()

    def no_bite(self, halt, why=None):
        """Nothing bit for NO_BITE_S (or `why`): recast, walk back to the spot or sell, in turn."""
        if self.pause or self.hold:
            self.say('WARN no_bite wait_s=%d waiting_for=%s then=reel_in' % (NO_BITE_S, 'sc_br' if self.pause else 'merchant'))
            return self.reel_in(halt)
        self.stage = (self.stage + 1) % 4
        self.say('no_bite_icon stage=%d idle=%d peak=%d needs=%d' % (self.stage, self.idle, peak, cutoff(self.idle)))
        first, again = (why, why + ' again') if why else ('no bite in %d s' % NO_BITE_S, 'still no bite')
        self.failsafe({1: first + ': casting again', 3: first + ': casting again', 2: again + ': walking back to the spot',
                       0: again + ': a full bag looks like this - selling'}[self.stage],
                      send=not (why and self.stage in (1, 3)))      # a missed Fish button only recasts: log only
        fclick('fishingMinigameResultCloseButton', 0.1)
        if self.stage in (1, 3):
            if not nap(1.0, halt):
                return False
            return self.cast(halt, 0.0 if self.zoomed else None)
        self.at_spot = False
        return True
