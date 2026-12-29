"""Dashboard and shell data, read every second on the Tk thread."""
import collections
import itertools
import os
import time

import bgmode
import multi_hooks

from webui import dialogs
from webui.settings import mod

_history = {'key': None, 'rows': []}


def _recent(app, n=7):
    """Last biomes logged, newest first; the file is re-read only when it changes."""
    m = mod(app)
    try:
        st = os.stat(m.game.HISTORY_FILE)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key != _history['key']:
        _history['key'], _history['rows'] = key, app.history()[-n:][::-1]
    out = []
    for ts, name in _history['rows']:
        try:
            at = time.strftime('%H:%M', time.localtime(ts))
        except (ValueError, OSError, OverflowError):
            at = ''
        out.append({'name': m.pretty(name), 'colour': m.hexcolour(m.BIOME_COLOURS[name]), 'at': at})
    return out


_note_ids = itertools.count(1)


def push(app, text, kind='', ms=2200):
    """A toast on the page only."""
    if not hasattr(app, '_web_notices'):
        _watch_notices(app)
    app._web_notices.append({'id': next(_note_ids), 'text': str(text), 'kind': kind, 'ms': ms})


def _watch_notices(app):
    """Notices (toasts over Roblox) also go to the page."""
    m = mod(app)
    app._web_notices = collections.deque(maxlen=8)
    shown, kinds = app.notice, {m.BAD: 'bad', m.GOOD: 'good'}

    def notice(text, colour=m.TEXT, ms=2200):
        push(app, text, kinds.get(colour, ''), ms)
        return shown(text, colour, ms)
    app.notice = notice


def _alts(app, m):
    there = bgmode.alts_there(app)
    return sum(s['alts'] for s in bgmode.statuses().values() if type(s.get('alts')) is int) if there else len(m.multi_accounts.RUN)


def live(app):
    m = mod(app)
    if not hasattr(app, '_web_notices'):
        _watch_notices(app)
    running = bool(app.running)
    name = m.base_biome(app.biome_now) if running else ''
    phase = (app.phase_text or 'Running') if running else (app.phase_text if app.updating else '')   # update download
    return {
        'version': m.VERSION,
        'running': running,
        'stopping': running and bool(m.game.ABORT),
        'biome': m.pretty(name) if name else '',
        'biome_colour': m.hexcolour(m.BIOME_COLOURS.get(name, 0x5b5b60)),
        'biome_since': int(time.time() - app.biome_at) if running and app.biome_at else 0,
        'run_s': int(time.time() - app.run_wall) if running and app.run_wall else 0,
        'phase': phase[:1].upper() + phase[1:],
        'recent': _recent(app),
        'alts_running': _alts(app, m) if app.multi_on.get() else None,
        'webhook_set': m.clean_url(app.webhook.get()).startswith('https://'),
        'webhook_state': multi_hooks.health(app.webhook.get(), 600),
        'link_set': bool(m.game.deeplink(m.game.tidy_link(app.server.get()))),
        'notices': list(app._web_notices),
        'dialogs': dialogs.pending(),
    }
