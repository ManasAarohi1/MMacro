"""Report a bug page: saves the report, sends it, and shows the zip in Explorer when it can't be sent."""
import os
import subprocess
import threading

import bugreport
from webui.settings import mod

MAX, MIN = 4000, 20


def make(app, args):
    wrong = args.get('wrong')
    if not isinstance(wrong, str):
        raise ValueError('wrong is text')
    if len(wrong.strip()) < MIN:
        raise ValueError('Describe the problem in at least %d characters' % MIN)
    if len(wrong) > MAX:
        raise ValueError('Use under %d characters' % MAX)
    if getattr(app, 'report', {}).get('state') == 'sending':
        raise ValueError('Still sending the last report')
    m = mod(app)
    try:
        path = bugreport.make(wrong, m.device_line())
    except OSError as e:
        raise ValueError('Could not save the report: %s' % (e.strerror or e))
    if not bugreport.URL:
        return keep(app, path, '')
    app.report = {'state': 'sending', 'text': 'Sending...'}

    def go():
        try:
            app.report = {'state': 'sent', 'text': 'Sent as report #%d' % bugreport.send(path, m.VERSION)}
        except OSError as e:
            keep(app, path, 'Could not send it: %s. ' % e)
    threading.Thread(target=go, daemon=True).start()
    return app.report


def keep(app, path, why):
    subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
    app.report = {'state': 'saved', 'text': '%sSaved as "%s". Post that file in #bug-reports on Discord.'
                  % (why, os.path.basename(path))}
    return app.report


ACTIONS = {'report.make': make}
