"""Discord page: result of the last Send a test ({n, state: sending|ok|bad, text}, or None) and the bot's state."""
import discord_bot
import multi_hooks
from webui.settings import mod


def live(app):
    return {'hook_test': getattr(app, '_web_hook_test', None), 'bot': discord_bot.status(),
            'bot_token_set': bool(mod(app).game.load_settings().get('bot_token')),
            'ping_biomes': multi_hooks.biome_names(app), 'ping_everyone': list(mod(app).EVERYONE),
            'ping_merchants': list(mod(app).MERCHANT_COLOURS)}
