"""Local web UI: a small HTTP server on 127.0.0.1 for the page in webui/window.py's native window.
Every touch of tk vars or App runs on the Tk thread (App's own _set(call=...) queue)."""
import importlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
# Live parts each page reads (lab/test_live_keys.py checks this against the page scripts). core and background
# always: the shell and Start read them. A page not listed here gets everything.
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


def state(app, page=None):
    """Settings and the live data for `page` ('' = only what the shell needs, None = every page)."""
    cfg = settings.mod(app).game.load_settings()
    out = {'settings': {k: '' if k in settings.SECRET else settings.get(app, k, cfg) for k in settings.SETTINGS}, 'live': {}}
    want = PAGE_LIVES.get(page) if page is not None else None
    for name, live in LIVES.items():
        if want is None or name in ('core', 'background') or name in want:
            out['live'].update(live(app))
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = 'MMacro'
    sys_version = ''

    def log_message(self, *a):          # pythonw has no stderr
        pass

    def _send(self, code, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' "
                         "'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self):
        """Only this server's own page: right Host (no DNS rebinding) and, for /api, the token."""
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
        if not self._allowed():
            return self._send(403, {'error': 'forbidden'})
        url = urllib.parse.urlsplit(self.path)
        if url.path.startswith('/api/'):
            return self._api(url.path, None, url.query)
        if url.path in ('/', '/index.html'):
            if not self._token_ok(urllib.parse.parse_qs(url.query).get('t', [''])[0]):
                return self._send(403, {'error': 'forbidden'})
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


def serve(app):
    """Start the server in a thread; returns (server, page url with the token)."""
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    srv.daemon_threads = True
    srv.app, srv.token, srv.ready = app, secrets.token_urlsafe(24), threading.Event()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d/?t=%s' % (srv.server_port, srv.token)


def window_command(url):
    """pywebview owns its process's main thread, and tk owns ours: the window is its own process."""
    if getattr(sys, 'frozen', False):
        return [sys.executable, '--webui-window', url, str(os.getpid())]
    exe = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    return [exe if os.path.isfile(exe) else sys.executable, '-m', 'webui.window', url, str(os.getpid())]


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
        srv, url = serve(app)
        if getattr(sys, 'frozen', False):
            unblock(getattr(sys, '_MEIPASS', os.path.dirname(sys.executable)))
        err = tempfile.TemporaryFile()
        proc = subprocess.Popen(window_command(url), cwd=os.path.dirname(HERE),
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                creationflags=0x08000000)       # no console window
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
        lines = err.read().decode('utf-8', 'replace').strip().splitlines()
        return (lines[-1] if lines else '')[:300].replace('"', "'")
    except Exception:
        return ''


def _watch(app, srv, proc, err):
    m = settings.mod(app)
    end = time.monotonic() + READY_S
    while not srv.ready.wait(0.25):
        if proc.poll() is not None or time.monotonic() > end:
            why = 'window exited code=%s' % proc.returncode if proc.poll() is not None else 'page never loaded'
            m.note('webui', 'WARN webui_off reason="%s" detail="%s" ui=tk' % (why, _tail(err)))
            end_window(proc)
            srv.shutdown()
            dialogs.uninstall()
            app.webui = None
            app._set(call=app.root.deiconify)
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
