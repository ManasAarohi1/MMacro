"""Buttons on the Macro and core and Accounts pages. Each runs on the Tk thread with (app, args)."""
import threading

import bgmode
import multi_admin
import multi_load
import multi_windows
from webui import settings
from webui.settings import CTRL, mod

COOKIE_MAX = 8192


def clip_keys_capture(app, args):
    """The tk key box: the next key combo pressed becomes the clip key."""
    if app.running:                     # would catch our own keys
        raise ValueError('Stop MMacro first, then set the clip key')
    app._set_clip_keys()
    return 'press it now'


def _alt(app, args):
    uid = args.get('user_id')
    if isinstance(uid, str):
        for a in app.alts:
            if str(a.get('user_id')) == uid:
                return a
    raise ValueError('that alt is gone')


def there(app, do, ids=()):
    """The alts play in the Background window: hand the button to that MMacro. False when they run here."""
    if not bgmode.alts_there(app):
        return False
    bgmode.alts(do, ids)
    return True


def changed(app, ids=()):
    """After a change to the saved alts: this list, and the Background window's. ids: started by hand or signed in again."""
    app._reload_alts()
    there(app, 'reload', ids)


def added(app, uid=''):
    """An account came in or signed in again. The first alt turns the mode on."""
    first = not app.alts
    changed(app, [uid] if uid else ())
    mod(app).note('multi', 'alt_signed_in alts=%d' % len(app.alts))
    if first and app.alts:
        app.multi_on.set(True)


def _job(app):
    return app.__dict__.setdefault('_web_add', {'id': 0, 'busy': False, 'error': ''})


def add_alt(app, args):
    """The cookie is never logged or sent back."""
    cookie = args.get('cookie')
    if not isinstance(cookie, str) or not cookie.strip():
        raise ValueError('paste the cookie first')
    if len(cookie) > COOKIE_MAX:
        raise ValueError('that is not a cookie, it is too long')
    m, job = mod(app), _job(app)
    if job['busy']:
        raise ValueError('still adding the last account, try again in a moment')
    job.update(id=job['id'] + 1, busy=True, error='')

    def done(got):
        job['busy'] = False
        if isinstance(got, Exception):
            job['error'] = str(got) if isinstance(got, (OSError, ValueError)) else 'could not add the account (%s)' % type(got).__name__
            return
        added(app, str(got.get('user_id')))
        app.notice('Added %s' % got.get('name'), m.GOOD)

    def run():
        try:
            got = m.multi_accounts.add(cookie)
        except Exception as e:
            got = e
        app._set(call=lambda: done(got))
    threading.Thread(target=run, daemon=True).start()
    return {'id': job['id']}


def alt_on(app, args):
    a = _alt(app, args)
    if not isinstance(args.get('on'), bool):
        raise ValueError('on is true or false')
    uid = str(a.get('user_id'))
    multi_admin.set_on(app, [uid], args['on'])
    if not args['on']:
        there(app, 'close', [uid])
    changed(app, [uid] if args['on'] else ())
    return args['on']


def alt_window(app, args):
    """Window 1 is this Windows account, window 2 the other account's window."""
    m, a, w = mod(app), _alt(app, args), args.get('window')
    if type(w) is not int or w not in (1, 2):
        raise ValueError('window is 1 or 2')
    if w == 2 and (a.get('main') or str(a.get('user_id')) == m.multi_accounts.MAIN['uid']):
        raise ValueError('this account was the main account last time, so it stays in window 1')
    a['window'] = w
    m.multi_accounts.save(app.alts)
    app._reload_alts()
    return w


def alts_split(app, args):
    """Spread the enabled alts over the windows, the set number in each."""
    import bg_split
    m = mod(app)
    per = m.game.load_settings().get('bg_per_window')
    per = max(1, min(20, per)) if type(per) is int else 4
    for a in app.alts:                              # the main stays in window 1 and counts as one of its accounts
        a['main'] = bool(a.get('main')) or str(a.get('user_id')) == m.multi_accounts.MAIN['uid']
    bg_split.split(app.alts, per)
    m.multi_accounts.save(app.alts)
    app._reload_alts()
    return per


def remove_alt(app, args):
    """Remove an alt from the list."""
    uid = str(_alt(app, args).get('user_id'))
    there(app, 'close', [uid])
    multi_admin.delete([uid])
    changed(app)
    return True


def alt_move(app, args):
    """One place earlier or later, or first: alts open in list order, and those past the limit wait."""
    a, by, ma = _alt(app, args), args.get('by'), mod(app).multi_accounts
    if by not in (-1, 1, 'first') or isinstance(by, bool):
        raise ValueError("by is -1, 1 or 'first'")
    order = ma.order(app.alts)
    i = order.index(a)
    if by == 'first':
        order.insert(0, order.pop(i))
        i = by = 0
    if not 0 <= i + by < len(order):
        return False
    order[i], order[i + by] = order[i + by], order[i]
    for x in order:                     # the order shown is the order from now on, no priorities over it
        x['priority'] = 0
    app.alts[:] = order
    ma.save(app.alts)
    changed(app)
    return True


def alt_link(app, args):
    """This alt's own server link; empty = the main's server. Saved, never sent back to the page."""
    m, a, link = mod(app), _alt(app, args), args.get('link')
    if not isinstance(link, str) or len(link) > 600 or CTRL.search(link):
        raise ValueError('that link is too long')
    link = m.game.tidy_link(link)
    if link and not m.game.deeplink(link):
        raise ValueError('that is not a Roblox game link or private server link')
    a['link'] = link
    m.multi_accounts.save(app.alts)
    changed(app)
    return bool(link)


def load_set(app, args):
    """One PC load level: its settings go through the page's checks. Low graphics last, it writes Roblox's file."""
    if args.get('level') not in multi_load.LEVELS:
        raise ValueError('normal, balanced or max')
    if args['level'] == 'normal':               # your own frame rate back now, not at the next Start
        multi_windows.fps_apply(0)
    for k, v in sorted(multi_load.apply(args['level']).items(), key=lambda kv: kv[0] == 'multi_low'):
        settings.put(app, k, v)
    return args['level']


def tile_alts(app, args):
    if bgmode.alts_there(app):
        raise ValueError('In Background Mode each alt fills the whole window, one at a time')
    app._tile_alts()
    return bool(app._alt_pids())


def merchant_fix(app, args):
    on = args.get('on')
    if not isinstance(on, bool):
        raise ValueError('needs true or false')
    try:
        return app._merchant_fix(on)
    except OSError as e:
        raise ValueError('Could not change Missing Merchants Fix: %s' % e)


ACTIONS = {
    'clip_keys_capture': clip_keys_capture,
    'add_alt': add_alt,
    'alt_on': alt_on,
    'alt_window': alt_window,
    'alts_split': alts_split,
    'remove_alt': remove_alt,
    'alt_move': alt_move,
    'load_set': load_set,
    'alt_link': alt_link,
    'tile_alts': tile_alts,
    'merchant_fix': merchant_fix,
}
