"""Discord page: Send a test whose answer the page can show (live_discord reads it)."""
import itertools

from webui import settings
from webui.settings import mod

_ids = itertools.count(1)


def hook_test(app, args):
    """The tk send_test embed; ok or why it failed lands in app._web_hook_test. The URL never goes in the text."""
    m = mod(app)
    url = m.clean_url(app.webhook.get())
    if not url.startswith('https://'):
        raise ValueError('Add your Discord webhook first')
    n = next(_ids)

    def done(state, text):
        app._web_hook_test = {'n': n, 'state': state, 'text': text}     # one assignment, safe from the post thread

    def failed(why):
        why = why.replace(url, 'the webhook')
        if 'HTTP Error 404' in why or 'HTTP Error 401' in why:
            why = "This webhook was deleted or the link is wrong. Copy it again from the channel's settings"
        done('bad', m.capital(why))

    done('sending', 'Sending a test')
    m.post_event(url, 'Test from MMacro', 'Webhook works', m.EMBED_GOOD,
                 on_ok=lambda: done('ok', 'Test sent to Discord'), on_error=failed)
    return n


def reveal(app, args):
    """The saved webhook or server link, only when the user presses Show."""
    if args.get('key') not in settings.SECRET:
        raise ValueError('unknown setting')
    return settings.get(app, args['key'])


ACTIONS = {'hook_test': hook_test, 'discord.reveal': reveal}
