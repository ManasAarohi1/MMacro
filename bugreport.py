"""Report a bug: a zip of the player's words, log ends and settings (no links or passwords), sent to the relay or saved."""
import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile

import plat
import game

URL = 'https://mmacro-reports.manasaarohi.workers.dev'  # the relay's address; empty = save only, the player posts the zip
FOLDER = os.path.join(game.APP_DIR, 'bug reports')
LOG_TAIL = 2 << 20                  # last 2 MB of each log
SMALL = 4 << 10                     # some networks cut the link after ~16 KB, so the retry stays well under
HIDDEN = '(hidden)'
SECRET_KEY = re.compile(r'pw|pass|pin|webhook|hook|server|link|url|cookie|token|secret|ping|user|account|owner|^bg_second$'
                        r'|^bg_ready$|^bg_refused$|^bot_alerts$|^multi_cpu_exempt$|^multi_sol_skip(_sc|_br)?$|^multi_fish_vip$', re.I)
SECRET_TEXT = re.compile(r'https?://\S+|discord(?:app)?\.gg/\S+|roblox\.com/\S+|roblox(?:-player)?:\S+|_\|WARNING[^\s"\']*'
                         r'|[\w+/=-]{40,}|[\w-]{20,}\.[\w-]{6,}\.[\w-]{20,}', re.I)


def clean_text(s):
    """Links, long keys, the home folder and the Windows user name taken out."""
    home = os.path.expanduser('~')
    if len(home) > 3:
        s = re.sub(re.escape(home), '~', s, flags=re.I)
    s = SECRET_TEXT.sub(HIDDEN, s)
    user = os.environ.get('USERNAME' if plat.WIN else 'USER', '')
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


def names():
    """The Windows accounts and alts: the settings hide them, but the log says them."""
    cfg = game.load_settings()
    try:
        with open(os.path.join(game.APP_DIR, 'accounts.json'), encoding='utf-8') as f:
            alts = [a.get('name') for a in json.load(f)]
    except (OSError, ValueError, AttributeError, TypeError):
        alts = []
    return [str(n) for n in [cfg.get('bg_rdp_user'), cfg.get('bg_second'), *alts] if n and len(str(n)) >= 3]


def make(wrong, facts=''):
    """Saves the zip in FOLDER and returns its path."""
    hide = '|'.join(map(re.escape, names()))
    out = lambda s: re.sub(r'(?<!\w)(?:%s)(?!\w)' % hide, HIDDEN, clean_text(s), flags=re.I) if hide else clean_text(s)
    os.makedirs(FOLDER, exist_ok=True)
    path = os.path.join(FOLDER, time.strftime('MMacro bug report %Y-%m-%d %H%M%S.zip'))
    text = 'What went wrong:\n%s\n\n%s\nMade %s\n' % (wrong.strip(), facts, time.strftime('%Y-%m-%d %H:%M:%S %z'))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.txt', out(text))
        z.writestr('settings.json', json.dumps(clean(game.load_settings()), indent=2))
        for name in ('logs.txt', 'crash.txt', 'startup_error.txt'):
            log = tail(os.path.join(game.APP_DIR, name))
            if log:
                z.writestr(name, out(log))
    return path


def shrink(data):
    """The zip cut to SMALL bytes: report, settings and as many of the newest log lines as fit."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {n: z.read(n) for n in z.namelist()}
    keep = len(data) * 20
    while True:
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, b in files.items():
                z.writestr(n, b if n in ('report.txt', 'settings.json') or len(b) <= keep else b[-keep:].split(b'\n', 1)[-1])
        if out.tell() <= SMALL or keep < 512:
            return out.getvalue()
        keep //= 2


def post(text, data, version):
    body = json.dumps({'text': text, 'version': version, 'zip': base64.b64encode(data).decode()}, ensure_ascii=False).encode()
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'MMacro'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)['number']
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e)['error']
        except (ValueError, KeyError, TypeError):
            why = 'the report server had a problem (%d)' % e.code
        raise OSError(why)
    except OSError as e:
        raise ConnectionError('could not reach the report server (%s)' % getattr(e, 'reason', e))
    except (ValueError, KeyError, TypeError) as e:      # it got the report but answered oddly: no second copy
        raise OSError('could not reach the report server (%s)' % e)


def send(path, version):
    """Sends a saved report; returns its number. Raises OSError with a reason the player can read.
    If the link drops, sends once more with a small zip (the full one stays saved)."""
    with open(path, 'rb') as f:
        data = f.read()
    with zipfile.ZipFile(path) as z:
        text = z.read('report.txt').decode('utf-8', 'replace')
    try:
        return post(text, data, version)
    except ConnectionError:
        if len(data) <= SMALL:
            raise
        return post(text[:1000], shrink(data), version)
