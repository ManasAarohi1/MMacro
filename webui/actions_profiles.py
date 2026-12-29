"""Profiles: named copies of the settings (Idle, Fishing, Eden...), saved in config.json under 'profiles'."""
from webui import settings
from webui.settings import mod

# Own links, ids and PC stay the same in every profile.
KEEP = ('webhook_url', 'private_server', 'eden_ping', 'pc_speed')
MAX_NAME, MAX_PROFILES = 30, 30


def _mine(key):
    return key not in KEEP and not key.startswith(('multi_', 'bg_', 'bot_'))     # window and bot settings stay out


def _all(app):
    p = mod(app).game.load_settings().get('profiles')
    return p if isinstance(p, dict) else {}


def _name(args):
    n = args.get('name')
    n = n.strip() if isinstance(n, str) else ''
    if not n or len(n) > MAX_NAME:
        raise ValueError('a profile name can be 1 to %d letters' % MAX_NAME)
    return n


def names(app, args):
    return sorted(_all(app), key=str.lower)


def save(app, args):
    n, saved = _name(args), _all(app)
    if n not in saved and len(saved) >= MAX_PROFILES:
        raise ValueError('Up to %d profiles. Delete one first' % MAX_PROFILES)
    saved[n] = {k: settings.get(app, k) for k in settings.SETTINGS if _mine(k)}
    mod(app).game.save_settings({'profiles': saved})
    return names(app, args)


# built-in: only these switches change
PRESETS = {
    # Idle runs in the background: Anti-AFK is the only thing that touches Roblox
    'Idle': {'anti_afk': True, 'auto_reconnect': False, 'merchant_on': False, 'collect_on': False, 'auto_items': False,
             'fish_on': False, 'eden_on': False, 'quest_on': False, 'craft_on': False, 'craft_hp': False,
             'memory_on': False, 'chalice_on': False, 'fischl_on': False, 'dailyq_on': False, 'bless_on': False,
             'selector_on': False, 'pop_on': False, 'equip_on': False,
             'clip_on': False, 'clip_key_on': False,
             'multi_fish': False, 'multi_actions_on': False, 'multi_sol_sc': False, 'multi_sol_br': False},
    'Fishing': {'anti_afk': True, 'auto_reconnect': True, 'merchant_on': True, 'fish_on': True, 'eden_on': False},
    'Eden': {'anti_afk': True, 'auto_reconnect': True, 'merchant_on': True, 'eden_on': True, 'fish_on': False},
}


def preset(app, args):
    if args.get('name') not in PRESETS:
        raise ValueError('preset is Idle, Fishing or Eden')
    got = dict(PRESETS[args['name']])
    if args['name'] == 'Idle':              # the alts' own items: off, but still in the list
        got['multi_items'] = [dict(r, on=False) for r in settings.get(app, 'multi_items') or [] if isinstance(r, dict)]
    return _apply(app, got, built_in=True)


def load(app, args):
    n = _name(args)
    got = _all(app).get(n)
    if not isinstance(got, dict):
        raise ValueError('no profile called %s' % n)
    return _apply(app, got)


def _apply(app, got, built_in=False):
    if app.running:
        raise ValueError('stop MMacro first')
    skipped = []
    # Turn switches off first: Fishing and Eden (and the two crafters) can't both be on
    for k, v in sorted(got.items(), key=lambda kv: kv[1] is True):
        if k in settings.SETTINGS and (built_in or _mine(k)):
            try:
                settings.put(app, k, v)
            except (ValueError, TypeError):
                skipped.append(k)       # a setting whose choices changed since it was saved
    app._autosave_later()
    return {'skipped': skipped}


def delete(app, args):
    saved = _all(app)
    saved.pop(_name(args), None)
    mod(app).game.save_settings({'profiles': saved})
    return names(app, args)


ACTIONS = {'profiles.names': names, 'profiles.save': save, 'profiles.load': load, 'profiles.delete': delete,
           'profiles.preset': preset}
