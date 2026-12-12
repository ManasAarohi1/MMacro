"""Report a bug: one zip with the player's words, the end of logs.txt and settings without links or passwords,
sent to the developer's report relay or kept for Discord."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile

import game

URL = 'https://mmacro-reports.manasaarohi.workers.dev'  # the relay's address; empty = save only, the player posts the zip
FOLDER = os.path.join(game.APP_DIR, 'bug reports')
LOG_TAIL = 2 << 20                  # last 2 MB of each log
HIDDEN = '(hidden)'
SECRET_KEY = re.compile(r'pw|pass|pin|webhook|hook|server|link|url|cookie|token|secret|ping|user|account|^bg_second$', re.I)
SECRET_TEXT = re.compile(r'https?://\S+|discord(?:app)?\.gg/\S+|roblox\.com/\S+|_\|WARNING[^\s"\']*|[\w+/=-]{40,}', re.I)


def clean_text(s):
    """Links, long keys, the home folder and the Windows user name taken out."""
    home = os.path.expanduser('~')
    if len(home) > 3:
        s = re.sub(re.escape(home), '~', s, flags=re.I)
    s = SECRET_TEXT.sub(HIDDEN, s)
    user = os.environ.get('USERNAME', '')
    if len(user) >= 3:
        s = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(user), '(user)', s, flags=re.I)
    return s


def clean(v, key=''):
    """Settings as they are, but secret-looking keys keep only whether they are set."""
    if SECRET_KEY.search(key) and not isinstance(v, bool):
        return HIDDEN if v not in ('', None, 0, [], {}) else v
    if isinstance(v, dict):
        return {k: clean(x, str(k)) for k, x in v.items()}
    if isinstance(v, list):
        return [clean(x) for x in v]
    return clean_text(v) if isinstance(v, str) else v


def tail(path):
    try:
        with open(path, 'rb') as f:
            f.seek(max(0, os.path.getsize(path) - LOG_TAIL))
            data = f.read()
    except OSError:
        return ''
    if len(data) >= LOG_TAIL:
        data = data.split(b'\n', 1)[-1]
    return data.decode('utf-8', 'replace')


def make(wrong, facts=''):
    """Saves the zip in FOLDER and returns its path."""
    os.makedirs(FOLDER, exist_ok=True)
    path = os.path.join(FOLDER, time.strftime('MMacro bug report %Y-%m-%d %H%M%S.zip'))
    text = 'What went wrong:\n%s\n\n%s\nMade %s\n' % (wrong.strip(), facts, time.strftime('%Y-%m-%d %H:%M:%S %z'))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.txt', clean_text(text))
        z.writestr('settings.json', json.dumps(clean(game.load_settings()), indent=2))
        for name in ('logs.txt', 'crash.txt', 'startup_error.txt'):
            log = tail(os.path.join(game.APP_DIR, name))
            if log:
                z.writestr(name, clean_text(log))
    return path


def send(path, version):
    """Sends a saved report; returns its number. Raises OSError with a reason the player can read."""
    with open(path, 'rb') as f:
        data = f.read()
    with zipfile.ZipFile(path) as z:
        text = z.read('report.txt').decode('utf-8', 'replace')
    body = json.dumps({'text': text, 'version': version, 'zip': base64.b64encode(data).decode()}).encode()
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'MMacro'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)['number']
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e)['error']
        except (ValueError, KeyError, TypeError):
            why = 'the report server said %d' % e.code
        raise OSError(why)
    except (urllib.error.URLError, ValueError, KeyError, TypeError) as e:
        raise OSError('could not reach the report server (%s)' % getattr(e, 'reason', e))
