"""Accounts page keys for multi_actions. store=cfg: kept in config.json."""
import multi_actions


def _rows(app, v):
    multi_actions.clean(v)


EXTRA = {
    'multi_actions_on': dict(kind='bool', store='cfg', default=False),
    'multi_actions': dict(kind='json', store='cfg', default=[], check=_rows),
    'multi_actions_key': dict(kind='choice', store='cfg', default='F6', choices=lambda app: multi_actions.HOTKEY_NAMES),
}
