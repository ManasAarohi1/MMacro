"""With the web UI on, tk is hidden, so tk message boxes would open out of sight and hold the app.
install() swaps them: show* become page toasts, ask* become page dialogs."""
import itertools
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog

import warn
from webui import live_core

TIMEOUT_S = 300                 # unanswered: the safe answer
_ids = itertools.count(1)
_open = {}                      # id -> {'d': what the page shows, 'done': Event, 'value': answer}
_lock = threading.Lock()
_real = {}
_app = None
YES, NO = ['Yes', True], ['No', False]
ASKS = {                        # buttons, safe answer (always the last button)
    'askyesno': ([YES, NO], False),
    'askokcancel': ([['OK', True], ['Cancel', False]], False),
    'askretrycancel': ([['Retry', True], ['Cancel', False]], False),
    'askquestion': ([['Yes', 'yes'], ['No', 'no']], 'no'),
    'askyesnocancel': ([YES, NO, ['Cancel', None]], None),
}


def _drain(app):
    """Apply queued app updates, as the app's pump does. Used while a dialog holds the main loop."""
    try:
        while True:
            app._apply(app.updates.get_nowait())
    except queue.Empty:
        pass
    except tk.TclError:
        pass
    except Exception as e:
        app._oops(type(e), e, None)


def _wait(done):
    """Wait for the answer while Tk keeps running, so the page's calls still get answered."""
    app, end = _app, time.monotonic() + TIMEOUT_S
    if app is None or threading.current_thread() is not threading.main_thread():
        done.wait(TIMEOUT_S)
        return
    flag = tk.BooleanVar(app.root)

    def check():
        try:
            _drain(app)
            if done.is_set() or time.monotonic() > end:
                flag.set(True)
            else:
                app.root.after(50, check)
        except tk.TclError:             # app closing
            flag.set(True)
    app.root.after(0, check)
    app.root.wait_variable(flag)


def _ask(kind, title, text, buttons, safe, field=None, wait=0):
    d = {'id': next(_ids), 'kind': kind, 'title': str(title or ''), 'text': str(text or ''),
         'buttons': buttons, 'safe': safe, 'field': field, 'wait': wait}
    box = {'d': d, 'done': threading.Event(), 'value': safe}
    with _lock:
        _open[d['id']] = box
    try:
        _wait(box['done'])
    finally:
        with _lock:
            _open.pop(d['id'], None)
    return box['value']


def _asker(kind):
    buttons, safe = ASKS[kind]
    return lambda title=None, message=None, **kw: _ask(kind, title, message, buttons, safe)


def _shower(kind):
    def show(title=None, message=None, **kw):
        text = str(message or '')
        if title and title != 'MMacro':
            text = '%s\n%s' % (title, text)
        live_core.push(_app, text, '' if kind == 'showinfo' else 'bad', 4000 + 40 * len(text))
        return 'ok'
    return show


def askstring(title, prompt, **kw):
    field = {'value': str(kw.get('initialvalue') or ''), 'secret': bool(kw.get('show'))}
    return _ask('askstring', title, prompt, [['OK', True], ['Cancel', None]], None, field)


def sure(title, text, parent=None):
    return _ask('sure', title, text, [YES, NO], False, wait=warn.WAIT_S)


def pending():
    with _lock:
        return [b['d'] for b in _open.values()]


def answer(app, args):
    """The page's answer: one of the dialog's buttons, or the typed text (None = Cancel)."""
    with _lock:
        box = _open.get(args.get('id'))
        if box is None:
            raise ValueError('that question is closed')
        v, d = args.get('value'), box['d']
        if d['field'] is not None:
            if not (v is None or isinstance(v, str) and len(v) <= 1000):
                raise ValueError('bad answer')
        elif not any(type(v) is type(b[1]) and v == b[1] for b in d['buttons']):
            raise ValueError('bad answer')
        box['value'] = v
        box['done'].set()
    return True


def install(app):
    global _app
    _app = app
    swaps = [(messagebox, n, _shower(n)) for n in ('showinfo', 'showwarning', 'showerror')]
    swaps += [(messagebox, n, _asker(n)) for n in ASKS] + [(simpledialog, 'askstring', askstring), (warn, 'sure', sure)]
    for mod, name, fn in swaps:
        _real.setdefault((mod, name), getattr(mod, name))
        setattr(mod, name, fn)


def uninstall():
    """Back to Tk boxes. Open questions get their safe answer."""
    for (mod, name), fn in _real.items():
        setattr(mod, name, fn)
    _real.clear()
    with _lock:
        for box in _open.values():
            box['done'].set()
