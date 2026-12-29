"""Accounts page buttons for multi_web. Each runs on the Tk thread with (app, args)."""
import threading

import bgmode
import multi_accounts
import multi_web as mw
from webui import live_accounts, settings
from webui.actions_macro import added, changed

TEXT_MAX = 4000
PRICE_MAX = 10000


def job(app):
    return app.__dict__.setdefault('_web_job', {'busy': False, 'what': '', 'lines': []})


def keep(app, accounts):
    """Tk thread: rotated cookies and new links (only where there was none) go into the saved alts.
    was: the sign-in the job started with. One changed elsewhere meanwhile is newer and stays."""
    new = {str(a.get('user_id')): a for a in accounts}
    new_ones = False
    for a in app.alts:
        n = new.get(str(a.get('user_id')))
        if n and n.get('cookie') and n['cookie'] != a.get('cookie') and n.get('was', a.get('cookie')) == a.get('cookie'):
            a['cookie'] = n['cookie']
            new_ones = True
        if n and n.get('link') and not a.get('link'):
            a['link'] = n['link']
            new_ones = True
    if new_ones:
        multi_accounts.save(app.alts)
    changed(app)


def _start(app, what, work, need_alts=True):
    """work(accounts, say) on its own thread with copies of the alts; one run at a time."""
    j = job(app)
    if j['busy']:
        raise ValueError('finish or close the other sign-in window first' if j['what'] == 'sign-in' else 'still busy with %s' % j['what'])
    app._reload_alts()
    accounts = [dict(a, was=a['cookie']) for a in app.alts if a.get('cookie')]
    if need_alts and not accounts:
        raise ValueError('add an alt first')
    j.update(busy=True, what=what, lines=[])

    def say(line):
        j['lines'] = (j['lines'] + [line])[-80:]

    def run():
        try:
            work(accounts, say)
        except Exception as e:      # Roblox answers never carry the cookie
            say('Stopped because of a problem: %s' % (e if isinstance(e, (OSError, ValueError)) else type(e).__name__))

        def done():
            j['busy'] = False
            if what == 'sign-in' and j['lines']:        # the page may show another part by now
                m, ok = settings.mod(app), j['lines'][-1].startswith(('Added', 'Signed in'))
                app.notice(j['lines'][-1], m.GOOD if ok else m.BAD, 5000 if ok else 8000)
            keep(app, accounts)
        app._set(call=done)
    threading.Thread(target=run, daemon=True).start()
    return what


def _closed(code):
    if code == 3:
        return 'The browser window needs Microsoft Edge WebView2. Use Cookie Sign-In instead'
    return 'The window closed before the sign-in was finished' if code == 0 else 'The window did not open (code %s). Use Cookie Sign-In instead' % code


def login(app, args):
    """Roblox's own sign-in page; the user signs in there. Nothing typed is read or kept.
    user_id: sign in to that alt again, no other account."""
    uid = args.get('user_id')
    alt = next((a for a in app.alts if isinstance(uid, str) and str(a.get('user_id')) == uid), None)
    if uid is not None and not alt:
        raise ValueError('that alt is gone')

    there_now = bgmode.alts_there(app)      # window 2 got its sign-ins at Start

    def work(accounts, say):
        accounts.clear()                # old copies: they must not go back over the new sign-in
        got = []
        code = mw.browser({'url': mw.LOGIN, 'title': 'Sign in to %s' % (alt['name'] if alt else 'an alt')}, got.append)
        if not got:
            say(_closed(code))
            return
        if alt:
            who, name = multi_accounts.whoami(got[0])
            if who != uid:
                raise ValueError('signed in to %s, not %s. Try again with the right account' % (name, alt['name']))
        a = multi_accounts.add(got[0])
        app._set(call=lambda: added(app, a['user_id']))
        say('%s %s' % ('Signed in to' if alt else 'Added', a['name'])
            + ('. It opens when you press Start again' if alt and alt.get('window') == 2 and there_now else ''))
    return _start(app, 'sign-in', work, need_alts=False)


def open_browser(app, args):
    uid = args.get('user_id')
    acct = next((dict(a) for a in app.alts if isinstance(uid, str) and str(a.get('user_id')) == uid and a.get('cookie')), None)
    if not acct:
        raise ValueError('that alt is gone')
    m = settings.mod(app)
    flagged = any(r['id'] == uid and r['fix'] in ('browser', 'signin') for r in live_accounts.live(app)['acc_rows'])

    def rotated(cookie):            # only a sign-in that is still this alt
        try:
            same = multi_accounts.whoami(cookie)[0] == uid
        except (OSError, ValueError):
            same = False
        if same:
            acct['cookie'] = cookie
            app._set(call=lambda: keep(app, [{'user_id': uid, 'cookie': cookie}]))

    def run():
        code = mw.browser({'url': mw.HOME, 'title': 'Roblox - %s' % acct['name'], 'cookie': acct['cookie']}, rotated)
        if not code and flagged:                    # looked at by hand: worth another try
            app._set(call=lambda: (multi_accounts.clear_flags(uid, app.alts), changed(app, [uid])))
        if code:
            app._set(call=lambda: app.notice(_closed(code), m.BAD, 5000))
    threading.Thread(target=run, daemon=True).start()
    return acct['name']


def block(app, args):
    text, unblock = args.get('names'), args.get('unblock')
    if not isinstance(text, str) or len(text) > TEXT_MAX or not isinstance(unblock, bool):
        raise ValueError('type some players first')
    names = mw.parse_names(text)
    if not names:
        raise ValueError('type some usernames or user IDs first')
    return _start(app, 'unblocking' if unblock else 'blocking', lambda acc, say: mw.block_all(acc, names, unblock, say))


def links(app, args):
    """Finds each alt's own private server. Makes one only with create=True and the price the page showed."""
    create, price = args.get('create'), args.get('price')
    if create is True:
        if not isinstance(price, int) or isinstance(price, bool) or not 0 <= price <= PRICE_MAX:
            raise ValueError('the price must be a whole number of Robux')
    else:
        price = None
    return _start(app, 'private servers', lambda acc, say: mw.grab_links(acc, price, say))


ACTIONS = {'web_login': login, 'web_browser': open_browser, 'web_block': block, 'web_links': links}
