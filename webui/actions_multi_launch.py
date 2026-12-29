"""Accounts page buttons for multi_launch. Each runs on the Tk thread with (app, args)."""
from webui.actions_macro import _alt, changed, there
from webui.settings import mod


def _save(app):
    mod(app).multi_accounts.save(app.alts)
    changed(app)


def last_once(app, args):
    a = _alt(app, args)
    a['last_once'] = not a.get('last_once')
    _save(app)
    return a['last_once']


def pause(app, args):
    if not isinstance(args.get('on'), bool):
        raise ValueError('on is true or false')
    if not there(app, 'pause' if args['on'] else 'resume'):
        mod(app).multi_accounts.set_paused(args['on'])
    return args['on']


def close_all(app, args):
    if there(app, 'close_all'):
        return None                     # it closes them; no count comes back
    return mod(app).multi_launch.close_all()


def orphans(app, args):
    return mod(app).multi_launch.kill_orphans()


ACTIONS = {'launch_last_once': last_once, 'launch_pause': pause, 'launch_close_all': close_all, 'launch_orphans': orphans}
