"""Local web UI: a small HTTP server on 127.0.0.1 for the page in webui/window.py.
Tk vars and App are only touched on the Tk thread, through App's _set(call=...) queue."""
import gzip
import importlib
import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import plat
from webui import dialogs, settings

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, 'static')
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.json': 'application/json'}
READY_S = 25            # window must load the page this soon, else the tk window comes back
BODY_MAX = 256 << 10


# ponytail: fixed list, so a frozen build that lost one fails here instead of opening without it
PLUGINS = {'actions': ('core', 'macro', 'fishing', 'items', 'biomes', 'credits', 'discord', 'profiles',
 'multi_launch', 'multi_admin', 'multi_windows', 'multi_cpu', 'multi_hooks', 'multi_sol', 'multi_actions', 'multi_web', 'background', 'report'),
           'live': ('core', 'macro', 'fishing', 'items', 'biomes', 'discord', 'report', 'multi_launch', 'multi_admin', 'multi_windows', 'multi_cpu', 'multi_hooks', 'multi_sol', 'multi_actions', 'multi_web', 'background')}


def _plugins(kind):
    """webui/<kind>_<page>.py for each page that has one."""
    return [importlib.import_module('webui.%s_%s' % (kind, page)) for page in PLUGINS[kind]]


ACTIONS = {}
for _m in _plugins('actions'):
    ACTIONS.update(_m.ACTIONS)
ACTIONS['dialog.answer'] = dialogs.answer
LIVES = dict(zip(PLUGINS['live'], (m.live for m in _plugins('live'))))
# Live parts each page reads (checked by lab/test_live_keys.py). core and background are always read.
# A page not listed here gets everything.
PAGE_LIVES = {'': (), 'dashboard': ('items', 'fishing'), 'macro': ('macro',), 'fishing': ('fishing',),
              'items': ('items', 'fishing'), 'merchant': (), 'biomes': ('biomes',), 'credits': (), 'report': ('report',), 'discord': ('discord',),
              'accounts': ('macro', 'multi_launch', 'multi_admin', 'multi_windows', 'multi_cpu', 'multi_hooks', 'multi_sol',
                           'multi_actions', 'multi_web')}


def on_tk(app, fn, timeout=10.0):
    """Run fn() on the Tk thread and return its result (or raise what it raised)."""
    done, box = threading.Event(), {}

    def call():
        try:
            box['v'] = fn()
        except BaseException as e:
            box['e'] = e
        done.set()
    app._set(call=call)
    if not done.wait(timeout):
        raise TimeoutError('the app is busy')
    if 'e' in box:
        raise box['e']
    return box['v']


_failed = set()


def _part(app, name, fn, default):
    """One setting or live block of the state. A part that fails is left out and logged once, so the page still loads."""
    try:
        return fn()
    except Exception as e:
        if name not in _failed:
            _failed.add(name)
            settings.mod(app).note('webui', 'ERROR state_failed part=%s type=%s msg="%s"' % (name, type(e).__name__, e))
        return default


def state(app, page=None):
    """Settings and the live data for `page` ('' = only what the shell needs, None = every page)."""
    cfg = settings.mod(app).game.load_settings()
    out = {'settings': {k: '' if k in settings.SECRET else _part(app, k, lambda: settings.get(app, k, cfg), None)
                        for k in settings.SETTINGS}, 'live': {},
           'choices': {k: _part(app, 'choices_' + k, lambda: [list(c) for c in settings.alts(app)], [])
                       for k, s in settings.SETTINGS.items() if s.get('choices') is settings.alts}}
    want = PAGE_LIVES.get(page) if page is not None else None
    for name, live in LIVES.items():
        if want is None or name in ('core', 'background') or name in want:
            out['live'].update(_part(app, 'live_' + name, lambda: live(app), {}))
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = 'MMacro'
    sys_version = ''

    def log_message(self, *a):          # pythonw has no stderr
        pass

    def _send(self, code, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.server.seen = (self.server.seen[0] + 1, (self.server.seen[1] + ' ' + '%s=%s' % (urllib.parse.urlsplit(self.path).path, code))[-300:].strip())
        # small answers: a network filter on some PCs (DPI bypass tools) stalls any connection past about 16 KB
        packed = len(data) > 1024 and not kind.startswith('image/') and 'gzip' in (self.headers.get('Accept-Encoding') or '')
        if packed:
            data = gzip.compress(data, 6)
        self.send_response(code)
        self.send_header('Content-Type', kind)
        if packed:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' "
                         "'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self):
        """Only this server's own page: right Host (no DNS rebinding) and origin."""
        host = '127.0.0.1:%d' % self.server.server_port
        if self.headers.get('Host') != host:
            return False
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + host:
            return False
        return True

    def _token_ok(self, given):
        return isinstance(given, str) and secrets.compare_digest(given, self.server.token)

    def do_GET(self):
        self.server.begun += 1
        if not self._allowed():
            return self._send(403, {'error': 'forbidden'})
        url = urllib.parse.urlsplit(self.path)
        if url.path.startswith('/api/'):
            return self._api(url.path, None, url.query)
        if url.path == '/hello':        # the page says how far it got and what went wrong, for the log if it never loads
            said = ''.join(c if c.isprintable() and c != '"' else ' ' for c in urllib.parse.unquote(url.query))[:200]
            self.server.said = (self.server.said + ' | ' + said)[-600:]
            return self._send(204, b'')
        if url.path in ('/', '/index.html'):
            rel = 'index.html'
        else:
            rel = urllib.parse.unquote(url.path)[1:]
        if not rel or rel[0] == '/' or '\\' in rel or ':' in rel:     # before any path call: a UNC path dials out
            return self._send(404, {'error': 'not found'})
        try:
            path = os.path.realpath(os.path.join(STATIC, rel))
            root = os.path.realpath(STATIC)
            if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
                return self._send(404, {'error': 'not found'})
            with open(path, 'rb') as f:
                data = f.read()
        except (OSError, ValueError):
            return self._send(404, {'error': 'not found'})
        self._send(200, data, TYPES.get(os.path.splitext(path)[1].lower(), 'application/octet-stream'))

    def do_POST(self):
        self.server.begun += 1
        if self._allowed() and self.path == '/api/claim':      # the page trades its one-time code for the token
            code = self.headers.get('X-Code', '')
            if code and code in self.server.codes and time.monotonic() - self.server.codes[code] < CODE_S:
                self.server.codes.clear()
                return self._send(200, {'token': self.server.token})
            return self._send(403, {'error': 'forbidden'})
        if not self._allowed() or not self._token_ok(self.headers.get('X-Token')):     # before the body is read
            return self._send(403, {'error': 'forbidden'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= BODY_MAX:
            return self._send(413 if n > BODY_MAX else 400, {'error': 'bad body'})
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except (ValueError, RecursionError):
            return self._send(400, {'error': 'bad json'})
        if not isinstance(body, dict):
            return self._send(400, {'error': 'bad json'})
        self._api(urllib.parse.urlsplit(self.path).path, body)

    def _api(self, path, body, query=''):
        if not self._token_ok(self.headers.get('X-Token')):
            return self._send(403, {'error': 'forbidden'})
        app = self.server.app
        try:
            if path == '/api/state' and body is None:
                page = urllib.parse.parse_qs(query, keep_blank_values=True).get('page', [None])[0]
                out = on_tk(app, lambda: state(app, page), 5)
                self.server.ready.set()
                return self._send(200, out)
            if path == '/api/meta' and body is None:
                m = settings.mod(app)
                return self._send(200, on_tk(app, lambda: {
                    'settings': settings.meta(app), 'version': m.VERSION, 'actions': sorted(ACTIONS),
                    'pages': [{'key': k, 'title': t, 'sub': s} for k, t, s in m.PAGES]}, 5))
            if path == '/api/set' and body is not None:
                key = body.get('key')
                if not isinstance(key, str) or key not in settings.SETTINGS:
                    return self._send(400, {'error': 'unknown setting'})
                return self._send(200, {'ok': True, 'value': on_tk(app, lambda: settings.put(app, key, body.get('value')))})
            if path == '/api/do' and body is not None:
                fn = ACTIONS.get(body.get('action')) if isinstance(body.get('action'), str) else None
                args = body.get('args') or {}
                if fn is None or not isinstance(args, dict):
                    return self._send(400, {'error': 'unknown action'})
                return self._send(200, {'ok': True, 'result': on_tk(app, lambda: fn(app, args))})
        except ValueError as e:
            return self._send(400, {'error': str(e)})
        except TimeoutError as e:
            return self._send(503, {'error': str(e)})
        except Exception as e:
            settings.mod(app).note('webui', 'ERROR api_failed path=%s type=%s msg="%s"' % (path, type(e).__name__, e))
            return self._send(500, {'error': '%s: %s' % (type(e).__name__, e)})
        self._send(404, {'error': 'not found'})


CODE_S = 60


def link(srv):
    """Page url with a code good for one claim within a minute; a new link voids the last. Other accounts can read a
    process's command line, so neither this nor the token goes there (see handoff)."""
    code = secrets.token_urlsafe(24)
    srv.codes = {code: time.monotonic()}
    return 'http://127.0.0.1:%d/?c=%s' % (srv.server_port, code)


def handoff(srv):
    """A file only this account can read that sends the browser on to a new link: its path is all a command line shows."""
    path = os.path.join(plat.data_dir(), 'open.html')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        os.chmod(path + '.tmp', 0o600)
        f.write('<meta http-equiv="refresh" content="0;url=%s">' % link(srv))
    os.replace(path + '.tmp', path)
    return pathlib.Path(path).as_uri()


def serve(app):
    """Start the server in a thread; returns (server, page url)."""
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    srv.daemon_threads = True
    srv.app, srv.token, srv.ready = app, secrets.token_urlsafe(24), threading.Event()
    srv.said, srv.begun = '', 0          # what the page reported; requests that arrived (more than answered = one hangs)
    srv.seen = (0, '')                  # requests answered, and the last one: says how far a page that never loads got
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, link(srv)


def window_command():
    """pywebview owns its process's main thread, and tk owns ours: the window is its own process. Its link and the
    token go in its environment (window_env), which other accounts cannot read."""
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--webui-window', 'env', str(os.getpid())]
    exe = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    return [exe if os.path.isfile(exe) else sys.executable, '-m', 'webui.window', 'env', str(os.getpid())]


def window_env(srv, **more):
    return dict(os.environ, MMACRO_URL=link(srv), MMACRO_TOKEN=srv.token, **more)


def browser_command(url):
    """The page in a browser window of its own (no tabs, no address bar), for a PC without the web window's parts."""
    for name in ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'brave-browser', 'brave',
                 'microsoft-edge', 'vivaldi'):
        exe = shutil.which(name)
        if exe:         # its own profile folder: the browser then stays one process that ends when the window closes
            return [exe, '--app=' + url, '--user-data-dir=' + os.path.join(plat.data_dir(), 'browser'),
                    '--no-first-run', '--no-default-browser-check', '--window-size=1140,760']
    return None


def flatpak_browser(url):
    """The same window from a Chromium-kind browser installed as a Flatpak, or None."""
    if not plat.LINUX or not shutil.which('flatpak'):
        return None
    for app in ('org.chromium.Chromium', 'com.google.Chrome', 'com.brave.Browser', 'com.microsoft.Edge', 'com.vivaldi.Vivaldi'):
        for base in ('/var/lib/flatpak', os.path.expanduser('~/.local/share/flatpak')):
            if os.path.isdir(os.path.join(base, 'app', app)):
                return ['flatpak', 'run', app, '--app=' + url, '--window-size=1140,760']
    return None


def other_ways(srv):
    """Off Windows: more ways to show the page, tried in turn when the web window does not load it. Each gets a new link."""
    if plat.WIN:
        return
    if plat.LINUX:      # the other kind of window, drawn without the graphics card
        yield 'qt', window_command(), window_env(srv, MMACRO_WEBUI_GUI='qt',
                                                 QTWEBENGINE_CHROMIUM_FLAGS='--no-proxy-server --disable-gpu')
    cmd = browser_command(handoff(srv))
    if cmd:
        yield 'browser', cmd, None
    cmd = flatpak_browser(link(srv))      # ponytail: a Flatpak browser may not see MMacro's folder, so the link goes
                                          # on its command line: one use, one minute
    if cmd:
        yield 'flatpak browser', cmd, None
    # Whatever browser is the default, from the package manager or a Flatpak. Python's own opener knows xdg-open,
    # gio and the usual browser names, so it also works on a desktop without xdg-open.
    url = handoff(srv)
    yield 'default browser', [sys.executable, '-m', 'webbrowser', url] if plat.LINUX else ['/usr/bin/open', url], None


HANDED = ('flatpak browser', 'default browser')     # these only hand the page to a browser and end: no window to watch


def unblock(base):
    """A zip unpacked by Windows marks every file as downloaded, and .NET then won't load the window's DLLs."""
    for d, _, files in os.walk(base):
        for f in files:
            if f.lower().endswith('.dll'):
                try:
                    os.remove(os.path.join(d, f) + ':Zone.Identifier')
                except OSError:
                    pass


def launch(app):
    """Web UI in its own window, tk window hidden. Falls back to the tk window if the web one can't open."""
    m = settings.mod(app)
    try:
        srv, _ = serve(app)
        if getattr(sys, 'frozen', False):
            unblock(getattr(sys, '_MEIPASS', os.path.dirname(sys.executable)))
        err = tempfile.TemporaryFile()
        proc = subprocess.Popen(window_command(), cwd=os.path.dirname(HERE), env=window_env(srv),
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                creationflags=0x08000000 if plat.WIN else 0)       # no console window
    except Exception as e:
        m.note('webui', 'WARN webui_off reason="%s: %s" ui=tk' % (type(e).__name__, e))
        return None
    app.root.withdraw()
    app.webui, srv.proc = srv, proc
    dialogs.install(app)                # tk boxes would open hidden and hold the app
    m.note('webui', 'webui_started port=%d pid=%d' % (srv.server_port, proc.pid))
    threading.Thread(target=_watch, args=(app, srv, proc, err), daemon=True).start()
    return srv


def end_window(proc):
    """Shut the window process and wait: in the onefile exe it shares our unpack folder, which can't go while it runs."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(3)


def _tail(err):
    try:
        err.seek(0)
        lines = [line.strip() for line in err.read().decode('utf-8', 'replace').splitlines() if line.strip()]
        return ' | '.join(lines[-3:])[-400:].replace('"', "'")
    except Exception:
        return ''


def _watch(app, srv, proc, err):
    m = settings.mod(app)
    end = time.monotonic() + READY_S
    ways, way = other_ways(srv), 'window'
    while not srv.ready.wait(0.25):
        gone = proc.poll() is not None and way not in HANDED
        if gone or time.monotonic() > end:
            why = 'window exited code=%s' % proc.returncode if gone else 'page never loaded'
            try:
                busy = 'no' if on_tk(app, lambda: True, 2) else '?'
            except Exception as e:
                busy = type(e).__name__
            stalled = '/app.js=200' in srv.seen[1] and 'script started' not in srv.said
            detail = '%s | arrived=%d requests=%d trail=%s app_busy=%s page_said=%s' % ((_tail(err), srv.begun) + srv.seen + (busy, srv.said.strip(' |') or 'nothing'))
            if stalled:                 # sent in full, never ran: seen with a DPI bypass tool (zapret, nfqws) filtering this PC's own traffic
                detail += ' hint=the page was sent but did not arrive whole. A network filter on this PC may be holding up local connections: leave 127.0.0.1 out of it'
            srv.seen, srv.said = (srv.seen[0], ''), ''
            end_window(proc)
            for way, cmd, env in ways:
                try:
                    err.seek(0)
                    err.truncate()
                    proc = srv.proc = subprocess.Popen(cmd, cwd=os.path.dirname(HERE), env=env, stdin=subprocess.DEVNULL,
                                                       stdout=subprocess.DEVNULL, stderr=err)
                except OSError:
                    continue
                m.note('webui', 'WARN webui_window_off reason="%s" detail="%s" ui=%s' % (why, detail, way.replace(' ', '_')))
                print('MMacro: FALLBACK in use. The window before this one did not work (%s: %s). Trying: %s.'
                      % (why, detail, way), flush=True)
                end = time.monotonic() + READY_S
                break
            else:
                m.note('webui', 'WARN webui_off reason="%s" detail="%s" ui=tk' % (why, detail))
                if not plat.WIN:
                    print('MMacro: FALLBACK in use. The web window did not work (%s: %s), so MMacro shows its plainer window.'
                          % (why, detail), flush=True)
                srv.shutdown()
                dialogs.uninstall()
                app.webui = None
                app._set(call=app.root.deiconify)
                return
    if way != 'window':
        m.note('webui', 'webui_shown ui=%s' % way.replace(' ', '_'))
    if way in HANDED:
        print('MMacro is open in your web browser. If you close that tab, open http://127.0.0.1:%d/ again in the '
              'same browser. To quit MMacro, close this terminal window.' % srv.server_port, flush=True)
        return
    code = proc.wait()
    m.note('webui', 'webui_window_closed code=%s detail="%s"' % (code, _tail(err) if code else ''))
    if app.running:                     # crashed mid-run: stop first, as the tk X would
        app._set(action='stop')
        end = time.monotonic() + 60
        while app.running and time.monotonic() < end:
            time.sleep(0.5)
    app._set(action='quit')
    time.sleep(10)
    os._exit(0)                         # quit never got through
