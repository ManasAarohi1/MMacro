"""Accounts page keys for multi_launch. store=cfg: kept in config.json."""

EXTRA = {
    'multi_gate': dict(kind='bool', store='cfg', default=True),
    'multi_gate_s': dict(kind='int', store='cfg', default=120, lo=10, hi=900),
    'multi_first_s': dict(kind='int', store='cfg', default=0, lo=0, hi=900),
    'multi_join_s': dict(kind='int', store='cfg', default=360, lo=60, hi=3600),
    'multi_offline_s': dict(kind='int', store='cfg', default=0, lo=0, hi=3600),
    'multi_inactive_s': dict(kind='int', store='cfg', default=0, lo=0, hi=3600),
    'multi_menu_min': dict(kind='int', store='cfg', default=0, lo=0, hi=240),
    'multi_one_server': dict(kind='bool', store='cfg', default=False),
    'multi_cap_limit': dict(kind='int', store='cfg', default=3, lo=0, hi=50),
    'multi_close_h': dict(kind='float', store='cfg', default=0.0, lo=0, hi=168, step=0.25),
    'multi_close_warn_min': dict(kind='int', store='cfg', default=5, lo=0, hi=240),
    'multi_close_ping': dict(kind='text', store='cfg', default='', max=40, pattern=r'<?@?!?\d{5,25}>?'),
}
