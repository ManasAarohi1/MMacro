# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Multi-account web: sign in with a browser, block lists, private server links.
Talks only to roblox.com, each account with its own cookie."""
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter

import game
import multi_accounts

HERE = os.path.dirname(os.path.abspath(__file__))
PLACE = '15532962292'
NAME = '.ROBLOSECURITY'
LOGIN = 'https://www.roblox.com/login'
HOME = 'https://www.roblox.com/home'
NAMES = 'https://users.roblox.com/v1/usernames/users'
BLOCK = 'https://apis.roblox.com/user-blocking-api/v1/users/%s/%s'
SERVERS = 'https://games.roblox.com/v1/games/%s/private-servers?limit=25&excludeFriendServers=true'
VIP = 'https://games.roblox.com/v1/vip-servers/%s'
UNIVERSE = 'https://apis.roblox.com/universes/v1/places/%s/universe'
CREATE = 'https://games.roblox.com/v1/games/vip-servers/%s'
PACE_S = 1.5            # seconds between calls on one account
NAMES_MAX = 100
_CSRF = {}              # user_id -> last token Roblox handed back


def jobs(app, halt, say):
    """Thread bodies to run next to the alts: [(target, args)]. halt is a threading.Event."""
    return []


def _api(acct, url, body=None, wait=time.sleep):
    """(status, json) as this account. Redoes a 403 with the token it hands back, waits out 429s.
    A cookie Roblox rotates lands in acct['cookie']."""
    uid = acct.get('user_id')
    for _ in range(4):
        status, head, data, acct['cookie'] = multi_accounts._http(url, acct['cookie'], body, _CSRF.get(uid, ''))
        token = head.get('x-csrf-token')
        if status == 403 and token and token != _CSRF.get(uid):
            _CSRF[uid] = token
            continue
        if status != 429:
            break
        try:
            wait(min(60.0, float(head.get('retry-after') or 10)))
        except ValueError:
            wait(10)
    return status, data


def _errors(data):
    err = (data.get('errors') or [{}])[0] if isinstance(data, dict) else {}
    return err if isinstance(err, dict) else {}


def _why(data):
    msg = str(_errors(data).get('message') or '')[:80]
    return ': ' + msg if msg else ''


# ------------------------------------------------------------------ block lists

def parse_names(text):
    """Usernames and user ids from a pasted list: commas, spaces or lines."""
    out = []
    for w in re.split(r'[\s,;]+', text or ''):
        if w and w not in out:
            out.append(w)
    return out[:NAMES_MAX]


def user_ids(acct, names):
    """Returns (user ids, names not found)."""
    ids = [n for n in names if n.isdigit()]
    words = [n for n in names if not n.isdigit()]
    ok = [w for w in words if re.fullmatch(r'\w{3,20}', w)]
    found = {}
    if ok:
        _, data = _api(acct, NAMES, {'usernames': ok, 'excludeBannedUsers': False})
        rows = data.get('data') if isinstance(data, dict) else None
        found = {str(r.get('requestedUsername', '')).lower(): str(r['id']) for r in rows or [] if isinstance(r, dict) and r.get('id')}
    return ids + [found[w.lower()] for w in ok if w.lower() in found], [w for w in words if w.lower() not in found]


def _result(status, data, unblock):
    if status in (200, 204):
        return 'unblocked' if unblock else 'blocked'
    err = _errors(data)
    msg = str(err.get('message') or '').lower()
    if status == 409 or (status == 404 and unblock) or (status == 400 and (
            err.get('code') == (4 if unblock else 1) or 'already' in msg or 'not blocked' in msg)):
        return 'already'
    if status == 401:
        return 'signed out'
    return 'did not work (HTTP %s)%s' % (status, _why(data))


def block_all(accounts, names, unblock, say, wait=time.sleep):
    """Block (or unblock) every name on every account, one call at a time."""
    ids, missing = user_ids(accounts[0], names)
    if missing:
        say('Not found: ' + ', '.join(missing))
    if not ids:
        say('No players to %s' % ('unblock' if unblock else 'block'))
        return
    for a in accounts:
        tally = Counter()
        for uid in ids:
            if uid == str(a.get('user_id')):
                continue
            wait(PACE_S)
            got = _result(*_api(a, BLOCK % (uid, 'unblock-user' if unblock else 'block-user'), {}, wait), unblock)
            tally[got] += 1
            if got == 'signed out':
                break
        say('%s: %s' % (a.get('name'), ', '.join('%d %s' % (n, k) for k, n in tally.items()) or 'nothing to do'))


# ------------------------------------------------------------------ private server links

def link_of(data):
    """A launchable link from a private server's details, or ''."""
    if not isinstance(data, dict):
        return ''
    code = str(data.get('joinCode') or '')
    if re.fullmatch(r'[A-Za-z0-9]+', code):
        return 'https://www.roblox.com/games/%s/-?privateServerLinkCode=%s' % (PLACE, code)
    link = game.tidy_link(str(data.get('link') or ''))
    return link if game.deeplink(link) else ''


def server_link(acct, price=None, wait=time.sleep):
    """Returns (link or '', status). Makes a server only if price is given: the user agreed to it."""
    status, data = _api(acct, SERVERS % PLACE, wait=wait)
    if status == 401:
        return '', 'signed out'
    if status != 200 or not isinstance(data, dict):
        return '', 'could not look it up (HTTP %s)' % status
    uid = str(acct.get('user_id'))
    own = [s for s in data.get('data') or [] if isinstance(s, dict) and s.get('vipServerId')
           and str((s.get('owner') or {}).get('id', uid)) == uid]
    sid, made = (own[0]['vipServerId'], '') if own else (None, 'made a private server, ')
    if not sid:
        if price is None:
            return '', 'it has no private server'
        wait(PACE_S)
        status, data = _api(acct, UNIVERSE % PLACE, wait=wait)
        uni = data.get('universeId') if isinstance(data, dict) else None
        if not uni:
            return '', 'could not look up the game (HTTP %s)' % status
        wait(PACE_S)
        status, data = _api(acct, CREATE % uni, {'name': str(acct.get('name') or 'MMacro')[:50], 'expectedPrice': int(price)}, wait)
        sid = (data.get('vipServerId') or data.get('id')) if isinstance(data, dict) else None
        if status not in (200, 201) or not sid:
            return '', 'could not make one (HTTP %s)%s' % (status, _why(data))
    wait(PACE_S)
    status, data = _api(acct, VIP % sid, wait=wait)
    if status != 200:
        return '', made + 'could not get its link (HTTP %s)' % status
    if isinstance(data, dict) and data.get('active') is False:
        return '', made + 'its private server is turned off'
    link = link_of(data)
    return link, made + ('link saved' if link else 'it has no link yet. Make one on its private server page on '
                                                   'Roblox')


def grab_links(accounts, price, say, wait=time.sleep):
    """Each alt without its own link gets its private server's link in acct['link']."""
    for a in accounts:
        if a.get('link'):
            say('%s: already has a link' % a.get('name'))
            continue
        link, said = server_link(a, price, wait)
        if link:
            a['link'] = link
        say('%s: %s' % (a.get('name'), said))


# ------------------------------------------------------------------ browser windows (own process)

def _command():
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--web-browser']
    exe = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    return [exe if os.path.isfile(exe) else sys.executable, '-m', 'multi_web']


def browser(job, on_cookie):
    """Roblox in a pywebview window. job = {url, title, cookie?}, sent over a pipe, never in the command line.
    on_cookie(value) for each new sign-in the window gets. Returns the exit code (3 = no WebView2)."""
    p = subprocess.Popen(_command(), cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    with p.stdin:
        p.stdin.write((json.dumps(job) + '\n').encode())
    for line in p.stdout:
        value = multi_accounts.clean_cookie(line.decode('ascii', 'ignore'))
        if value:
            on_cookie(value)
    return p.wait()


def browser_main():
    """The window process. Prints the sign-in cookie whenever it changes; with no cookie given
    (sign-in), it closes once Roblox signs the user in."""
    import webview
    from webview.platforms import winforms
    if winforms.renderer != 'edgechromium' or sys.stdout is None:
        sys.exit(3)
    job = json.loads(sys.stdin.readline() or '{}')
    window = webview.create_window(job.get('title') or 'Roblox', html='<body style="background:#141415"></body>',
                                   width=1100, height=760, background_color='#141415')

    def run():
        window.events.loaded.wait()
        if job.get('cookie'):
            from System import Func, Type

            def put():           # WebView2's own store: the only way to set an httpOnly cookie
                cm = window.native.browser.webview.CoreWebView2.CookieManager
                c = cm.CreateCookie(NAME, job['cookie'], '.roblox.com', '/')
                c.IsHttpOnly = c.IsSecure = True
                cm.AddOrUpdateCookie(c)
            window.native.Invoke(Func[Type](put))
        window.load_url(job['url'])
        last = job.get('cookie') or ''
        while True:
            time.sleep(2)
            try:
                got = next((c[NAME].value for c in window.get_cookies() if NAME in c), '')
            except Exception:
                return           # window closed
            if got and got != last:
                last = got
                print(got, flush=True)
                if not job.get('cookie'):
                    window.destroy()
                    return

    webview.start(run, gui='edgechromium', private_mode=True)
    os._exit(0)                  # run() can wait on a cookie read the closed window never answers


if __name__ == '__main__':
    browser_main()
