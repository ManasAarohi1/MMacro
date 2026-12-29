# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account launch (from M.J.JARAM): close timer, pause, close all Roblox, orphan cleanup.
Launch order and checks live in multi_accounts.keep()."""
import os
import sys
import time

import psutil

import game
import multi_accounts as ma

STARTED = [0.0]          # when this run's alts started: the close timer counts from it


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    STARTED[0] = time.time()
    return [(closer, (app, halt, say))]


def close_in(cfg=None):
    """Seconds until the alts close (multi_close_h), or None when off or not running."""
    h = float((cfg or game.load_settings()).get('multi_close_h') or 0)
    return None if not h or not STARTED[0] else STARTED[0] + h * 3600 - time.time()


def post(app, title, text, ping=''):
    m = sys.modules[type(app).__module__]
    m.post_event(app.url, title, text, m.EMBED_BAD, 'Accounts', ping=m.mention(ping))


def closer(app, halt, say):
    """Closes every alt after multi_close_h hours and pauses them, with a warning multi_close_warn_min before."""
    warned = False
    while not halt.wait(10):
        cfg = game.load_settings()
        left = close_in(cfg)
        if left is None:
            warned = False
            continue
        warn = float(cfg.get('multi_close_warn_min') or 0) * 60
        if not warned and warn and 0 < left <= warn:
            warned = True
            say('alts_close_warning in_s=%d' % left)
            post(app, 'Alts close soon', 'Alts close in %d min' % max(1, round(left / 60)), cfg.get('multi_close_ping', ''))
        if left <= 0:
            ma.set_paused(True)
            n = close_alts()
            say('alts_closed n=%d after_h=%g' % (n, float(cfg['multi_close_h'])))
            post(app, 'Alts closed', '%d alt%s closed after %g h. Press Resume on the Accounts page to open them '
                                     'again'
                 % (n, '' if n == 1 else 's', float(cfg['multi_close_h'])), cfg.get('multi_close_ping', ''))
            return


def close_alts():
    """Close every alt client this macro runs. Returns how many."""
    n = 0
    ma.CLOSES += 1
    for uid in list(ma.RUN):
        n += 1
        ma.kill(uid)
    return n


def _clients():
    for p in psutil.process_iter(['name', 'pid']):
        try:
            if (p.info['name'] or '').lower() in game.CLIENT_EXES and p.pid != os.getpid() and game.mine(p.pid) \
                    and not game.studio_helper(p):
                yield p
        except psutil.Error:
            continue


def close_all():
    """Every Roblox client in this Windows session, main too (only Roblox exes, never this app). Alts paused."""
    ma.set_paused(True)
    clients, n = list(_clients()), 0
    close_alts()
    for p in clients:
        try:
            p.kill()
            n += 1
        except psutil.Error:
            pass
    return n


def orphans():
    """Alt clients this macro opened that it no longer tracks (left by a crash or a failed close)."""
    if ma._launching.locked():
        return []               # one being launched is not in RUN yet
    live = {r['pid'] for r in list(ma.RUN.values()) if game._same_client(r)}
    out = []
    for p in _clients():
        try:
            if p.info['name'].lower() == ma.PLAYER and p.pid not in live and \
                    'browsertrackerid:' + ma.MARK in ' '.join(p.cmdline()):
                out.append(p)
        except psutil.Error:
            continue
    return out


def kill_orphans():
    n = 0
    for p in orphans():
        try:
            p.kill()
            n += 1
        except psutil.Error:
            pass
    return n
