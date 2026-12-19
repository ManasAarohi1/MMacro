"""Background mode status, read every second on the Tk thread. While it is on, the shown run is the background one."""
import time

import bgmode
from webui.settings import mod


def live(app):
    cfg = mod(app).game.load_settings()
    if cfg.get('bg_on') is not True or bgmode.WORKER or app.running:
        return {'background': {'on': False}, 'bg_wait': ''}
    s = bgmode.summary(cfg)
    phase = s['phase'] or ('Running' if s['running'] else '')
    if not s['running'] and all(l.endswith('window closed') for l in s['lines']):     # nothing open yet, so show what Start does
        g = mod(app).game
        nxt = ('Background mode: press Start and paste your private server link' if not g.deeplink(g.tidy_link(app.server.get()))
               else 'Background mode: press Start, it asks for your Windows password once' if bgmode.needs_password(cfg)
               else 'Background mode: press Start')
        s['lines'] = [nxt]
    return {'background': {'on': True, 'lines': s['lines'], 'why': getattr(app, '_bg_why', '')},
            'bg_wait': next((l for l in s['lines'] if not l.endswith(('window closed', 'not running'))), ''),
            'running': s['running'], 'phase': phase[:1].upper() + phase[1:],
            'run_s': int(time.time() - s['run_wall']) if s['running'] and s['run_wall'] else 0}
