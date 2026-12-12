"""Discord page: how the last Send a test went ({n, state: sending|ok|bad, text}, or None)."""


def live(app):
    return {'hook_test': getattr(app, '_web_hook_test', None)}
