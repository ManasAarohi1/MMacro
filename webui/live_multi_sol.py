"""Accounts page data for multi_sol, read every second on the Tk thread."""
import time


def live(app):
    import multi_sol
    from webui import live_accounts
    now, names = time.monotonic(), multi_sol._names(app)
    nxt, said = {}, live_accounts.said(app)
    for (uid, item), at in list(multi_sol.DUE.items()):
        nxt.setdefault(names.get(uid, uid), []).append('%s in %dm' % (item.title(), max(0, at - now) // 60))
    for uid in list(multi_sol.multi_accounts.RUN):
        for r in multi_sol.rules_for(uid):
            at = multi_sol.rule_due(uid, r)
            if at > now:
                nxt.setdefault(names.get(uid, uid), []).append('%s in %dm' % (r['item'], max(0, at - now) // 60))
    return {'sol_items': said['items'], 'sol_fish': said['fish'],
            'sol_due': '   '.join('%s: %s' % (n, ', '.join(v)) for n, v in sorted(nxt.items()))}
