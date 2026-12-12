"""Discord page: how the last Send a test went ({n, state: sending|ok|bad, text}, or None), and the bot's state."""
import discord_bot
from webui.settings import mod


def live(app):
    return {'hook_test': getattr(app, '_web_hook_test', None), 'bot': discord_bot.status(),
            'bot_token_set': bool(mod(app).game.load_settings().get('bot_token'))}
