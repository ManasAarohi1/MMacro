"""Macro and core page data, read every second on the Tk thread."""
from webui.settings import mod


def live(app):
    m = mod(app)
    return {
        'clip_capturing': bool(getattr(app, '_capturing', False)),
        'clip_big': [q for q, h in m.clipper.HEIGHTS.items() if h > 1080],
        'equip_hint': app.equip_hint.cget('text'),
        'equip_bad': app.equip_hint.cget('fg') == m.BAD,
    }
