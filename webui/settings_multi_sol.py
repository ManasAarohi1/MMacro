"""Accounts page keys for multi_sol. store=cfg: kept in config.json."""
import multi_hooks
import multi_sol
from webui.settings import alts, mod


def _rules(app, v):
    v[:] = multi_sol.clean(v)           # saved with every field filled in


def _biomes(app):
    return [(b, mod(app).pretty(b)) for b in multi_hooks.biome_names(app)]


EXTRA = {
    'multi_sol_sc': dict(kind='bool', store='cfg', default=False, old='multi_sol_items'),
    'multi_sol_br': dict(kind='bool', store='cfg', default=False, old='multi_sol_items'),
    'multi_sol_skip_sc': dict(kind='multi', store='cfg', default=[], old='multi_sol_skip', choices=alts),
    'multi_sol_skip_br': dict(kind='multi', store='cfg', default=[], old='multi_sol_skip', choices=alts),
    'multi_items': dict(kind='json', store='cfg', default=[], check=_rules, choices=_biomes, items=lambda app: list(multi_sol.potions.POTIONS)),
    'multi_fish': dict(kind='bool', store='cfg', default=False),
    'multi_fish_vip': dict(kind='multi', store='cfg', default=[], choices=alts),
}
