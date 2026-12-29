"""Accounts page buttons for multi_actions. Each runs on the Tk thread with (app, args)."""
import game
import multi_actions as ma
from webui import settings

PRESETS_MAX = 20


def _name(args):
    return ma._text(args.get('name'), 'Name')


def test(app, args):
    note = settings.mod(app).note
    n = ma.test(app, _name(args), lambda m: note('multi', m))
    return 'Testing on %d alt%s' % (n, '' if n == 1 else 's')


def pause(app, args):
    ma.PAUSED = not ma.PAUSED
    return ma.PAUSED


def pick(app, args):
    ma.pick()
    return True


def preset_save(app, args):
    name, p = _name(args), ma.presets()
    if name not in p and len(p) >= PRESETS_MAX:
        raise ValueError('Up to %d presets can be saved' % PRESETS_MAX)
    p[name] = ma.rows()
    game.save_settings({'multi_actions_presets': p})
    return sorted(p)


def preset_load(app, args):
    p = ma.presets()
    name = _name(args)
    if name not in p:
        raise ValueError('No preset called %s' % name)
    game.save_settings({'multi_actions': ma.clean(p[name])})
    return True


def preset_delete(app, args):
    p = ma.presets()
    p.pop(_name(args), None)
    game.save_settings({'multi_actions_presets': p})
    return sorted(p)


ACTIONS = {'act_test': test, 'act_pause': pause, 'act_pick': pick, 'act_preset_save': preset_save,
           'act_preset_load': preset_load, 'act_preset_delete': preset_delete}
