"""Accounts page buttons for multi_admin. Each runs on the Tk thread with (app, args)."""
import os
import threading

import multi_admin as A
import plat
from webui import settings
from webui.settings import mod


def _ids(app, args):
    ids = args.get('ids')
    have = {str(a.get('user_id')) for a in app.alts}
    ids = [i for i in ids if isinstance(i, str) and i in have] if isinstance(ids, list) else []
    if not ids:
        raise ValueError('pick at least one alt first')
    return ids


def _say(app):
    m = mod(app)
    return lambda line: m.note('multi', line) or app._set(toast=line)


def _start(app, args, restart):
    m, ids = mod(app), _ids(app, args)
    link = app.server_link or m.game.tidy_link(app.server.get())
    if not link and any(not a.get('link') for a in app.alts if str(a.get('user_id')) in ids):
        raise ValueError('set your private server link first, or give these alts their own')
    A.start(app, ids, link, restart, _say(app))
    return len(ids)


def _reloaded(app, n):
    app._reload_alts()
    return n


def edit(app, args):
    uid = args.get('user_id')
    if uid not in {str(a.get('user_id')) for a in app.alts}:
        raise ValueError('no such alt')
    A.edit(uid, args.get('note'), args.get('group'), args.get('ping'), args.get('exempt'))
    return True


def match(app, args):
    days, flags = args.get('days', 30), args.get('flags') or []
    if not isinstance(days, int) or not 1 <= days <= 36500:
        raise ValueError('days: a whole number from 1')
    if not isinstance(flags, list) or not set(flags) <= set(A.FLAGS):
        raise ValueError('unknown flag')
    ids = A.stale(app.alts, days, args.get('use_days') is not False, args.get('never') is True, flags, args.get('all') is True)
    names = {str(a.get('user_id')): a.get('name', '') for a in app.alts}
    return [{'id': i, 'name': names[i]} for i in ids]


def ram_import(app, args):
    """Account Manager import on its own thread; the answer comes back as a notice."""
    port, pwd, group = args.get('port', 7963), args.get('password') or '', args.get('group') or ''
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError('port: 1 to 65535')
    if not isinstance(pwd, str) or not isinstance(group, str) or len(pwd) > 200 or len(group) > 100:
        raise ValueError('password or group too long')
    merge, cookies, links = args.get('merge') is not False, args.get('cookies') is True, args.get('links') is True

    def run():
        try:
            n = A.ram_import(A.ram_rows(port, pwd, group), merge, cookies, links)
            app._set(call=app._reload_alts, ok='Imported %d alt%s' % (n, '' if n == 1 else 's'))
        except (OSError, ValueError) as e:
            app._set(toast=str(e))
    threading.Thread(target=run, daemon=True).start()
    return 'started'


def restore(app, args):
    """Alts and extras back from the file; settings go through the page's checks."""
    cfg = A.restore(args.get('name'))
    skipped = 0
    if cfg:
        rest = {}
        for k, v in cfg.items():
            if k in settings.SETTINGS:
                try:
                    settings.put(app, k, v)
                except Exception:
                    skipped += 1
            else:
                rest[k] = v
        mod(app).game.save_settings(rest)
    app._reload_alts()
    return skipped


def open_folder(app, args):
    os.makedirs(A.BACKUPS, exist_ok=True)
    plat.open_path(A.BACKUPS)
    return True


ACTIONS = {
    'admin_start': lambda app, args: _start(app, args, False),
    'admin_restart': lambda app, args: _start(app, args, True),
    'admin_close': lambda app, args: A.close(_ids(app, args)),
    'admin_show': lambda app, args: A.show(_ids(app, args), True),
    'admin_hide': lambda app, args: A.show(_ids(app, args), False),
    'admin_enable': lambda app, args: _reloaded(app, A.set_on(app, _ids(app, args), True)),
    'admin_disable': lambda app, args: _reloaded(app, A.set_on(app, _ids(app, args), False)),
    'admin_clear': lambda app, args: A.clear_flags(_ids(app, args)),
    'admin_delete': lambda app, args: _reloaded(app, A.delete(_ids(app, args))),
    'admin_edit': edit,
    'admin_match': match,
    'admin_import': ram_import,
    'admin_backup': lambda app, args: A.backup(),
    'admin_backups_open': open_folder,
    'admin_restore': restore,
}
