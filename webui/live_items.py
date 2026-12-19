"""Items page and dashboard: the Chalice boost now (biomes in it, total bonus, time left), the next Quest Board visit."""
import time

from webui.settings import mod


def quest_next(app):
    """Seconds to the next Quest Board visit. None when it only shows on the Quests dot, False when not running."""
    if not (app.running and app.quest_on.get()):
        return False
    due = getattr(app, 'quest_due', None)
    return None if due is None else max(0, round(due - time.monotonic()))


def live(app):
    m = mod(app)
    c = app.chalice
    active = [{'name': m.pretty(b), 'colour': m.hexcolour(m.BIOME_COLOURS.get(b, 0x5b5b60))} for b in c.live()]
    return {'chalice': {'active': active, 'luck': c.luck(), 'speed': c.speed(), 'left': c.left()},
            'quest_next': quest_next(app)}
