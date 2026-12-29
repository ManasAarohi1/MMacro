"""Accounts page data: one row per account with what it is doing in plain words, read every second on the Tk thread."""
import re
import time

import bgmode
import multi_admin as A
import multi_fish
import multi_load
from webui.settings import mod

NOBODY = {'id': 0, 'busy': False, 'error': ''}


def _text(n):
    return lambda v: re.sub(r'[\x00-\x1f\x7f]', ' ', v[:n]) if isinstance(v, str) else ''


def _num(v):
    return int(v) if type(v) in (int, float) and 0 <= v < 1e11 else 0


def _hex(v):
    return v if isinstance(v, str) and re.fullmatch('#[0-9a-fA-F]{6}', v) else ''


def _list(v, n):
    return v[:n] if isinstance(v, list) else []


# What the Background window's MMacro says about an alt. Another Windows account may have written it: only these, checked.
TAKE = {'running': lambda v: v is True, 'hidden': lambda v: v is True,
        'tone': lambda v: v if v in ('good', 'busy', 'bad') else 'off',
        'fix': lambda v: v if v in ('signin', 'browser', 'open', 'link', 'resume', 'close') else '',
        'say': _text(200), 'fish': _text(200), 'last': _text(120), 'biome': _text(40), 'server': _text(8), 'colour': _hex,
        'up': _num, 'restarts': _num, 'active': _num, 'afk': _num}
SAID = {'items': _text(300), 'fish': _text(600)}


def _colour(m, name):
    return m.hexcolour(m.BIOME_COLOURS.get(m.base_biome(name), 0x5b5b60))


def _state(ma, a, uid, run, closed):
    """(tone, words, fix): tone is good, busy, bad or off; fix names the button that sorts it out.
    closed: what to say of one that is closed for no reason of its own."""
    bad, off = a.get('bad') or not a.get('cookie'), not a.get('on', True)
    if off and not run:                         # turned off: not a problem to shout about
        return 'off', 'Off, and signed out by Roblox' if bad else 'Off', 'signin' if bad else ''
    if bad:
        return 'bad', 'Signed out by Roblox. Sign in again', 'signin'
    if a.get('cap'):
        return 'bad', 'Roblox may want a human check. Open the browser, finish the check, then close it', 'browser'
    if run:
        if run.get('gone'):
            return 'off', 'Disconnected. ' + closed, 'open'
        if not run.get('in', True):
            return 'busy', 'Joining', ''
        if run.get('menu') or not run.get('play'):
            return 'busy', 'On the title screen', ''
        return 'good', 'In game', ''
    if a.get('window') == 2 and a.get('away'):
        return 'off', 'Opens in the second Background window', ''
    note = ma.NOTE.get(uid)
    if note:
        left = max(0, int(note['until'] - time.time())) if note['until'] else 0
        words = note['text'] + (', trying again in %d s' % left if left else '')
        code = note['code']
        return 'bad' if code in ('retry', 'blocked', 'nolink') else 'busy' if code in ('starting', 'queued') else 'good' if code == 'main' else 'off', words, \
            {'held': 'open', 'nolink': 'link', 'paused': 'resume', 'blocked': 'close'}.get(code, '')
    return 'off', 'Waiting its turn' if ma.KEEPING else 'Closed. ' + closed, ''


def rows(app):
    m = mod(app)
    ma, now = m.multi_accounts, time.time()
    if not ma.KEEPING or ma.PAUSED:         # nobody else is watching them
        ma.look()
    closed = 'Multi Macro is off' if not m.game.load_settings().get('multi_on') else \
        'Opens at the next Start' if app.running else 'Opens on Start'
    where = {n: r for r in m.multi_scope.servers() for n in r['accounts']}
    afk, out = getattr(m.multi_tools, 'AFK_LAST', {}), []
    for a in ma.order(list(app.alts)):
        uid = str(a.get('user_id'))
        run, r, s = ma.RUN.get(uid), A.of(uid), (where.get(a.get('name')) if uid in ma.RUN else None) or {}
        tone, say, fix = _state(ma, a, uid, run, closed)
        last = ma.LAST.get(uid)
        out.append({
            'id': uid, 'name': a.get('name', ''), 'on': bool(a.get('on', True)), 'running': run is not None,
            'tone': tone, 'say': say, 'fix': fix, 'up': int(now - run['at']) if run else 0,
            'fish': multi_fish.EACH.get(a.get('name'), '') if run and multi_fish.ON else '',
            'restarts': ma.RESTARTS.get(uid, 0),
            'last': '%s, %s' % (time.strftime('%H:%M', time.localtime(last[0])), last[1]) if last else '',
            'hidden': uid in A.HIDDEN, 'link': bool(a.get('link')), 'server': (s.get('server') or '')[:8],
            'biome': m.pretty(s['biome']) if s.get('biome') else '', 'colour': _colour(m, s['biome']) if s.get('biome') else '',
            'exempt': bool(r.get('exempt')), 'group': r.get('group', ''), 'note': r.get('note', ''),
            'active': now if run and run.get('in') else r.get('active') or 0,
            'afk': afk.get(run['pid'], 0) if run else 0, 'last_once': bool(a.get('last_once')),
            'window': 2 if a.get('window') == 2 else 1})
    return out


def servers(app):
    m = mod(app)
    return [{'server': (r['server'] or '')[:8], 'accounts': ', '.join(r['accounts']),
             'biome': m.pretty(r['biome']) if r['biome'] else '', 'colour': _colour(m, r['biome']) if r['biome'] else '',
             'merchants': [[n, time.strftime('%H:%M', time.localtime(t))]
                           for n, t in sorted(r['merchants'].items(), key=lambda x: -x[1])]} for r in m.multi_scope.servers()]


def _said():
    import multi_sol
    return dict(multi_sol.SAID, fish=multi_fish.SAID['fish'])


def page(app, lent):
    """The Background window's part of this page, for its status file. lent: only the alts lent to this account."""
    m = mod(app)
    ma, left = m.multi_accounts, m.multi_launch.close_in() if app.multi_live() else None
    ids = {str(a.get('user_id')) for a in list(app.alts) if a.get('lent') or not lent}
    return {'rows': [dict({k: r[k] for k in TAKE if r[k]}, id=r['id']) for r in rows(app) if r['id'] in ids],
            'servers': servers(app), 'paused': ma.PAUSED, 'watched': ma.KEEPING, 'close_in': left, 'said': _said()}


def _there(app):
    """[page() of each Background window], the first window first. Empty when the alts run here."""
    if not bgmode.alts_there(app):
        return []
    st = bgmode.statuses()
    got = [st.get(t, {}).get('acc') for t in bgmode.targets(mod(app).game.load_settings())]
    return [g if isinstance(g, dict) else {} for g in got]


def said(app):
    """The last fishing and item lines, from where the alts run."""
    there = [g.get('said') for g in _there(app)]
    if not there:
        return _said()
    return {k: next((f(g[k]) for g in there if isinstance(g, dict) and g.get(k)), '') for k, f in SAID.items()}


def _merge(mine, there):
    """(rows, servers, paused, watched, close_in) from the Background windows, over this MMacro's own rows."""
    for i, g in enumerate(there):
        got = {r['id']: r for r in _list(g.get('rows'), 300) if isinstance(r, dict) and isinstance(r.get('id'), str)}
        for r in mine:
            if r['id'] in got and (not i or r['window'] == 2 and not r['running']):     # window 2 speaks for its own alts only
                r.update({k: f(got[r['id']].get(k)) for k, f in TAKE.items()})
    where = [
        {'server': _text(8)(s.get('server')), 'accounts': _text(400)(s.get('accounts')), 'biome': _text(40)(s.get('biome')),
         'colour': _hex(s.get('colour')), 'merchants': [[_text(20)(x) for x in p] for p in _list(s.get('merchants'), 10)
                                                        if isinstance(p, list) and len(p) == 2]}
        for g in there for s in _list(g.get('servers'), 40) if isinstance(s, dict)]
    g = there[0]
    return (mine, where, g.get('paused') is True, g.get('watched') is True,
            None if g.get('close_in') is None else _num(g['close_in']))


def live(app):
    m = mod(app)
    ma, cfg = m.multi_accounts, m.game.load_settings()
    left = m.multi_launch.close_in(cfg) if app.multi_live() else None
    got, there = (rows(app), servers(app), ma.PAUSED, ma.KEEPING, left), _there(app)
    if there:
        got = _merge(got[0], there)
    return {'acc_rows': got[0], 'acc_servers': got[1], 'acc_add': dict(getattr(app, '_web_add', NOBODY)),
            'acc_paused': got[2], 'acc_watched': got[3], 'acc_close_in': None if got[4] is None else max(0, int(got[4])),
            'acc_load': multi_load.level(cfg), 'acc_backups': A.backups()[:12], 'merchant_fix': m.multi_tools.merchant_fix_on(),
            'acc_there': bool(there), 'acc_windows': all(cfg.get(k) is True for k in ('bg_on', 'bg_second_on', 'bg_second_multi'))}
