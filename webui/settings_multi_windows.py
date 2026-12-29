"""Accounts page keys for multi_windows. store=cfg: kept in config.json."""
import re

AFK_ACTIONS = ('', 'jump', 'ws', 'zoom', 'off')
MENU_ACTIONS = ('', 'skip', 'jump', 'ws', 'zoom')


def _afk_accounts(app, v):
    """{user_id: {action, menu, hold_ms, alternate}}"""
    if not isinstance(v, dict) or len(v) > 500:
        raise ValueError('needs a list of alts')
    for uid, o in v.items():
        if not re.fullmatch(r'\d{1,20}', uid) or not isinstance(o, dict) or set(o) - {'action', 'menu', 'hold_ms', 'alternate'}:
            raise ValueError('not a valid alt setting')
        if o.get('action', '') not in AFK_ACTIONS or o.get('menu', '') not in MENU_ACTIONS:
            raise ValueError('not one of the actions')
        hold = o.get('hold_ms', 400)
        if isinstance(hold, bool) or not isinstance(hold, int) or not 50 <= hold <= 5000:
            raise ValueError('the key hold time must be 50 to 5000 ms')
        if not isinstance(o.get('alternate', False), bool):
            raise ValueError('alternate is on or off')


def _int(default, lo, hi):
    return dict(kind='int', store='cfg', default=default, lo=lo, hi=hi)


def _bool():
    return dict(kind='bool', store='cfg', default=False)


EXTRA = {
    'multi_afk_accounts': dict(kind='json', store='cfg', default={}, check=_afk_accounts),
    'multi_trim_s': _int(15, 5, 3600),
    'multi_trim_mb': _int(1024, 0, 65536),
    'multi_ram_cap': _bool(),
    'multi_ram_cap_mb': _int(2048, 256, 65536),
    'multi_win_place': dict(kind='choice', store='cfg', default='off',
                            choices=lambda app: [('off', 'Off'), ('spot', 'One spot'), ('grid', 'Grid')]),
    'multi_win_x': _int(0, -10000, 10000),
    'multi_win_y': _int(0, -10000, 10000),
    'multi_win_w': _int(800, 80, 7680),
    'multi_win_h': _int(600, 60, 4320),
    'multi_win_bare': _bool(),
    'multi_one_window': _bool(),
    'multi_strap_one': _bool(),
    'multi_popups': _bool(),
    'multi_logs_clean': _bool(),
    'multi_logs_h': _int(24, 1, 720),
    'multi_clock_start': _bool(),
    'multi_fps_cap': _int(0, 0, 240),
}
