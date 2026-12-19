"""Buttons on the Macro and core and Accounts pages. Each runs on the Tk thread with (app, args)."""
import threading

from webui.settings import CTRL, mod

COOKIE_MAX = 8192


def clip_keys_capture(app, args):
    """The tk key box: the next key combo pressed becomes the clip key."""
    if app.running:                     # would catch our own keys
        raise ValueError('Stop the macro first, then set the clip key')
    app._set_clip_keys()
    return 'press it now'


def _alt(app, args):
    uid = args.get('user_id')
    if isinstance(uid, str):
        for a in app.alts:
            if str(a.get('user_id')) == uid:
                return a
    raise ValueError('no such alt')


def _job(app):
    return app.__dict__.setdefault('_web_add', {'id': 0, 'busy': False, 'error': ''})


def add_alt(app, args):
    """The cookie is never logged or sent back."""
    cookie = args.get('cookie')
    if not isinstance(cookie, str) or not cookie.strip():
        raise ValueError('paste the cookie first')
    if len(cookie) > COOKIE_MAX:
        raise ValueError('that is too long for a cookie')
    m, job = mod(app), _job(app)
    if job['busy']:
        raise ValueError('still adding the last one')
    job.update(id=job['id'] + 1, busy=True, error='')

    def done(got):
        job['busy'] = False
        if isinstance(got, Exception):
            job['error'] = str(got) if isinstance(got, (OSError, ValueError)) else 'could not add it (%s)' % type(got).__name__
            return
        app._reload_alts()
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
    app._alt_on(a, args['on'])
    app._reload_alts()
    return args['on']


def alt_window(app, args):
    """Window 1 is this Windows account, window 2 the other account's window."""
    m, a, w = mod(app), _alt(app, args), args.get('window')
    if type(w) is not int or w not in (1, 2):
        raise ValueError('window is 1 or 2')
    if w == 2 and (a.get('main') or str(a.get('user_id')) == m.multi_accounts.MAIN['uid']):
        raise ValueError('your main account stays in window 1')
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
    mod(app).multi_accounts.remove(_alt(app, args).get('user_id'))
    app._reload_alts()
    return True


def alt_up(app, args):
    """One place earlier: alts start in list order, and with Spares the last ones wait."""
    a = _alt(app, args)
    i = app.alts.index(a)
    if i:
        order = list(app.alts)
        order[i - 1], order[i] = order[i], order[i - 1]
        mod(app).multi_accounts.save(order)
        app._reload_alts()
    return i > 0


def alt_link(app, args):
    """This alt's own server link; empty = the main's server. Saved, never sent back to the page."""
    m, a, link = mod(app), _alt(app, args), args.get('link')
    if not isinstance(link, str) or len(link) > 600 or CTRL.search(link):
        raise ValueError('needs a link up to 600 characters')
    link = m.game.tidy_link(link)
    if link and not m.game.deeplink(link):
        raise ValueError('not a Roblox game or private server link')
    a['link'] = link
    m.multi_accounts.save(app.alts)
    app._reload_alts()
    return bool(link)


def import_alts(app, args):
    app._import_alts()                  # its own thread; the result comes back as a notice
    return 'started'


def tile_alts(app, args):
    app._tile_alts()
    return bool(app._alt_pids())


def merchant_fix(app, args):
    on = args.get('on')
    if not isinstance(on, bool):
        raise ValueError('needs true or false')
    try:
        return app._merchant_fix(on)
    except OSError as e:
        raise ValueError('Merchant fix not changed: %s' % e)


ACTIONS = {
    'clip_keys_capture': clip_keys_capture,
    'add_alt': add_alt,
    'alt_on': alt_on,
    'alt_window': alt_window,
    'alts_split': alts_split,
    'remove_alt': remove_alt,
    'alt_up': alt_up,
    'alt_link': alt_link,
    'import_alts': import_alts,
    'tile_alts': tile_alts,
    'merchant_fix': merchant_fix,
}
