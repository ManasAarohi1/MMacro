"""Fishing page: this run's catch, from the run's own counters (no file reads)."""
from webui.live_biomes import this_run


def live(app):
    d, _, running = this_run(app)
    if d is None:
        return {'fishing': None}
    c, hours = d['c'], max(d['s'], 1) / 3600
    return {'fishing': {
        'caught': c.get('Fish caught', 0),
        'per_h': round(c.get('Fish caught', 0) / hours, 1),
        'points': c.get('Fish points gained', 0),
        'reading': bool(d.get('reading')) and not c.get('Fish points gained'),
        'sells': c.get('Sells', 0),
        'lost': c.get('Fish lost', 0),
        'running': running,
    }}
