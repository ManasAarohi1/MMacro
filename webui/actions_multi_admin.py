"""Accounts page buttons for multi_admin. Each runs on the Tk thread with (app, args)."""
import os
import threading

import bgmode
import multi_admin as A
import plat
from webui import settings
from webui import live_accounts
from webui.actions_macro import added, changed, there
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
        raise ValueError('add a private server link first, or give these alts their own')
    now, limit = live_accounts.live(app), int(m.game.load_settings().get('multi_limit') or 4)
    rows = [r for r in now['acc_rows'] if not r['exempt']]
    for w in (1, 2) if now['acc_windows'] and now['acc_there'] else (None,):        # each window has its own limit
        here = [r for r in rows if w in (None, r['window'])]
        want, others = [r for r in here if r['id'] in ids], [r for r in here if r['running'] and r['id'] not in ids]
        if now['acc_watched'] and not restart and others and any(not r['running'] for r in want) \
                and len(others) + len(want) > limit:                                # the keeper would close others for these
            raise ValueError('%d alts are open and Max Alts Open is %d. Close one first, or raise that number'
                             % (sum(r['running'] for r in here), limit))
    if app.bg_outer() and not app.running:          # never on the desktop: the same account would play twice
        if not bgmode.alts_there(app):
            raise ValueError('press Start first, because Background Mode opens the alts in its own window')
        for a in app.alts:
            a['on'] = bool(a.get('on')) or str(a.get('user_id')) in ids
        m.multi_accounts.save(app.alts)
        A.clear_flags(ids, app.alts)
        bgmode.alts('restart' if restart else 'start', ids)
    else:
        A.start(app, ids, link, restart, _say(app))
    app._reload_alts()
    return len(ids)


def _close(app, args):
    ids = _ids(app, args)
    if not there(app, 'close', ids):
        A.close(ids)
    return len(ids)


def _show(app, args, on):
    ids = _ids(app, args)
    return len(ids) if there(app, 'show' if on else 'hide', ids) else A.show(ids, on)


def _use(app, args, on):
    ids = _ids(app, args)
    A.set_on(app, ids, on)
    if not on:
        there(app, 'close', ids)
    changed(app, ids if on else ())
    return len(ids)


def _clear(app, args):
    ids = _ids(app, args)
    A.clear_flags(ids, app.alts)
    changed(app, ids)
    return len(ids)


def _delete(app, args):
    ids = _ids(app, args)
    there(app, 'close', ids)
    n = A.delete(ids)
    changed(app)
    return n


def edit(app, args):
    uid = args.get('user_id')
    if uid not in {str(a.get('user_id')) for a in app.alts}:
        raise ValueError('that alt is gone')
    A.edit(uid, args.get('note'), args.get('group'), args.get('exempt'))
    return True


def match(app, args):
    days, flags = args.get('days', 30), args.get('flags') or []
    if not isinstance(days, int) or not 1 <= days <= 36500:
        raise ValueError('type a whole number of days, 1 or more')
    if not isinstance(flags, list) or not set(flags) <= set(A.FLAGS):
        raise ValueError('unknown flag')
    ids = A.stale(app.alts, days, args.get('use_days') is not False, args.get('never') is True, flags, args.get('all') is True)
    names = {str(a.get('user_id')): a.get('name', '') for a in app.alts}
    return [{'id': i, 'name': names[i]} for i in ids]


def ram_import(app, args):
    """Account Manager import on its own thread; the answer comes back as a notice."""
    port, pwd, group = args.get('port', 7963), args.get('password') or '', args.get('group') or ''
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError('the port must be from 1 to 65535')
    if not isinstance(pwd, str) or not isinstance(group, str) or len(pwd) > 200 or len(group) > 100:
        raise ValueError('the password or group is too long')
    merge, cookies, links = args.get('merge') is not False, args.get('cookies') is True, args.get('links') is True

    def run():
        try:
            n = A.ram_import(A.ram_rows(port, pwd, group), merge, cookies, links)
            app._set(call=lambda: added(app), ok='Added %d alt%s' % (n, '' if n == 1 else 's'))
        except (OSError, ValueError) as e:
            app._set(toast=str(e))
    threading.Thread(target=run, daemon=True).start()
    return 'started'


def restore(app, args):
    """Alts and extras back from the file; settings go through the page's checks."""
    cfg = A.restore(args.get('name'))
    skipped = 0
    if cfg:
        mod(app).game.fill_never_buy(cfg)
        rest = {}
        for k, s in settings.SETTINGS.items():      # one older setting may have become two
            if s.get('old') in cfg:
                cfg.setdefault(k, cfg[s['old']])
        for k, v in cfg.items():
            if k.startswith(('bot_', 'beta_')):         # a backup someone else made must not bring their bot along
                continue
            if k in settings.SETTINGS:
                try:
                    settings.put(app, k, v)
                except Exception:
                    skipped += 1
            else:
                rest[k] = v
        mod(app).game.save_settings(rest)
    changed(app)
    return skipped


def open_folder(app, args):
    os.makedirs(A.BACKUPS, exist_ok=True)
    plat.open_path(A.BACKUPS)
    return True


ACTIONS = {
    'admin_start': lambda app, args: _start(app, args, False),
    'admin_restart': lambda app, args: _start(app, args, True),
    'admin_close': _close,
    'admin_show': lambda app, args: _show(app, args, True),
    'admin_hide': lambda app, args: _show(app, args, False),
    'admin_enable': lambda app, args: _use(app, args, True),
    'admin_disable': lambda app, args: _use(app, args, False),
    'admin_clear': _clear,
    'admin_delete': _delete,
    'admin_edit': edit,
    'admin_match': match,
    'admin_import': ram_import,
    'admin_backup': lambda app, args: A.backup(),
    'admin_backups_open': open_folder,
    'admin_restore': restore,
}
