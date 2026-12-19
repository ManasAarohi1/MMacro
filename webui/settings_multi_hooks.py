"""Accounts page keys for multi_hooks. store=cfg: kept in config.json."""
import multi_hooks

_URL = dict(kind='text', store='cfg', default='', max=400, pattern=r'https://\S{3,400}')

EXTRA = {
    'multi_hooks': dict(kind='json', store='cfg', default=[], check=lambda app, v: multi_hooks.check_hooks(v)),
    'multi_hook_merchant': _URL,
    'multi_hook_sinister': _URL,
    'multi_hook_players': _URL,
    'multi_hook_report': _URL,
    'multi_hook_skip_unknown': dict(kind='bool', store='cfg', default=False),
    'multi_hook_hourly': dict(kind='bool', store='cfg', default=False),
    'multi_found_window': dict(kind='choice', store='cfg', default='3600', choices=lambda app: [
        ('3600', 'Last hour'), ('86400', 'Last day'), ('604800', 'Last 7 days'), ('0', 'All time')]),
    'multi_biomes': dict(kind='json', store='cfg', default={}, check=lambda app, v: multi_hooks.check_biomes(v)),
}
