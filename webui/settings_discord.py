"""Discord page keys. store=cfg: kept in config.json. A bot key's change restarts the bot."""
import re

import multi_hooks



def _pings(v, rare=()):
    if not isinstance(v, dict) or len(v) > 100:
        raise ValueError('needs up to 100 names')
    for k, x in v.items():
        if not isinstance(k, str) or not isinstance(x, str) or len(x) > 300:
            raise ValueError('each one needs off, post, everyone or ids')
        if x not in ('off', 'post', 'everyone') and not re.fullmatch(r'\s*&?\d{15,25}(\s*,\s*&?\d{15,25})*\s*', x):
            raise ValueError('type Discord IDs with commas between them, and & in front of a role ID')
        if x == 'off' and k.replace(' ', '') in rare:
            raise ValueError('%s can\'t be turned off' % k.capitalize())


def _restart(app):
    import discord_bot
    discord_bot.start(app)


EXTRA = {
    'bot_on': dict(kind='bool', store='cfg', default=False, after=_restart),
    'bot_token': dict(kind='text', store='cfg', default='', max=120, pattern=r'[\w.-]{50,120}', after=_restart),
    'bot_owner': dict(kind='text', store='cfg', default='', max=300, pattern=r'\d{15,25}(\s*,\s*\d{15,25})*', after=_restart),
    'biome_pings': dict(kind='json', store='cfg', default={}, check=lambda app, v: _pings(v, multi_hooks.RARE)),
    'merchant_pings': dict(kind='json', store='cfg', default={}, check=lambda app, v: _pings(v)),
    'summary_on': dict(kind='bool', store='cfg', default=False),
    'summary_min': dict(kind='int', store='cfg', default=60, lo=5, hi=1440),
    'summary_hook': dict(kind='bool', store='cfg', default=True),
    'summary_bot': dict(kind='bool', store='cfg', default=True),
    'bot_stuck': dict(kind='bool', store='cfg', default=True),
    'bot_stuck_min': dict(kind='int', store='cfg', default=10, lo=3, hi=240),
}
