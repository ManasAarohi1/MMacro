"""Fischl's daily shop: open it, look at every card the player can buy, buy all but the skipped ones."""
import difflib
import re
import time

import cv2

import game
import labels
import merchant
import points

ITEMS = ('Lucky Potion', 'Lucky Potion L', 'Lucky Potion XL', 'Fortune Potion I', 'Fortune Potion II',
         'Fortune Potion III', 'Speed Potion', 'Speed Potion L', 'Speed Potion XL', 'Haste Potion I', 'Haste Potion II',
         'Haste Potion III', 'Mixed Potion', 'Rage Potion', 'Diver Potion', 'Jewelry Potion', 'Zombie Potion',
         'Godly Potion (Zeus)', 'Godly Potion (Hades)', 'Godly Potion (Poseidon)', 'Potion of Bound', 'Heavenly Potion',
         'Godlike Potion', 'Oblivion Potion', 'Strange Potion I', 'Strange Potion II', 'Warp Potion', "Stella's Candle",
         'Portable Device', 'Rune of Eclipse')
REVEAL_S = 1.5  # a hidden card flips open
BUY_S = 2.0     # the shop answers a buy
READS = 3       # tries at a card's name


def card_spot(i):
    """The card's empty left edge: a hidden card flips open there, an open one ignores it."""
    b = points.box('dailyShopCard[%d]' % i)
    return None if b is None else (round(b[0] + 0.06 * (b[2] - b[0])), round(b[1] + 0.45 * (b[3] - b[1])))


def read_card(i):
    """The card's name as read, without its '[x15]' count."""
    img = points.grab('dailyShopCardName[%d]' % i)
    lines = [] if img is None or img.size == 0 else merchant.read_lines(cv2.copyMakeBorder(
        cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), 16, 16, 16, 16, cv2.BORDER_REPLICATE))
    return re.sub(r'\s*\[.*$', '', ' '.join(lines)).strip()


def listed(seen, names):
    """The entry of `names` the card shows, or None; look-alikes ('Lucky Potion L' for 'Lucky Potion') don't count."""
    if not seen or not names:
        return None
    item = merchant.identify(seen, list(names) + [n for n in ITEMS + tuple(merchant.KNOWN_ITEMS) if n not in names])
    return item if item in names else None


def close(a, b):
    a, b = merchant.clean(a).replace(' ', ''), merchant.clean(b).replace(' ', '')
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def could_be(seen):
    """The shop items the whole read could be: one, all of I/II/III when the numeral was lost, or none when the
    read is unclear or carries more than one name."""
    item = listed(seen, ITEMS + tuple(merchant.KNOWN_ITEMS))
    if item:
        return [item] if item in ITEMS and close(seen, item) else []     # not sold here: a misread
    base = re.sub(r'[\s!|1Il]+$', '', seen)
    return [n for n in ITEMS if re.search(r' I+$', n) and close(base, re.sub(r' I+$', '', n))]


def looks(i, names):
    """How much the card's name looks like each of `names` in the game's own font (0 to 1)."""
    img = points.grab('dailyShopCardName[%d]' % i)
    if img is None or img.size == 0:
        return {n: 0.0 for n in names}
    w, h = 0.95 * img.shape[1], 0.7 * img.shape[0]          # the name fills most of its strip
    return {n: labels.find(img, n, labels.sizes(n, w, h))[0] for n in names}


def skipped(i, maybe, skip):
    """The skipped item the card looks more like than what was read, or None. Look-alikes ('Lucky Potion' and
    'Lucky Potion L') are left to the read: one is inside the other, so their looks tie."""
    rivals = [n for n in skip if n in ITEMS and not any(m.startswith(n) or n.startswith(m) for m in maybe)]
    if not rivals:
        return None
    v = looks(i, maybe + rivals)
    top = max(rivals, key=v.get)
    return top if v[top] >= max(v[m] for m in maybe) else None


def restock_left():
    """Seconds until the shop changes, from its HH:MM:SS timer, or None."""
    t = ''.join(merchant.read_lines(points.grab('dailyShopTimer'))).replace('o', '0').replace('O', '0')
    m = re.search(r'(\d{1,2})\D*(\d{2})\D*(\d{2})', t)
    return None if not m else int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))


def shop_up():
    return any('daily' in t.lower() for t in merchant.read_lines(points.grab('dailyShopTitle')))


def cards(vip, vip_plus):
    """(page, card) pairs to look at: pages 1-2 are free, page 3 is VIP on the left and VIP+ on the other two.
    A locked card is never clicked (its lock opens a Robux prompt)."""
    page3 = [1] * vip + [2, 3] * vip_plus
    return [(p, i) for p in (1, 2) for i in (1, 2, 3)] + [(3, i) for i in page3]


def shop(skip, pay_points, halt, say=print, vip=False, vip_plus=False):
    """Standing by Fischl: open his shop and buy every card but the `skip` ones, with Points for the `pay_points`
    ones and Coins for the rest. (names bought, seconds till it changes or None), or None if it never opened."""
    if not merchant.open_shop(halt, say) and not shop_up():
        say('WARN daily_shop_open_failed')
        return None
    if not merchant.nap(1.0, halt) or not shop_up():
        say('WARN daily_shop_not_seen')
        points.leave_dialogue(skip=True)
        return None
    bought, left = [], restock_left()
    say('daily_shop_restock_s=%s' % left)
    try:
        for n in range(5):      # it opens on the page it was left on, and a click can be lost: go back until Prev is gone
            if n >= 2 and not merchant.lit('dailyShopPrevPage'):
                break
            points.click('dailyShopPrevPage', 1.0)
        on = 1
        for page, i in cards(vip, vip_plus):
            while on < page:
                points.click('dailyShopNextPage', 1.0)
                on += 1
            at = card_spot(i)
            if halt() or at is None:
                return bought, left
            merchant.press(at, game.LIMIT)
            time.sleep(REVEAL_S)
            for _ in range(READS):                         # unclear or numeral lost: a fresh look
                seen = read_card(i)
                maybe = could_be(seen)
                if len(maybe) == 1:
                    break
                time.sleep(0.3)
            if len(maybe) > 1:                              # I, II or III lost: the longest that fits the look
                v = looks(i, maybe)
                maybe = [max((n for n in maybe if v[n] >= max(v.values()) - 0.02), key=len)]
            buy = bool(maybe) and not set(maybe) & set(skip)    # an unclear card is never bought
            seems = buy and skipped(i, maybe, skip)             # misread as another item: looks like a skipped one
            buy = buy and not seems
            pay = 'Points' if maybe and set(maybe) <= set(pay_points) else 'Coins'
            say('daily_shop_card page=%d card=%d read="%s" looks_like="%s" buy=%s pay=%s'
                % (page, i, seen.replace('"', "'"), seems or '', 'true' if buy else 'false', pay))
            if buy and points.click('dailyShopCard%s[%d]' % (pay, i), BUY_S):
                bought.append(maybe[0])
    finally:
        points.click('dailyShopCloseButton', 0.5)
        points.leave_dialogue(skip=True)
    return bought, left
