# Ported from M.J.JARAM (https://github.com/ManasAarohi1/M.J.JARAM) by Jirach1, Cresqnt and Manas.
# Licensed under the GNU Affero General Public License v3.0: see LICENSES/AGPL-3.0.md and NOTICE.
"""Tracks several accounts' Roblox logs at once, grouped by the server each one is in."""
import json
import os
import re
import threading
import time
from collections import deque

import game

COUNTS = os.path.join(game.APP_DIR, 'scope_counts.json')
FOUND = os.path.join(game.APP_DIR, 'scope_found.jsonl')     # one line per find, for counts over time
FOUND_KEEP_S = 31 * 86400
MERCHANTS = {'18247420806': 'Jester', '18247165978': 'Mari', '97148159887178': 'Rin'}
MERCHANT_S = 300.0                  # one visit per server
_JOB = re.compile(r"Joining game '([0-9a-fA-F-]+)'")
_ASSET = re.compile(r'rbxassetid://(\d+)')
_PLAYER = re.compile(r'load failed in Workspace\.([0-9A-Za-z]+(?:_[0-9A-Za-z]+)?)\.Humanoid\.Clothes:')

_lock = threading.RLock()
_accounts = {}                      # name -> path, pos, tail, quiet, job, pending, menu
_servers = {}                       # job -> biome, since, merchants
# ponytail: servers are never dropped (a rejoin keeps its biome); a few bytes each
_sent = {}
_counts = None
_found = None                       # [(time, kind, name)] of the last FOUND_KEEP_S
_times = {}                         # stage -> last 200 timings in ms


def _load():
    global _counts
    if _counts is None:
        try:
            with open(COUNTS, encoding='utf-8') as f:
                _counts = json.load(f)
        except (OSError, ValueError):
            _counts = {}
    return _counts


def counts():
    """All-time {'biome': {name: n}, 'merchant': {name: n}}."""
    with _lock:
        return {k: dict(v) for k, v in _load().items()}


def _bump(kind, name):
    c = _load().setdefault(kind, {})
    c[name] = c.get(name, 0) + 1
    now = time.time()
    _found_list().append((now, kind, name))
    try:
        os.makedirs(os.path.dirname(COUNTS), exist_ok=True)
        with open(COUNTS + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(_counts, f)
        os.replace(COUNTS + '.tmp', COUNTS)
        with open(FOUND, 'a', encoding='utf-8') as f:
            f.write(json.dumps([round(now), kind, name]) + '\n')
    except OSError:
        pass


def _found_list():
    """Loaded once; finds older than FOUND_KEEP_S are dropped from the file too."""
    global _found
    if _found is None:
        rows, cut = [], time.time() - FOUND_KEEP_S
        try:
            with open(FOUND, encoding='utf-8') as f:
                for line in f:
                    try:
                        rows.append(tuple(json.loads(line)))
                    except ValueError:
                        pass
        except OSError:
            pass
        _found = [r for r in rows if len(r) == 3 and r[0] >= cut]
        if len(_found) < len(rows):
            try:
                with open(FOUND + '.tmp', 'w', encoding='utf-8') as f:
                    f.writelines(json.dumps(list(r)) + '\n' for r in _found)
                os.replace(FOUND + '.tmp', FOUND)
            except OSError:
                pass
    return _found


def found(seconds=0, now=None):
    """{'biome': {name: n}, 'merchant': {name: n}} found in the last `seconds`; 0 = all time."""
    if not seconds:
        return counts()
    cut = (time.time() if now is None else now) - seconds
    out = {'biome': {}, 'merchant': {}}
    with _lock:
        for t, kind, name in _found_list():
            if t >= cut and kind in out:
                out[kind][name] = out[kind].get(name, 0) + 1
    return out


def sample(stage, ms):
    """One timing for the detection page: 'detect' (log line to read), 'cycle' (one pass), 'webhook' (queued to sent)."""
    with _lock:
        _times.setdefault(stage, deque(maxlen=200)).append(ms)


def timings():
    """{stage: {last, p50, p95, max, n}} in ms."""
    with _lock:
        got = {k: list(v) for k, v in _times.items() if v}
    out = {}
    for k, v in got.items():
        s = sorted(v)
        out[k] = {'last': round(v[-1]), 'p50': round(s[len(s) // 2]), 'p95': round(s[min(len(s) - 1, int(len(s) * .95))]),
                  'max': round(s[-1]), 'n': len(s)}
    return out


def allow(kind, name, server='', every=300.0, now=None):
    """True at most once per `every` seconds for this event on this server; call before posting."""
    now = time.time() if now is None else now
    key = (kind, name, server)
    with _lock:
        if now - _sent.get(key, -1e18) < every:
            return False
        _sent[key] = now
        return True


def servers():
    """[{server, accounts, menu, biome, since, merchants: {name: last seen}}] for servers with an account in them."""
    with _lock:
        rows = []
        for job, s in _servers.items():
            who = sorted(n for n, a in _accounts.items() if a['job'] == job)
            if who:
                rows.append({'server': job, 'accounts': who, 'menu': [n for n in who if _accounts[n]['menu']],
                             'biome': s['biome'], 'since': s['since'], 'merchants': dict(s['merchants'])})
        return rows


def _leave(name, a, why, out):
    if a['job']:
        if not a['quiet']:
            out.append(('left', name, a['job'], why))
        a['job'], a['menu'] = None, False


def _line(name, a, line, out):
    def emit(kind, data):
        if not a['quiet']:
            out.append((kind, name, a['job'], data))
            if kind in ('biome', 'merchant'):
                _bump(kind, data)
                if stamp:
                    sample('detect', max(0.0, time.time() - stamp) * 1000)

    stamp = game.time_from_line(line)
    t = stamp or time.time()
    s = _servers.get(a['job'])
    if s and 'Humanoid.Clothes:' in line:
        for p in _PLAYER.findall(line):
            if p not in s['players']:
                s['players'].add(p)
                emit('player', p)
    m = _ASSET.search(line)
    who = MERCHANTS.get(m.group(1)) if m else None
    if who and s and t - s['merchants'].get(who, -1e18) >= MERCHANT_S:
        s['merchants'][who] = t
        emit('merchant', who)
    if game.RPC_MARKER in line:
        if game.aura_from_line(line) is not None:
            a['menu'] = False
        elif 'In Main Menu' in line:
            a['menu'] = True
        biome = game.biome_from_line(line)
        if biome and s and biome.upper() != s['biome']:
            s['biome'], s['since'] = biome.upper(), t
            emit('biome', s['biome'])
        return
    m = _JOB.search(line)
    if m:
        a['pending'] = m.group(1).lower()
    elif game.GAME_OUTPUT in line:
        return
    elif game.lost_line(line):
        _leave(name, a, game._lost_reason(line), out)
    elif any(k in line for k in game.JOINED) and a['pending'] and a['pending'] != a['job']:
        _leave(name, a, 'moved server', out)
        a['job'] = a['pending']
        _servers.setdefault(a['job'], {'biome': None, 'since': t, 'merchants': {}, 'players': set()})
        emit('joined', None)


def poll(logs, on_event, began=0.0):
    """One pass over every account's log. Logs made before `began` are read silently."""
    out, began_at = [], time.perf_counter()
    with _lock:
        for name in [n for n in _accounts if n not in logs]:
            _leave(name, _accounts.pop(name), 'no longer watched', out)
        for name, where in list(logs.items()):
            path = game.newest_log(where) if os.path.isdir(where) else where
            a = _accounts.setdefault(name, {'path': None, 'pos': 0, 'tail': b'', 'quiet': False,
                                            'job': None, 'pending': None, 'menu': False})
            if not path or not os.path.exists(path):
                continue
            if path != a['path']:
                _leave(name, a, 'the client started again', out)
                a.update(path=path, pos=0, tail=b'', pending=None, quiet=game._stat(path, 'st_ctime') < began)
            try:
                size = os.path.getsize(path)
                if size < a['pos']:
                    a['pos'], a['tail'] = 0, b''
                if size == a['pos']:
                    a['quiet'] = False
                    continue
                with open(path, 'rb') as f:
                    f.seek(a['pos'])
                    data = f.read()
                    a['pos'] = f.tell()
            except OSError:
                continue
            lines = (a['tail'] + data).split(b'\n')        # bytes: a character cut between reads stays whole
            a['tail'] = lines.pop()
            for line in lines:
                _line(name, a, line.decode('utf-8', 'replace'), out)
            a['quiet'] = False
        if logs:
            sample('cycle', (time.perf_counter() - began_at) * 1000)
    for ev in out:
        on_event(*ev)


def watch(logs, halt, on_event, every=1.0):
    """Thread body. logs = {account: log file or log folder}, may change while running.
    on_event(kind, account, server, data): 'joined', 'left' (data = why), 'biome', 'merchant', 'player' (data = name)."""
    stop = getattr(halt, 'is_set', halt)
    began = time.time()
    while not stop():
        poll(logs, on_event, began)
        time.sleep(every)
