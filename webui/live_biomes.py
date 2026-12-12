"""Stats page data, the same numbers App._draw_stats and App._fill_biomes show. Files are re-read only when they change."""
import collections
import os
import time

from webui.settings import mod

_files = {}


def _cached(path, read):
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    got = _files.get(path)
    if got is None or got[0] != key:
        got = _files[path] = (key, read())
    return got[1]


def _day(ts):
    return time.strftime('%Y-%m-%d', time.localtime(ts))


def this_run(app):
    """(summary, record not saved yet, running) of the run here, or of the Background one while it plays."""
    m = mod(app)
    cfg = m.game.load_settings()
    if not app.running and not m.bgmode.WORKER and cfg.get('bg_on') is True:
        s = m.bgmode.summary(cfg)
        if s['running'] and s.get('stats'):
            return s['stats'], s.get('pending'), True
    if app.stats:
        now = time.monotonic()
        return app.stats.summary(now), app.stats.pending(now), bool(app.running)
    return None, None, False


def run_stats(app):
    st = mod(app).stats
    view = app.stats_view
    records = _cached(st.HISTORY, lambda: st.load(st.HISTORY))
    live, pending, running = this_run(app)
    if view == 'Last run':
        label = 'Last run' + (' (running)' if running else '')
        last = st.last_run(records)
        d = live or (st.total(last, 0, float('inf')) if last else None)
    else:
        since, until = st.span(view, custom=app.stats_custom)
        records = records + ([pending] if pending else [])
        label = view if view != 'Custom' else '%s to %s' % (_day(since), _day(until - 1))
        d = st.total(records, since, until)
    custom = app.stats_custom
    out = {'view': view, 'views': list(st.VIEWS), 'label': label,
           'from': _day(custom[0]) if custom else '', 'to': _day(custom[1] - 1) if custom else '',
           'tiles': [], 'sections': []}
    if d is not None:
        tiles, sections = st.layout(d)
        out['tiles'] = [list(t) for t in tiles]
        out['sections'] = [[title, [list(r) for r in rows], wide] for title, rows, wide in sections]
    out['empty'] = d is None
    return out


def biome_counts(app):
    """Counted only when the history file changes."""
    m = mod(app)
    return _cached(m.game.HISTORY_FILE, lambda: _counts(m, collections.Counter(n for _, n in app.history())))


def _counts(m, seen):
    top = max(seen.values()) if seen else 1
    colour = lambda n: m.hexcolour(m.BIOME_COLOURS[n])
    return {
        'total': sum(seen.values()),
        'seen': [{'name': m.pretty(n), 'colour': colour(n), 'n': c, 'f': c / top}
                 for n, c in sorted(seen.items(), key=lambda kv: -kv[1])],
        'unseen': [{'name': m.pretty(n), 'colour': colour(n)}
                   for n in m.BIOME_COLOURS if n not in seen and n not in m.HALLOWEEN],
    }


def live(app):
    return {'stats': run_stats(app), 'biome_counts': biome_counts(app)}
