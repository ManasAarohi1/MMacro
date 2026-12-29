"""Items page keys saved outside the tk vars: Memory Match rewards to skip."""
import os

from multi_hooks import RARE

from webui.settings import _names, mod


_skip = {'key': None, 'v': []}


def _skip_get(app):
    """Re-read only when the settings file changes. Leave out pictures no longer shipped, or every save is refused."""
    game = mod(app).game
    try:
        st = os.stat(game.CONFIG_FILE)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key != _skip['key']:
        known = set(mod(app).memmatch.rewards())
        _skip['key'], _skip['v'] = key, sorted(n for n in game.load_settings().get('memory_skip') or [] if n in known)
    return _skip['v']


def _skip_set(app, v):
    m = mod(app)
    _names(v, set(m.memmatch.rewards()))
    m.game.save_settings({'memory_skip': sorted(v)})     # same format the tk picker writes


def _bless_biomes(app):
    return [b for b in mod(app).BIOME_COLOURS if b not in mod(app).HALLOWEEN]


EXTRA = {
    'memory_skip': dict(kind='list', get=_skip_get, set=_skip_set, items=lambda app: mod(app).memmatch.rewards()),
    'quest_dismiss': dict(kind='bool'),
    # read by the run from config.json, no widgets
    'quest_break_biomes': dict(kind='multi', store='cfg', default=[],
                               choices=lambda app: [(b, mod(app).pretty(b)) for b in mod(app).questboard.BREAK_BIOMES],
                               check=lambda app, v: _names(v, set(mod(app).questboard.BREAK_BIOMES))),
    'quest_res_biomes': dict(kind='multi', store='cfg', default=[],
                             choices=lambda app: [(b, mod(app).pretty(b)) for b in mod(app).questboard.RES_BIOMES],
                             check=lambda app, v: _names(v, set(mod(app).questboard.RES_BIOMES))),
    'quest_cap_on': dict(kind='bool', store='cfg', default=False),
    'quest_cap_min': dict(kind='int', store='cfg', lo=5, hi=1440, default=30),
    'bless_every': dict(kind='int', store='cfg', lo=3, hi=1440, default=30),
    'bless_biomes': dict(kind='multi', store='cfg', default=list(RARE),
                         choices=lambda app: [(b, mod(app).pretty(b)) for b in _bless_biomes(app)],
                         check=lambda app, v: _names(v, set(_bless_biomes(app)))),
    'chalice_on': dict(kind='bool'),
    'chalice_biomes': dict(kind='multi', attr='chalice_pick',
                           choices=lambda app: [(b, mod(app).pretty(b)) for b in app.chalice_pick]),
}
