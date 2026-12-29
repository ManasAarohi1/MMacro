"""Buttons every page can use. Each runs on the Tk thread with (app, args) and returns something JSON-able."""
import os

import bgmode
import plat
from webui.settings import mod


def pop_up(win):
    """Show a tk Toplevel in front of the web window."""
    if win is None or not win.winfo_exists():
        return
    win.wm_transient('')            # a transient follows its hidden master and never shows
    win.deiconify()
    win.lift()
    win.attributes('-topmost', True)
    win.after(400, lambda: win.winfo_exists() and win.attributes('-topmost', False))
    win.focus_force()


def later(app, fn):
    """For anything that may open a dialog: answer the page now, run it on the next Tk turn."""
    app.root.after(0, fn)
    return 'started'


def start(app, args):
    if not app.running:
        cfg, g = mod(app).game.load_settings(), mod(app).game
        if cfg.get('bg_on') is True and not g.deeplink(g.tidy_link(app.server.get())):
            return {'running': False, 'link_needed': True}           # Background mode opens Roblox itself, so the page asks for the link
        who = bgmode.needs_password(cfg)
        if who:                     # Background mode needs it: the page asks once, then Start again
            return {'running': False, 'password_for': who}
        later(app, app.start)       # the tk Start button; its first run can take a while (screen reader loads)
    elif mod(app).game.ABORT:       # still stopping: start again right after
        app.start_again = True
    return {'running': app.running}


def stop(app, args):
    close = args.get('close') is True           # Roblox too
    if app.running or app.bg_outer() or close:  # Background mode: the run is in the other session
        app.stop(close=close)
    return {'running': app.running}


def close(app, args):
    """The window's X, as the tk X: stops a run, else quits."""
    if app.running:
        app.stop()
        return 'stopping'
    app.root.after(50, app.close)
    return 'quit'


def calibrate(app, args):
    m = mod(app)
    only = {None: None, 'play': m.game.PLAY_POINT, 'contract': m.eden.POINTS}
    if args.get('only') not in only:
        raise ValueError('only is play or contract')
    points = only[args.get('only')]

    def go():
        app.calibrate(points)
        pop_up(app._cal_window)
    return later(app, go)


def open_folder(app, args):
    m = mod(app)
    where = {'logs': m.game.APP_DIR, 'clips': m.clipper.CLIP_DIR}
    if args.get('what') not in where:
        raise ValueError('what is logs or clips')
    os.makedirs(where[args['what']], exist_ok=True)
    plat.open_path(where[args['what']])
    return True


def open_link(app, args):
    m = mod(app)
    links = {'invite': m.INVITE, 'releases': m.RELEASE_PAGE}
    if args.get('to') not in links:
        raise ValueError('to is invite or releases')
    m.webbrowser.open(links[args['to']])
    return True


ACTIONS = {
    'start': start,
    'stop': stop,
    'close': close,
    'send_test': lambda app, args: app.send_test(),
    'calibrate': calibrate,
    'open_folder': open_folder,
    'open_link': open_link,
}
