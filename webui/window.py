"""The web UI's native window (pywebview + WebView2), run as its own process.
Start with: pythonw -m webui.window <url> <app pid>, or MMacro.exe --webui-window <url> <app pid>.
Exits 3 when WebView2 is missing, so the app falls back to its tk window."""
import ctypes
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request

import plat

HERE = os.path.dirname(os.path.abspath(__file__))
BG = '#141415'


def _post(url, body):
    u = urllib.parse.urlsplit(url)
    req = urllib.request.Request('%s://%s/api/do' % (u.scheme, u.netloc), json.dumps(body).encode(),
                                 {'Content-Type': 'application/json', 'X-Token': os.environ.get('MMACRO_TOKEN', '')})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as r:     # never by a proxy
        return json.load(r)


class Api:
    """window.pywebview.api for the page."""

    def __init__(self, pid):
        # ponytail: private (_) on purpose: pywebview walks public attributes and
        # never ends on the .NET Window objects (stack overflow in the exe).
        self._pid = pid
        self._window = None

    def pick_ahk(self):
        """Native open-file box for an AutoHotkey walk script; its path, or '' when cancelled."""
        import webview
        kind = webview.FileDialog.OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
        got = self._window.create_file_dialog(kind, file_types=('AutoHotkey script (*.ahk)', 'All files (*.*)'))
        return got[0] if got else ''

    def lend_focus(self):
        """Lets the app's own dialogs (tk boxes) come to the front after a click here."""
        if plat.WIN:
            ctypes.windll.user32.AllowSetForegroundWindow(self._pid)
        return True


def _wait_gone(pid):
    if plat.WIN:
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)           # SYNCHRONIZE
        if h:
            k.WaitForSingleObject(h, 0xFFFFFFFF)
        return
    while os.getppid() == pid:                              # the app started us; a new parent means it is gone
        time.sleep(1)


def _when_app_dies(pid, window):
    _wait_gone(pid)
    try:
        window.destroy()
    finally:
        threading.Timer(3, lambda: os._exit(0)).start()


def main(url, pid):
    url = os.environ.get('MMACRO_URL', '') if url == 'env' else url
    if plat.LINUX:                     # Qt window: without its X11 parts it can still open on a Wayland desktop
        os.environ.setdefault('QT_QPA_PLATFORM', 'xcb;wayland')
        for name in ('QT_PLUGIN_PATH', 'QML2_IMPORT_PATH'):     # a KDE desktop's own Qt parts do not fit the Qt MMacro brings
            os.environ.pop(name, None)
        # Qt window: Ubuntu 24.04 and its relatives forbid the page sandbox Qt wants, and the window then stays
        # blank. The only page shown is MMacro's own, from this computer, so it runs without that sandbox.
        os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
        os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--no-proxy-server')    # the page is on this computer
        os.environ.setdefault('WEBKIT_DISABLE_DMABUF_RENDERER', '1')     # GTK window: stays blank on some graphics cards
    for wait in (2.0, None):           # .NET can fail on the first open (still being scanned): retry once, then quit
        try:
            import webview
            if plat.WIN:
                from webview.platforms import winforms
            break
        except Exception as e:
            sys.stderr.write('web window could not load: %s: %s\n' % (type(e).__name__, e))
            if wait is None:
                sys.exit(3)            # the app opens its own window instead of a crash box
            time.sleep(wait)
    if plat.WIN and winforms.renderer != 'edgechromium':
        sys.stderr.write('WebView2 runtime not found (renderer=%s)\n' % winforms.renderer)
        sys.exit(3)
    at = os.environ.get('MMACRO_WEBUI_AT', '')          # "x,y" for tests on another monitor
    x, y = (int(v) for v in at.split(',')) if at else (None, None)
    api = Api(pid)
    window = api._window = webview.create_window('MMacro', url, js_api=api, width=1140, height=760, x=x, y=y,
                                                min_size=(900, 560), background_color=BG)

    def closing():
        try:
            return _post(url, {'action': 'close'}).get('result') != 'stopping'     # False keeps it open
        except Exception:
            return True                                 # app already gone

    def shown():
        try:
            hwnd = window.native.Handle.ToInt32()
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)   # dark title bar
        except Exception:
            pass

    def menus():                        # right-click Cut/Copy/Paste in text boxes; pywebview turns the menu off
        try:
            from System import Action
            f = window.native
            f.Invoke(Action(lambda: setattr(f.browser.webview.CoreWebView2.Settings, 'AreDefaultContextMenusEnabled', True)))
        except Exception:
            pass

    def step(what):                     # the app logs our last lines when the page never loads
        return lambda *a: sys.stderr.write('web window %s (%s)\n' % (what, getattr(webview.guilib, '__name__', '?'))) and sys.stderr.flush()

    window.events.closing += closing
    window.events.shown += shown
    window.events.shown += step('shown')
    window.events.loaded += step('page loaded')
    if plat.WIN:
        window.events.loaded += menus
    threading.Thread(target=_when_app_dies, args=(pid, window), daemon=True).start()
    icon = os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(HERE)), 'icon.ico')
    webview.start(gui='edgechromium' if plat.WIN else os.environ.get('MMACRO_WEBUI_GUI'), icon=icon if plat.WIN and os.path.isfile(icon) else None, private_mode=True)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
