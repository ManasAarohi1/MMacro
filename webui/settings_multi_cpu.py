"""Accounts page keys for multi_cpu. store=cfg: kept in config.json."""
from multi_cpu import DEFAULTS as D
from webui.settings import alts


EXTRA = {
    'multi_cpu_on': dict(kind='bool', store='cfg', default=D['multi_cpu_on']),
    'multi_cpu_game_pct': dict(kind='int', store='cfg', default=D['multi_cpu_game_pct'], lo=0, hi=95),
    'multi_cpu_menu_pct': dict(kind='int', store='cfg', default=D['multi_cpu_menu_pct'], lo=0, hi=95),
    'multi_cpu_min_fps': dict(kind='int', store='cfg', default=D['multi_cpu_min_fps'], lo=0, hi=60),
    'multi_cpu_exempt': dict(kind='multi', store='cfg', default=D['multi_cpu_exempt'], choices=alts),
    'multi_cpu_wait_name': dict(kind='bool', store='cfg', default=D['multi_cpu_wait_name']),
    'multi_cpu_hold_biome': dict(kind='bool', store='cfg', default=D['multi_cpu_hold_biome']),
    'multi_cpu_hold_merchant': dict(kind='bool', store='cfg', default=D['multi_cpu_hold_merchant']),
    'multi_cpu_edge': dict(kind='bool', store='cfg', default=D['multi_cpu_edge']),
}
