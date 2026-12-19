"""Macro, core and Accounts page data, read every second on the Tk thread."""
import time

from webui.settings import mod


def _colour(m, name):
    return m.hexcolour(m.BIOME_COLOURS.get(m.base_biome(name), 0x5b5b60))


def _accounts(app, m):
    rows = m.multi_scope.servers()
    where = {n: r for r in rows for n in r['accounts']}
    alts = []
    for a in app.alts:
        s = where.get(a.get('name')) or {}
        uid = str(a.get('user_id'))
        run = m.multi_accounts.RUN.get(uid)
        alts.append({'id': uid, 'name': a.get('name', ''), 'on': bool(a.get('on', True)),
                     'running': run is not None, 'server': (s.get('server') or '')[:8],
                     'up': int(time.time() - run['at']) if run else 0,
                     'restarts': m.multi_accounts.RESTARTS.get(uid, 0), 'link': bool(a.get('link')),
                     'biome': m.pretty(s['biome']) if s.get('biome') else '',
                     'colour': _colour(m, s['biome']) if s.get('biome') else ''})
    servers = [{'server': (r['server'] or '')[:8], 'accounts': ', '.join(r['accounts']),
                'biome': m.pretty(r['biome']) if r['biome'] else '',
                'colour': _colour(m, r['biome']) if r['biome'] else '',
                'merchants': [['Sinister S.' if n == 'Boss' else n, time.strftime('%H:%M', time.localtime(t))]
                              for n, t in sorted(r['merchants'].items(), key=lambda x: -x[1])]} for r in rows]
    return alts, servers


def live(app):
    m = mod(app)
    alts, servers = _accounts(app, m) if app.multi_on.get() else (None, None)
    return {
        'clip_capturing': bool(getattr(app, '_capturing', False)),
        'clip_big': [q for q, h in m.clipper.HEIGHTS.items() if h > 1080],
        'equip_hint': app.equip_hint.cget('text'),
        'equip_bad': app.equip_hint.cget('fg') == m.BAD,
        'alt_add': dict(getattr(app, '_web_add', {'id': 0, 'busy': False, 'error': ''})),
        'alts': alts,
        'servers': servers,
        'merchant_fix': m.multi_tools.merchant_fix_on() if app.multi_on.get() else None,
    }
