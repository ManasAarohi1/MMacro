"""Alts across the two Background mode windows: which window runs which, and lending window 2's alts to the
other Windows account through one file only that account may read."""
import ctypes
import glob
import json
import os
import re
from ctypes import wintypes

import bgmode
import plat


class _Attrs(ctypes.Structure):
    _fields_ = [('n', wintypes.DWORD), ('sd', ctypes.c_void_p), ('inherit', wintypes.BOOL)]


def split(accounts, per):
    """First `per` alts that are on go to window 1 (the main one always, and it counts), the rest to window 2."""
    on = sorted((a for a in accounts if a.get('on', True)), key=lambda a: not a.get('main'))
    for i, a in enumerate(on):
        a['window'] = 1 if i < max(1, int(per or 1)) else 2
    return accounts


def for_window(accounts, n, second_active):
    if not second_active:
        return list(accounts)
    return [a for a in accounts if (1 if a.get('main') else a.get('window') or 1) == n]


def _path(folder, target):
    return os.path.join(folder, 'alts-%s.json' % bgmode.tag(target))


def _create(path, sddl):
    """Handle of a new empty file that has those permissions from its first moment. Never an older file."""
    a, k = ctypes.WinDLL('advapi32'), ctypes.WinDLL('kernel32')
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(ctypes.c_wchar_p(sddl), 1, ctypes.byref(sd), None):
        raise OSError('Windows would not build the file rule')
    k.LocalFree.argtypes = [ctypes.c_void_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, ctypes.c_void_p]
    try:
        attrs = _Attrs(ctypes.sizeof(_Attrs), sd, False)
        h = k.CreateFileW(path, 0x40000000, 0, ctypes.byref(attrs), 1, 0x80, None)     # write, not shared, CREATE_NEW
    finally:
        k.LocalFree(sd)
    if h in (None, ctypes.c_void_p(-1).value):
        raise OSError('Windows would not make %s' % path)
    return h


def lend(folder, target, accounts, reader_sid):
    """Write window 2's alts for the account `reader_sid` to borrow. Returns how many."""
    path = _path(folder, target)
    rows = [{'name': a.get('name', ''), 'user_id': str(a.get('user_id', '')), 'cookie': a['cookie'], 'on': True,
             **({'link': a['link']} if a.get('link') else {})}
            for a in for_window(accounts, 2, True) if a.get('on', True) and a.get('cookie')]
    if os.path.lexists(path):
        os.remove(path)                 # an old file keeps its old permissions: always a new one
    if not rows:
        return 0
    me = bgmode.my_sid()
    if not me or not re.fullmatch(r'S-1(-\d+)+', reader_sid or ''):
        raise OSError('no account to lend the alts to')
    if not plat.WIN:
        raise OSError('lending alts needs Windows')
    import msvcrt
    try:
        # me, SYSTEM, Administrators: full. The borrower: read + delete. Nothing inherited.
        h = _create(path, 'D:P(A;;FA;;;%s)(A;;0x130089;;;%s)(A;;FA;;;SY)(A;;FA;;;BA)' % (me, reader_sid))
    except AttributeError:
        raise OSError('lending alts needs Windows') from None
    try:
        with os.fdopen(msvcrt.open_osfhandle(h, 0), 'w', encoding='utf-8') as f:
            json.dump(rows, f)
    except BaseException:
        os.remove(path)
        raise
    return len(rows)


def unlend(folder):
    for p in glob.glob(os.path.join(glob.escape(folder), 'alts-*.json')):
        try:
            os.remove(p)
        except OSError:                     # gone, or locked: Stop must not fail over it
            pass


def borrow(where, target):
    """The alts lent to this account for `target`, or [] unless the account that made the folder also made the file."""
    path = _path(where, target)
    try:
        owner = bgmode.owner_sid(path)
        if not owner or owner != bgmode.owner_sid(where):
            return []
        with open(path, encoding='utf-8') as f:
            rows = json.load(f)
        return [dict(r, lent=True, main=False, window=2) for r in rows
                if isinstance(r, dict) and r.get('user_id') and isinstance(r.get('cookie'), str) and r['cookie']]
    except (OSError, ValueError, TypeError):
        return []
