"""Items page keys the tk page saves outside its vars: the Memory Match rewards to skip."""
import os

from webui.settings import _names, mod


_skip = {'key': None, 'v': []}


def _skip_get(app):
    """Re-read only when the settings file changes (this runs every poll). Names of pictures no longer shipped are
    left out, or the page sends them back and every save is refused."""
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
    m.game.save_settings({'memory_skip': sorted(v)})     # as the tk picker saves it


EXTRA = {
    'memory_skip': dict(kind='list', get=_skip_get, set=_skip_set, items=lambda app: mod(app).memmatch.rewards()),
    'quest_dismiss': dict(kind='bool'),
    # read by the run from config.json: no tk widgets
    'quest_break_biomes': dict(kind='multi', store='cfg', default=[],
                               choices=lambda app: [(b, mod(app).pretty(b)) for b in mod(app).questboard.BREAK_BIOMES],
                               check=lambda app, v: _names(v, set(mod(app).questboard.BREAK_BIOMES))),
    'quest_res_biomes': dict(kind='multi', store='cfg', default=[],
                             choices=lambda app: [(b, mod(app).pretty(b)) for b in mod(app).questboard.RES_BIOMES],
                             check=lambda app, v: _names(v, set(mod(app).questboard.RES_BIOMES))),
    'quest_cap_on': dict(kind='bool', store='cfg', default=False),
    'quest_cap_min': dict(kind='int', store='cfg', lo=5, hi=1440, default=30),
    'chalice_on': dict(kind='bool'),
    'chalice_biomes': dict(kind='multi', attr='chalice_pick',
                           choices=lambda app: [(b, mod(app).pretty(b)) for b in app.chalice_pick]),
}
