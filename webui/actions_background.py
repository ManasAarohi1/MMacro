"""Background mode buttons. Each runs on the Tk thread with (app, args)."""
import bgmode
import plat
from webui.settings import mod


def password(app, args):
    which, text = args.get('which'), args.get('text')
    if which not in ('first', 'second') or not isinstance(text, str) or len(text) > 256:
        raise ValueError('needs which and a password')
    cfg = mod(app).game.load_settings()
    name = bgmode.rdp_user(cfg) if which == 'first' else (cfg.get('bg_second') or '').strip()
    if not name:
        raise ValueError('pick the account first')
    if not text:
        raise ValueError(('%s has no Windows password, and Remote Desktop only signs in to an account with one. Add a '
                          'password in Settings > Accounts > Sign-in options > Password, or turn "Use Remote Desktop" off.' % name)
                         if bgmode.no_password(name) else 'Type the password first.')
    if text and bgmode.password_ok(name, text) is False:
        raise ValueError('That is not the password of %s. Try your Microsoft account password (not your PIN). Changed it lately? Lock the PC and sign in with it once, '
                         'so Windows knows it.' % name)
    mod(app).game.save_settings({'bg_pw' if which == 'first' else 'bg_second_pw': bgmode.protect(text)})
    return 'saved'


def check(app, args):
    cfg = mod(app).game.load_settings()
    f = bgmode.facts()
    link = mod(app).game.deeplink(mod(app).game.tidy_link(app.server.get()))
    steps = ([] if link else [(False, 'Paste your private server link (the one you send friends to invite them).')]) + bgmode.problems(cfg, f)
    return {'steps': [{'auto': fix, 'text': t} for fix, t in steps],
            'wrap': plat.WIN and (bgmode.is_wrap(f['dll']) or bgmode.is_wrap(bgmode._saved_dll())),    # RDPWrapKit is on this PC
            'second': plat.WIN,                 # the second window signs in to another Windows account
            'account': plat.MAC,                # a Mac plays in a second account, picked on the page
            'password': bgmode.needs_password(dict(cfg, bg_on=True))}                    # Start asks for it once


def show(app, args):
    cfg = mod(app).game.load_settings()
    if cfg.get('bg_on') is not True:
        raise ValueError('turn on Background mode first')
    bgmode.open_windows(cfg)
    return 'opened'


def link(app, args):
    """The private server link from Start's pop-up: kept only if it opens a private server."""
    g, text = mod(app).game, args.get('text')
    if not isinstance(text, str) or len(text) > 600:
        raise ValueError('needs a link')
    if not g.deeplink(g.tidy_link(text)):
        raise ValueError('That link does not open a private server. Copy the link you use to invite friends to your '
                         'private server (it starts with https://www.roblox.com/share?code=) and paste it here.')
    app.server.set(text.strip())
    return 'saved'


ACTIONS = {'background.link': link, 'background.password': password, 'background.check': check, 'background.show': show}
