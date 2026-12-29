"""Background mode keys. store=cfg: kept in config.json, no tk var. Passwords go through background.password."""
import os

import bgmode

def _accounts(key, own):
    """The Windows accounts on this PC to pick from (the saved one stays listed whatever Windows says)."""
    def choices(app):
        from webui.settings import mod
        saved = mod(app).game.load_settings().get(key) or ''
        names = [n for n in bgmode.accounts() if own or not bgmode.is_me(n)]
        return [('', 'Pick an account')] + [(n, n + (' (current user)' if bgmode.is_me(n) else '')) for n in dict.fromkeys(names + [saved]) if n]
    return choices


def _off(app):
    app.bg_switched()


EXTRA = {
    'bg_on': dict(kind='bool', store='cfg', default=False, after=_off),
    'bg_swap': dict(kind='bool', store='cfg', default=False, after=lambda app: app.bg_swap_changed()),
    'bg_size': dict(kind='choice', store='cfg', default=bgmode.SIZES[0], choices=lambda app: [(s, s) for s in bgmode.SIZES]),
    'bg_rdp': dict(kind='bool', store='cfg', default=False),
    'bg_self': dict(kind='bool', store='cfg', default=False),
    'bg_rdp_user': dict(kind='choice', store='cfg', default=os.environ.get('USERNAME', ''), choices=_accounts('bg_rdp_user', True)),
    'bg_second_on': dict(kind='bool', store='cfg', default=False, after=lambda app: bgmode.take_back()),
    'bg_second_multi': dict(kind='bool', store='cfg', default=False, after=lambda app: bgmode.take_back()),
    'bg_per_window': dict(kind='int', store='cfg', default=4, lo=1, hi=20),
    'bg_second': dict(kind='choice', store='cfg', default='', choices=_accounts('bg_second', False),
                      after=lambda app: bgmode.take_back()),
}
