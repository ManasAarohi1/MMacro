"""Accounts page buttons for multi_hooks. Each runs on the Tk thread with (app, args)."""
import multi_hooks
from webui import settings


def test(app, args):
    """A test post to one webhook: {'index': n} in the list, or {'key': 'multi_hook_merchant'...}."""
    m = settings.mod(app)
    if 'index' in args:
        hooks = settings.get(app, 'multi_hooks') or []
        i = args['index']
        if not isinstance(i, int) or not 0 <= i < len(hooks):
            raise ValueError('that webhook is gone')
        url = hooks[i].get('url')
    elif args.get('key') in ('multi_hook_merchant', 'multi_hook_players', 'multi_hook_report'):
        url = settings.get(app, args['key'])
    else:
        raise ValueError('that webhook is gone')
    url = multi_hooks.clean(url)
    if not url:
        raise ValueError('add the webhook link first')
    multi_hooks._post(app, url, 'Test from MMacro', 'Webhook works', m.EMBED_GOOD, 'Accounts')
    return True


def state(app, args):
    """Is the link being typed still a webhook? 'checking' first: ask again for the answer."""
    return multi_hooks.health(str(args.get('url') or '')[:400])


def report(app, args):
    if not multi_hooks.send_report(app):
        raise ValueError('add a report webhook or a Discord webhook first')
    return True


ACTIONS = {'hooks_test': test, 'hooks_check': state, 'hooks_report': report}
