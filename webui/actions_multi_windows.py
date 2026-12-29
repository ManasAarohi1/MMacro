"""Accounts page buttons for multi_windows. Each runs on the Tk thread with (app, args)."""
import threading

import multi_tools
import multi_windows as mw
from webui.actions_macro import there
from webui.settings import mod


def _bg(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def _tell(app, text, ok=True):
    """A toast from a worker thread, shown on the Tk thread."""
    m = mod(app)
    app._set(call=lambda: app.notice(text, m.GOOD if ok else m.DIM))


def _os(fn, *a):
    try:
        return fn(*a)
    except OSError as e:
        raise ValueError(e.strerror or str(e))


def afk_test(app, args):
    """One Anti-AFK action now, in one alt (user_id) or every alt, with their own settings."""
    uid = args.get('user_id')
    runs = mw.multi_accounts.RUN
    pids = [runs[uid]['pid']] if uid in runs else [] if uid else [r['pid'] for r in list(runs.values())]
    pids = multi_tools.alts(pids)
    if not pids:
        raise ValueError('that alt is not open' if uid else 'no alts are open')

    action = app.multi_afk_action.get()

    def run():
        for pid in pids:
            ok = multi_tools.afk_one(pid, action)
            _tell(app, 'Anti-AFK test: %s' % {True: 'done', False: 'could not reach the window', None: 'set to do nothing'}[ok], ok)
    _bg(run)
    return len(pids)


def save_spot(app, args):
    return mw.save_spot(app._alt_pids)


def clean_logs(app, args):
    n, mb = mw.clean_logs(mw.cfg().get('multi_logs_h', 24))
    return 'Deleted %d old logs (%.0f MB)' % (n, mb)


def rs_read(app, args):
    return _os(mw.rs_read)


def rs_write(app, args):
    values = args.get('values')
    if not isinstance(values, dict) or not values or len(values) > 500:
        raise ValueError('nothing to save')
    _os(mw.rs_write, values)
    return len(values)


def rs_lock(app, args):
    _os(multi_tools.lock, bool(args.get('on')))
    return multi_tools.locked()


def rs_profile(app, args):
    do, name = args.get('do'), args.get('name')
    fn = {'save': mw.profile_save, 'apply': mw.profile_apply, 'delete': mw.profile_delete}.get(do)
    if not fn:
        raise ValueError('save, apply or delete')
    _os(fn, name)
    return mw.profiles()


def clock_sync(app, args):
    _bg(lambda: _tell(app, 'Clock: %s' % mw.clock_sync()))
    return 'syncing'


def heap(app, args):
    if args.get('undo'):
        _os(mw.heap_restore)
    elif not _os(mw.heap_raise):
        return 'already done'
    return 'restart the PC for it to work'


def multi_check(app, args):
    if mw.multi_ok():
        return 'Several Roblox windows can open'
    raise ValueError('Roblox was opened before MMacro. Close Roblox, or press Fix')


def multi_fix(app, args):
    if args.get('close') and there(app, 'multi_fix'):
        return 'closing Roblox in the Background window'
    return mw.multi_start(bool(args.get('close')))


ACTIONS = {'win_' + f.__name__: f for f in (afk_test, save_spot, clean_logs, rs_read, rs_write, rs_lock, rs_profile,
                                            clock_sync, heap, multi_check, multi_fix)}
