"""PC load: one choice that sets the speed settings of the alts together."""
LEVELS = {
    'normal': {'multi_lowcpu': True, 'multi_low': False, 'multi_fps_cap': 0, 'multi_cpu_on': False,
               'multi_trim': False, 'multi_ram_cap': False},
    'balanced': {'multi_lowcpu': True, 'multi_low': True, 'multi_fps_cap': 30, 'multi_cpu_on': True,
                 'multi_cpu_game_pct': 50, 'multi_cpu_menu_pct': 80, 'multi_cpu_min_fps': 10,
                 'multi_trim': False, 'multi_ram_cap': False},
    'max': {'multi_lowcpu': True, 'multi_low': True, 'multi_fps_cap': 20, 'multi_cpu_on': True,
            'multi_cpu_game_pct': 70, 'multi_cpu_menu_pct': 80, 'multi_cpu_min_fps': 10,
            'multi_trim': True, 'multi_trim_s': 60, 'multi_trim_mb': 1024, 'multi_ram_cap': False},
}
# what a setting is while it was never saved
UNSET = {'multi_lowcpu': False, 'multi_low': False, 'multi_fps_cap': 0, 'multi_cpu_on': False, 'multi_cpu_game_pct': 50,
         'multi_cpu_menu_pct': 80, 'multi_cpu_min_fps': 10, 'multi_trim': False, 'multi_trim_s': 15,
         'multi_trim_mb': 1024, 'multi_ram_cap': False}


def apply(level):
    """The settings to save for this level."""
    return dict(LEVELS[level])


def level(cfg):
    """The level these settings match, 'custom' for none. Untouched settings count as 'normal'."""
    now = {**UNSET, **cfg}
    for name, want in list(LEVELS.items()) + [('normal', dict(LEVELS['normal'], multi_lowcpu=False))]:
        if all(now[k] == v for k, v in want.items()):
            return name
    return 'custom'
