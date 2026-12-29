"""Accounts page data for multi_hooks, read every second on the Tk thread."""
import time

import game
import multi_hooks
import multi_scope

_cache = {'at': -1e9, 'key': None, 'v': None}


def live(app):
    cfg = game.load_settings()
    window = str(cfg.get('multi_found_window', '3600'))
    window = int(window) if window.isdigit() else 3600
    if time.monotonic() - _cache['at'] > 10 or _cache['key'] != window:     # counts change slowly
        got = multi_scope.found(window)
        _cache.update(at=time.monotonic(), key=window, v={k: sorted(v.items(), key=lambda x: -x[1])
                                                           for k, v in got.items() if k in ('biome', 'merchant')})
    with multi_hooks._lock:
        queued = sum(len(q) for q in multi_hooks._q.values())
        paused = max([0.0] + [t - multi_hooks._now() for t in multi_hooks._until.values()])
    return {'hooks_state': [multi_hooks.health(h.get('url')) for h in cfg.get('multi_hooks') or []],
            'hooks_state_other': {k: multi_hooks.health(cfg.get(k)) for k in multi_hooks.OTHER},
            'hooks_found': _cache['v'], 'hooks_timing': multi_scope.timings(),
            'hooks_gate': dict(multi_hooks.STATS, queued=queued, paused=round(paused)),
            'hooks_accounts': multi_hooks.account_names(app), 'hooks_biomes': multi_hooks.biome_names(app),
            'hooks_names': {b: multi_hooks.M(app).pretty(b) for b in multi_hooks.biome_names(app)},
            'hooks_everyone': list(multi_hooks.M(app).EVERYONE)}
