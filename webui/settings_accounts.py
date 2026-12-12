"""Accounts page keys: start spacing, spares, fresh starts, CPU priority, alt merchants."""

EXTRA = {
    'multi_stagger': dict(kind='int', lo=2, hi=300),
    'multi_spares': dict(kind='bool'),
    'multi_age_h': dict(kind='int', lo=0, hi=168),
    'multi_lowcpu': dict(kind='bool'),
    'multi_merchants': dict(kind='bool'),
}
