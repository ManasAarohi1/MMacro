"""Discord page keys for the remote bot. store=cfg: kept in config.json, no tk var. Any change restarts the bot."""


def _restart(app):
    import discord_bot
    discord_bot.start(app)


EXTRA = {
    'bot_on': dict(kind='bool', store='cfg', default=False, after=_restart),
    'bot_token': dict(kind='text', store='cfg', default='', max=120, pattern=r'[\w.-]{50,120}', after=_restart),
    'bot_owner': dict(kind='text', store='cfg', default='', max=300, pattern=r'\d{15,25}(\s*,\s*\d{15,25})*', after=_restart),
    'summary_on': dict(kind='bool', store='cfg', default=False),
    'summary_min': dict(kind='int', store='cfg', default=60, lo=5, hi=1440),
    'summary_hook': dict(kind='bool', store='cfg', default=True),
    'summary_bot': dict(kind='bool', store='cfg', default=True),
    'bot_stuck': dict(kind='bool', store='cfg', default=True),
    'bot_stuck_min': dict(kind='int', store='cfg', default=10, lo=3, hi=240),
}
