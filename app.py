import calendar
import collections
import contextlib
import ctypes
import email.utils
import faulthandler
import gc
import glob
import io
import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, simpledialog
import urllib.error
import urllib.request
import uuid
import webbrowser
import plat
import warn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')      # low-RAM PCs fail to open otherwise


def _trust_certifi():
    """HTTPS also trusts certifi's roots: a fresh PC can lack Discord's root ('CERTIFICATE_VERIFY_FAILED')."""
    try:
        import certifi
        path = certifi.where()
        if os.path.isfile(path):
            os.environ.setdefault('SSL_CERT_FILE', path)    # every new SSL context reads it; the Windows store stays too
    except Exception:
        pass


_trust_certifi()

try:                                                    # reason survives a crash before logs.txt
    _crash_dir = plat.data_dir()
    os.makedirs(_crash_dir, exist_ok=True)
    if not plat.WIN:
        os.chmod(_crash_dir, 0o700)                     # settings hold links and keys: this user only
    _crash_file = open(os.path.join(_crash_dir, 'crash.txt'), 'a', encoding='utf-8')
    faulthandler.enable(_crash_file)
    _first_hook = sys.excepthook

    def _log_crash(kind, err, tb):
        _crash_file.write('%s\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'),
                                        ''.join(traceback.format_exception(kind, err, tb))))
        _crash_file.flush()
        _first_hook(kind, err, tb)
    sys.excepthook = _log_crash
except OSError:
    pass


def dpi_aware():
    """Real pixels on every monitor. Must run before any window exists."""
    if not plat.WIN:
        return
    for aware in (lambda: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)),
                  lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0,
                  lambda: ctypes.windll.user32.SetProcessDPIAware()):
        try:
            if aware():
                return
        except (AttributeError, OSError):
            pass


dpi_aware()
if plat.LINUX and not os.environ.get('DISPLAY'):        # before the imports below: they need the display too
    plat.message('MMacro', 'MMacro needs X11 or XWayland: no display was found (DISPLAY is not set).')
    sys.exit(1)
if plat.LINUX:
    import plat_linux  # noqa: E402
    plat_linux.tk_one_monitor()

try:
    from pynput import keyboard, mouse  # noqa: E402
    from PIL import Image, ImageTk  # noqa: E402
    import game  # noqa: E402
    import eden  # noqa: E402
    import fishing  # noqa: E402
    import fishing_paths  # noqa: E402
    import merchant as shop  # noqa: E402
    import clipper  # noqa: E402
    import equip  # noqa: E402
    import selector  # noqa: E402
    import potions  # noqa: E402
    import crafter  # noqa: E402
    import craftpath  # noqa: E402
    import fischl  # noqa: E402
    import memmatch  # noqa: E402
    import questboard  # noqa: E402
    import dailyquests  # noqa: E402
    import grail  # noqa: E402
    import chalice  # noqa: E402
    import merchant_cache  # noqa: E402
    import stats  # noqa: E402
    import multi_accounts  # noqa: E402
    import multi_scope  # noqa: E402
    import multi_tools  # noqa: E402
    import multi_launch  # noqa: E402
    import multi_admin  # noqa: E402
    import multi_windows  # noqa: E402
    import multi_cpu  # noqa: E402
    import bgmode  # noqa: E402
    import multi_hooks  # noqa: E402
    import multi_sol  # noqa: E402
    import multi_fish  # noqa: E402
    import multi_actions  # noqa: E402
    import multi_web  # noqa: E402
    MULTI_PLUGINS = (multi_launch, multi_admin, multi_windows, multi_cpu, multi_hooks, multi_sol, multi_actions, multi_web)
except Exception as e:          # numpy's DLLs raise OSError, not ImportError
    why = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
    try:
        folder = plat.data_dir()
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'startup_error.txt'), 'w', encoding='utf-8') as f:
            f.write('%s\n\nexe: %s\n' % (e, sys.executable))
    except OSError:
        pass
    plat.message('MMacro', 'MMacro could not load one of its own files.\n\n%s\n\n'
                                     'Most often an antivirus removed it, or the PC is out of memory:\n'
                                     '  - add MMacro to antivirus exclusions and download it again\n'
                                     '  - close other programs, then open it again\n%s\n'
                                     'Send this message to Manas if it keeps happening.'
                                     % (why, '  - on Windows N or KN, install the Media Feature Pack (Settings > Apps '
                                        '> Optional features)\n' if 'DLL load failed' in why else ''))
    sys.exit(1)

BG, PANEL, SUNK, EDGE = '#141415', '#19191b', '#141415', '#2b2b2e'     # graphite: page, card, input, hairline
SIDE, RAISED, MUTED, PINK = '#0f0f10', '#232325', '#85858b', '#f08fae'
TEXT, DIM, ACCENT, GOOD, BAD = '#ededed', '#a1a1a6', '#ededed', '#4cc38a', '#e5484d'
UI, UIB, UID, MONO = 'Segoe UI', 'Segoe UI Semibold', 'Segoe UI', 'Consolas'   # Variable faces when Windows has them
SMALL_BUTTON = dict(bg=RAISED, fg=TEXT, activebackground='#2a2a2d', activeforeground=TEXT, relief='flat',
                    font=(UIB, 9), pady=4, cursor='hand2', borderwidth=0,
                    highlightthickness=1, highlightbackground=EDGE)
PAGES = (('dashboard', 'Dashboard', 'What MMacro is doing now'),
         ('macro', 'General', 'Keeps MMacro running for hours'),
         ('accounts', 'Accounts', 'Play other accounts beside the main one'),
         ('fishing', 'Auto Fishing', "Walks to the ocean, catches fish, sells at Captain Flarg's shop"),
         ('items', 'Items and Potions', 'Biome items, potions, crafting and quests'),
         ('merchant', 'Merchants and Eden', "Auto Fishing and Eden Detector can't run together"),
         ('biomes', 'Stats', 'What MMacro did, and every biome seen'),
         ('credits', 'Credits', 'Who made MMacro'),
         ('report', 'Report a Bug', 'Logs are sent with the report'),
         ('discord', 'Discord and Server', 'Webhook, private server link, pings and Discord bot'))


def pick_fonts(root):
    """Windows 11's Segoe UI Variable and Cascadia Mono when installed, plain Segoe UI and Consolas otherwise."""
    global UI, UIB, UID, MONO
    have = set(tkfont.families(root))
    if 'Segoe UI Variable Text' in have:
        UI = 'Segoe UI Variable Text'
        UIB = 'Segoe UI Variable Text Semibold' if 'Segoe UI Variable Text Semibold' in have else UIB
        UID = 'Segoe UI Variable Display' if 'Segoe UI Variable Display' in have else UI
    if 'Cascadia Mono' in have:
        MONO = 'Cascadia Mono'
    SMALL_BUTTON['font'] = (UIB, 9)


def hexcolour(n):
    return '#%06x' % n

TITLE = 'MMacro'
MAIN_NAME = 'Main account'              # the main's log in the server list
VERSION = '1.6.0'
RELEASE_PAGE = 'https://github.com/ManasAarohi1/MMacro/releases/latest'
RELEASES = os.environ.get('MMACRO_UPDATE_URL') or 'https://api.github.com/repos/ManasAarohi1/MMacro/releases/latest'
INVITE = 'https://discord.gg/oppression'
ITEM_EVERY_S = {game.SC: 20 * 60, game.BR: 35 * 60}
ITEM_RETRY_S = 5 * 60
ITEM_SPARE_S = 15                       # lands just after the cooldown
BR_CHECK_S = 20                         # a BR that worked starts a biome by then
BR_AGAIN_S = 60                         # else (a little early) one more go after this
SELECTOR_ITEMS_S = 20 * 60 + 30         # SC and BR do nothing for this long after the Biome Selector
SELECTOR_RETRY_S = 5 * 60               # after an unstable biome
POP_BIOMES = ('GLITCHED', 'DREAMSPACE', 'CYBERSPACE')
CRAFT_LUCKIES = 250                     # Lucky Potions per Heavenly Potion
CRAFT_POINTS_S = 5 * 60                 # too few fish points for them: look again (the next sale reads them)
ABYSSAL = 'Abyssal Hunter'               # worn for walks when "Abyssal for walks" is on
CRAFT_RETRY_S = 10 * 60                 # after a failed buy or cauldron trip
CRAFT_SELL_SOON_S = 3 * 60              # a sell trip this soon buys the Luckies
MEMORY_EVERY_S = 12 * 60 * 60 + 60      # 12 h after a game
FISCHL_EVERY_S = 24 * 60 * 60           # once a day: the shop's timer says when, this if it can't be read
MEMORY_RETRY_S = 15 * 60                # doubles up to 2 h
QUEST_EVERY_S = 60 * 60                 # a new paper an hour, while a slot is free
QUEST_RETRY_S = 15 * 60
QUEST_LOOK_S = 30                       # how often the Quests dot is looked for
DAILYQ_EVERY_S = 2 * 60 * 60            # Daily Quests looked at this often, sooner when its dot shows
DAILYQ_RETRY_S = 15 * 60
DAILYQ_WAIT_S = 5 * 60                  # potions to pick up: looked at again after this
DAILYQ_SOON_S = 90                      # back to claim after doing one
DAILYQ_TRIES = 3                        # goes at one quest a day
DAILYQ_WAITS = 12                       # quick looks a day at potions being picked up, then only the normal ones
DAILYQ_OBBY_S = 150                     # the blessing takes about 2 minutes to come back
DAILYQ_OBBY_RUNS = 12                   # obby runs a day (one a visit)
DAILYQ_NEW_S = 5 * 60                   # new quests for everyone at midnight UTC: the rejoin waits 5 min past it
DAILYQ_REJOIN = 'new daily quests'
OBBY_TRIES = 3                          # walks a run, until the blessing is taken
OBBY_REST_S = 80                        # after a run, so the next one gets to the top once the blessing is back
BLESS_RETRY_S = 5 * 60                  # Auto obby blessing: a run that didn't happen is tried again after this
STUCK_REJOIN_S = 60 * 60                # without fishing, a Collection that never opens restarts Roblox this often at most
QUEST_SOON_S = 120                      # back to the board after a delivery or a hunt
WALKS = {'quest', 'memory', 'chalice', 'craft', 'fischl'}     # between_fish tags that walk (the others are menu work)
STILL_PUBLIC = 'still in a public server'   # rejoins the private link even with Auto reconnect off
HUNT_REST_S = 3600                      # a Player Hunt that gave up waits this long before the next one
CHALICE_TRIPS = 2                       # Grail trips per biome that don't get an offer in, then left alone
CHALICE_RETRY_S = 60
CHALICE_SHORT = {'WINDY', 'SNOWY', 'RAINY'}     # 2-minute biomes: a trip that leaves after CHALICE_LATE_S never makes it
CHALICE_LATE_S = 40
QUEST_HINTS = {'fishing': 'Only finish with Auto Fishing on',
               'delivery': 'Walks over to hand in the item. Dismissed if not owned',
               'resonance': 'Walks to the Grail when its biome starts. Gives the item',
               'player': 'Joins a public server. Fights with the aura below until done, 30 minutes at most'}
SPEED_NORMAL = 1.2                      # slider 1.0x is this speed
PACES = {'normal': round(1 / SPEED_NORMAL, 3), 'potato': 2.0, 'fast': 0.6}      # old names still work


def tallest(win):
    """Most a window may take of the screen's height; the rest scrolls."""
    return int(win.winfo_screenheight() * 0.85)


def speed_of(v):
    """Wait multiplier: 2.0 (Potato) to 0.2 (mouse at full speed). Waits never go under game.WAIT_FLOOR; past it
    only the mouse gets quicker."""
    try:
        return round(min(2.0, max(0.2, float(PACES.get(v, v)))), 3)
    except (TypeError, ValueError):
        return PACES['normal']


def shown_speed(pace):
    """The slider's number for a pace: right = faster, Normal 1.0x."""
    return round(1 / (speed_of(pace) * SPEED_NORMAL), 1)
HALLOWEEN = ('GRAVEYARD', 'PUMPKIN MOON', 'BLOOD RAIN')     # event over: not offered in biome pickers
CONCERTS = {'うっせぇわ': 191, '唱': 189, '踊': 208, 'ビバリウム': 271, 'モンストロ': 193}   # Ado's Concert songs: seconds
HOLD_BIOMES = ('GLITCHED', 'DREAMSPACE', 'CYBERSPACE', 'THE RADIANT FOREST', 'SINGULARITY') + tuple(CONCERTS)
SELECTOR_REFUSED_S = 11 * 60            # 3 refusals outlast the 20 min cooldown
SELECTOR_REFUSALS = 3                   # likely out of that Drive
SELECTOR_MISSES = 3
REJOIN_WAITS = (15, 30, 60)             # last one repeats
NO_WINDOW_TRIES = 5                     # rejoins in a row with no Roblox window: stop, retrying won't help
IN_GAME_S = 150                         # after a rejoin, time to really be in game
CLOSED_WAIT_S = 10                      # Roblox closed with the game: maybe by hand, time to press Stop first
OUT_S = 180                             # Roblox up, not in game = disconnect
PLAY_EVERY_S = 20
STALL_S = 600                           # loop stuck this long = restart the run
STALE_LOG_S = 600                       # a drop logged this long ago is not the Roblox open now
SLEPT_S = 60                            # clock jumped this far = PC slept
WATCH_EVERY = 0.5
CRASH_WAITS = (30, 60, 120, 300)        # last one repeats
LOOK_EVERY_S = 1.5                      # also how often Eden is looked for
AFK_EVERY_S = 300                       # Roblox kicks after 20 idle min
# with all of these off only Anti-AFK touches Roblox: no Play, daily, stray-window, points or window-size clicks
IDLE_OFF = ('fish_on', 'eden_on', 'quest_on', 'craft_on', 'craft_hp', 'memory_on', 'fischl_on', 'dailyq_on', 'bless_on', 'chalice_on', 'selector_on', 'pop_on',
            'equip_on', 'auto_items', 'merchant_on', 'collect_on', 'auto_reconnect')
AFK_QUIET_S = 1.5                       # jump in a pause this long in your typing,
AFK_WAIT_S = 120                        # or after this long anyway
AFK_RETRY_S = 60                        # a jump Windows would not let through
EDEN_RETRY_S = 60
EDEN_GIVE_UP_S = 30 * 60                # then move on
EDEN_AFK_REST_S = 900                   # no jumps while the contract is up
CRACK = 'portable crack'                # goes to Eden's spawn
CRACK_S = 3.0
EQUIP_RETRY_S = 5 * 60
EQUIP_TELL_AT = 3       # failed tries in a row before the kept aura posts
ALT_BURST_S = 60        # alt account news within this goes out as one post
ALT_REPEAT_S = 15 * 60  # the same alt line is posted at most this often
JOIN_NONE_S = 300                       # 'nothing equipped' right after a join = title screen
EQUIP_GAP_S = 90                        # auto roll swaps fast
MERCHANT_STALE_S = 150                  # merchants stay ~3 min
LATE_RESULT_S = 8                       # reel result can be this late
DAILY_UTC_S = 60                         # daily reset: midnight UK time, pressed a minute after
DAILY_AGAIN_S = (5 * 60, 10 * 60, 60 * 60)
CLOCK_URLS = ('https://www.google.com', 'https://www.cloudflare.com', 'https://github.com')
DAILY_LATE_S = 90                       # no reset seen: claim anyway
STATS_FIRST_S = 30
STATS_EVERY_S = 600
STRAY_EVERY_S = 20                      # a cutscene can hide an open window
STRAY_QUIET_S = 60                      # no stray closing while you use mouse or keys
CRAFT_POSTED_S = 15                     # same craft as our post
MEMORY_EVERY_TRIM_S = 60
OCR_IDLE_S = 60                         # OCR models freed when idle
MERCHANT_REPEAT_S = 600
REOPEN_WHY = 'a merchant was loaded past the block'
LOG_IDLE_TOAST = ("MMacro can't see biomes or merchants: Roblox stopped writing its log file. Restart Roblox. If it keeps happening, send a bug report")
MERCHANT_REOPEN_TOAST = ('MMacro closed Roblox to spot merchants. Rejoins in about 30 seconds. Keep MMacro running')
BLOCK_HOLD_S = 60                       # re-blocked sooner = being undone
MERCHANT_TRIES = 3                      # retried while the merchant stays

LOG_MAX = 4 << 20


_log_lock = threading.Lock()
STATS_HOOK = None                       # the running App's stats counter


LEVELS = ('DEBUG', 'INFO', 'WARN', 'ERROR')


def note(tag, msg):
    """Append a line to logs.txt; never raises. A message may start with its level ('WARN ...')."""
    with _log_lock:
        _note(tag, msg)
        if STATS_HOOK is not None:
            try:
                STATS_HOOK(tag, msg)
            except Exception:
                pass


def log_line(tag, msg, now=None):
    """'2026-11-22 10:00:00.123 WARN  fishing    event key=value'"""
    now = time.time() if now is None else now
    level, _, rest = str(msg).partition(' ')
    if level not in LEVELS:
        level, rest = 'INFO', str(msg)
    stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now)) + '.%03d' % (now % 1 * 1000)
    return '%s %-5s %-10s %s' % (stamp, level, tag, rest.strip())


def _note(tag, msg):
    try:
        lab = os.path.normcase(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lab', ''))
        folder = tempfile.gettempdir() if os.path.normcase(os.path.abspath(sys.argv[0])).startswith(lab) else game.APP_DIR
        os.makedirs(folder, exist_ok=True)              # lab tests: never the real logs.txt
        path = os.path.join(folder, 'logs.txt')
        if os.path.exists(path) and os.path.getsize(path) > LOG_MAX:
            with open(path, 'rb') as f:
                f.seek(-LOG_MAX // 2, os.SEEK_END)
                tail = f.read().split(b'\n', 1)[-1]
            with open(path, 'wb') as f:
                f.write(tail)
        with open(path, 'a', encoding='utf-8') as f:
            f.write(log_line(tag, msg) + '\n')
    except OSError:
        pass


CACHE_UNREADABLE = ("MMacro can't see merchants: it can't read a Roblox file. Close Roblox, delete the rbx-storage.db files in %s (Roblox makes them again), then open Roblox normally, not as administrator."
                    % ('%LOCALAPPDATA%\\Roblox' if plat.WIN else plat.roblox_dir()))
STORE_ROBLOX = ('Merchant Detection needs a Roblox file (rbx-storage.db) not found on this PC. Works with Roblox from roblox.com, Bloxstrap or Fishstrap.\n\nOpen Roblox once and try again, or turn Merchant Detection off.')
MERCHANTS_HINT = "Discord message when a merchant shows in an alt's server. Needs Merchant Detection on"
ALT_FIXES = {'signin': 'Sign in again', 'browser': 'Open in a browser', 'open': 'Open it', 'link': 'Set server', 'resume': 'Resume',
             'close': 'Close Roblox to fix'}
FIX_HINT = ('Keep on, or MMacro only notices a merchant the first time it comes. Windows asks permission. Some looks and effects may be missing. Works from the next time Roblox opens')


F2_GRACE_S = 0.5                # F2 this soon after Start is the same key press, not a stop

class _ToLog:
    """The windowed exe has no console: print goes to logs.txt, tagged with the module."""

    def __init__(self):
        self.buf = ''

    def write(self, s):
        self.buf += s
        try:
            tag = sys._getframe(1).f_globals.get('__name__', 'out')
        except ValueError:
            tag = 'out'
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            if line.strip():
                note(tag, line.strip())

    def flush(self):
        pass


if sys.stdout is None or type(sys.stdout).__name__ == 'NullWriter':     # PyInstaller's no-console stub
    sys.stdout = sys.stderr = _ToLog()


def clip_floor(text):
    """'from 1 in' as a number; junk means 1 in a billion, never every roll."""
    try:
        return max(1, int(float(re.sub(r'[,\s_]', '', text or ''))))
    except (ValueError, OverflowError):
        return 1_000_000_000


def device_line():
    """PC info for bug reports; never raises."""
    try:
        import platform
        w = game.find_roblox_window()
        client = 'no Roblox window'
        if not plat.WIN:
            if w is not None:
                x, y, cw, ch = game.client_rect(w)
                client = '%dx%d at %d,%d' % (cw, ch, x, y)
            return 'v%s, %s %s, desktop %s, Roblox client %s' % (
                VERSION, 'macOS' if plat.MAC else 'Linux', platform.mac_ver()[0] if plat.MAC else platform.release(),
                'macOS' if plat.MAC else os.environ.get('XDG_SESSION_TYPE') or 'unknown', client)
        u = ctypes.windll.user32
        if w is not None:
            x, y, cw, ch = game.client_rect(w)
            s = game.window_scale(w)
            client = '%dx%d at %d,%d (%s%s)' % (cw, ch, x, y, game.awareness(w.hwnd), '' if s == 1 else
                                               ', laid out at %dx%d, drawn %d%% bigger'
                                               % (round(cw / s), round(ch / s), round(s * 100)))
        dpi = u.GetDpiForWindow(w.hwnd) if w is not None else 0
        return ('v%s, Windows %s, screen %dx%d (all %dx%d), Roblox client %s, scale %d%%%s, MMacro %s%s%s'
                % (VERSION, platform.version(), u.GetSystemMetrics(0), u.GetSystemMetrics(1), u.GetSystemMetrics(78),
                   u.GetSystemMetrics(79), client, round(dpi * 100 / 96), game.in_dpi(game.REAL, display_line, w),
                   game.awareness(), '' if u.IsProcessDPIAware() else ' (a compatibility setting on the exe?)',
                   ', mouse buttons swapped' if u.GetSystemMetrics(23) else ''))
    except Exception as e:
        return 'v%s, device not read: %s: %s' % (VERSION, type(e).__name__, e)


def display_line(w):
    """Real monitor resolution and scale, outside our own DPI view."""
    try:
        u, g = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
        u.GetDC.restype = u.MonitorFromWindow.restype = ctypes.c_void_p
        u.GetDC.argtypes, u.ReleaseDC.argtypes = [ctypes.c_void_p], [ctypes.c_void_p, ctypes.c_void_p]
        g.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        hdc = u.GetDC(None)
        real = '%dx%d' % (g.GetDeviceCaps(hdc, 118), g.GetDeviceCaps(hdc, 117))    # DESKTOPHORZRES, DESKTOPVERTRES
        u.ReleaseDC(None, hdc)
        mon = u.MonitorFromWindow(w.hwnd if w is not None else None, 2)            # nearest monitor
        x, y = ctypes.c_uint(), ctypes.c_uint()
        ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(mon), 0, ctypes.byref(x), ctypes.byref(y))
        return ' (display %s, monitor scale %d%%%s)' % (real, round(x.value * 100 / 96),
                                                        ', remote desktop' if u.GetSystemMetrics(0x1000) else '')
    except Exception as e:
        return ' (display not read: %s)' % type(e).__name__


# ================================================================ Discord
FOOTER = 'Join Manas Biome Support/Hunt Server'
TESTERS = ('Forsakened One', 'Daniel', 'Slpxy', 'Nova', 'imsomeone', 'Evil Talin Siran', 'ghost', '███\'█_Guest',
           'delta_likes_cats_xd')
EMBED_GOOD, EMBED_BAD, EMBED_INFO, EMBED_BIOME, EMBED_GOLD = 0x57F287, 0xED4245, 0x8A8F98, 0x58B9FF, 0xFFD700
BIOME_COLOURS = {'NORMAL': 0xB5BAC1, 'WINDY': 0x9ED9FF, 'RAINY': 0x4A7BD0, 'SNOWY': 0xDCEBFF, 'SAND STORM': 0xE0A85A,
                 'HELL': 0xC0392B, 'STARFALL': 0x6C7BFF, 'CORRUPTION': 0x8E44AD, 'NULL': 0x6B6B6B, 'HEAVEN': 0xFFE89A,
                 'LOST FOREST': 0x2E8B57, 'GLITCHED': 0x3BE37A, 'DREAMSPACE': 0xE86AF0, 'CYBERSPACE': 0x2FD3FF,
                 'SINGULARITY': 0x4B1E8C, 'THE RADIANT FOREST': 0xFFF1A8,
                 'GRAVEYARD': 0x5E6B5A, 'PUMPKIN MOON': 0xFF7A1A, 'BLOOD RAIN': 0x8B0A1A,
                 'うっせぇわ': 0xFF2336, '唱': 0xFFB226, '踊': 0x2DD5FF, 'ビバリウム': 0x99D2EB, 'モンストロ': 0xD742FF}
PING = {'GLITCHED', 'DREAMSPACE', 'CYBERSPACE', 'SINGULARITY'}
EVERYONE = multi_hooks.RARE
PING_IDS = re.compile(r'&?\d{15,25}')
CLIP_COLOURS = ((10 ** 10, 0xFFC94D), (10 ** 9, 0xB38CFF), (10 ** 8, 0x58B9FF), (1, EMBED_GOOD))  # by rarity
MERCHANT_COLOURS = {'Rin': 0xFF8C00, 'Mari': 0xFFD700, 'Jester': 0x9B59B6}


def base_biome(name):
    """Event biomes may come as '(Event) Graveyard'."""
    return re.sub(r'^\W*EVENT\W*', '', (name or '').upper()).strip()


def biome_colour(name):
    return BIOME_COLOURS.get(base_biome(name), EMBED_BIOME)


_clock_off = 0.0        # internet time minus the PC clock


def sync_clock(timeout=10):
    """Seconds the PC clock is off internet time (web servers' Date header)."""
    global _clock_off
    why = None
    for url in CLOCK_URLS:
        try:
            req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'MMacro'})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=timeout) as r:
                date = r.headers['Date']
            t1 = time.time()
            _clock_off = email.utils.parsedate_to_datetime(date).timestamp() + 0.5 - (t0 + t1) / 2
            return _clock_off
        except Exception as e:
            why = e
    raise OSError('no time server answered: %s' % why)


def utc_now():
    return time.time() + _clock_off


def uk_ahead_s(t):
    """Seconds UK time is ahead of GMT at epoch t: 1 h from the last Sunday of March to the last of October."""
    y = time.gmtime(t).tm_year
    last_sunday = lambda m: (lambda d: d - (time.gmtime(d).tm_wday + 1) % 7 * 86400)(
        calendar.timegm((y, m, 31, 1, 0, 0)))
    return 3600 if last_sunday(3) <= t < last_sunday(10) else 0


def dailyq_today():
    """The daily quests' day number: they change for everyone at midnight UTC."""
    return int((utc_now() - DAILYQ_NEW_S) // 86400)


def next_daily(now=None):
    """Next press in epoch seconds by internet time: just after midnight UK time, then DAILY_AGAIN_S after it."""
    now = utc_now() if now is None else now
    day = now // 86400 * 86400
    return min(t for d in (day - 86400, day, day + 86400, day + 2 * 86400)
               for base in [d - uk_ahead_s(d) + DAILY_UTC_S] for t in [base] + [base + a for a in DAILY_AGAIN_S]
               if t > now)


def rune_biome(name, picked):
    """The picked biome `name` is, or None."""
    squashed = base_biome(name).replace(' ', '')
    return next((b for b in picked if b.replace(' ', '') == squashed), None)


def is_rare(name):
    squashed = name.upper().replace(' ', '')
    return any(p in squashed for p in PING)


def pings_everyone(name):
    return base_biome(name).replace(' ', '') in EVERYONE


def biome_ping(name, alert=True):
    """Mention text for a biome start ('' = post only), None = send nothing. Setting biome_pings:
    {biome: 'off' | 'post' | 'everyone' | ids}, an id with & in front is a role."""
    mode = (game.load_settings().get('biome_pings') or {}).get(base_biome(name)) or 'auto'
    if mode == 'auto' or mode == 'off' and pings_everyone(name):          # rare ones are never off
        mode = 'everyone' if pings_everyone(name) else 'post'
    return mentions(mode, alert)


def merchant_ping(name):
    """Same for a merchant (setting merchant_pings, keyed like MERCHANT_COLOURS); unset = post only."""
    return mentions((game.load_settings().get('merchant_pings') or {}).get(name) or 'post')


def mentions(mode, alert=True):
    if mode == 'off':
        return None
    if not alert or mode == 'post':
        return ''
    if mode == 'everyone':
        return '@everyone'
    return ' '.join('<@&%s>' % i[1:] if i[0] == '&' else '<@%s>' % i for i in PING_IDS.findall(mode))


def stays(name):
    """A rejoin now would lose this biome."""
    return is_rare(name) or base_biome(name) in CONCERTS


class BiomeWatcher:
    """Tracks biome changes; each biome pings once per cooldown, even at start."""

    def __init__(self, cooldown=300.0):
        self.cooldown = cooldown
        self.current = None
        self._last_alert = {}

    def feed(self, name, now=None):
        """(biome, alert) on a change, else None."""
        if not name:
            return None
        name = name.upper()
        if name == self.current:
            return None
        now = time.time() if now is None else now
        self.current = name
        last = self._last_alert.get(name)
        alert = last is None or now - last >= self.cooldown
        if alert:
            self._last_alert[name] = now
        return name, alert


def pretty(name):
    if base_biome(name) in CONCERTS:
        return "Ado's Concert (%s)" % base_biome(name)
    return ' '.join(w.capitalize() for w in name.split())


stats.BIOMES = tuple(pretty(b) for b in BIOME_COLOURS if b not in HALLOWEEN)
stats.KNOWN = set(pretty(b) for b in BIOME_COLOURS)


def clean_url(text):
    """Strip whitespace; pasted URLs often pick some up."""
    return ''.join((text or '').split())


def _post(webhook_url, payload, files=None, on_error=None, on_ok=None):
    """Posts on a thread; `files` {name: png} go as attachment://name."""
    def run():
        try:
            if not files:
                body, kind = json.dumps(payload).encode(), 'application/json'
            else:
                b = uuid.uuid4().hex
                body = ('--%s\r\nContent-Disposition: form-data; name="payload_json"\r\n'
                        'Content-Type: application/json\r\n\r\n%s\r\n' % (b, json.dumps(payload))).encode()
                for i, (name, png) in enumerate(files.items()):
                    body += ('--%s\r\nContent-Disposition: form-data; name="files[%d]"; filename="%s"\r\n'
                             'Content-Type: image/png\r\n\r\n' % (b, i, name)).encode() + png + b'\r\n'
                body += ('--%s--\r\n' % b).encode()
                kind = 'multipart/form-data; boundary=' + b
            request = urllib.request.Request(webhook_url, data=body,
                                             headers={'Content-Type': kind, 'User-Agent': 'SolsBiomeLogger/1.0'})
            urllib.request.urlopen(request, timeout=30).close()
            if on_ok:
                on_ok()
        except Exception as e:                          # also a half-read reply: never let it reach the run
            if on_error:
                on_error('webhook failed: %s: %s' % (type(e).__name__, e))
    try:
        threading.Thread(target=run, daemon=True).start()
    except RuntimeError as e:                           # no thread to spare
        if on_error:
            on_error('webhook failed: %s' % e)


def _timestamp():
    return time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(utc_now()))


_logo = []


def logo_png():
    """axolotl.png bytes for the embed icon, or None."""
    if not _logo:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'axolotl.png'), 'rb') as f:
                _logo.append(f.read())
        except OSError:
            _logo.append(None)
    return _logo[0]


def server_field(link):
    link = (link or '').strip()
    if not link:
        return 'No private server link'
    if link.startswith(('https://', 'http://')) and ' ' not in link:
        return '[Join](%s)' % link[:900]
    return link[:1000]


def post_event(webhook_url, title, description='', colour=EMBED_INFO, area='Macro', fields=(), ping='', shot=None,
               footer=True, on_error=None, on_ok=None):
    """Posts one embed. `ping` = mentions text, `shot` = PNG under it."""
    if not webhook_url:
        return
    embed = {'author': {'name': 'MMacro · %s' % area, 'url': INVITE}, 'title': title[:256], 'color': colour,
             'timestamp': _timestamp()}
    files = {}
    if logo_png():
        files['logo.png'] = logo_png()
        embed['author']['icon_url'] = 'attachment://logo.png'
    if description:
        embed['description'] = description[:4000]
    if footer:
        fields = list(fields) + [('​', '-# [%s](%s)' % (FOOTER, INVITE), False)]
    if fields:
        embed['fields'] = [{'name': n, 'value': str(v)[:1024] or '-', 'inline': i} for n, v, i in fields]
    if shot:
        files['shot.png'] = shot
        embed['image'] = {'url': 'attachment://shot.png'}
    _post(webhook_url, {'content': ping, 'embeds': [embed]}, files, on_error, on_ok)


def capital(text):
    text = text or ''
    return text[:1].upper() + text[1:]


def mention(user_id):
    user_id = ''.join(c for c in user_id or '' if c.isdigit())
    return '<@%s>' % user_id if user_id else ''


def span(seconds):
    """3h 12m, 47m or <1m."""
    m = int(max(0, seconds)) // 60
    return '%dh %dm' % divmod(m, 60) if m >= 60 else '%dm' % m if m else '<1m'


def post_biome(webhook_url, name, ping='', server='', running=None, here=None, shot=None):
    """`ping` = mentions text. Run and server times when given; `shot` = PNG under it."""
    fields = [('Private server', server_field(server), True)]
    if running is not None:
        fields += [('Running', span(running), True), ('This server', span(here), True)]
    found = 'Found <t:%d:R>' % utc_now()
    if base_biome(name) in CONCERTS:
        found += '\nEnds <t:%d:R>' % (utc_now() + CONCERTS[base_biome(name)])
    post_event(webhook_url, 'Biome Started - %s' % pretty(name), found,
               biome_colour(name), 'Biome', fields, ping, shot=shot,
               footer=False)


def post_merchant(webhook_url, name, server='', accounts=()):
    """`accounts` = who is in that server (multi-account mode)."""
    ping = merchant_ping(name)
    if ping is None:
        return
    fields = [('Private server', server_field(server), True)]
    if accounts:
        fields.append(('Accounts', ', '.join(accounts), True))
    post_event(webhook_url, 'Merchant Arrived - %s' % name, 'Found <t:%d:R>' % utc_now(),
               MERCHANT_COLOURS.get(name, EMBED_GOLD), 'Merchant', fields, ping, footer=False)


def post_shot(webhook_url, title, colour, ping='', detail='', area='Macro', fields=()):
    """Posts a screenshot of Roblox."""
    if not webhook_url and game.load_settings().get('bot_on') is not True:      # the Discord bot gets it too
        return
    post_event(webhook_url, title, detail, colour, area, fields, mention(ping), game.shot_png())


def append_history(biome):
    """Never raises: a locked folder mustn't stop biome watching."""
    try:
        os.makedirs(os.path.dirname(game.HISTORY_FILE), exist_ok=True)
        with open(game.HISTORY_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'ts': time.time(), 'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'biome': biome}) + '\n')
    except OSError:
        pass


# ================================================================ updates
# swap in the update after exit, then restart
SWAP_BAT = r"""@echo off
set sys=%SystemRoot%\System32
set n=0
:wait
"%sys%\tasklist.exe" /FI "PID eq %MMACRO_PID%" 2>nul | "%sys%\find.exe" "%MMACRO_PID%" >nul || goto swap
set /a n+=1
if %n% geq 30 goto swap
"%sys%\PING.EXE" -n 2 127.0.0.1 >nul
goto wait
:swap
set n=0
:again
if "%MMACRO_ZIP%"=="1" (
  "%sys%\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Expand-Archive -Force -LiteralPath $env:MMACRO_NEW -DestinationPath $env:MMACRO_DIR" >nul 2>&1
) else (
  move /y "%MMACRO_NEW%" "%MMACRO_EXE%" >nul 2>&1
)
if not errorlevel 1 goto start
set /a n+=1
if %n% geq 30 goto start
"%sys%\PING.EXE" -n 2 127.0.0.1 >nul
goto again
:start
if "%MMACRO_ZIP%"=="1" del "%MMACRO_NEW%"
start "" "%MMACRO_EXE%"
del "%~f0"
"""


def version_tuple(text):
    return tuple(int(n) for n in re.findall(r'\d+', text or '')[:3])


def folder_build():
    return os.path.isdir(os.path.join(os.path.dirname(sys.executable), '_internal'))


def latest_release():
    """(tag, url, size) of the newest release, or None."""
    req = urllib.request.Request(RELEASES, headers={'User-Agent': TITLE, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)
    if not plat.WIN:                    # no self-update here: offer_update opens the download page
        return (d.get('tag_name', ''), RELEASE_PAGE, 0) if d.get('tag_name') else None
    ext = '.zip' if folder_build() else '.exe'
    asset = next((a for a in d.get('assets', []) if a.get('name', '').lower().endswith(ext)), None)
    return (d.get('tag_name', ''), asset['browser_download_url'], int(asset.get('size') or 0)) if asset else None


def download(url, dest, size, progress=lambda f: None):
    got = 0
    req = urllib.request.Request(url, headers={'User-Agent': TITLE})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, 'wb') as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if size:
                progress(got / size)
    if size and got != size:
        os.remove(dest)
        raise IOError('download cut short (%d of %d bytes)' % (got, size))


def can_write(folder):
    probe = os.path.join(folder, '.mmacro_write_test')
    try:
        with open(probe, 'wb') as f:
            f.write(b'0')
        os.remove(probe)
        return True
    except OSError:
        return False


def install(new, exe, pid, zipped):
    bat = os.path.join(tempfile.gettempdir(), 'mmacro_update_%d.bat' % pid)
    with open(bat, 'w', encoding='ascii') as f:
        f.write(SWAP_BAT)       # paths via env vars: a .bat mangles them
    # so the new exe unpacks its own files
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('_PYI_', '_MEIPASS'))}
    env.update(PYINSTALLER_RESET_ENVIRONMENT='1', MMACRO_NEW=new, MMACRO_EXE=exe, MMACRO_DIR=os.path.dirname(exe), MMACRO_PID=str(pid),
               MMACRO_ZIP='1' if zipped else '0')
    subprocess.Popen(['cmd', '/c', bat], env=env, creationflags=0x08000000 | 0x00000200, close_fds=True)


# ================================================================ widgets
class Check(tk.Canvas):
    """Drawn on/off switch."""
    W, H = 34, 20

    def __init__(self, parent, variable, side=None, ask=None):
        if side:
            self.W, self.H = int(side * 1.7), side
        tk.Canvas.__init__(self, parent, width=self.W + 4, height=self.H + 4, bg=parent.cget('bg'),
                           highlightthickness=0, bd=0, cursor='hand2')
        self.var = variable
        self.bind('<Button-1>', lambda e: (self.var.get() or not ask or ask()) and self.var.set(not self.var.get()))
        self.bind('<Enter>', lambda e: self._draw(True))
        self.bind('<Leave>', lambda e: self._draw(False))
        self.var.trace_add('write', lambda *a: self._draw())
        self._draw()

    def _draw(self, hover=False):
        self.delete('all')
        on = bool(self.var.get())
        w, h, p = self.W, self.H, 2
        r = h / 2
        track = TEXT if on else ('#38383c' if hover else '#2e2e31')
        self.create_oval(p, p, p + h, p + h, fill=track, outline=track)
        self.create_oval(p + w - h, p, p + w, p + h, fill=track, outline=track)
        self.create_rectangle(p + r, p, p + w - r, p + h, fill=track, outline=track)
        k = h - 6
        x = p + w - 3 - k if on else p + 3
        knob = BG if on else MUTED
        self.create_oval(x, p + 3, x + k, p + 3 + k, fill=knob, outline=knob)


class Slider(tk.Canvas):
    """Drawn slider with marks underneath. Click, drag or scroll."""
    W, H = 210, 40

    def __init__(self, parent, variable, lo, hi, step, marks, bg=PANEL):
        k = (parent.winfo_fpixels('1i') or 96) / 96.0
        self.k, self.lo, self.hi, self.step, self.marks = k, lo, hi, step, marks
        self.w, self.h = int(self.W * k), int(self.H * k)
        tk.Canvas.__init__(self, parent, width=self.w, height=self.h, bg=bg, highlightthickness=0, bd=0,
                           cursor='hand2')
        self.var, self.hover = variable, False
        self.x0, self.x1, self.y = 10 * k, self.w - 10 * k, 12 * k
        for ev in ('<Button-1>', '<B1-Motion>'):
            self.bind(ev, lambda e: self._set_x(e.x))
        self.bind('<MouseWheel>', lambda e: self._set(self.var.get() + (step if e.delta > 0 else -step)))
        self.bind('<Enter>', lambda e: self._hover(True))
        self.bind('<Leave>', lambda e: self._hover(False))
        self.var.trace_add('write', lambda *a: self._draw())
        self._draw()

    def _xof(self, v):
        return self.x0 + (self.x1 - self.x0) * (v - self.lo) / (self.hi - self.lo)

    def _set_x(self, x):
        self._set(self.lo + (self.hi - self.lo) * (x - self.x0) / (self.x1 - self.x0))

    def _set(self, v):
        v = round(round(min(self.hi, max(self.lo, v)) / self.step) * self.step, 2)
        if v != self.var.get():
            self.var.set(v)

    def _hover(self, on):
        self.hover = on
        self._draw()

    def _draw(self):
        self.delete('all')
        k, y = self.k, self.y
        x = self._xof(min(self.hi, max(self.lo, self.var.get())))
        self.create_line(self.x0, y, self.x1, y, fill=EDGE, width=6 * k, capstyle='round')
        self.create_line(self.x0, y, x, y, fill=ACCENT, width=6 * k, capstyle='round')
        for v, text in self.marks:
            mx = self._xof(v)
            self.create_line(mx, y + 7 * k, mx, y + 10 * k, fill=DIM)
            side = 'w' if v == self.lo else 'e' if v == self.hi else 'center'     # end words stay inside
            tx = mx - 6 * k if side == 'w' else mx + 6 * k if side == 'e' else mx
            self.create_text(tx, y + 19 * k, text=text, fill=DIM, font=(UI, 8), anchor=side)
        r = (8 if self.hover else 7) * k
        self.create_oval(x - r, y - r, x + r, y + r, fill=TEXT, outline=ACCENT, width=2 * k)


class Switch(tk.Canvas):
    """Sliding two- or three-way switch."""
    W, H, SLIDE_MS, STEP_MS = 72, 30, 180, 12

    def __init__(self, parent, variable, options, bg=PANEL, w=None):
        self.options = options
        k = parent.winfo_fpixels('1i') / 96.0
        self.w, self.h = int((w or self.W) * k), int(self.H * k)
        tk.Canvas.__init__(self, parent, width=self.w * len(options) + 2, height=self.h + 2, bg=bg,
                           highlightthickness=0, bd=0, cursor='hand2')
        self.var = variable
        self.x = float(self._target())
        self.hover = None
        self._job = None
        self.bind('<Button-1>', lambda e: self.var.set(self.options[self._at(e.x)][0]))
        self.bind('<Motion>', lambda e: self._hover(self._at(e.x)))
        self.bind('<Leave>', lambda e: self._hover(None))
        self.var.trace_add('write', lambda *a: self._slide())
        self._draw()

    def _at(self, x):
        return max(0, min(len(self.options) - 1, int((x - 1) // self.w)))

    def _target(self):
        keys = [k for k, _ in self.options]
        value = self.var.get()
        return 1 + self.w * (keys.index(value) if value in keys else 0)

    def _hover(self, i):
        if i != self.hover:
            self.hover = i
            self._draw()

    def _slide(self):
        if self._job is not None:
            self.after_cancel(self._job)
        start, end, t0 = self.x, self._target(), time.perf_counter()

        def step():
            f = min(1.0, (time.perf_counter() - t0) * 1000.0 / self.SLIDE_MS)
            self.x = start + (end - start) * (1 - (1 - f) ** 3)
            self._draw()
            self._job = self.after(self.STEP_MS, step) if f < 1 else None
        step()

    def _pill(self, x0, y0, x1, y1, r, **kw):
        pts = (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
               x0, y1, x0, y1 - r, x0, y0 + r, x0, y0)
        return self.create_polygon(pts, smooth=True, **kw)

    def _draw(self):
        self.delete('all')
        n, w, h = len(self.options), self.w, self.h
        r = h // 2
        self._pill(0, 0, n * w + 1, h + 1, r, fill=SUNK, outline=EDGE)
        self._pill(self.x + 2, 3, self.x + w - 2, h - 2, r - 3, fill=ACCENT, outline=ACCENT)
        picked = self._at(self.x + w / 2)
        for i, (_, text) in enumerate(self.options):
            colour = BG if i == picked else TEXT if i == self.hover else DIM
            self.create_text(1 + w * i + w / 2, h / 2 + 1, text=text, fill=colour, font=(UIB, 9))


def whole(text, default):
    text = str(text).strip()
    return int(text) if text.isdigit() else default


def dark_title(win):
    """Dark title bar to match (Windows 10 20H1+; 19 on older builds), once the window is on screen."""
    try:
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        on = ctypes.c_int(1)
        if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(on), 4)
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x27)     # redraw the frame now
    except Exception:
        pass


def card(parent, **pack):
    f = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, highlightcolor=EDGE)
    pack.setdefault('padx', 28)
    if pack.get('padx') == 16:
        pack['padx'] = 28
    f.pack(**pack)
    return f


def rule(parent, padx=22):
    tk.Frame(parent, bg=EDGE, height=1).pack(fill='x', padx=padx)


def entry(parent, var, **kw):
    return tk.Entry(parent, textvariable=var, bg=SUNK, fg=TEXT, insertbackground=TEXT, relief='flat',
                    highlightthickness=1, highlightbackground=EDGE, highlightcolor=PINK, **kw)


class Calibrate(tk.Toplevel):
    """Button calibrator. Set records your next click, which still reaches Roblox."""

    def __init__(self, app, points=None):
        tk.Toplevel.__init__(self, app.root, bg=BG)
        self.after(30, lambda: dark_title(self))
        self.app = app
        self.only = points is not None          # only these buttons (Play, Contract)
        sections = [(None, points)] if points else [
            ('Items (Auto SC + BR)', game.POINTS), ('Fishing', game.FISH_POINTS),
            ('Merchant Buying', game.MERCHANT_POINTS), ('Daily Rewards', game.DAILY_POINTS)]
        self.points = [p for _, group in sections for p in group]
        self.capturing = None
        self.banner = None
        self.title('Set Buttons')
        tall = 230 + 52 * len(self.points) if points else 520
        self.geometry('460x%d' % min(tall, self.winfo_screenheight() - 140))
        self.minsize(420, 300)
        self.configure(bg=BG)
        self.transient(app.root)
        self.protocol('WM_DELETE_WINDOW', self.finish)

        head = tk.Frame(self, bg=BG)
        head.pack(fill='x', padx=22, pady=(20, 12))
        tk.Label(head, text='Fix Missed Clicks', bg=BG, fg=TEXT, font=(UIB, 14)).pack(anchor='w')
        tk.Label(head, text='Use only if a click misses',
                 bg=BG, fg=DIM, font=(UI, 9), wraplength=400, justify='left', anchor='w').pack(fill='x', pady=(4, 0))

        bar = tk.Frame(self, bg=BG)
        bar.pack(side='bottom', fill='x', padx=22, pady=16)
        scroll = app._scroller(self)
        self.rows, self.sections = {}, []
        for heading, group in sections:
            box = card(scroll, fill='x', padx=22, pady=(0, 10))
            inner = tk.Frame(box, bg=PANEL)
            if heading:
                top = tk.Frame(box, bg=PANEL, cursor='hand2')
                top.pack(fill='x', padx=18, pady=10)
                arrow = tk.Label(top, text='\u25b8', bg=PANEL, fg=DIM, font=(UIB, 10), cursor='hand2')
                arrow.pack(side='left')
                tk.Label(top, text=heading, bg=PANEL, fg=TEXT, font=(UIB, 10), cursor='hand2').pack(side='left', padx=(6, 0))
                summary = tk.Label(top, text='', bg=PANEL, fg=DIM, font=(UI, 9), cursor='hand2')
                summary.pack(side='right')
                toggle = lambda e=None, i=inner, a=arrow: self._fold(i, a)
                for w in (top, arrow, summary) + tuple(top.winfo_children()):
                    w.bind('<Button-1>', toggle)
                self.sections.append(([n for n, _ in group], summary))
            else:
                inner.pack(fill='x', pady=(4, 4))
            for i, (name, what) in enumerate(group):
                if i:
                    rule(inner, 18)
                self.rows[name] = self._row(inner, name, what)

        self.done_b = tk.Button(bar, text='Done', command=self.finish, bg=ACCENT, fg=BG, activebackground=ACCENT,
                                activeforeground=BG, relief='flat', font=(UIB, 10), pady=9, cursor='hand2',
                                borderwidth=0)
        self.done_b.pack(fill='x')
        self._refresh()

    def _fold(self, inner, arrow):
        if inner.winfo_manager():
            inner.pack_forget()
            arrow.configure(text='\u25b8')
        else:
            inner.pack(fill='x', pady=(0, 6))
            arrow.configure(text='\u25be')

    def _row(self, parent, name, what):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', padx=18, pady=5)
        tick = tk.Label(row, text='', bg=PANEL, fg=GOOD, font=(UIB, 8), width=4, anchor='w')
        tick.pack(side='left')
        tk.Label(row, text=what, bg=PANEL, fg=TEXT, font=(UI, 9), anchor='w').pack(side='left', fill='x', expand=True)
        quiet = dict(bg=SUNK, fg=DIM, activebackground=SUNK, activeforeground=ACCENT, relief='flat', font=(UI, 9),
                     padx=10, pady=3, cursor='hand2', borderwidth=0)
        b = tk.Button(row, text='Set', command=lambda: self.capture(name), padx=14, **SMALL_BUTTON)
        b.pack(side='right')
        test = tk.Button(row, text='Test', command=lambda: self.show(name), **quiet)
        test.pack(side='right', padx=(0, 6))
        reset = tk.Button(row, text='Reset', command=lambda: self.reset(name), **quiet) if name in game.BUILT_IN else None
        return tick, b, test, reset

    def show(self, name):
        """Move the pointer to the click spot without clicking."""
        at = game.point_at(name)
        if at is not None:
            game.glide(*at)

    def reset(self, name):
        import points
        game.forget_point(name)
        points.forget(game.BUILT_IN.get(name, name))       # and look for it again
        self._refresh()

    def _refresh(self):
        stored = game.load_points()
        for name, (tick, b, test, reset) in self.rows.items():
            done = name in stored
            tick.configure(text='set' if done else 'auto' if name in game.BUILT_IN else 'not set',
                           fg=GOOD if done else DIM)
            b.configure(text='Redo' if done else 'Set')
            if reset is not None:
                if done and not reset.winfo_manager():
                    reset.pack(side='right', padx=(0, 6), before=test)
                elif not done and reset.winfo_manager():
                    reset.pack_forget()
        for names, summary in self.sections:
            n = sum(1 for name in names if name in stored)
            summary.configure(text='%d set' % n if n else 'all automatic' if all(x in game.BUILT_IN for x in names)
                              else 'not set', fg=GOOD if n else DIM)
        left = [n for n, _ in self.points if n not in stored and n not in game.BUILT_IN]
        self.done_b.configure(text='Done' if not left else 'Done  (%d still to set)' % len(left))

    def capture(self, name):
        if self.capturing:
            return
        self.capturing = name
        self.withdraw()
        self.banner = self._make_banner('Click %s      (Esc to cancel)' % dict(self.points)[name])
        self._got = []

        def on_click(x, y, button, pressed):
            if pressed and button == mouse.Button.left:
                self._got.append((x, y))
                return False

        self._listener = mouse.Listener(on_click=on_click)
        self._listener.start()
        self.after(60, self._poll)

    def _make_banner(self, text):
        top = tk.Toplevel(self, bg=ACCENT)
        top.overrideredirect(True)
        top.attributes('-topmost', True)
        tk.Label(top, text=text, bg=ACCENT, fg=BG, font=(UIB, 12), padx=26, pady=12).pack()
        top.update_idletasks()
        top.geometry('+%d+%d' % (max(0, (top.winfo_screenwidth() - top.winfo_reqwidth()) // 2), 40))
        top.bind('<Escape>', lambda e: self._cancel())
        self.bind_all('<Escape>', lambda e: self._cancel())
        return top

    def _poll(self):
        if not self.capturing:
            return
        if self._got:
            try:
                game.save_point(self.capturing, game.to_fraction(*self._got[0]))
            except Exception:
                pass
            self._end_capture()
        elif not self._listener.running:
            self._end_capture()
        else:
            self.after(60, self._poll)

    def _cancel(self):
        if self.capturing:
            self._end_capture()

    def _end_capture(self):
        self.capturing = None
        try:
            self._listener.stop()
        except Exception:
            pass
        if self.banner is not None:
            self.banner.destroy()
            self.banner = None
        self.unbind_all('<Escape>')
        self.deiconify()
        self.lift()
        self._refresh()

    def finish(self):
        self._cancel()
        if getattr(self, 'only', False):
            self.app._cal_window = None
            self.destroy()
            return
        self.app.phase('buttons saved', GOOD)
        self.app._cal_window = None
        self.destroy()


# ================================================================ the window
class Toast:
    """Click-through notice over Roblox that never takes focus."""
    if plat.WIN:
        _place = ctypes.WinDLL('user32').SetWindowPos
        _place.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           ctypes.c_uint]
    TOPMOST = ctypes.c_void_p(-1 & 0xFFFFFFFFFFFFFFFF)     # HWND_TOPMOST, 64-bit

    def __init__(self, root):
        u32 = ctypes.windll.user32 if plat.WIN else None
        self.top = tk.Toplevel(root, bg=EDGE)
        self.top.overrideredirect(True)
        self.top.attributes('-topmost', True)
        self.top.attributes('-alpha', 0.94)
        self.label = tk.Label(self.top, bg=SUNK, fg=TEXT, font=(UIB, 12), padx=22, pady=10, wraplength=720,
                              justify='center')
        self.label.pack(padx=1, pady=1)
        self.top.withdraw()
        self.top.update_idletasks()
        self.job = None
        if not plat.WIN:
            return
        self.hwnd = u32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        ex = u32.GetWindowLongW(self.hwnd, -20)
        # no activate, no taskbar button, click-through, layered
        u32.SetWindowLongW(self.hwnd, -20, ex | 0x08000000 | 0x80 | 0x20 | 0x80000)
        self.job = None

    def show(self, text, colour=TEXT, ms=2200):
        self.label.configure(text=text, fg=colour)
        self.top.update_idletasks()
        w, h = self.top.winfo_reqwidth(), self.top.winfo_reqheight()
        x, y, cw = 0, 0, self.top.winfo_screenwidth()
        try:
            win = game.find_roblox_window()
            if win is not None:
                x, y, cw, _ = game.client_rect(win)
        except Exception:
            pass
        if plat.WIN:
            self._place(self.hwnd, self.TOPMOST, x + (cw - w) // 2, y + 40, w, h, 0x0010 | 0x0040)   # no activate, show
        else:
            self.top.geometry('+%d+%d' % (x + (cw - w) // 2, y + 40))
            self.top.deiconify()
        if self.job is not None:
            self.top.after_cancel(self.job)
        self.job = self.top.after(ms, self.hide)

    def hide(self):
        self.job = None
        if not plat.WIN:
            return self.top.withdraw()
        ctypes.windll.user32.ShowWindow(self.hwnd, 0)


def dropped_client(watch):
    """The open Roblox itself logged that drop and nothing since: it still shows the Disconnected box."""
    try:
        return (watch.path is not None and game._log_age(watch.path) >= 60
                and 0 < game.psutil.Process(game.roblox_window().pid).create_time() < game._stat(watch.path, 'st_mtime'))
    except Exception:
        return False


def memory_left(at, cap=None):
    """Seconds until a saved Memory Match time; 0 when it's past, not a number or too far off."""
    try:
        left = float(at) - time.time()
    except (TypeError, ValueError):
        return 0.0
    return left if 0 < left <= (cap or MEMORY_EVERY_S) else 0.0


# stop_why after a Stop by the user, not a watchdog, crash or closed Background window
USER_STOPS = ('Stop pressed', 'F2 pressed', 'Paused from Discord', 'MMacro was closed')


class App:
    def __init__(self, root):
        self.root = root
        self.running = False
        self.biome_stop = None
        self._last_hotkey = {}
        self._closing = False
        self._cal_window = None
        self.url = ''
        self.use_items = False
        self.server_link = ''
        self.reconnect_on = self.idle_only = False
        self.browser_rejoin = False
        self.speed = PACES['normal']
        self.need_rejoin = None
        self.start_again = False
        self.item_due = {}
        self.item_miss = {}             # passes in a row an item wasn't found
        self._toast = None
        self._key_stop = False          # F2: say 'stopped' when done
        self.played = False             # claim daily rewards once back in
        self.hold_biomes = set(HOLD_BIOMES)
        self.selector_biome, self.selector_due, self.selector_refused, self.selector_missed = None, None, 0, 0
        self.pop_biomes, self.pop_due, self.pop_list = set(), None, {}
        self.pop_left = None                # left after an interrupted pop
        self.rejoining = False
        self.resting = False            # main loop idle: other accounts may take focus
        self.hunting = False            # Player Hunt wears its own aura
        self.hunt_end = -1e9
        self.multi_halt = None
        self.watch = None
        self.merchant_detect = False
        self.block_on = False       # Tk vars are UI-thread only
        self.blocked = {}           # file key: when Roblox last read the real one (ms)
        self.block_at, self.block_undone = {}, False   # last write per block
        self.block_path = None
        self.block_lock = threading.Lock()
        self.got_past_block = False  # real animation loaded: reopen
        self.log_told = None         # the Watch a stale Roblox log was shown for
        self.merchant_due = None
        self.merchant_at = 0.0
        self._merchant_posted = {}
        self.collect = False
        self.wanted = {}
        self.collect_names = set()
        self.clipper = None
        self.clip_min = 0
        self.equip_aura = None
        self.crack_on = False       # crack after a merchant or rejoin
        self.in_dimension = True    # merchants and rejoins leave it
        self.eden_leave = set()     # biomes waited out in the main world (reset there, crack when it ends)
        self.eden_back = ''         # why the crack is owed: used once the walks due are done
        self.spawn_at = 0.0             # last real server join (not Start): at spawn then
        self.moved_at = 0.0             # last walk of any kind (or Start): spawn_at > moved_at = still on the pad
        self.quest_fresh = True         # no Start yet: the first one goes straight to the Quest Board
        self.equip_due = None       # monotonic, None = not due
        self.equip_busy_at = 0.0    # so our own equip isn't clipped as a roll
        self.abyssal_at = -1e9      # nor the Abyssal swap for a walk
        self.aura_logged = (None, 0.0)
        self.worn = set()           # auras worn this session: one worn again was put back on, not rolled
        self.br_used, self.br_retry = None, False   # last BR visit (start, end), checked for a biome after
        self.items_held = False     # a held back use was posted
        self.run_wall = 0.0
        self.equip_fails = 0
        self.joined_at = 0.0
        self.biome_now = ''
        self.fisher = None
        self.out_since = None
        self._look_at = self._played = 0.0
        self.beat = time.monotonic()
        self.restart_run = False
        self.run_id = 0             # old connection watchers quit when this changes
        self.updates = queue.Queue()
        self.cfg = game.load_settings()

        root.title(TITLE)
        try:
            root.iconbitmap(default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icon.ico'))
        except tk.TclError:
            pass
        pick_fonts(root)
        root.configure(bg=BG)
        root.after(30, lambda: dark_title(root))
        k = root.winfo_fpixels('1i') / 96.0
        w = min(int(1140 * k), root.winfo_screenwidth() - 40)
        h = min(int(760 * k), tallest(root))
        root.geometry('%dx%d+%d+%d' % (w, h, max(0, (root.winfo_screenwidth() - w) // 2), 20))
        root.minsize(min(w, int(1000 * k)), min(h, int(480 * k)))
        shell = tk.Frame(root, bg=BG)
        shell.pack(fill='both', expand=True)
        self.side = tk.Frame(shell, bg=SIDE, width=int(232 * k))
        self.side.pack(side='left', fill='y')
        self.side.pack_propagate(False)
        tk.Frame(shell, bg=EDGE, width=1).pack(side='left', fill='y')
        main = tk.Frame(shell, bg=BG)
        main.pack(side='left', fill='both', expand=True)
        self.body = self._scroller(main)
        self._scroll_top = self.body.top
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.report_callback_exception = self._oops

        self.tab = tk.StringVar(value='dashboard')
        self._header()
        self.stats, self.stats_view, self.stats_custom, self.stats_buttons = None, 'Last run', None, {}
        self.pages = {key: tk.Frame(self.body, bg=BG) for key, _, _ in PAGES}
        self._settings_card(self.pages['macro'])
        self._accounts_page(self.pages['accounts'])
        self._biome_card(self.pages['discord'])
        self._items_card(self.pages['items'])
        self._pop_card(self.pages['items'])
        self._craft_card(self.pages['items'])
        self._fishing_card(self.pages['fishing'])
        self._merchant_card(self.pages['merchant'])
        self._eden_card(self.pages['merchant'])
        self._credits_card(self.pages['credits'])
        self._report_card(self.pages['report'])
        self._stats_card(self.pages['biomes'])
        self._biomes_page(self.pages['biomes'])
        self._dashboard(self.pages['dashboard'])
        try:                                            # what the web page has and this window lacked
            import tk_more
            self.more = tk_more.More(self)
        except Exception as e:
            self.more = None
            note('ui', 'WARN more_settings_off type=%s msg="%s"' % (type(e).__name__, e))
        if self.eden_on.get() and self.fish_on.get():
            self.fish_on.set(False)                     # both on: keep Eden
        self.eden_on.trace_add('write', lambda *a: self._one_of(self.eden_on, self.fish_on, 'Auto Fishing'))
        self.fish_on.trace_add('write', lambda *a: self._one_of(self.fish_on, self.eden_on, 'Eden Detector'))
        self._sidebar()
        self.tab.trace_add('write', self._show_tab)
        self._show_tab()

        self.phase('idle', DIM)
        self.cache = merchant_cache.Tracker()
        threading.Thread(target=self._watch_cache, daemon=True).start()
        threading.Thread(target=self._trim_memory, daemon=True).start()
        self.remember()
        self._autosave()
        self._hotkeys()
        root.after(100, self._pump)
        self.updating = self.ran = False
        self.check_update()
        threading.Thread(target=self._fetch_auras, daemon=True).start()
        threading.Thread(target=shop.ocr_ok, daemon=True).start()   # loads the screen reader now, not on Start

    def _fetch_auras(self):
        self._sync_clock()
        try:
            note('clip', 'aura_list_fetched n=%d' % clipper.refresh())
        except Exception as e:
            note('clip', 'WARN aura_list_fetch_failed fallback=saved type=%s msg="%s"' % (type(e).__name__, e))

    # ----------------------------------------------------------------- layout
    def _scroller(self, parent):
        root = parent.winfo_toplevel()
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0, yscrollincrement=20)
        canvas.pack(fill='both', expand=True)
        body = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=body, anchor='nw')
        taller = lambda: body.winfo_reqheight() > canvas.winfo_height()

        def fit(_=None):
            canvas.configure(scrollregion=canvas.bbox('all'))
            if not taller():
                canvas.yview_moveto(0)
        body.bind('<Configure>', fit)
        canvas.bind('<Configure>', lambda e: (canvas.itemconfigure(win, width=e.width), fit()))
        body.top = lambda: canvas.yview_moveto(0)
        root.bind('<MouseWheel>', lambda e: taller() and canvas.yview_scroll(int(-e.delta / 40), 'units'))
        return body

    def _header(self):
        """Page title and the line under it, filled in by _show_tab."""
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill='x', padx=28, pady=(22, 16))
        self.page_title = tk.Label(bar, bg=BG, fg=TEXT, font=(UID, 21), anchor='w')
        self.page_title.pack(fill='x')
        self.page_sub = tk.Label(bar, bg=BG, fg=DIM, font=(UI, 10), anchor='w')
        self.page_sub.pack(fill='x', pady=(2, 0))

    def _sidebar(self):
        side = self.side
        top = tk.Frame(side, bg=SIDE)
        top.pack(fill='x', padx=14, pady=(18, 18))
        try:
            img = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'axolotl.png')).resize((24, 24))
            self.side_logo = ImageTk.PhotoImage(img)
            tk.Label(top, image=self.side_logo, bg=SIDE).pack(side='left', padx=(4, 10))
        except (OSError, tk.TclError):
            pass
        tk.Label(top, text=TITLE, bg=SIDE, fg=TEXT, font=(UIB, 12)).pack(side='left')
        tk.Label(top, text=VERSION, bg=SIDE, fg=MUTED, font=(MONO, 9)).pack(side='right')
        self.nav = {}
        for key, label, _ in PAGES:
            row = tk.Label(side, text=label, bg=SIDE, fg=DIM, font=(UI, 10), anchor='w', padx=12, pady=7,
                           cursor='hand2')
            row.pack(fill='x', padx=10, pady=1)
            row.bind('<Button-1>', lambda e, key=key: self.tab.set(key))
            row.bind('<Enter>', lambda e, key=key: self.tab.get() != key and e.widget.configure(fg=TEXT))
            row.bind('<Leave>', lambda e, key=key: self.tab.get() != key and e.widget.configure(fg=DIM))
            self.nav[key] = row
        self.multi_on.trace_add('write', self._multi_nav)
        self._multi_nav()
        foot = tk.Frame(side, bg=SIDE)
        foot.pack(side='bottom', fill='x', padx=14, pady=(8, 16))
        self._buttons(foot)
        keys = tk.Frame(foot, bg=SIDE)
        keys.pack(fill='x', pady=(10, 0))
        for key, what in (('F1', 'start'), ('F2', 'stop')):
            tk.Label(keys, text=key, bg=RAISED, fg=TEXT, font=(MONO, 9), padx=6, highlightthickness=1,
                     highlightbackground=EDGE).pack(side='left')
            tk.Label(keys, text=what, bg=SIDE, fg=DIM, font=(UI, 9)).pack(side='left', padx=(6, 14))

    def _multi_nav(self, *_):
        if self.multi_on.get():
            multi_accounts.hold_mutex()     # a main opened before Start would be shut by the first alt

    def _show_tab(self, *_):
        key = self.tab.get()
        for page in self.pages.values():
            page.pack_forget()
        if getattr(self, 'more', None):
            self.more.refresh()
        self.pages[key].pack(fill='x', pady=(0, 24))
        _, title, sub = next(p for p in PAGES if p[0] == key)
        self.page_title.configure(text=title)
        self.page_sub.configure(text=sub)
        for name, row in getattr(self, 'nav', {}).items():
            on = name == key
            row.configure(bg=RAISED if on else SIDE, fg=TEXT if on else DIM, font=(UIB if on else UI, 10))
        if key == 'biomes':
            self._draw_stats()
            self._fill_biomes()
        if key == 'dashboard':
            self._fill_recent()
        if key == 'accounts':
            self._tick_alts()
        self._scroll_top()

    def _when(self, parent, var, **pack):
        """A frame shown only while `var` is on."""
        slot = tk.Frame(parent, bg=PANEL, height=1)
        slot.pack(fill='x', **pack)
        opts = tk.Frame(slot, bg=PANEL)

        def show(*_):
            if var.get():
                opts.pack(fill='x')
            else:
                opts.pack_forget()
                slot.configure(height=1)        # else an emptied frame keeps its old size
            self.root.after_idle(self._fit_window)
        var.trace_add('write', show)
        show()
        return opts

    def _items_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.auto_items = self._toggle(box, 'Auto SC + BR', 'Uses a Strange Controller and Biome Randomizer when ready. Skips biomes Auto Potions uses', 'auto_items')
        self._hold_row(box)
        rule(box)
        self.selector_on = self._toggle(box, 'Auto Biome Selector', 'Uses the Biome Selector every hour for the picked biome',
                                        'selector_on')
        opts = self._when(box, self.selector_on, pady=(0, 10))
        row = tk.Frame(opts, bg=PANEL)
        row.pack(fill='x', padx=22)
        tk.Label(row, text='Biome', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        picked = self.cfg.get('selector_biome')
        self.selector_pick = tk.StringVar(value=picked if picked in selector.DRIVES else 'HEAVEN')
        pick = tk.Button(row, padx=10, **SMALL_BUTTON)
        pick.configure(command=lambda: self._selector_menu(pick))
        pick.pack(side='right')
        shown = lambda *_: pick.configure(text='%s  ▾' % pretty(self.selector_pick.get()))
        self.selector_pick.trace_add('write', shown)
        shown()

    def _hold_row(self, box):
        """Biomes waited out: no SC, BR or Biome Selector until they end."""
        saved = self.cfg.get('hold_biomes', list(HOLD_BIOMES))
        saved = saved if isinstance(saved, list) else list(HOLD_BIOMES)
        self.hold_pick = {n: tk.BooleanVar(value=n in saved) for n in BIOME_COLOURS if n not in ('NORMAL',) + HALLOWEEN}
        opts = self._when(box, self.auto_items, pady=(0, 8))
        row = tk.Frame(opts, bg=PANEL)
        row.pack(fill='x', padx=22)
        tk.Label(row, text='Biomes to Skip', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left', anchor='n')
        pick = tk.Button(row, text='Pick ▾', padx=10, **SMALL_BUTTON)
        pick.configure(command=lambda: self._hold_menu(pick))
        pick.pack(side='right', anchor='n')
        names = tk.Label(row, bg=PANEL, fg=DIM, font=(UI, 9), anchor='w', justify='left', wraplength=240)
        names.pack(side='left', fill='x', expand=True, padx=(8, 8))
        shown = lambda *_: names.configure(text=', '.join(pretty(n) for n, v in self.hold_pick.items() if v.get())
                                           or 'None picked: MMacro changes every biome')
        for var in self.hold_pick.values():
            var.trace_add('write', shown)
            var.trace_add('write', lambda *_: self._autosave_later())
        shown()

    def _hold_menu(self, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                                    selectcolor=ACCENT, font=(UI, 9), relief='flat', borderwidth=0)
        for name, var in self.hold_pick.items():
            menu.add_checkbutton(label=pretty(name), variable=var)
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _selector_menu(self, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                                    selectcolor=ACCENT, font=(UI, 9), relief='flat', borderwidth=0)
        for name in selector.DRIVES:
            menu.add_radiobutton(label='%s   %s' % (pretty(name), selector.DRIVES[name]), value=name,
                                 variable=self.selector_pick)
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _settings_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.anti_afk = self._toggle(box, 'Anti-AFK', 'Jumps every 5 minutes so Roblox does not kick for idling', 'anti_afk')
        rule(box)
        self.clip_on = tk.BooleanVar(value=bool(self.cfg.get('clip_on')))
        row, text = self._row(box, 'Clip Rare Auras', 'Saves a video when a rare aura is rolled', lambda r: Check(r, self.clip_on))
        tk.Button(row, text='Clips', command=self._open_clips, padx=12, **SMALL_BUTTON).pack(side='right', padx=(12, 0),
                                                                                         before=text)
        text = self._when(text, self.clip_on)
        line = tk.Frame(text, bg=PANEL)
        line.pack(fill='x', pady=(4, 0))
        tk.Label(line, text='from 1 in', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='left')
        self.clip_from = tk.StringVar(value=str(self.cfg.get('clip_min', '1,000,000,000')))
        entry(line, self.clip_from, width=14, justify='center', font=(MONO, 9)).pack(side='left', padx=(6, 0), ipady=1)
        tk.Label(line, text='quality', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='left', padx=(12, 0))
        q = self.cfg.get('clip_quality')
        self.clip_quality = tk.StringVar(value=q if q in clipper.HEIGHTS else '768p')
        tk.Button(line, textvariable=self.clip_quality, padx=8, **dict(SMALL_BUTTON, font=(MONO, 9), pady=1),
                  command=self._next_quality).pack(side='left', padx=(6, 0))
        keys = tk.Frame(text, bg=PANEL)
        keys.pack(fill='x', pady=(4, 0))
        self.clip_key_on = tk.BooleanVar(value=bool(self.cfg.get('clip_key_on')))
        Check(keys, self.clip_key_on, side=14).pack(side='left')
        tk.Label(keys, text='Own Recorder', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='left', padx=(6, 0))
        self.clip_keys = tk.StringVar(value=self.cfg.get('clip_keys') or 'Win+Alt+G')
        self.clip_key_button = tk.Button(keys, textvariable=self.clip_keys, command=self._set_clip_keys, padx=8,
                                         **dict(SMALL_BUTTON, font=(MONO, 9), pady=1))
        self.clip_key_button.pack(side='left', padx=(6, 0))
        tk.Label(text, text='Click the key box, then press the clip key', bg=PANEL, fg=DIM,
                 font=(UI, 8), anchor='w').pack(fill='x', pady=(2, 0))
        rule(box)
        self.equip_on = tk.BooleanVar(value=bool(self.cfg.get('equip_on')))
        row, text = self._row(box, 'Auto Equip Aura', 'Puts the chosen aura back on after a new roll',
                              lambda r: Check(r, self.equip_on))
        line = tk.Frame(self._when(text, self.equip_on), bg=PANEL)
        line.pack(fill='x', pady=(4, 0))
        self.equip_name = tk.StringVar(value=self.cfg.get('equip_aura', ''))
        name_box = entry(line, self.equip_name, width=24, font=(UI, 9))
        name_box.pack(side='left', ipady=1)
        self.equip_hint = tk.Label(line, text='', bg=PANEL, fg=DIM, font=(UI, 8), anchor='w')
        self.equip_hint.pack(side='left', padx=(6, 0))
        name_box.bind('<FocusOut>', lambda e: self._correct_aura())
        name_box.bind('<Return>', lambda e: self._correct_aura())
        self._correct_aura(quiet=True)
        rule(box)
        self._row(box, 'Fix Missed Clicks', 'Teaches MMacro where the buttons are. Only if it clicks the wrong place',
                  lambda r: tk.Button(r, text='Set buttons', command=self.calibrate, padx=12, **SMALL_BUTTON))
        rule(box)
        self.auto_reconnect = tk.BooleanVar(value=bool(self.cfg.get('auto_reconnect')))
        row, text = self._row(box, 'Auto Reconnect', 'Rejoins your private server after a disconnect',
                              lambda r: Check(r, self.auto_reconnect))
        # turned off mid-run counts at once
        self.auto_reconnect.trace_add('write', lambda *_: setattr(self, 'reconnect_on', bool(
            self.auto_reconnect.get() and game.deeplink(self.server_link))))
        tk.Button(row, text='Set Play button', command=lambda: self.calibrate(game.PLAY_POINT), padx=12,
                  **SMALL_BUTTON).pack(side='right', padx=(12, 0), before=text)
        rule(box)
        self.rejoin_browser = self._toggle(box, 'Rejoin Through Browser', "For when Auto Reconnect can't open Roblox",
                                           'rejoin_browser')
        rule(box)
        saved = self.cfg.get('pc_speed') or ('potato' if self.cfg.get('low_end') else 'normal')
        if self.cfg.get('pc_speed_v') != 2 and speed_of(saved) == 1.0:
            saved = 'normal'
        self.pc_speed = tk.DoubleVar(value=speed_of(saved))
        self._row(box, 'PC Speed', '1.0x is normal. Left if the PC lags, right to go faster. Above 1.4x only the mouse gets faster', self._speed_slider)
        rule(box)
        self.multi_on = self._toggle(box, 'Multi Macro', 'Play other accounts beside the main one', 'multi_on')

    def _speed_slider(self, parent):
        frame = tk.Frame(parent, bg=PANEL)
        fast = self.pc_fast = tk.DoubleVar(value=shown_speed(self.pc_speed.get()))
        Slider(frame, fast, 0.4, 4.0, 0.1, ((0.4, 'Slowest'), (1.0, ''), (1.4, ''), (4.0, 'Fastest'))).pack(
            side='left')
        shown = tk.Label(frame, bg=SUNK, fg=ACCENT, font=(UIB, 9), width=5, padx=4, pady=2,
                         highlightthickness=1, highlightbackground=EDGE)
        shown.pack(side='left', padx=(8, 0), anchor='n')

        def moved(*_):
            shown.configure(text='%.1fx' % fast.get())
            self.pc_speed.set(speed_of(1 / (max(0.1, fast.get()) * SPEED_NORMAL)))    # saved as a slowdown
        fast.trace_add('write', moved)
        shown.configure(text='%.1fx' % fast.get())
        return frame

    def _craft_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=(0, 10))
        self.craft_hp = self._toggle(box, 'Auto Heavenly Potion', "Heavenly Potions at Stella's cauldron. "
                                                                  "Each one needs %d Lucky Potions. Buying them "
                                                                  "needs Auto Fishing" % CRAFT_LUCKIES, 'craft_hp')
        rule(box)
        self.craft_on = self._toggle(box, 'Auto Craft', "Crafts picked items at Stella's cauldron, one by one", 'craft_on')
        if self.craft_hp.get() and self.craft_on.get():
            self.craft_on.set(False)
        both = 'Auto Heavenly Potion and Auto Craft'
        self.craft_hp.trace_add('write', lambda *a: self._one_of(self.craft_hp, self.craft_on, 'Auto Craft', both))
        self.craft_on.trace_add('write', lambda *a: self._one_of(self.craft_on, self.craft_hp,
                                                                 'Auto Heavenly Potion', both))
        opts = self._when(box, self.craft_on, pady=(0, 10))
        self.craft_names =tk.StringVar(value=self.cfg.get('craft_names', 'Heavenly Potion'))
        head = tk.Frame(opts, bg=PANEL)
        head.pack(fill='x', padx=22, pady=(8, 4))
        tk.Label(head, text='Items to Craft', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        pick = tk.Button(head, text='List ▾', padx=10, **SMALL_BUTTON)
        pick.configure(command=lambda: self._craft_menu(pick))
        pick.pack(side='right')
        self.craft_box = tk.Frame(opts, bg=PANEL)
        self.craft_box.pack(fill='x', padx=12)
        self.craft_rows = {}
        for name in self._craft_picked():
            self._craft_row(name)
        self.craft_every = self._field(opts, 'Time per Item', str(self.cfg.get('craft_every', 60)),
                                       'Minutes before the next item')
        self.craft_readd = self._toggle(opts, 'Refill After Crafting', 'Adds all ingredients again right after each craft', 'craft_readd')
        rule(box)
        self.memory_on = self._toggle(box, 'Auto Memory Match', 'Plays every 12 hours, when ready', 'memory_on')
        opts = self._when(box, self.memory_on, pady=(0, 10))
        self._row(opts, 'Rewards to Skip', 'Tries to match the rest',
                  lambda r: tk.Button(r, text='Pick', command=self._skip_window, bg=SUNK, fg=TEXT, activebackground=EDGE,
                                      activeforeground=TEXT, relief='flat', font=(UIB, 9), padx=14, cursor='hand2',
                                      borderwidth=0, highlightthickness=1, highlightbackground=EDGE))
        rule(box)
        self.quest_on = self._toggle(box, 'Auto Quest Board', 'Takes, finishes and claims quests. Pick which below', 'quest_on')
        opts = self._when(box, self.quest_on, pady=(0, 10))
        kinds = self.cfg.get('quest_kinds', ['aura', 'biome', 'meditation'])
        self.quest_kinds = {}
        for key, label in questboard.KINDS.items():
            var = self.quest_kinds[key] = tk.BooleanVar(value=key in kinds)
            self._row(opts, label, QUEST_HINTS.get(key, ''), lambda r, v=var: Check(r, v))
        self.quest_dismiss = tk.BooleanVar(value=self.cfg.get('quest_dismiss', False))
        self._row(opts, 'Dismiss Other Quests', 'Removes quests not turned on, so new ones show. Off: keeps them on the board', lambda r: Check(r, self.quest_dismiss))
        self.quest_skip = tk.StringVar(value=self.cfg.get('quest_skip', ''))
        self._row(opts, 'Quests to Dismiss', 'Quest names with commas between them, like Give Warp Potion to Jake',
                  lambda r: entry(r, self.quest_skip, width=22, font=(UI, 10)), ipady=4)
        self.hunt_aura = tk.StringVar(value=self.cfg.get('hunt_aura', ''))
        self._row(opts, 'Player Hunt Aura', 'Aura for fights in the public server. MMacro keeps using its skills',
                  lambda r: entry(r, self.hunt_aura, width=16, font=(UI, 10)), ipady=4)
        rule(box)
        self.fischl_on = self._toggle(box, 'Auto Fischl Shop', "Buys from Fischl's daily shop once a day",
                                      'fischl_on')
        rule(box)
        self.dailyq_on = self._toggle(box, 'Auto Daily Quests', 'Finishes daily quests and claims them', 'dailyq_on')
        rule(box)
        self.bless_on = self._toggle(box, 'Auto Obby Blessing', 'Runs the obby for the Basic Blessing on a timer',
                                     'bless_on')
        rule(box)
        self.chalice_on = self._toggle(box, 'Auto Chalice', "Gives the biome's item to the Grail in each new biome "
                                                            "for its boost",
                                       'chalice_on', ask=lambda: warn.sure('Auto Chalice', chalice.WARN, self.root))
        picked = self.cfg.get('chalice_biomes', list(chalice.BOOST))
        self.chalice_pick = {b: tk.BooleanVar(value=b in picked) for b in chalice.BOOST}
        self.chalice = chalice.Boost(self.cfg.get('chalice_active'), self.cfg.get('chalice_until', 0))

    def _skip_window(self):
        old = getattr(self, '_skip_top', None)
        if old is not None and old.winfo_exists():          # two would save over each other
            old.destroy()
        top = self._skip_top = tk.Toplevel(self.root, bg=BG)
        top.after(30, lambda: dark_title(top))
        top.title('Memory Match Rewards')
        top.attributes('-topmost', True)
        names = memmatch.rewards()
        skip = set(game.load_settings().get('memory_skip') or [])
        before = set(skip)
        tk.Label(top, text="Click rewards to skip (red). Skipped ones are never paired on purpose. "
                           'All others are matched', bg=BG, fg=DIM,
                 font=(UI, 9), wraplength=620, justify='left').pack(padx=12, pady=(10, 0))

        def done():
            top.destroy()
            if skip and skip != before:
                messagebox.showinfo('Rewards to Skip', 'Memory Match will SKIP these rewards:\n\n%s\n\nMMacro tries to match all the others.'
                                    % '\n'.join(sorted(os.path.splitext(n)[0] for n in skip)), parent=self.root)
        top.protocol('WM_DELETE_WINDOW', done)
        grid = tk.Frame(top, bg=BG)
        grid.pack(padx=12, pady=10)
        top.pics = []
        for n, name in enumerate(names):
            try:
                img = Image.open(memmatch.path_of(name)).convert('RGB')
            except OSError:
                continue
            img = img.crop((0, 0, img.width, int(0.76 * img.height)))      # drop the amount
            img.thumbnail((64, 64))
            top.pics.append(ImageTk.PhotoImage(img))
            tile = tk.Frame(grid, bg=BAD if name in skip else EDGE, padx=3, pady=3, cursor='hand2')
            tile.grid(row=n // 5, column=n % 5, padx=4, pady=4, sticky='nsew')
            parts = (tk.Label(tile, image=top.pics[-1], bg=SUNK),
                     tk.Label(tile, text=os.path.splitext(name)[0], bg=SUNK, fg=TEXT, font=(UI, 8), wraplength=112,
                              width=17))
            for part in parts:
                part.pack(fill='x')

            def flip(e, name=name, tile=tile):
                skip.symmetric_difference_update({name})
                tile.configure(bg=BAD if name in skip else EDGE)
                game.save_settings({'memory_skip': sorted(skip)})
            for w in (tile,) + parts:
                w.bind('<Button-1>', flip)

    def _craft_picked(self):
        return [n.strip() for n in self.craft_names.get().split(',') if n.strip()]

    def _craft_row(self, name):
        row = tk.Frame(self.craft_box, bg=PANEL)
        row.pack(fill='x', pady=1)
        tk.Label(row, text=name, bg=PANEL, fg=ACCENT, font=(UI, 9), anchor='w').pack(side='left', padx=(6, 0))
        tk.Button(row, text='✕', command=lambda: self._craft_set(name, False), padx=6, **SMALL_BUTTON).pack(
            side='right', padx=(6, 6))
        self.craft_rows[name] = row

    def _craft_set(self, name, on):
        """Tick or untick a craft item. Names are kept in craft_names, comma separated."""
        names = [n for n in self._craft_picked() if n != name] + ([name] if on else [])
        if on and name not in self.craft_rows:
            self._craft_row(name)
        if not on and name in self.craft_rows:
            self.craft_rows.pop(name).destroy()
        self.craft_names.set(', '.join(names))
        self.root.after_idle(self._fit_window)

    def _craft_menu(self, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT,
                                    activeforeground=BG, font=(UI, 9), relief='flat', borderwidth=0)
        for name in crafter.CRAFTABLE:
            if name not in self.craft_rows:
                menu.add_command(label=name, command=lambda n=name: self._craft_set(n, True))
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def craft_minutes(self):
        try:
            return max(5, int(self.craft_every.get().strip() or 60))
        except ValueError:
            return 60

    def _pop_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=(0, 10))
        self.pop_on = self._toggle(box, 'Auto Potions', 'Uses picked potions when a biome starts', 'pop_on')
        box = self._when(box, self.pop_on)
        self.pop_sets = {}
        saved = self.cfg.get('pop_items')
        saved = saved if isinstance(saved, dict) else {}
        if saved and all(not isinstance(v, dict) for v in saved.values()):     # one list for every picked biome
            old = self.cfg.get('pop_biomes', list(POP_BIOMES))
            saved = {b: dict(saved) for b in (old if isinstance(old, list) else POP_BIOMES)}
        for biome, items in saved.items():
            if biome in BIOME_COLOURS and isinstance(items, dict):
                self.pop_sets[biome] = {n: str(a) for n, a in items.items() if n in potions.POP}
        self.pop_box = tk.Frame(box, bg=PANEL)
        self.pop_box.pack(fill='x', padx=12)
        self.pop_frames = {}
        for biome in self.pop_sets:
            self._pop_biome(biome)
        add = tk.Button(box, text='Add biome \u25be', padx=10, **SMALL_BUTTON)
        add.configure(command=lambda: self._pop_biome_menu(add))
        add.pack(anchor='w', padx=22, pady=(4, 10))

    def _pop_biome(self, biome):
        frame = tk.Frame(self.pop_box, bg=PANEL)
        frame.pack(fill='x', pady=(6, 2))
        top = tk.Frame(frame, bg=PANEL)
        top.pack(fill='x', padx=6)
        tk.Label(top, text=pretty(biome), bg=PANEL, fg=TEXT, font=(UIB, 9)).pack(side='left')
        tk.Button(top, text='\u2715', command=lambda: self._drop_pop_biome(biome), padx=6, **SMALL_BUTTON).pack(
            side='right')
        pick = tk.Button(top, text='Add potion \u25be', padx=10, **SMALL_BUTTON)
        pick.configure(command=lambda: self._pop_menu(biome, pick))
        pick.pack(side='right', padx=(0, 6))
        self.pop_frames[biome] = (frame, {})
        for name in self.pop_sets[biome]:
            self._pop_row(biome, name)
        self.root.after_idle(self._fit_window)

    def _pop_biome_menu(self, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                                    font=(UI, 9), relief='flat', borderwidth=0)
        for biome in (n for n in BIOME_COLOURS if n not in ('NORMAL',) + HALLOWEEN and n not in self.pop_frames):
            menu.add_command(label=pretty(biome), command=lambda b=biome: self._add_pop_biome(b))
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _add_pop_biome(self, biome):
        self.pop_sets.setdefault(biome, {})
        self._pop_biome(biome)
        self._autosave_later()

    def _drop_pop_biome(self, biome):
        self.pop_sets.pop(biome, None)
        self.pop_frames.pop(biome)[0].destroy()
        if not self.pop_frames:
            self.pop_box.configure(height=1)
        self._autosave_later()
        self.root.after_idle(self._fit_window)

    def _pop_row(self, biome, name):
        amount = tk.StringVar(value=self.pop_sets[biome][name])
        row = tk.Frame(self.pop_frames[biome][0], bg=PANEL)
        row.pack(fill='x', pady=1)
        tk.Label(row, text=name, bg=PANEL, fg=ACCENT, font=(UI, 9), anchor='w').pack(side='left', padx=(18, 0))
        tk.Button(row, text='\u2715', command=lambda: self._drop_pop(biome, name), padx=6, **SMALL_BUTTON).pack(
            side='right', padx=(6, 6))
        tk.Button(row, text='\u2191', command=lambda: self._pop_up(biome, name), padx=6, **SMALL_BUTTON).pack(
            side='right', padx=(6, 0))
        entry(row, amount, width=5, justify='center', font=(MONO, 9)).pack(side='right', ipady=2)
        tk.Label(row, text='1 = on, 0 = off' if name == potions.BLESSING else 'Amount', bg=PANEL, fg=DIM,
                 font=(UI, 8)).pack(side='right', padx=(0, 6))

        def edited(*_):
            self.pop_sets[biome][name] = amount.get()
            self._autosave_later()
        amount.trace_add('write', edited)
        self.pop_frames[biome][1][name] = row

    def _pop_menu(self, biome, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                                    font=(UI, 9), relief='flat', borderwidth=0)
        for name in potions.POP:
            if name not in self.pop_sets[biome]:
                menu.add_command(label=name, command=lambda n=name: (
                    n != potions.BLESSING or self.bless_ok(biome)) and self._add_pop(biome, n))
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def bless_ok(self, biome):
        """Obby blessing in a common biome: warn first."""
        return pings_everyone(biome) or warn.sure('Obby blessing in ' + pretty(biome), potions.BLESS_WARN
                                                  + '\n\nUse it in %s?' % pretty(biome), self.root)

    def _add_pop(self, biome, name):
        self.pop_sets[biome][name] = '1'
        self._pop_row(biome, name)
        self._autosave_later()
        self.root.after_idle(self._fit_window)

    def _pop_up(self, biome, name):
        names = list(self.pop_sets[biome])
        i = names.index(name)
        if i:
            names[i - 1:i + 1] = names[i], names[i - 1]
            self._pop_order(biome, names)

    def _pop_order(self, biome, names):
        """Put a biome's list in this order: it is popped from the top down."""
        self.pop_sets[biome] = {n: self.pop_sets[biome][n] for n in names}
        for n in names:
            row = self.pop_frames[biome][1][n]
            row.pack_forget()
            row.pack(fill='x', pady=1)
        self._autosave_later()

    def _drop_pop(self, biome, name):
        self.pop_sets[biome].pop(name, None)
        self.pop_frames[biome][1].pop(name).destroy()
        self._autosave_later()
        self.root.after_idle(self._fit_window)

    def pop_items(self):
        """{biome: {potion: amount}} for biomes with potions, in list order; blank or bad amounts count as 1, 0 is
        skipped."""
        out = {}
        for biome, items in self.pop_sets.items():
            got = {n: int(a) if a.strip().isdecimal() else 1 for n, a in items.items()}
            if got:
                out[biome] = got
        return out

    def _eden_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.eden_on = self._toggle(box, 'Eden Detector', 'Discord message when Eden shows up', 'eden_on')
        rule(box)
        self.eden_path = tk.BooleanVar(value=bool(self.cfg.get('eden_path')))
        row, text = self._row(box, 'Walk to Eden', '', lambda r: Check(r, self.eden_path))
        tk.Button(row, text='Set button', command=lambda: self.calibrate(eden.POINTS), padx=12,
                  **SMALL_BUTTON).pack(side='right', padx=(12, 0), before=text)
        rule(box)
        self.eden_record = self._toggle(box, 'Record Eden', 'Saves a 60 second video of Eden', 'eden_record')
        rule(box)
        tk.Label(box, text='Discord Ping', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22, pady=(10, 3))
        self.eden_ping = tk.StringVar(value=self.cfg.get('eden_ping', ''))
        entry(box, self.eden_ping, font=(MONO, 9)).pack(fill='x', padx=22, ipady=6)
        hint = tk.Label(box, text='Discord user ID pinged when Eden shows up',
                        bg=PANEL, fg=DIM, font=(UI, 8), anchor='w', justify='left')
        hint.pack(fill='x', padx=22, pady=(4, 12))
        hint.bind('<Configure>', lambda e: hint.configure(wraplength=e.width))

    def _credits_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.pfps = []
        for pfp, name, *what in (('axolotl.png', 'Manas', 'Solo developer and creator of MMacro'),
                                 ('coteab.png', '@criticize.', 'Fishing logic from Coteab',
                                  'took like 2% but he wants to aurafarm so hes on here now ig'),
                                 ('jirach1.gif', 'Cresqnt and Jirach1', 'Multi Macro from M.J.JARAM')):
            row = tk.Frame(box, bg=PANEL)
            row.pack(fill='x', padx=22, pady=14)
            try:
                img = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), pfp)).convert('RGBA').resize((72, 72))
                self.pfps.append(ImageTk.PhotoImage(img))
                tk.Label(row, image=self.pfps[-1], bg=PANEL).pack(side='left', padx=(0, 14))
            except (OSError, tk.TclError):
                pass
            text = tk.Frame(row, bg=PANEL)
            text.pack(side='left', fill='x', expand=True)
            top = tk.Frame(text, bg=PANEL)
            top.pack(fill='x')
            tk.Label(top, text=name, bg=PANEL, fg=TEXT, font=(UIB, 12), anchor='w').pack(side='left')
            if name == 'Manas':
                link = tk.Label(top, text=INVITE.split('//')[-1], bg=PANEL, fg=ACCENT, font=(UI, 9), cursor='hand2')
                link.pack(side='left', padx=(10, 0))
                link.bind('<Button-1>', lambda e: webbrowser.open(INVITE))
                link.bind('<Enter>', lambda e: e.widget.configure(font=(UI, 9, 'underline')))
                link.bind('<Leave>', lambda e: e.widget.configure(font=(UI, 9)))
            for i, line in enumerate(what):
                label = tk.Label(text, text=line, bg=PANEL, fg=DIM, font=(UI, 9 if i == 0 else 7), anchor='w',
                                 justify='left')
                label.pack(fill='x', pady=(2, 0))
                label.bind('<Configure>', lambda e: e.widget.configure(wraplength=e.width))
            rule(box)
        tk.Label(box, text='Testers', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22,
                                                                                        pady=(12, 3))
        names = tk.Label(box, text=' · '.join(TESTERS), bg=PANEL, fg=DIM, font=(UI, 9), anchor='w', justify='left')
        names.pack(fill='x', padx=22, pady=(0, 14))
        names.bind('<Configure>', lambda e: names.configure(wraplength=e.width))

    def _report_card(self, parent):
        from webui import actions_report
        box = card(parent, fill='x', padx=16, pady=10)
        tk.Label(box, text='Problem', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22, pady=(12, 3))
        wrong = tk.Text(box, height=5, bg=SUNK, fg=TEXT, insertbackground=TEXT, relief='flat', wrap='word', font=(UI, 9),
                        highlightthickness=1, highlightbackground=EDGE, highlightcolor=PINK)
        wrong.pack(fill='x', padx=22)
        tk.Label(box, text='Also sends MMacro version, screen size, logs and settings. Passwords, '
                           'webhooks and sign-ins are not sent. Only Manas can read it', bg=PANEL,
                 fg=DIM, font=(UI, 8), anchor='w', justify='left', wraplength=560).pack(fill='x', padx=22, pady=(6, 8))
        said = tk.Label(box, text='', bg=PANEL, fg=DIM, font=(UI, 9), anchor='w', justify='left', wraplength=560)
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill='x', padx=22, pady=(0, 6))
        said.pack(fill='x', padx=22, pady=(0, 12))

        def show():
            r = getattr(self, 'report', None) or {}
            said.configure(text=r.get('text', ''))
            if r.get('state') == 'sending':
                self.root.after(500, show)

        def send():
            try:
                actions_report.make(self, {'wrong': wrong.get('1.0', 'end')})
            except ValueError as e:
                messagebox.showerror(TITLE, str(e))
                return
            if self.report.get('state') != 'saved':
                wrong.delete('1.0', 'end')
            show()
        self._button(row, 'Send report', send, RAISED, TEXT)

    # ------------------------------------------------------------ dashboard
    def _accounts_page(self, parent):
        box = card(parent, fill='x', pady=(0, 12))
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill='x', padx=22, pady=(16, 8))
        tk.Label(head, text='Alts', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        tk.Button(head, text='Account Manager Import', command=self._import_alts, padx=12,
                  **SMALL_BUTTON).pack(side='right')
        tk.Button(head, text='Add', command=self._add_alt, padx=12, **SMALL_BUTTON).pack(side='right', padx=(0, 8))
        self.alt_rows = tk.Frame(box, bg=PANEL)
        self.alt_rows.pack(fill='x', padx=22, pady=(0, 12))
        self.alts, self.alt_status = [], {}

        box = card(parent, fill='x', pady=(0, 12))
        self.multi_limit = self._field(box, 'Max Alts Open', str(self.cfg.get('multi_limit', 4)), 'The rest wait for their turn')
        rule(box)
        self.multi_stagger = self._field(box, 'Wait Between Alts', str(self.cfg.get('multi_stagger', 8)),
                                         'Seconds to wait before the next alt opens')
        rule(box)
        self.multi_spares = self._toggle(box, 'Spare Alts', 'If an alt stops working, a waiting one takes its place', 'multi_spares')
        rule(box)
        self.multi_age_h = self._field(box, 'Restart Alts Every', str(self.cfg.get('multi_age_h', 0)),
                                       'Hours before an alt restarts. 0 = never')
        rule(box)
        self.multi_lowcpu = self._toggle(box, 'Main Account First', 'Main account gets CPU power before alts',
                                         'multi_lowcpu')
        rule(box)
        self.multi_afk = tk.BooleanVar(value=self.cfg.get('multi_afk', True))
        _, text = self._row(box, 'Anti-AFK', 'Moves each alt now and then. Stops Roblox kicking it for idling',
                            lambda r: Check(r, self.multi_afk))
        line = tk.Frame(self._when(text, self.multi_afk), bg=PANEL)
        line.pack(fill='x', pady=(4, 0))
        tk.Label(line, text='every', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='left')
        self.multi_afk_min = tk.StringVar(value=str(self.cfg.get('multi_afk_min', 10)))
        entry(line, self.multi_afk_min, width=4, justify='center', font=(MONO, 9)).pack(side='left', padx=(6, 0), ipady=1)
        tk.Label(line, text='min', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='left', padx=(6, 12))
        act = self.cfg.get('multi_afk_action')
        self.multi_afk_action = tk.StringVar(value=act if act in multi_tools.ACTIONS else 'jump')
        Switch(line, self.multi_afk_action, (('jump', 'Jump'), ('ws', 'Walk'), ('zoom', 'Zoom')), w=56).pack(side='left')
        rule(box)
        self.multi_trim = self._toggle(box, 'Free Up Memory', 'Takes memory from heavy alts. Skips alts that are fishing', 'multi_trim')
        rule(box)
        self._row(box, 'Arrange Windows', 'Lines up alt windows side by side',
                  lambda r: tk.Button(r, text='Arrange', command=lambda: self._alt_do('tile_alts'), padx=12, **SMALL_BUTTON))
        rule(box)
        self.multi_low = self._toggle(box, 'Low Graphics', 'Low quality and 30 FPS, main account too. Restart Roblox after', 'multi_low')
        self.multi_low.trace_add('write', lambda *_: self._low_graphics())

        box = card(parent, fill='x', pady=(0, 12))
        self.multi_merchants = tk.BooleanVar(value=self.cfg.get('multi_merchants', True))
        self._row(box, 'Merchant Notification', MERCHANTS_HINT, lambda r: Check(r, self.multi_merchants))
        rule(box)
        self._row(box, 'Missing Merchants Fix', FIX_HINT, lambda r: tk.Button(
            r, text='Turn on or off', command=self._merchant_fix_click, padx=12, **SMALL_BUTTON))

        box = card(parent, fill='x')
        tk.Label(box, text='Account Servers', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22, pady=(16, 8))
        self.server_rows = tk.Frame(box, bg=PANEL)
        self.server_rows.pack(fill='x', padx=22, pady=(0, 12))
        self._reload_alts()

    def _reload_alts(self):
        multi_accounts.refresh(self.alts)
        for w in self.alt_rows.winfo_children():
            w.destroy()
        self.alt_status = {}
        for a in self.alts:
            line = tk.Frame(self.alt_rows, bg=PANEL)
            line.pack(fill='x', pady=4)
            on = tk.BooleanVar(value=a.get('on', True))
            on.trace_add('write', lambda *_, a=a, v=on: self._alt_on(a, v.get()))
            Check(line, on, side=18).pack(side='left')
            tk.Label(line, text=a.get('name', ''), bg=PANEL, fg=TEXT, font=(UI, 10), width=18,
                     anchor='w').pack(side='left', padx=(10, 0))
            tk.Button(line, text='Remove', command=lambda a=a: self._remove_alt(a), padx=10,
                      **SMALL_BUTTON).pack(side='right')
            fix = tk.Button(line, padx=10, **SMALL_BUTTON)
            status = tk.Label(line, text='', bg=PANEL, fg=DIM, font=(UI, 9), anchor='w', justify='left', wraplength=300)
            status.pack(side='left', fill='x', expand=True, padx=(10, 0))
            self.alt_status[str(a.get('user_id'))] = status, fix
        if not self.alts:
            tk.Label(self.alt_rows, text='No alts yet. Add an account that is not the main one',
                     bg=PANEL, fg=MUTED, font=(UI, 10), anchor='w').pack(fill='x', pady=6)
        self._tick_alts()

    def _tick_alts(self):
        """Live parts of the Accounts page, every 2 s while it is shown."""
        if getattr(self, '_alts_job', None):
            self.root.after_cancel(self._alts_job)
            self._alts_job = None
        if self.tab.get() != 'accounts':
            return
        try:
            from webui import live_accounts
            got = live_accounts.live(self)
            rows = got['acc_servers']
            for r in got['acc_rows']:
                status, fix = self.alt_status[r['id']]
                status.configure(text='   '.join(p for p in (r['say'], r['fish'], r['biome']) if p),
                                 fg=BAD if r['tone'] == 'bad' else DIM)
                if getattr(fix, 'does', '') == r['fix']:
                    continue
                fix.does = r['fix']
                if r['fix'] in ALT_FIXES:
                    fix.configure(text=ALT_FIXES[r['fix']], command=lambda r=r: self._fix_alt(r))
                    fix.pack(side='right', padx=(0, 8), before=status)
                else:
                    fix.pack_forget()
            for w in self.server_rows.winfo_children():
                w.destroy()
            for r in rows:
                line = tk.Frame(self.server_rows, bg=PANEL)
                line.pack(fill='x', pady=3)
                tk.Label(line, text=r['server'], bg=PANEL, fg=DIM, font=(MONO, 9), width=10,
                         anchor='w').pack(side='left')
                tk.Label(line, text=r['biome'] or 'Biome unknown', bg=PANEL, fg=TEXT,
                         font=(UI, 10), width=18, anchor='w').pack(side='left')
                tk.Label(line, text=r['accounts'], bg=PANEL, fg=DIM, font=(UI, 9),
                         anchor='w').pack(side='left', fill='x', expand=True)
            if not rows:
                tk.Label(self.server_rows, text='No account is in a server yet', bg=PANEL, fg=MUTED, font=(UI, 10),
                         anchor='w').pack(fill='x', pady=6)
        except tk.TclError:
            return
        self._alts_job = self.root.after(2000, self._tick_alts)

    def _alt_do(self, name, **args):
        """The web page's button of that name, for this window."""
        from webui import server
        try:
            return server.ACTIONS[name](self, args)
        except (OSError, ValueError) as e:
            self.notice(str(e), BAD, 5000)

    def _alt_on(self, a, on):
        self.root.after_idle(lambda: self._alt_do('alt_on', user_id=str(a.get('user_id')), on=bool(on)))

    def _fix_alt(self, r):
        if r['fix'] == 'signin':
            self._add_alt()                 # the same account's cookie again replaces the old one
        elif r['fix'] == 'link':
            link = simpledialog.askstring(TITLE, "%s's private server link. Leave empty to use the main one" % r['name'], parent=self.root)
            if link is not None:
                self._alt_do('alt_link', user_id=r['id'], link=link.strip())
        elif r['fix'] == 'browser':
            self._alt_do('web_browser', user_id=r['id'])
        elif r['fix'] == 'close':
            if warn.sure('Close Roblox', 'Close every Roblox on this PC, main account included? MMacro then '
                                         'opens the alts again, and the main one if Auto Reconnect is on.', self.root):
                self._alt_do('win_multi_fix', close=True)
        elif r['fix'] == 'resume':
            self._alt_do('launch_pause', on=False)
        else:
            self._alt_do('admin_start', ids=[r['id']])

    def _remove_alt(self, a):
        if warn.sure('Remove alt', 'Remove %s from MMacro? Signing in again is needed to use it later. A backup is '
                                   'saved first.' % a.get('name'), self.root):
            self._alt_do('remove_alt', user_id=str(a.get('user_id')))

    def _add_alt(self):
        top = tk.Toplevel(self.root, bg=BG)
        top.after(30, lambda: dark_title(top))
        top.title('Add Alt')
        top.transient(self.root)
        tk.Label(top, text="Paste the alt's .ROBLOSECURITY cookie. Saved locked to this Windows user", bg=BG,
                 fg=DIM, font=(UI, 9), wraplength=420, justify='left').pack(fill='x', padx=16, pady=(14, 6))
        cookie = tk.StringVar()
        box = entry(top, cookie, show='•', font=(MONO, 9), width=48)
        box.pack(fill='x', padx=16, ipady=6)
        box.focus_set()
        said = tk.Label(top, text='', bg=BG, fg=BAD, font=(UI, 9), anchor='w')
        said.pack(fill='x', padx=16, pady=(6, 0))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill='x', padx=16, pady=(8, 14))

        def done(got):
            if not top.winfo_exists():
                return
            if isinstance(got, Exception):
                said.configure(text=str(got))
                add.configure(state='normal')
                return
            top.destroy()
            from webui import actions_macro
            actions_macro.added(self, str(got.get('user_id')))
            self.notice('Added %s' % got.get('name'), GOOD)

        def go():
            value = cookie.get()
            cookie.set('')
            add.configure(state='disabled')

            def run():
                try:
                    got = multi_accounts.add(value)
                except (OSError, ValueError) as e:
                    got = e
                self._set(call=lambda: done(got))
            threading.Thread(target=run, daemon=True).start()
        add = tk.Button(bar, text='Add', command=go, padx=12, **SMALL_BUTTON)
        add.pack(side='right')
        tk.Button(bar, text='Cancel', command=top.destroy, padx=12, **SMALL_BUTTON).pack(side='right', padx=(0, 8))
        box.bind('<Return>', lambda e: go())

    def _import_alts(self):
        self._alt_do('admin_import', cookies=True)

    _alt_lock = threading.Lock()

    def alt_news(self, line):
        """Alt starts, restarts, kicks and limits: one post per ALT_BURST_S, the same line at most every ALT_REPEAT_S."""
        if line.endswith((multi_accounts.OPEN_AS_MAIN, 'Waiting for your main account to open')):
            return                                  # no problem: the page shows it
        now = time.monotonic()
        with self._alt_lock:
            seen = self.__dict__.setdefault('_alt_seen', {})
            if now - seen.get(line, -1e9) < ALT_REPEAT_S:
                return
            seen[line] = now
            lines = self.__dict__.setdefault('_alt_lines', [])
            lines.append(line)
            if len(lines) > 1:
                return

        def flush():
            with self._alt_lock:
                got, self._alt_lines = self._alt_lines, []
            ok = all(m.startswith('Starting ') for m in got)
            post_event(self.url, 'Alts started' if ok else 'Problem with an alt', '\n'.join(got)[:4000],
                       EMBED_GOOD if ok else EMBED_BAD, 'Accounts')
        timer = threading.Timer(ALT_BURST_S, flush)
        timer.daemon = True
        timer.start()

    def _alt_pids(self):
        return [r['pid'] for r in list(multi_accounts.RUN.values())]

    def _tile_alts(self):
        if not multi_tools.tile(self._alt_pids()):
            self.notice('No alts are open', DIM)

    def _merchant_fix(self, on=None):
        """Flips it (or sets `on`). Raises OSError when Windows won't allow it."""
        on = not multi_tools.merchant_fix_on() if on is None else bool(on)
        try:
            multi_tools.merchant_fix(on)
        except OSError as e:
            note('multi', 'WARN merchant_fix_failed on=%s msg="%s"' % (str(on).lower(), e))
            raise
        note('multi', 'merchant_fix on=%s' % str(on).lower())
        return on

    def _merchant_fix_click(self):
        try:
            on = self._merchant_fix()
            self.notice('Missing Merchants Fix is %s. Works from the next time Roblox opens' % ('on' if on else 'off'), GOOD)
        except OSError as e:
            self.notice('Could not change Missing Merchants Fix: %s' % e, BAD)

    def _low_graphics(self):
        try:
            multi_tools.low_graphics(bool(self.multi_low.get()))
        except OSError as e:
            self.notice('Could not change graphics: %s' % e, BAD)

    def start_alts(self):
        """Alts next to the main account until the run ends; they keep running after it unless multi_stop is 'close'."""
        multi_accounts.hold_mutex()
        halt = self.multi_halt = threading.Event()
        say = lambda m: note('multi', m)
        multi_accounts.fresh(say)
        jobs = [(multi_accounts.keep, (self.alts, self.server_link if game.deeplink(self.server_link) else '', halt.is_set,
                                       lambda m: say(m) or self.alt_news(m), whole(self.multi_limit.get(), 4),
                                       max(2, whole(self.multi_stagger.get(), 8)), bool(self.multi_spares.get()),
                                       whole(self.multi_age_h.get(), 0), multi_admin.exempt_ids,
                                       multi_accounts.main_now,
                                       lambda: self.reconnect_on or not game.roblox_gone())),
                (self._scope, (halt,))]
        # each loop reads its own switch, so turning one on or off counts at once
        # alts are poked while the main loop naps; Auto fishing never naps, so it hands them a turn between fish
        jobs.append((multi_tools.anti_afk, (self._alt_pids, halt, say, 60 * max(1, whole(self.multi_afk_min.get(), 10)),
                                            self.multi_afk_action.get(), lambda: self.running and not self.resting)))
        jobs.append((multi_tools.trim_loop, (self._alt_pids, halt, 15, 1024, say)))
        jobs.append((multi_tools.low_cpu_loop, (lambda: list(multi_accounts.RUN.values()), halt)))
        for m in MULTI_PLUGINS:                     # multi_<part>.jobs(app, halt, say): [(thread body, args)]
            try:
                jobs += m.jobs(self, halt, say)
            except Exception as e:
                say('ERROR plugin_jobs_failed part=%s type=%s msg="%s"' % (m.__name__, type(e).__name__, e))
        for target, args in jobs:
            threading.Thread(target=target, args=args, daemon=True).start()

    def multi_live(self):
        """Alts' and the main's logs are being read (merchants come from them, not the cache)."""
        return self.multi_halt is not None and not self.multi_halt.is_set()

    def _scope(self, halt):
        """Alt logs, and the main's to know its server, until the run ends."""
        began = time.time()
        while not halt.is_set():
            names = {str(a.get('user_id')): a.get('name') for a in list(self.alts)}
            logs = {names.get(uid) or uid: r['log'] for uid, r in list(multi_accounts.RUN.items()) if r.get('log')}
            main = game.newest_log()
            if main:
                logs[MAIN_NAME] = main
            try:
                multi_scope.poll(logs, self._alt_event, began)
            except Exception as e:
                note('multi', 'ERROR scope_failed type=%s msg="%s"' % (type(e).__name__, e))
            halt.wait(1.0)

    def _alt_event(self, kind, name, server, data):
        """Biomes and merchants from every account's log. The main handles its own server (merchants once per
        server, whoever saw it first), alts post the others."""
        multi_hooks.event(self, kind, name, server, data)
        if kind not in ('biome', 'merchant'):
            return
        row = next((r for r in multi_scope.servers() if r['server'] == server), {})
        who = row.get('accounts', [])
        if MAIN_NAME in who:
            if kind == 'merchant' and self.running and self.merchant_detect:
                self.merchant_arrived(data, 'log of %s' % name, accounts=who)
            return
        if name == MAIN_NAME:
            return
        if kind == 'merchant' and not self.multi_merchants.get():
            return
        if not multi_scope.allow(kind, data, server):
            return
        note('multi', 'alt_%s name="%s" server=%s' % (kind, data, (server or '')[:8]))
        ping = biome_ping(data) if kind == 'biome' else None
        if ping is not None and not questboard.IN_PUBLIC and not game.load_settings().get('multi_hooks'):
            post_biome(self.url, data, ping, server=self.server_link)
        elif kind == 'merchant':
            post_merchant(self.url, data, self.server_link, who)

    def _dashboard(self, parent):
        top = card(parent, fill='x', pady=(0, 12))
        inner = tk.Frame(top, bg=PANEL)
        inner.pack(fill='x', padx=22, pady=18)
        left = tk.Frame(inner, bg=PANEL)
        left.pack(side='left', fill='x', expand=True)
        tk.Label(left, text='Biome now', bg=PANEL, fg=DIM, font=(UI, 10), anchor='w').pack(fill='x')
        line = tk.Frame(left, bg=PANEL)
        line.pack(fill='x', pady=(6, 0))
        self.dash_dot = tk.Canvas(line, width=16, height=16, bg=PANEL, highlightthickness=0)
        self.dash_dot.pack(side='left', padx=(0, 10))
        self.dash_biome = tk.Label(line, text='Not running', bg=PANEL, fg=TEXT, font=(UID, 26), anchor='w')
        self.dash_biome.pack(side='left')
        self.dash_since = tk.Label(line, text='', bg=PANEL, fg=DIM, font=(UI, 10), anchor='sw')
        self.dash_since.pack(side='left', padx=(12, 0), pady=(10, 0))
        self.dash_state = tk.Label(left, text='Press Start or F1', bg=PANEL, fg=DIM, font=(UI, 10), anchor='w')
        self.dash_state.pack(fill='x', pady=(8, 0))
        self.dash_alts = tk.Label(left, text='', bg=PANEL, fg=DIM, font=(UI, 10), anchor='w')
        right = tk.Frame(inner, bg=PANEL)
        right.pack(side='right', anchor='n')
        self.dash_clock = tk.Label(right, text='0:00:00', bg=PANEL, fg=TEXT, font=(MONO, 18))
        self.dash_clock.pack(anchor='e')
        tk.Label(right, text='Running time', bg=PANEL, fg=DIM, font=(UI, 9)).pack(anchor='e')

        row = tk.Frame(parent, bg=BG)
        row.pack(fill='x', padx=28)
        recent = tk.Frame(row, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        recent.pack(side='right', fill='y')
        auto = tk.Frame(row, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        auto.pack(side='left', fill='both', expand=True, padx=(0, 12))
        tk.Label(auto, text='Quick Switches', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22,
                                                                                            pady=(16, 8))
        grid = tk.Frame(auto, bg=PANEL)
        grid.pack(fill='x', padx=16, pady=(0, 16))
        quick = (('Anti-AFK', self.anti_afk), ('Clip Rare Auras', self.clip_on), ('Auto Equip Aura', self.equip_on),
                 ('Auto Reconnect', self.auto_reconnect), ('Auto SC + BR', self.auto_items), ('Auto Potions', self.pop_on),
                 ('Auto Fishing', self.fish_on), ('Auto Merchant Buying', self.collect_on), ('Eden Detector', self.eden_on))
        for n, (label, var) in enumerate(quick):
            cell = tk.Frame(grid, bg=SUNK, highlightthickness=1, highlightbackground=EDGE)
            cell.grid(row=n // 3, column=n % 3, sticky='ew', padx=4, pady=4)
            tk.Label(cell, text=label, bg=SUNK, fg=TEXT, font=(UI, 10), anchor='w').pack(side='left', padx=(12, 8),
                                                                                       pady=8)
            Check(cell, var, side=18).pack(side='right', padx=(0, 10))
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform='q')
        tk.Label(recent, text='Recent Biomes', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22,
                                                                                                 pady=(16, 4))
        self.recent_box = tk.Frame(recent, bg=PANEL)
        self.recent_box.pack(fill='x', padx=22, pady=(0, 14))

        hook = card(parent, fill='x', pady=(12, 0))
        line = tk.Frame(hook, bg=PANEL)
        line.pack(fill='x', padx=22, pady=14)
        self.dash_hook = tk.Label(line, bg=PANEL, fg=DIM, font=(UI, 10), anchor='w')
        self.dash_hook.pack(side='left')
        tk.Button(line, text='Set buttons', command=self.calibrate, padx=12, **SMALL_BUTTON).pack(side='right')
        tk.Button(line, text='Send a test', command=self.send_test, padx=12, **SMALL_BUTTON).pack(side='right',
                                                                                              padx=(0, 8))
        self.biome_at = 0.0
        self.phase_text = 'idle'
        self._tick_dash()

    def _tick_dash(self):
        """Live parts of the dashboard, every second."""
        try:
            name = base_biome(self.biome_now) if self.running else ''
            colour = hexcolour(BIOME_COLOURS.get(name, 0x5b5b60))
            self.dash_dot.delete('all')
            self.dash_dot.create_oval(2, 2, 14, 14, fill=colour, outline=colour)
            self.dash_biome.configure(text=pretty(name) if name else ('Waiting for a biome' if self.running
                                                                       else 'Not running'))
            gone = int(time.time() - self.biome_at) if self.running and self.biome_at else 0
            self.dash_since.configure(text=('for %d min' % (gone // 60) if gone >= 60 else 'for %d s' % gone) if gone else '')
            ran = int(time.time() - self.run_wall) if self.running and self.run_wall else 0
            self.dash_clock.configure(text='%d:%02d:%02d' % (ran // 3600, ran // 60 % 60, ran % 60))
            text = (self.phase_text or 'Running') if self.running else 'Press Start or F1'
            self.dash_state.configure(text=text[:1].upper() + text[1:] if text else '')
            if self.multi_on.get():
                n = len(multi_accounts.RUN)
                self.dash_alts.configure(text='%d alt%s open' % (n, '' if n == 1 else 's'))
                self.dash_alts.pack(fill='x', pady=(2, 0))
            else:
                self.dash_alts.pack_forget()
            hook = clean_url(self.webhook.get()).startswith('https://')
            live = multi_hooks.health(self.webhook.get(), 60 if self.hook_state.winfo_viewable() else 600)
            bad = live['state'] == 'bad'
            self.hook_state.configure(text=live['text'], fg=BAD if bad else DIM)
            self.dash_hook.configure(text='Discord webhook does not work. Check it in Discord and Server' if hook and bad else
                                     'Discord webhook added' if hook else 'No Discord webhook yet. Add it in Discord '
                                                                        'and Server', fg=BAD if hook and bad else DIM if hook else MUTED)
        except tk.TclError:
            return
        self.root.after(1000, self._tick_dash)

    def history(self):
        """Biomes logged so far, oldest first: [(ts, NAME)]. Unknown names are left out."""
        out = []
        try:
            with open(game.HISTORY_FILE, encoding='utf-8', errors='replace') as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        name = base_biome(row.get('biome'))
                        if name in BIOME_COLOURS:
                            out.append((float(row.get('ts') or 0), name))
                    except (ValueError, TypeError, AttributeError):
                        continue
        except OSError:
            pass
        return out

    def _fill_recent(self):
        for w in self.recent_box.winfo_children():
            w.destroy()
        rows = self.history()[-5:][::-1]
        if not rows:
            tk.Label(self.recent_box, text='Biomes show up here once a run starts', bg=PANEL, fg=MUTED,
                     font=(UI, 9), anchor='w').pack(fill='x', pady=6)
        for ts, name in rows:
            line = tk.Frame(self.recent_box, bg=PANEL)
            line.pack(fill='x', pady=3)
            dot = tk.Canvas(line, width=10, height=10, bg=PANEL, highlightthickness=0)
            dot.create_oval(1, 1, 9, 9, fill=hexcolour(BIOME_COLOURS[name]), outline='')
            dot.pack(side='left', padx=(0, 10))
            tk.Label(line, text=pretty(name), bg=PANEL, fg=TEXT, font=(UI, 10), anchor='w').pack(side='left')
            try:
                at = time.strftime('%H:%M', time.localtime(ts))
            except (ValueError, OSError, OverflowError):
                at = ''
            tk.Label(line, text=at, bg=PANEL, fg=MUTED,
                     font=(MONO, 9)).pack(side='right')

    def send_test(self):
        url = clean_url(self.webhook.get())
        if not url.startswith('https://'):
            self.notice('Add a Discord webhook first, in Discord and Server', BAD, 4000)
            return
        self.notice('Sending a test...', DIM, 2000)
        post_event(url, 'Test from MMacro', 'Webhook works', EMBED_GOOD,
                   on_error=lambda m: self._set(toast=m), on_ok=lambda: self._set(ok='Test sent to Discord'))

    # ---- biome counts
    def _biomes_page(self, parent):
        box = card(parent, fill='x')
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill='x', padx=22, pady=(16, 8))
        tk.Label(head, text='Biomes Seen', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        self.biome_total = tk.Label(head, bg=PANEL, fg=TEXT, font=(MONO, 18))
        self.biome_total.pack(side='right')
        self.biome_rows = tk.Frame(box, bg=PANEL)
        self.biome_rows.pack(fill='x', padx=22, pady=(0, 12))
        self.biome_unseen = tk.Label(parent, bg=BG, fg=MUTED, font=(UI, 9), anchor='w', justify='left')
        self.biome_unseen.pack(fill='x', padx=28, pady=(10, 0))

    def _fill_biomes(self):
        for w in self.biome_rows.winfo_children():
            w.destroy()
        seen = {}
        for _, name in self.history():
            seen[name] = seen.get(name, 0) + 1
        top = max(seen.values()) if seen else 1
        self.biome_total.configure(text='{:,}'.format(sum(seen.values())))
        for name, n in sorted(seen.items(), key=lambda kv: -kv[1]):
            line = tk.Frame(self.biome_rows, bg=PANEL)
            line.pack(fill='x', pady=4)
            tk.Label(line, text=pretty(name), bg=PANEL, fg=TEXT, font=(UI, 10), width=24, anchor='w').pack(side='left')
            tk.Label(line, text='{:,}'.format(n), bg=PANEL, fg=DIM, font=(MONO, 9), width=7, anchor='e').pack(side='right')
            bar = tk.Canvas(line, height=8, bg=PANEL, highlightthickness=0)
            bar.pack(side='left', fill='x', expand=True, padx=(8, 12))
            colour = hexcolour(BIOME_COLOURS[name])
            bar.bind('<Configure>', lambda e, b=bar, c=colour, f=n / top: (
                b.delete('all'), b.create_rectangle(0, 1, e.width, 7, fill=RAISED, outline=''),
                b.create_rectangle(0, 1, max(3, e.width * f), 7, fill=c, outline='')))
        if not seen:
            tk.Label(self.biome_rows, text='Nothing yet: biomes are counted while MMacro runs', bg=PANEL, fg=MUTED,
                     font=(UI, 10), anchor='w').pack(fill='x', pady=6)
        missing = [pretty(n) for n in BIOME_COLOURS if n not in seen and n not in HALLOWEEN]
        self.biome_unseen.configure(text=('Not seen yet: ' + ', '.join(missing)) if missing else '')

    def _fishing_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.fish_on = self._toggle(box, 'Auto Fishing', 'Walks to the ocean and catches fish', 'fish_on')
        rule(box)
        self.fish_vip = self._toggle(box, 'VIP', 'For the VIP game pass: faster walks. Keep off without it. VIP+ alone does not count', 'fish_vip')
        rule(box)
        self.walk_abyssal = self._toggle(box, 'Abyssal Hunter Walks', 'Worn for walks to Stella, Lime, Jake and the obby. All but the obby need VIP',
                                         'walk_abyssal')
        rule(box)
        self.fish_sell, every = tk.StringVar(value=str(self.cfg.get('fish_sell', 0))), []
        self._row(box, 'Sell After', 'Fish caught before selling. 0 = off. Not used with Sell When Bag Is Full',
                  lambda r: every.append(entry(r, self.fish_sell, width=6, justify='center', font=(MONO, 12),
                                               disabledbackground=PANEL, disabledforeground=DIM)) or every[0], ipady=6)
        rule(box)
        self.fish_sell_all = self._toggle(box, 'Sell All Fish', 'Sells every fish in the bag', 'fish_sell_all')
        rule(box)
        self.fish_full_check = self._toggle(box, 'Sell When Bag Is Full', '', 'fish_full_check')
        rule(box)
        self.fish_sell_amount = tk.StringVar(value=str(self.cfg.get('fish_sell_amount', 10)))
        amount = []
        self._row(box, 'Types of Fish to Sell', 'Different fish sold each time. Not used with Sell All Fish',
                  lambda r: amount.append(entry(r, self.fish_sell_amount, width=6, justify='center', font=(MONO, 12),
                                                disabledbackground=PANEL, disabledforeground=DIM)) or amount[0], ipady=6)
        lock = lambda *_: amount[0].configure(state='disabled' if self.fish_sell_all.get() else 'normal')
        self.fish_sell_all.trace_add('write', lock)
        lock()
        lock_every = lambda *_: every[0].configure(state='disabled' if self.fish_full_check.get() else 'normal')
        self.fish_full_check.trace_add('write', lock_every)
        lock_every()
        tk.Frame(box, bg=PANEL, height=6).pack()

    def _stats_card(self, parent):
        box = card(parent, fill='x', pady=(0, 14))
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill='x', padx=22, pady=(16, 10))
        tk.Label(head, text='Runs', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        views = tk.Frame(head, bg=SUNK, highlightthickness=1, highlightbackground=EDGE)
        views.pack(side='right')
        self.stats_buttons = {}
        for view in stats.VIEWS:
            b = tk.Label(views, text=view, bg=SUNK, fg=DIM, font=(UI, 9), padx=9, pady=3, cursor='hand2')
            b.pack(side='left', padx=1, pady=1)
            b.bind('<Button-1>', lambda e, v=view: self.pick_stats(v))
            self.stats_buttons[view] = b
        self.stats_body = tk.Frame(box, bg=PANEL)
        self.stats_body.pack(fill='x', padx=22, pady=(0, 18))

    def pick_stats(self, view):
        if view == 'Custom':
            today = time.strftime('%Y-%m-%d')
            a = simpledialog.askstring(TITLE, 'From (YYYY-MM-DD):', initialvalue=today, parent=self.root)
            b = a and simpledialog.askstring(TITLE, 'To (YYYY-MM-DD):', initialvalue=today, parent=self.root)
            if not b:
                return
            self.stats_custom = stats.custom_span(a, b)
            if self.stats_custom is None:
                messagebox.showerror(TITLE, 'Dates are YYYY-MM-DD, with To on or after From.')
                return
        self.stats_view = view
        note('stats', 'stats_view view="%s"' % view)
        self.show_stats()

    def show_stats(self):
        """Redraw the run stats while the Stats page is open (UI thread)."""
        if self.tab.get() == 'biomes':
            self._draw_stats()

    def _draw_stats(self):
        now = time.monotonic()
        if self.stats_view == 'Last run':
            label = 'Last run' + (' (running)' if self.running and self.stats else '')
            last = stats.last_run(stats.load())
            d = self.stats.summary(now) if self.stats else stats.total(last, 0, float('inf')) if last else None
        else:
            since, until = stats.span(self.stats_view, custom=self.stats_custom)
            records = stats.load() + ([self.stats.pending(now)] if self.stats else [])
            label = self.stats_view if self.stats_view != 'Custom' else '%s to %s' % (
                time.strftime('%Y-%m-%d', time.localtime(since)), time.strftime('%Y-%m-%d', time.localtime(until - 1)))
            d = stats.total(records, since, until)
        for view, button in self.stats_buttons.items():
            on = view == self.stats_view
            button.configure(bg=RAISED if on else SUNK, fg=TEXT if on else DIM)
        body = self.stats_body
        for w in body.winfo_children():
            w.destroy()
        tk.Label(body, text=label, bg=PANEL, fg=MUTED, font=(UI, 9), anchor='w').pack(fill='x')
        if d is None:
            tk.Label(body, text='Press Start to begin a run.', bg=PANEL, fg=TEXT, font=(UI, 10), anchor='w').pack(
                fill='x', pady=(6, 0))
            return
        tiles, sections = stats.layout(d)
        top = tk.Frame(body, bg=PANEL)
        top.pack(fill='x', pady=(6, 0))
        for i, (name, value) in enumerate(tiles):
            tile = tk.Frame(top, bg=SUNK, padx=12, pady=10, highlightthickness=1, highlightbackground=EDGE)
            tile.grid(row=0, column=i, sticky='nsew', padx=(0, 6 if i < len(tiles) - 1 else 0))
            top.columnconfigure(i, weight=1, uniform='tile')
            tk.Label(tile, text=value, bg=SUNK, fg=TEXT, font=(MONO, 15), anchor='w').pack(fill='x')
            tk.Label(tile, text=name, bg=SUNK, fg=DIM, font=(UI, 9), anchor='w').pack(fill='x', pady=(2, 0))
        grid = tk.Frame(body, bg=PANEL)
        grid.pack(fill='x', pady=(18, 0))
        grid.columnconfigure(0, weight=1, uniform='col')
        grid.columnconfigure(1, weight=1, uniform='col')
        row = col_at = 0
        for title, rows, wide in sections:
            if wide and col_at:
                row, col_at = row + 1, 0
            col = tk.Frame(grid, bg=PANEL)
            col.grid(row=row, column=col_at, columnspan=2 if wide else 1, sticky='new',
                     padx=(0, 18) if col_at == 0 and not wide else 0, pady=(0, 12))
            per = 3 if wide else 1
            for k in range(per):
                col.columnconfigure(2 * k, weight=1)
            tk.Label(col, text=title, bg=PANEL, fg=DIM, font=(UIB, 9), anchor='w').grid(
                row=0, column=0, columnspan=2 * per, sticky='w', pady=(0, 4))
            down = -(-len(rows) // per)
            for j, (name, value) in enumerate(rows):
                r, k = 1 + j % down, j // down
                zero = value in ('0', '')
                tk.Label(col, text=name, bg=PANEL, fg=MUTED if zero else TEXT, font=(UI, 10), anchor='w').grid(
                    row=r, column=2 * k, sticky='w', pady=1)
                tk.Label(col, text=value, bg=PANEL, fg=MUTED if zero else TEXT, font=(MONO, 10), anchor='e').grid(
                    row=r, column=2 * k + 1, sticky='e', padx=(8, 18 if k < per - 1 else 0))
            if wide:
                row += 1
            else:
                row, col_at = (row + 1, 0) if col_at else (row, 1)

    def count_event(self, tag, msg):
        if threading.get_ident() == self.run_thread and not str(msg).startswith(('WARN', 'ERROR')):
            self.beat = time.monotonic()                    # the run logged a step: slow, not stuck
        got = stats.counts_for(tag, msg)
        if got and self.stats is not None:
            self.stats.counts.update(got)
            self._set(stats=True)
        if self.stats is not None:
            for value in stats.readings_for(tag, msg):           # sell step's reads: points/h from the first sale
                self.stats.points(value)

    def stats_turn(self, final=False, read=True):
        """Read the fish points (not with a line out), log the run stats and add them to the history."""
        s, t = self.stats, time.monotonic()
        try:
            value = None if self.idle_only or not read else stats.read_points_sure()
        except Exception as e:
            note('stats', 'WARN points_read_failed type=%s msg="%s"' % (type(e).__name__, e))
            value = None
        if value is not None:
            note('stats', 'points_read value=%d change=%+d took_s=%.1f' % (value, s.points(value), time.monotonic() - t))
        elif read:
            note('stats', 'WARN points_unread took_s=%.1f' % (time.monotonic() - t))
        s.save(time.monotonic())
        if final:
            s.end = time.monotonic()
        note('stats', '%s %s mem_mb=%d window_mb=%d' % (('run_stats' if final else 'stats',
                                                       stats.line(s.summary(time.monotonic()))) + game.memory_mb()))
        self._set(stats=True)

    def _merchant_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=10)
        self.merchant_on = self._toggle(box, 'Merchant Detection', 'Discord message when a merchant arrives', 'merchant_on')
        self.block_on = bool(self.merchant_on.get())
        self.merchant_on.trace_add('write', self._merchant_toggled)
        rule(box)
        self.collect_on = self._toggle(box, 'Auto Merchant Buying', 'Teleports to the merchant and buys items below', 'collect_on')
        rule(box)
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill='x', padx=22, pady=(10, 4))
        tk.Label(row, text='Buy From', bg=PANEL, fg=TEXT, font=(UIB, 10)).pack(side='left')
        names = ['Jester', 'Mari']                  # Rin: detected and posted, never collected
        picked = self.cfg.get('collect_merchants', names)
        picked = picked if isinstance(picked, list) else names
        self.collect_from = {}
        for name in reversed(names):
            var = tk.BooleanVar(value=name in picked)
            tk.Label(row, text=name, bg=PANEL, fg=TEXT, font=(UI, 9)).pack(side='right', padx=(4, 10))
            Check(row, var, side=16).pack(side='right')
            var.trace_add('write', lambda *_: self._autosave_later())
            self.collect_from[name] = var
        rule(box)
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill='x', padx=22, pady=(10, 0))
        tk.Label(head, text='Items to Buy', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(side='left')
        self.buy_count = tk.Label(head, text='', bg=PANEL, fg=ACCENT, font=(UIB, 9))
        self.buy_count.pack(side='right')
        tk.Label(box, text='Empty Amount buys all they have', bg=PANEL, fg=DIM, font=(UI, 8), anchor='w', justify='left',
                 wraplength=380).pack(fill='x', padx=22, pady=(2, 6))
        tabs = tk.Frame(box, bg=PANEL)
        tabs.pack(fill='x', padx=22, pady=(0, 6))
        self.buy_for = tk.StringVar(value=names[0])
        self.buy_tabs = {}
        for name in names:
            b = tk.Button(tabs, text=name, padx=10, command=lambda n=name: self.buy_for.set(n), **SMALL_BUTTON)
            b.pack(side='left', padx=(0, 6))
            self.buy_tabs[name] = b
        add = tk.Frame(box, bg=PANEL)
        add.pack(fill='x', padx=22, pady=(0, 6))
        self.new_item = tk.StringVar()
        field = entry(add, self.new_item, font=(UI, 9))
        field.pack(side='left', fill='x', expand=True, ipady=5)
        field.bind('<Return>', lambda e: self._add_item())
        tk.Button(add, text='Add', command=self._add_item, padx=12, **SMALL_BUTTON).pack(side='right', padx=(6, 0))
        pick = tk.Button(add, text='List ▾', padx=10, **SMALL_BUTTON)
        pick.configure(command=lambda: self._item_menu(pick))
        pick.pack(side='right', padx=(6, 0))
        self.items_box = tk.Frame(box, bg=PANEL)
        self.items_box.pack(fill='x', padx=12, pady=(0, 10))
        self.item_rows = {}
        saved = self.cfg.get('buy_items')
        saved = {k: v for k, v in saved.items() if k != 'Rin'} if isinstance(saved, dict) else {}
        if not set(saved) <= set(names):                # old shared list: each merchant gets a copy
            flat = {n: v.get('qty') for n, v in saved.items() if isinstance(v, dict) and v.get('on')}
            saved = {m: flat for m in names}
        self.buy_lists = {}                             # {merchant: {item: amount text}}, '' = all
        for m in names:
            items = saved.get(m) if isinstance(saved.get(m), dict) else {}
            self.buy_lists[m] = {str(n): '' if q is None else str(q).strip() for n, q in items.items()}
        for name, amount in shop.wanted_from_text(self.cfg.get('buy_list', '')).items():
            for items in self.buy_lists.values():
                items.setdefault(shop.identify(name, shop.KNOWN_ITEMS) or name, '' if amount is None else str(amount))
        self.buy_for.trace_add('write', lambda *_: self._show_buy_list())
        self._show_buy_list()

    def _show_buy_list(self):
        """Rows for the picked merchant's list."""
        pick = self.buy_for.get()
        for m, b in self.buy_tabs.items():
            b.configure(bg=ACCENT if m == pick else RAISED, fg=BG if m == pick else TEXT)
        for _, _, row in self.item_rows.values():
            row.destroy()
        self.item_rows = {}
        for name, qty in self.buy_lists[pick].items():
            self._item_row(name, {'qty': qty})
        if not self.item_rows:
            self.items_box.configure(height=1)
        self._count_items()
        self.root.after_idle(self._fit_window)

    def _item_row(self, name, saved):
        on = tk.BooleanVar(value=True)
        qty = tk.StringVar(value=str(saved.get('qty') or ''))
        items = self.buy_lists[self.buy_for.get()]
        row = tk.Frame(self.items_box, bg=PANEL)
        row.pack(fill='x', pady=1)
        tk.Label(row, text=name, bg=PANEL, fg=ACCENT, font=(UI, 9), anchor='w').pack(side='left', padx=(6, 0))
        tk.Button(row, text='✕', command=lambda: self._drop_item(name), padx=6, **SMALL_BUTTON).pack(side='right',
                                                                                                     padx=(6, 6))
        entry(row, qty, width=5, justify='center', font=(MONO, 9)).pack(side='right', ipady=2)
        tk.Label(row, text='Amount', bg=PANEL, fg=DIM, font=(UI, 8)).pack(side='right', padx=(0, 6))
        qty.trace_add('write', lambda *_: (items.__setitem__(name, qty.get().strip()), self._autosave_later()))
        self.item_rows[name] = (on, qty, row)

    def _item_menu(self, button):
        if getattr(self, '_menu', None) is not None:
            self._menu.destroy()
        menu = self._menu = tk.Menu(self.root, tearoff=0, bg=SUNK, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                       font=(UI, 9), relief='flat', borderwidth=0)
        for name in shop.KNOWN_ITEMS:
            if name not in self.item_rows:
                menu.add_command(label=name, command=lambda n=name: (self.new_item.set(n), self._add_item()))
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def _add_item(self):
        name = ' '.join(self.new_item.get().split())
        if not name:
            return
        name = shop.list_name(name)
        name = next((n for n in self.item_rows if n.lower() == name.lower()), name)
        if name not in self.item_rows:
            self.buy_lists[self.buy_for.get()][name] = ''
            self._item_row(name, {})
        self.new_item.set('')
        self._count_items()
        self._autosave_later()
        self.root.after_idle(self._fit_window)

    def _drop_item(self, name):
        self.item_rows.pop(name)[2].destroy()
        self.buy_lists[self.buy_for.get()].pop(name, None)
        if not self.item_rows:
            self.items_box.configure(height=1)
        self._count_items()
        self._autosave_later()
        self.root.after_idle(self._fit_window)

    def _count_items(self):
        if hasattr(self, 'buy_count'):
            n = sum(1 for on, _, _ in self.item_rows.values() if on.get())
            self.buy_count.configure(text='%d chosen' % n if n else '')

    def wanted_items(self):
        """{merchant: {name: amount}}, None = as many as the shop has."""
        return {m: {n: int(q) if q.isdecimal() and int(q) > 0 else None for n, q in items.items()}
                for m, items in self.buy_lists.items()}

    def _fit_window(self):
        """No-op: the window keeps its size and the page scrolls."""

    def _row(self, parent, label, hint, widget, **pack):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', padx=22, pady=9)
        widget(row).pack(side='right', padx=(12, 0), **pack)
        text = tk.Frame(row, bg=PANEL)
        text.pack(side='left', fill='x', expand=True)
        tk.Label(text, text=label, bg=PANEL, fg=TEXT, font=(UI, 10), anchor='w').pack(fill='x')
        if hint:
            note = tk.Label(text, text=hint, bg=PANEL, fg=DIM, font=(UI, 9), anchor='w', justify='left', wraplength=240)
            note.pack(fill='x', pady=(2, 0))
            text.bind('<Configure>', lambda e: note.configure(wraplength=max(100, e.width)))
        return row, text

    def _field(self, parent, label, default, hint):
        var = tk.StringVar(value=default)
        self._row(parent, label, hint, lambda r: entry(r, var, width=6, justify='center', font=(MONO, 12)),
                  ipady=6)
        return var

    def _toggle(self, parent, label, hint, key, ask=None):   # ask: called before turning on, False keeps it off
        var = tk.BooleanVar(value=bool(self.cfg.get(key)))
        self._row(parent, label, hint, lambda r: Check(r, var, ask=ask))
        return var

    def _buttons(self, parent):
        bar = self.button_bar = tk.Frame(parent, bg=SIDE)
        bar.pack(fill='x')
        self.start_b = self._button(bar, 'Start', self.start, TEXT, BG)
        self.stop_b = self._button(bar, 'Stop', self.stop, RAISED, TEXT)
        self.stop_b.configure(state='disabled')

    def _button(self, parent, text, cmd, bg, fg):
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                      relief='flat', disabledforeground=MUTED, font=(UIB, 10), pady=8, cursor='hand2', borderwidth=0,
                      highlightthickness=1, highlightbackground=EDGE)
        b.pack(side='left', fill='x', expand=True, padx=(0, 6))
        return b

    def _biome_card(self, parent):
        box = card(parent, fill='x', padx=16, pady=(0, 10))
        tk.Label(box, text='Discord Webhook', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22, pady=(10, 3))
        self.webhook = tk.StringVar(value=self.cfg.get('webhook_url', ''))
        entry(box, self.webhook, show='•', font=(MONO, 9)).pack(fill='x', padx=22, ipady=6)
        tk.Label(box, text='Sends biomes, merchants and Eden to this channel, with the server link', bg=PANEL, fg=DIM, font=(UI, 8), anchor='w').pack(fill='x', padx=22, pady=(4, 0))
        self.hook_state = tk.Label(box, bg=PANEL, fg=DIM, font=(UI, 8), anchor='w')
        self.hook_state.pack(fill='x', padx=22, pady=(0, 8))
        tk.Label(box, text='Private Server Link', bg=PANEL, fg=TEXT, font=(UIB, 10), anchor='w').pack(fill='x', padx=22, pady=(0, 4))
        self.server = tk.StringVar(value=self.cfg.get('private_server', ''))
        entry(box, self.server, font=(MONO, 9)).pack(fill='x', padx=22, ipady=6)
        tk.Label(box, text='Used to rejoin after a disconnect. Sent with every biome', bg=PANEL, fg=DIM, font=(UI, 8),
                 anchor='w').pack(fill='x', padx=22, pady=(4, 8))
        tk.Frame(box, bg=PANEL, height=4).pack()

    # --------------------------------------------------------------- settings
    def _autosave(self):
        """Save shortly after edits stop."""
        self._pending = None

        def later(*_):
            if self._pending is not None:
                self.root.after_cancel(self._pending)
            self._pending = self.root.after(800, self.remember)

        self._autosave_later = later
        for var in (self.auto_items, self.selector_on, self.selector_pick, self.pop_on,
                    self.anti_afk, self.merchant_on, self.webhook, self.auto_reconnect, self.server,
                    self.pc_speed, self.rejoin_browser, self.eden_on, self.eden_path, self.eden_record,
                    self.eden_ping, self.fish_on, self.fish_vip, self.walk_abyssal, self.fish_sell, self.fish_sell_all, self.fish_full_check, self.fish_sell_amount, self.collect_on, self.clip_on, self.clip_from,
                    self.clip_quality, self.clip_key_on, self.clip_keys, self.equip_on, self.equip_name,
                    self.craft_hp, self.craft_on, self.craft_names, self.craft_every, self.craft_readd, self.memory_on, self.fischl_on, self.dailyq_on, self.bless_on,
                    self.quest_on, *self.quest_kinds.values(), self.quest_dismiss, self.quest_skip, self.hunt_aura,
                    self.chalice_on, *self.chalice_pick.values(),
                    self.multi_on, self.multi_limit, self.multi_afk, self.multi_afk_min, self.multi_afk_action,
                    self.multi_trim, self.multi_low, self.multi_stagger, self.multi_spares, self.multi_age_h,
                    self.multi_lowcpu, self.multi_merchants):
            var.trace_add('write', later)

    def remember(self):
        try:
            self.wanted = self.wanted_items()               # list edits apply mid-run too
            self.hold_biomes = {n for n, v in self.hold_pick.items() if v.get()}
            self.pop_list = self.pop_items()
            game.save_settings({'auto_items': bool(self.auto_items.get()),
                                'hold_biomes': [n for n, v in self.hold_pick.items() if v.get()],
                                'selector_on': bool(self.selector_on.get()),
                                'selector_biome': self.selector_pick.get(),
                                'pop_on': bool(self.pop_on.get()),
                                'pop_items': self.pop_items(),
                                'anti_afk': bool(self.anti_afk.get()),
                                'merchant_on': bool(self.merchant_on.get()),
                                'webhook_url': clean_url(self.webhook.get()),
                                'private_server': game.tidy_link(self.server.get()),
                                'auto_reconnect': bool(self.auto_reconnect.get()),
                                'rejoin_browser': bool(self.rejoin_browser.get()),
                                'pc_speed': speed_of(self.pc_speed.get()),
                                'pc_speed_v': 2,
                                'craft_hp': bool(self.craft_hp.get()),
                                'craft_on': bool(self.craft_on.get()),
                                'craft_names': self.craft_names.get().strip(),
                                'craft_every': self.craft_minutes(),
                                'craft_readd': bool(self.craft_readd.get()),
                                'memory_on': bool(self.memory_on.get()),
                                'fischl_on': bool(self.fischl_on.get()),
                                'dailyq_on': bool(self.dailyq_on.get()),
                                'bless_on': bool(self.bless_on.get()),
                                'quest_on': bool(self.quest_on.get()),
                                'quest_kinds': [k for k, v in self.quest_kinds.items() if v.get()],
                                'quest_dismiss': bool(self.quest_dismiss.get()),
                                'hunt_aura': self.hunt_aura.get().strip(),
                                'quest_skip': self.quest_skip.get().strip(),
                                'chalice_on': bool(self.chalice_on.get()),
                                'chalice_biomes': [b for b, v in self.chalice_pick.items() if v.get()],
                                'low_end': speed_of(self.pc_speed.get()) >= 1.5,
                                'eden_on': bool(self.eden_on.get()),
                                'eden_path': bool(self.eden_path.get()),
                                'eden_record': bool(self.eden_record.get()),
                                'eden_ping': self.eden_ping.get().strip(),
                                'fish_on': bool(self.fish_on.get()),
                                'fish_vip': bool(self.fish_vip.get()),
                                'walk_abyssal': bool(self.walk_abyssal.get()),
                                'fish_sell': self.sell_every(),
                                'fish_sell_all': bool(self.fish_sell_all.get()),
                                'fish_full_check': bool(self.fish_full_check.get()),
                                'fish_sell_amount': self.sell_amount(),
                                'collect_on': bool(self.collect_on.get()),
                                'collect_merchants': [n for n, v in self.collect_from.items() if v.get()],
                                'clip_on': bool(self.clip_on.get()),
                                'clip_min': self.clip_from.get().strip(),
                                'clip_quality': self.clip_quality.get(),
                                'clip_key_on': bool(self.clip_key_on.get()),
                                'clip_keys': self.clip_keys.get(),
                                'equip_on': bool(self.equip_on.get()),
                                'equip_aura': self.equip_name.get().strip(),
                                'buy_items': {m: dict(items) for m, items in self.buy_lists.items()},
                                'buy_list': '',
                                'multi_on': bool(self.multi_on.get()),
                                'multi_limit': whole(self.multi_limit.get(), 4),
                                'multi_afk': bool(self.multi_afk.get()),
                                'multi_afk_min': whole(self.multi_afk_min.get(), 10),
                                'multi_afk_action': self.multi_afk_action.get(),
                                'multi_trim': bool(self.multi_trim.get()),
                                'multi_low': bool(self.multi_low.get()),
                                'multi_stagger': max(2, whole(self.multi_stagger.get(), 8)),
                                'multi_spares': bool(self.multi_spares.get()),
                                'multi_age_h': whole(self.multi_age_h.get(), 0),
                                'multi_lowcpu': bool(self.multi_lowcpu.get()),
                                'multi_merchants': bool(self.multi_merchants.get())})
        except Exception:
            pass

    def _next_quality(self):
        names = list(clipper.HEIGHTS)
        q = names[(names.index(self.clip_quality.get()) + 1) % len(names)]
        if clipper.HEIGHTS[q] > 1080 and not warn.sure(
                'Clip Quality', 'Clips above 1080p can slow Roblox and MMacro on weaker PCs. At 4K they use '
                                'up to 2 GB of memory.\n\nOnly helps with a 1440p or 4K screen.\n\nUse '
                                '%s?' % q, self.root):
            q = names[0]
        self.clip_quality.set(q)

    def _open_clips(self):
        os.makedirs(clipper.CLIP_DIR, exist_ok=True)
        plat.open_path(clipper.CLIP_DIR)

    def _correct_aura(self, quiet=False):
        """Turn what was typed into a real aura name (typos, partial, any case)."""
        typed = self.equip_name.get().strip()
        if not typed:
            self.equip_hint.configure(text='Type an aura name', fg=DIM)
            return None
        name = equip.resolve(typed)
        if name is None:
            self.equip_hint.configure(text='No aura found. Type more of its name', fg=BAD)
            return None
        if name != typed:
            self.equip_name.set(name)
            if not quiet:
                note('equip', 'aura_name_corrected typed="%s" name="%s"' % (typed, name))
        self.equip_hint.configure(text='', fg=DIM)
        return name

    def _set_clip_keys(self):
        """The next key combo pressed becomes the clip key."""
        if getattr(self, '_capturing', False):
            return
        if self.running:                        # would catch our own keys
            messagebox.showinfo('Clip key', 'Stop MMacro first, then set the clip key.', parent=self.root)
            return
        self._capturing, before = True, self.clip_keys.get()
        self.clip_key_button.configure(textvariable='', text='press it now...')

        def wait():
            got = clipper.capture_keys()
            self._set(call=lambda: done(got))

        def done(got):
            self._capturing = False
            self.clip_key_button.configure(textvariable=self.clip_keys)
            try:
                if got:
                    clipper.parse_keys(got)
            except ValueError as e:
                messagebox.showwarning('Clip key not set', str(e), parent=self.root)
                got = None
            self.clip_keys.set(got or before)
            if got:
                note('clip', 'clip_key_set keys="%s"' % got)

        threading.Thread(target=wait, daemon=True).start()

    def sell_every(self):
        try:
            return max(0, int(self.fish_sell.get().strip() or 0))
        except ValueError:
            return 0

    def sell_amount(self):
        try:
            return max(1, int(self.fish_sell_amount.get().strip() or 10))
        except ValueError:
            return 10

    def _oops(self, kind, value, tb):
        note('run', 'ERROR ui_error type=%s msg="%s"' % (kind.__name__, value))
        try:
            self.phase('%s: %s' % (kind.__name__, value), BAD)
        except Exception:
            pass

    def _hotkeys(self):
        """F1/F2 by polling keys; a keyboard hook can freeze Alt+Tab."""
        self._keyboard = keyboard
        threading.Thread(target=self._poll_hotkeys, daemon=True).start()

    def _poll_hotkeys(self):
        """Windows can silently drop a hook, but not this."""
        was = {}
        while not self._closing:
            for vk, key in ((0x70, keyboard.Key.f1), (0x71, keyboard.Key.f2)):
                held = plat.key_down(vk)                    # 'pressed since' bit fails over RDP
                if held and not was.get(vk) and not getattr(self, '_capturing', False):
                    self.on_key(key)
                was[vk] = held
            time.sleep(0.01)                                # a quick tap lasts 30-50 ms

    def on_key(self, key, *_):
        """Hotkey handler; never raises, never suppresses."""
        try:
            kb = self._keyboard
            if key is not kb.Key.f1 and key is not kb.Key.f2:
                return True
            now = time.perf_counter()
            which = 'start' if key is kb.Key.f1 else 'stop'
            if now - self._last_hotkey.get(which, 0.0) < 0.75:     # a held key repeats
                return True
            self._last_hotkey[which] = now
            note('run', 'hotkey key=F%d' % (1 if which == 'start' else 2))
            if which == 'start' and getattr(getattr(self, 'bg_worker', None), 'same', False):
                return True                                 # the main MMacro sends Start with its settings
            if which == 'stop':
                started = now - getattr(self, 'started_at', -1e9)
                if plat.key_down(0x70) or started < F2_GRACE_S:
                    note('run', 'WARN hotkey_f2_ignored f1_held_or_just_started=true since_start_s=%.2f' % started)
                    return True                             # a key that sends F1 and F2 together
                self.stop_why = 'F2 pressed'
                game.ABORT = True
            self.updates.put({'action': which, 'key': True})
        except Exception:
            pass
        return True

    def calibrate(self, points=None):
        try:
            if game.find_roblox_window() is None:
                raise RuntimeError('no Roblox window')
        except Exception:
            messagebox.showinfo(TITLE, 'Open Roblox first, then set the buttons.')
            return
        if self._cal_window is not None and self._cal_window.winfo_exists():
            self._cal_window.lift()
            return
        if points is None and not self._calibrate_anyway():
            return
        self._cal_window = Calibrate(self, points)

    def _calibrate_anyway(self):
        """Buttons are already auto: say so, then ask."""
        import points as gui
        size = game.window_size()
        if gui.stored(*size):
            name = gui.NAMES.get(size, 'a common size')
            text = ('Roblox window is %s (%dx%d). MMacro already knows every button spot at this size.' % ((name,) + size))
        else:
            text = ('Roblox window is %dx%d. MMacro works out the button spots at this size, so a click could miss. If Roblox is not fullscreen, MMacro changes its size when it starts.' % size)
        return warn.sure('Set buttons', 'Most players should not change this.\n\n%s\n\nSet the buttons yourself anyway?' % text, self.root)

    # ----------------------------------------------------------- biome alerts
    def start_biomes(self, url):
        if self.biome_stop is not None and not self.biome_stop.is_set():
            return
        if not (url.startswith('https://') or self.merchant_detect or self.clipper or self.equip_aura
                or self.selector_biome or self.pop_biomes or self.use_items     # needs the biome
                or self.quest_on.get() or self.chalice_on.get() or self.bless_on.get()     # Resonance, Chalice, blessing
                or game.load_settings().get('bot_on') is True):                # the Discord bot's alerts
            return
        self.biome_stop = threading.Event()
        threading.Thread(target=self._watch_biomes, args=(url,), daemon=True).start()

    def _watch_biomes(self, url):
        cfg = game.load_settings()
        stop = self.biome_stop
        failed = None
        post_event(url, 'MMacro started', '', EMBED_GOOD)
        self._set(biome=('watching', GOOD))
        try:
            watcher = BiomeWatcher(float(cfg.get('cooldown_seconds') or 300))
            self._merchant_posted = {}
            last_aura = None                        # the first one seen was already on
            for line in game.follow(stop.is_set):
                try:
                    last_aura = self._read_line(line, url, watcher, last_aura)
                except Exception as e:              # one bad line shouldn't kill detection
                    note('biomes', 'ERROR log_line_unreadable type=%s msg="%s"' % (type(e).__name__, e))
        except Exception as e:
            failed = '%s: %s' % (type(e).__name__, e)
        finally:
            if failed:
                post_event(url, 'Biomes are not being detected', '`%s`' % failed, EMBED_BAD, 'Biome')
            else:
                post_event(url, 'MMacro stopped', getattr(self, 'stop_why', '') or '')
            if self.biome_stop is stop:
                self.biome_stop = None
            self._set(biome=(failed, BAD) if failed else ('', DIM))

    def merchant_arrived(self, merchant, how, url=None, accounts=()):
        """Posts a merchant once per visit and queues collection if wanted."""
        if questboard.IN_PUBLIC:                        # the hunt's public server: not ours to post or visit
            return
        posted = self._merchant_posted
        if time.time() - posted.get(merchant, 0.0) <= MERCHANT_REPEAT_S:
            return
        posted[merchant] = time.time()
        note('merchant', 'merchant_arrived name="%s" via="%s"' % (merchant, how))
        post_merchant(url or self.url, merchant, self.server_link or game.load_settings().get('private_server', ''),
                      accounts)
        self._set(phase='%s arrived' % merchant, colour=GOOD)
        if self.collect and merchant in self.collect_names:
            self.merchant_due, self.merchant_at, self.merchant_tries = merchant, time.monotonic(), 0

    def _watch_cache(self):
        """Watches Roblox's cache for merchant animations and keeps the block up."""
        said = posted = False
        while not self._closing:
            try:
                came = self.cache.poll()
                said = posted = False
                if came and self.running and self.merchant_detect and not self.multi_live():   # one cache for all
                    for name in came:
                        self.merchant_arrived(name, 'cache')
                self._keep_block()
            except Exception as e:
                if not said:
                    path = self.cache.cache() or ''
                    bad = merchant_cache.unreadable(path) if path else []
                    note('merchant', 'ERROR cache_unreadable type=%s msg="%s" path="%s"%s' % (
                        type(e).__name__, e,
                        path.replace(merchant_cache.LOCAL, '%LOCALAPPDATA%') if plat.WIN else path.replace(plat.HOME, '~'),
                        ' locked=[%s]' % ','.join(bad) if bad else ''))
                    said = True
                if not posted and self.running and self.merchant_detect:
                    post_event(self.url, 'Merchant Detection is not working', CACHE_UNREADABLE, EMBED_BAD, 'Merchant')
                    posted = True
            time.sleep(2)

    def _merchant_toggled(self, *_):
        self.block_on = bool(self.merchant_on.get())
        if not self.block_on:
            self.merchant_detect = False

    def _keep_block(self):
        """Block merchant animations while detection is on, take the block out when off."""
        keys = {k for ks in merchant_cache.FILES.values() for k in ks}
        with self.block_lock:
            if self._closing or not keys:
                return
            if self.block_on:
                path = self.cache.cache()
                if not path:
                    return
                wrote = merchant_cache.block(keys, path)
                if wrote:
                    self.cache.forget(wrote)
                    now = time.monotonic()
                    undone = any(now - self.block_at.get(k, -1e9) < BLOCK_HOLD_S for k in wrote)
                    self.block_at = {**self.block_at, **{k: now for k in wrote}}
                    if undone:                          # not a merchant load: no reopen
                        if not self.block_undone:
                            note('merchant', 'WARN block_undone action=reblock reopen=false')
                        self.block_undone = True
                    else:
                        self.block_undone = False
                        past = self.loaded_already(wrote)
                        note('merchant', 'block_written n=%d again=%s already_loaded=%s' % (
                            len(wrote), str(bool(self.blocked)).lower(), str(bool(past)).lower()))
                        # alts load them too, so only the main's log tells: no reopen
                        self.got_past_block = self.got_past_block or past and not self.multi_live()
                    self.blocked = {**self.blocked, **wrote}      # replaced: other threads read it
                    self.block_path = path
            elif self.blocked or self.cache.ours:
                self._unblock(keys)

    def _unblock(self, keys):
        path = self.block_path or self.cache.cache()
        note('merchant', 'block_removed n=%d' % merchant_cache.unblock(keys, path))
        self.blocked, self.block_path = {}, None

    def loaded_already(self, blocked=None):
        """True if a real animation loaded before the block, so a reopen is needed."""
        blocked = self.blocked if blocked is None else blocked
        starts = []
        for p in game.roblox_processes():
            try:
                if plat.is_roblox(p.name()):
                    starts.append(p.create_time())
            except Exception:
                pass
        return bool(starts) and any(t and t / 1000.0 > min(starts) for t in blocked.values())

    def _read_line(self, line, url, watcher, last_aura):
        """Handles one log line. Returns the aura worn after it."""
        biome = game.biome_from_line(line) if line else None
        self.biome_now = biome or self.biome_now
        aura = game.aura_from_line(line) if line and (self.clipper or self.equip_aura) else None
        if aura == '_None_' and (last_aura is None or time.monotonic() - self.joined_at < JOIN_NONE_S):
            aura = None                             # title screen after a join, not a roll
        if aura:
            self.aura_logged = (aura, time.time())
        if aura and aura != last_aura:
            hunt_aura = self.hunt_aura.get().strip()
            ours = (self.hunting or hunt_aura and clipper.norm(aura) == clipper.norm(hunt_aura)   # late hunt line
                    and time.monotonic() - self.hunt_end < 300
                    or (self.equip_aura and clipper.norm(aura) == clipper.norm(self.equip_aura)
                        and time.monotonic() - self.equip_busy_at < 120)
                    or (clipper.norm(aura) in (clipper.norm(ABYSSAL), clipper.norm(self.equip_aura or ''))
                        and time.monotonic() - self.abyssal_at < 120))
            ours = ours or clipper.norm(aura) in self.worn         # worn before: put back on, not rolled
            self.worn.update((clipper.norm(aura), clipper.norm(last_aura or '')))
            if self.clipper and self.clip_on.get() and last_aura is not None and aura != '_None_' and not ours:
                self.clip_aura(aura, line)
            if self.equip_aura and not self.hunting and clipper.norm(aura) != clipper.norm(self.equip_aura):
                note('equip', 'aura_changed worn="%s" reequip="%s"' % (aura, self.equip_aura))
                if self.equip_due is None:
                    self.equip_due = max(time.monotonic(), self.equip_busy_at + EQUIP_GAP_S)
            last_aura = aura
        change = watcher.feed(biome)
        if change:
            name, alert = change
            note('biome', 'biome_start biome="%s"' % pretty(name))
            self.biome_at = time.time()
            self.pop_biome_changed(name)
            append_history(name)
            server = self.server_link or game.load_settings().get('private_server', '')
            times = (time.time() - self.run_wall, time.monotonic() - self.joined_at) if self.running else (None, None)
            ping = biome_ping(name, alert)
            if ping is not None and not questboard.IN_PUBLIC:     # a hunt's public server: nobody wants that link
                post_biome(url, name, ping, server=server, running=times[0], here=times[1],
                           shot=game.shot_png() if url and name in CONCERTS else None)
            self._set(biome=(pretty(name), ACCENT if is_rare(name) else DIM), recent=True)
        return last_aura

    def clip_aura(self, aura, line):
        n = clipper.rarity(aura, self.biome_now, line)
        if n is not None and n < self.clip_min:     # not on the list: may be a new rare
            return
        odds = '1 in {:,}'.format(n) if n else 'rarity unknown'
        note('clip', 'clip_start aura="%s" rarity=%s' % (aura, n or 'unknown'))
        self._set(phase='%s rolled - clipping' % aura, colour=GOOD)

        colour = next((c for least, c in CLIP_COLOURS if (n or 0) >= least), EMBED_INFO)
        shot = self.clipper.shot(time.time())

        def done(path):
            if path:
                how = 'Clipped using hotkey' if path is True else os.path.join('clips', os.path.basename(path))
                post_event(self.url, 'Aura Clipped - %s' % aura, '', colour, 'Clip',
                           [('Rarity', odds, True), ('Biome', pretty(self.biome_now) or '-', True), ('Clip', how, True)],
                           shot=shot)
        self.clipper.clip('%s' % aura, done)

    # --------------------------------------------------------------- plumbing
    def phase(self, text, colour=TEXT):
        """Status goes in the title bar and on the dashboard."""
        text = (text or '').replace(' -- ', ', ').replace(' - ', ', ')
        self.phase_text = text
        self.root.title(TITLE if not text or text == 'idle' else '%s  |  %s' % (TITLE, text))

    def _set(self, **kw):
        """Thread-safe UI update through the queue."""
        self.updates.put(kw)

    def _pump(self):
        if not self.root.winfo_exists():
            return
        try:
            while True:
                self._apply(self.updates.get_nowait())
        except queue.Empty:
            pass
        except tk.TclError as e:            # one update that failed must not stop all later ones (the web page waits on them)
            try:
                self.root.winfo_exists()
            except tk.TclError:
                return                      # the app is closing
            note('run', 'ERROR update_failed type=TclError msg="%s"' % e)
        except Exception as e:
            self._oops(type(e), e, None)
        self.root.after(50, self._pump)

    def notice(self, text, colour=TEXT, ms=2200):
        """Toast over Roblox so F1/F2 in game get feedback."""
        try:
            if self._toast is None:
                self._toast = Toast(self.root)
            self._toast.show(text, colour, ms)
        except Exception as e:
            note('ui', 'ERROR notice_failed type=%s msg="%s"' % (type(e).__name__, e))

    def _key_notice(self, kw):
        if kw.get('action') == 'start':
            if self.running and game.ABORT:
                self.notice('MMacro: stopping, then starting again', DIM)
            elif self.running:
                self.notice('MMacro is already running  (F2 stops it)', ACCENT)
            else:
                self.notice('MMacro: starting', GOOD, 1200)
        elif kw.get('action') == 'stop':
            self._key_stop = self.running
            self.notice('MMacro: stopping' if self.running else 'MMacro is not running  (F1 starts it)',
                        BAD if self.running else DIM)

    def _apply(self, kw):
        if 'toast' in kw:
            self.notice(kw['toast'], BAD, 12000)
        if 'ok' in kw:
            self.notice(kw['ok'], GOOD, 2500)
        if 'phase' in kw:
            self.phase(kw['phase'], kw.get('colour', TEXT))
        if 'stats' in kw:
            self.show_stats()
        if 'biome' in kw:
            self.phase(*kw['biome'])
        if kw.get('key'):
            self._key_notice(kw)
        if kw.get('recent') and self.tab.get() == 'dashboard':
            self._fill_recent()
        if kw.get('action') == 'start' and self.running and game.ABORT:
            self.start_again = True                         # F1 while still stopping: start again after
            self.phase('stopping, then starting again', DIM)
        elif kw.get('action') == 'start' and not self.running:
            self.phase('starting', GOOD)
            self.start()
        elif kw.get('action') == 'stop' and (self.running or self.bg_outer()):
            self.stop()
        elif kw.get('action') == 'quit':
            self.close()
        elif kw.get('action') == 'idle':
            self.start_b.configure(state='normal')
            self.stop_b.configure(state='disabled')
            if self._key_stop:
                self._key_stop = False
                self.notice('MMacro: stopped', DIM)
            if self.start_again:
                self.start_again = False
                self.root.after(200, self.start)
        if 'update' in kw:
            self.offer_update(kw['update'])
        if 'call' in kw:
            kw['call']()

    def check_update(self):
        if not getattr(sys, 'frozen', False) and not os.environ.get('APPIMAGE'):      # the exe and the Linux one-file build
            return

        def run():
            for attempt in range(4):
                try:
                    found = latest_release()
                except Exception as e:
                    note('update', 'WARN update_check_failed attempt=%d/4 type=%s msg="%s"' % (attempt + 1, type(e).__name__, e))
                    time.sleep(20)
                    continue
                if found and version_tuple(found[0]) > version_tuple(VERSION):
                    note('update', 'update_available latest=%s running=%s' % (found[0], VERSION))
                    self._set(update=found)
                else:
                    note('update', 'update_none running=%s' % VERSION)
                return
        threading.Thread(target=run, daemon=True).start()

    def offer_update(self, found):
        tag, url, size = found
        if self.updating or self.ran or version_tuple(tag) <= version_tuple(VERSION):
            return
        folder = os.path.dirname(sys.executable)
        if not plat.WIN or not can_write(folder):
            why = "this folder can't be written to:\n%s" % folder if plat.WIN else "it can't update itself on this system."
            if messagebox.askyesno(TITLE, "MMacro %s is out, but %s\n\n"
                                   'Open the download page?' % (tag.lstrip('v'), why), parent=self.root):
                webbrowser.open(RELEASE_PAGE)
            return
        if not messagebox.askyesno(TITLE, 'MMacro %s is out (running %s).\n\nUpdate now? It restarts by itself.'
                                   % (tag.lstrip('v'), VERSION), parent=self.root):
            return
        self.updating = True
        self.start_b.configure(state='disabled')
        zipped = url.lower().endswith('.zip')
        new = os.path.join(tempfile.gettempdir(), 'MMacro_update.zip') if zipped else sys.executable + '.new'

        def run():
            try:
                note('update', 'update_download url=%s' % url)
                download(url, new, size, lambda f: self._set(phase='downloading update %d%%' % round(100 * f)))
                install(new, sys.executable, os.getpid(), zipped)
                self._set(action='quit')
            except Exception as e:
                note('update', 'ERROR update_failed type=%s msg="%s"' % (type(e).__name__, e))
                self.updating = False
                try:
                    os.remove(new)
                except OSError:
                    pass
                self._set(phase='update failed: %s' % e, colour=BAD, action='idle', toast='Update failed: %s' % e)
        threading.Thread(target=run, daemon=True).start()

    # ---------------------------------------------------------------- actions
    def start(self):
        if self.running or self.updating:
            return
        if 'discord_bot' in sys.modules:
            sys.modules['discord_bot']._run['paused'] = 0       # any Start ends a Discord pause
        if self.bg_outer():
            self._bg_start()
            return
        self.ran = True
        self.started_at, self.stop_why, self.gave_up = time.perf_counter(), '', ''
        self.close_after = False
        self.server_link = game.tidy_link(self.server.get())
        self.server.set(self.server_link)
        self.reconnect_on = bool(self.auto_reconnect.get())
        self.idle_only = self.idle_now()
        self.played = False
        self.br_used, self.br_retry, self.items_held = None, False, False
        self.browser_rejoin = bool(self.rejoin_browser.get())
        self.speed = speed_of(self.pc_speed.get())
        if self.reconnect_on and not game.deeplink(self.server_link):
            self.phase('Auto Reconnect needs a private server link', BAD)
            self.refused('Auto Reconnect needs a private server link. Paste it in Discord and Server, or turn '
                         'Auto Reconnect off.')
            return
        if self.multi_on.get() and not game.deeplink(self.server_link) \
                and any(a.get('on') and not a.get('link') for a in self.alts):
            self.phase('Alts need a private server link', BAD)
            self.refused('Multi Macro needs a private server link. Paste one on the Accounts page, or give each '
                         'alt its own.')
            return
        if game.roblox_elevated():
            self.phase('Roblox is running as administrator', BAD)
            self.refused('Roblox is running as administrator, so Windows stops MMacro pressing keys or clicking '
                         'in it.\n\nClose Roblox, open it normally (not with "Run as administrator"), then '
                         'press Start again.')
            return
        if not shop.ocr_ok():
            self.phase('MMacro\'s files are broken', BAD)
            self.refused('MMacro can\'t read the screen: some files are from different versions (an update '
                         'did not finish).\n\nClose MMacro, download it again and unzip it into a new, empty folder.')
            return
        self.merchant_detect = bool(self.merchant_on.get())
        if self.merchant_detect and not merchant_cache.cache_found():
            self.phase("Merchant Detection can't find a Roblox file", BAD)
            self.refused(STORE_ROBLOX)
            return
        self.collect = bool(self.collect_on.get())
        if self.collect and not self.merchant_detect:
            self.phase('Auto Merchant Buying needs Merchant Detection', BAD)
            self.refused('Auto Merchant Buying needs Merchant Detection. Turn it on in Merchants and Eden.')
            return
        self.wanted = self.wanted_items()
        self.collect_names = {n for n, v in self.collect_from.items() if v.get()}
        self.merchant_due = None
        self.remember()
        self.url = clean_url(self.webhook.get())
        self.use_items = bool(self.auto_items.get())
        self.hold_biomes = {n for n, v in self.hold_pick.items() if v.get()}
        self.selector_biome = self.selector_pick.get() if self.selector_on.get() else None
        self.selector_due = time.monotonic() if self.selector_biome else None
        self.selector_refused = self.selector_missed = self.selector_stray = 0
        self.craft_list = [n.strip() for n in self.craft_names.get().split(',') if n.strip()] \
            if self.craft_on.get() and not self.craft_hp.get() else []
        self.craft_due = time.monotonic() if self.craft_list else None
        self.craft_again = None                         # re-add everything after it crafts
        self.craft_turn = 0
        self.craft_stage, self.craft_at = None, 0.0     # Heavenly Potion: 'cauldron' (once), 'wait', 'buy'
        self.craft_short = 0                            # buy trips in a row without the fish points
        self.memory_due = None
        if self.memory_on.get():                        # stand time from last run holds
            self.memory_due = time.monotonic() + memory_left(game.load_settings().get('memory_at'))
        self.memory_fails = 0
        self.fischl_due = None
        if self.fischl_on.get():                        # the next restock from last run holds
            self.fischl_due = time.monotonic() + memory_left(game.load_settings().get('fischl_at'), FISCHL_EVERY_S + 120)
        self.quest_look = 0.0
        self.dailyq_due = self.dailyq_look = self.dailyq_dot = 0.0       # a look soon after Start
        self.dailyq_seen = dailyq_today()
        self.bless_due = 0.0
        self.quest_start()
        self.chalice_tries, self.chalice_at = {}, 0.0
        self.biome_now = grail.current_biome()          # a biome already on at Start: the watcher skips old lines
        self.craft_buy = game.load_settings().get('craft_buy_lucky', True) is not False
        if self.craft_hp.get():
            if self.fish_on.get() or not self.craft_buy:
                self.craft_stage = 'cauldron'
            else:
                note('craft', 'WARN craft_hp_off reason="buying Lucky Potions needs Auto fishing"')
                self._set(toast='Auto Heavenly Potion is off until Start is pressed again. Buying Lucky Potions '
                                'needs Auto Fishing. Turn Auto Fishing on, or turn Buy Lucky Potions off')
        self.pop_list, self.pop_due, self.pop_left = self.pop_items(), None, None
        self.pop_biomes = set(self.pop_list) if self.pop_on.get() else set()
        self.clip_min = clip_floor(self.clip_from.get())
        self.clipper = None
        if self.clip_on.get() and self.clip_key_on.get():
            try:
                self.clipper = clipper.KeyClipper(self.clip_keys.get(), lambda text: note('clip', text))
            except ValueError as e:
                note('clip', 'ERROR clip_key_invalid msg="%s" clips=off' % e)
        elif self.clip_on.get():
            self.clipper = clipper.Clipper(lambda text: note('clip', text),
                                           height=clipper.HEIGHTS.get(self.clip_quality.get(), clipper.HEIGHT))
        if self.clipper:
            self.clipper.start()
        self.equip_aura = self._correct_aura() if self.equip_on.get() else None
        if self.equip_on.get() and not self.equip_aura:
            note('equip', 'WARN equip_off reason="aura not in list"')
        self.equip_due = time.monotonic() if self.equip_aura else None
        self.crack_on, self.in_dimension = bool(self.eden_on.get()), not self.eden_on.get()
        self.eden_leave = set(game.load_settings().get('eden_leave') or [])
        self.eden_back = 'to Eden\'s dimension at Start' if self.crack_on else ''   # after the walks due at Start
        self.crack_at, self.crack_fails = 0.0, 0
        self.run_wall, self.equip_busy_at, self.equip_fails = time.time(), -EQUIP_GAP_S, 0
        self.start_biomes(self.url)
        try:
            fishing.FPS = multi_windows.run_fps(game.load_settings())
            note('window', 'fps_cap fps=%d flag_files=%d' % (fishing.FPS, multi_windows.fps_apply(
                game.load_settings().get('multi_fps_cap'))))
        except Exception as e:
            note('window', 'ERROR fps_cap_failed type=%s msg="%s"' % (type(e).__name__, e))
        share = bgmode.ALTS if bgmode.WORKER else 'all'         # this window's alts (see bgmode.Worker.obey)
        for a in self.alts:                                     # window 1 leaves the second window's accounts alone
            a['away'] = share == 1 and a.get('window') == 2 and not a.get('main') \
                and str(a.get('user_id')) != multi_accounts.last_main()     # not lent to window 2 either
        if share != 'none' and (self.multi_on.get() or any(a.get('lent') for a in self.alts)):
            self.start_alts()
        self.running = True
        self.at_cauldron, self.craft_posted = False, -1e9
        if self.craft_stage or self.craft_list:
            threading.Thread(target=self._watch_crafted, daemon=True).start()
        self.start_b.configure(state='disabled')
        self.stop_b.configure(state='normal')
        threading.Thread(target=self._guard, daemon=True).start()

    def refused(self, why):
        """Why Start was refused, one box at a time."""
        if getattr(self, '_refusing', False):
            return
        self._refusing = True
        text = why[:1].upper() + why[1:]
        self.gave_up = 'Cannot start: ' + text.split('\n')[0]        # In Background mode the main MMacro shows this
        self.notice(self.gave_up, BAD, 8000)
        try:
            self._over_roblox(lambda: messagebox.showwarning('Cannot start', text, parent=self.root))
        except Exception:
            pass
        finally:
            self._refusing = False

    def _over_roblox(self, show):
        """Keep our window on top so the box isn't hidden behind fullscreen Roblox."""
        try:
            self.root.attributes('-topmost', True)
        except tk.TclError:
            pass
        try:
            return show()
        finally:
            try:
                self.root.attributes('-topmost', False)
            except tk.TclError:
                pass

    def tell(self, title, detail='', colour=None, area='Macro', shot=None):
        """Discord and the title bar at once."""
        post_event(self.url, title, detail, colour if colour is not None else EMBED_INFO, area, shot=shot)
        self._set(phase='%s%s' % (title, ' - ' + detail if detail else ''))

    def _guard(self):
        """Runs until Stop; restarts after a crash."""
        plat.keep_awake(True)
        try:
            for k in itertools.count():
                try:
                    self.play()
                    if not self.restart_run:
                        return
                except Exception as e:
                    multi_fish.ON, multi_fish.FISHING, fishing.SIDE = False, set(), None     # keys and clicks stop pulling windows forward
                    try:
                        game.release_all()
                    except Exception:
                        pass
                    why = '%s: %s' % (type(e).__name__, e)
                    note('crash', 'ERROR run_crash type=%s msg="%s"\n%s' % (type(e).__name__, e,
                                                                         traceback.format_exc()[-1500:]))
                    if game.ABORT and not self.restart_run:
                        self.tell('MMacro crashed', '`%s`' % why, EMBED_BAD)
                        return
                    if not self.restart_run:
                        wait = CRASH_WAITS[min(k, len(CRASH_WAITS) - 1)]
                        self.tell('MMacro crashed', '`%s`\nStarting again in %ds' % (why, wait), EMBED_BAD)
                        if not self.nap(wait):
                            return
                if self.restart_run:                    # watchdog restart: straight back in
                    self.restart_run = self.start_again = False
                    try:
                        game.release_all()
                    except Exception:
                        pass
                    note('run', 'WARN run_restart reason=stall')
                    self.stop_why = ''
        except BaseException as e:                      # SystemExit and the like skip the crash handler
            note('crash', 'ERROR run_crash type=%s msg="%s"\n%s' % (type(e).__name__, e, traceback.format_exc()[-1500:]))
            self.stop_why = 'MMacro crashed: %s' % type(e).__name__
            raise
        finally:
            plat.keep_awake(False)
            if self.multi_halt is not None:
                self.multi_halt.set()
            multi_accounts.MAIN.update(opening=0, closed=[])
            if str(getattr(self, 'stop_why', '')).startswith(USER_STOPS) and not self.start_again:
                self.close_alts()
            if self.close_after:                        # still "running" till it is closed, so a new Start waits
                self.shut_roblox()
            self.running = False
            if not getattr(self, 'stop_why', ''):
                self.stop_why = 'run ended by itself (see logs.txt)'
            note('run', 'run_over why="%s"' % self.stop_why)
            if self.biome_stop is not None:
                self.biome_stop.set()
            if self.clipper is not None:
                self.clipper.stop()
            self._set(action='idle')

    def nap(self, seconds, halt=None):
        """Sleep that answers Stop (and `halt`). False if stopped."""
        halt = halt or (lambda: game.ABORT)
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            self.beat = time.monotonic()
            if halt():
                return False
            time.sleep(0.2)
        return not halt()

    def play(self):
        self.beat, self.run_thread = time.monotonic(), threading.get_ident()   # before ABORT clears: the last run's watcher still looks
        game.ABORT = False
        game.arm()
        game.fresh_session()
        game.set_pace(speed_of(self.speed))
        global STATS_HOOK
        self.stats = stats.Stats(time.monotonic())
        STATS_HOOK = self.count_event
        note('run', 'run_start device="%s"' % device_line())
        self.joined_at = self.moved_at = time.monotonic()     # wherever Start finds the character: not known at spawn
        self.need_rejoin = self.out_since = None
        game.align_fails = 0                # the last run's strikes would close a healthy game
        self.watch = game.Watch()
        self.watch.poll()
        if not game.roblox_running():
            self.need_rejoin = 'Roblox is not running'
        elif self.merchant_detect and self.reconnect_on and self.loaded_already():
            note('merchant', 'WARN merchant_preloaded action=reopen_roblox at=start')
            self._set(toast=MERCHANT_REOPEN_TOAST)
            game.close_roblox()
            self.need_rejoin = 'a merchant was loaded before the block'
        self.got_past_block = False
        self.run_id += 1
        self.beat = time.monotonic()
        if not self.ready_to_play():
            game.release_all()
            note('run', 'run_end reason="Roblox not ready" stop_pressed=%s' % str(bool(game.ABORT)).lower())
            return
        self.fit_roblox()
        if self.need_rejoin is None:
            self.daily_later()                          # joined by hand before Start

        seer = eden.Watcher() if self.eden_on.get() else None
        afk_due = time.monotonic() + AFK_EVERY_S
        stray_due = time.monotonic() + STRAY_EVERY_S
        self.daily_at = next_daily()
        halt = lambda: game.ABORT or self.need_rejoin is not None
        busy = lambda: halt() or self.merchant_due is not None or self.pop_due is not None   # these drop everything
        catching = lambda: halt() or self.merchant_due is not None                        # only a merchant presses Exit
        fishing_now = lambda: bool(self.fisher and self.fisher.at_spot and self.fisher.line_out)
        def fisher(say, report, vip=None):
            f = fishing_paths.make_fisher(vip=bool(self.fish_vip.get()) if vip is None else vip,
                                          sell_every=0 if self.fish_full_check.get() else self.sell_every(),
                                          sell_amount=self.sell_amount(), sell_all=bool(self.fish_sell_all.get()),
                                          full_check=bool(self.fish_full_check.get()), say=say, report=report)
            f.alive = lambda: setattr(self, 'beat', time.monotonic())
            return f
        self.fisher = fisher(lambda m: note('fishing', m), self.post_fishing) if self.fish_on.get() else None
        if self.fisher:             # auto-buy on the main account only
            self.fisher.shop_list = lambda: fishing.shop_wanted(game.load_settings())
            self.fisher.slow_down = self.kept_off       # on again after the first catch, by the main loop
            # skip the reset right after a join, not after a quest or other walk
            self.fisher.joined = lambda: self.spawn_at if self.spawn_at > self.moved_at else 0.0
        pool = None
        cfg = game.load_settings()
        if self.fisher and self.multi_live() and cfg.get('multi_fish'):
            vip = {str(u) for u in cfg.get('multi_fish_vip') or []}
            pool = multi_fish.Pool(lambda name, uid: fisher(lambda m: note('fishing', '%s alt="%s"' % (m, name)),
                                                            lambda m: self.post_fishing('%s: %s' % (name, m)),
                                                            uid in vip),
                                   lambda m: note('fishing', m), lambda name: stays(multi_sol.biome_of(name)), self.fisher)
        multi_fish.ON, alt_items = pool is not None, []
        stats_due = time.monotonic() + STATS_FIRST_S
        self._set(phase='running', colour=GOOD)
        while not game.ABORT:
            self.beat = time.monotonic()                    # watchdog is for a hung call
            self.idle_only = self.idle_now()                # a switch turned on mid-run brings its clicks back
            if self.need_rejoin:
                self.merchant_due = None
                if self.need_rejoin != REOPEN_WHY:          # same server after a reopen: its merchant was seen
                    self._merchant_posted = {}
                if self.fisher:
                    self.fisher.hold = self.fisher.pause = False
                if not self.reconnect():
                    note('run', 'ERROR run_stop reason="could not get back in"')
                    self.tell('Could not get back in', 'MMacro stopped', EMBED_BAD, 'Connection')
                    break
                self.joined_at = self.spawn_at = time.monotonic()
                self.got_past_block = False
                self.in_dimension = False                   # new servers start in the main dimension
                self.fit_roblox()
                if self.fisher:
                    self.fisher.lost()
                if self.crack_on:
                    self.eden_back, self.crack_at = 'back to Eden\'s dimension after the rejoin', 0.0
            if (self.got_past_block and self.merchant_detect and self.reconnect_on and not self.merchant_due
                    and not (self.fisher and self.fisher.line_out) and not stays(self.biome_now)):
                self.got_past_block = False
                note('merchant', 'WARN merchant_preloaded action=reopen_roblox at=run')
                self._set(toast=MERCHANT_REOPEN_TOAST)
                game.close_roblox()
                time.sleep(game.CLOSED_SETTLE_S)            # closing Roblox can swallow it
                self.need_rejoin = REOPEN_WHY
                continue
            self.check_in_game()
            if (not self.fisher and game.align_fails >= fishing.ALIGN_REJOIN and self.reconnect_on and not self.need_rejoin
                    and not stays(self.biome_now)               # with fishing on, the fisher asks for this
                    and time.monotonic() - getattr(self, 'stuck_at', -1e9) > STUCK_REJOIN_S):
                self.stuck_at = time.monotonic()
                game.close_roblox()
                self.need_rejoin = 'Collection would not open or shut %d times in a row' % game.align_fails
            if self.need_rejoin:
                continue
            # not fishing: Roblox may be behind your windows, or you may be playing in it
            shown = self.fisher is not None or (game.roblox_in_front() and game.user_idle_s() >= STRAY_QUIET_S)
            if time.monotonic() >= stray_due and not busy() and not fishing_now() and shown:
                stray_due = time.monotonic() + STRAY_EVERY_S
                self.close_strays()
            if self.crack_on and not self.need_rejoin and not halt() and self.merchant_due is None:
                self.eden_biome_turn(halt)      # before Auto pop: a picked biome's potions go on in the main world
            if self.pop_due and not self.need_rejoin and fishing_now():
                if not self.fisher.pause:                       # land this fish first
                    self.fisher.pause = True
                    note('pop', 'wait_for_catch biome="%s"' % pretty(self.pop_due))
            elif self.pop_due and not self.need_rejoin:
                if self.fisher:
                    self.drop_fishing(halt, 'fishing_dropped for=pop biome="%s"' % pretty(self.pop_due))
                self.shut_selector()
                self.pop_turn(halt)
                if self.fisher:
                    self.fisher.lost()
                continue
            if self.merchant_due and time.monotonic() - self.merchant_at > MERCHANT_STALE_S:
                note('merchant', 'WARN merchant_stale name="%s" age_s=%d limit_s=%d action=skip' % (
                    self.merchant_due, time.monotonic() - self.merchant_at, MERCHANT_STALE_S))
                self.merchant_due = None
            if self.merchant_due and not self.need_rejoin:
                if self.fisher:
                    self.drop_fishing(halt, 'fishing_dropped for=merchant name="%s"' % self.merchant_due)
                self.merchant_tries = getattr(self, 'merchant_tries', 0) + 1
                self.shut_selector()
                if self.collect_merchant(self.merchant_due, halt) is not False or self.merchant_tries >= MERCHANT_TRIES:
                    self.merchant_due, self.merchant_tries = None, 0
                self.moved_at = time.monotonic()        # a merchant teleport or walk
                if self.fisher:
                    self.fisher.lost()
                continue
            if time.monotonic() >= stats_due and not busy():     # saved every 10 min, so "Last hour" is about an hour
                stats_due = time.monotonic() + STATS_EVERY_S
                self.stats_turn(read=shown and not (self.fisher and self.fisher.line_out))   # a screen read: never mid-catch
            if self.use_items and not game.ABORT and self.items_due():
                self.items_turn(busy)
            if (self.selector_due is not None and time.monotonic() >= self.selector_due and not busy()
                    and not self.item_hold() and not self.selector_landed()):
                self.between_fish(busy, 'selector', 'Biome Selector due', self.selector_turn)
            if utc_now() >= self.daily_at and not busy() and shown:
                self.between_fish(busy, 'daily', 'daily rewards reset', self.daily_reset_turn)
            if game.after_align and time.monotonic() >= self.daily_by and not busy() and not fishing_now():
                game.after_align = None
                self.claim_daily()
            if (getattr(self, 'abyssal_on', False) and not busy()          # a walk cut short (merchant) left it on
                    and time.monotonic() >= getattr(self, 'abyssal_retry', 0)):
                self.between_fish(busy, 'equip', 'taking Abyssal Hunter off', lambda: self.abyssal_off(busy))
            now = time.monotonic()
            if self.craft_stage == 'buy' and self.fisher and self.fisher.to_buy is None and self.fisher.bought is not None:
                self.lucky_done(busy)                   # a sell trip bought them
            elif self.craft_stage == 'buy' and self.fisher and now >= self.craft_at and not busy():
                if fishing.affords('Lucky Potion', CRAFT_LUCKIES) is False:      # no walk for a buy it can't pay
                    note('craft', 'lucky_buy_waiting reason="not enough fish points" points=%d need=%d recheck_s=%d' % (
                        fishing.known['points'], fishing.known['prices'].get('luckypotion', 0) * CRAFT_LUCKIES,
                        CRAFT_POINTS_S))
                    self.craft_at = now + CRAFT_POINTS_S
                else:
                    self.between_fish(busy, 'craft', 'buying Lucky Potions', lambda: self.lucky_turn(busy))
            if ((self.craft_stage == 'cauldron' and now >= self.craft_at)
                    or (self.craft_due is not None and now >= self.craft_due)
                    or (self.craft_again and now >= self.craft_at)) and not busy():
                self.between_fish(busy, 'craft', 'to Stella\'s cauldron', lambda: self.cauldron_turn(busy))
            if self.fisher and not busy() and multi_tools.afk_due():      # fishing never naps: alts get theirs between fish
                self.between_fish(busy, 'multi', 'alt Anti-AFK due', lambda: [
                    note('multi', 'Anti-AFK: alt %d %s (between fish)' % (pid, 'kept active' if ok else 'skipped: ' + multi_tools.SKIPPED['why']))
                    for pid, ok in multi_tools.afk_now(busy)])
            if self.fisher and self.multi_live() and not busy() and multi_sol.play_due():
                self.between_fish(busy, 'multi', 'alt on its title screen',
                                  lambda: multi_sol.play_now(busy, lambda m: note('multi', m), multi_sol._names(self)))
            if self.fisher and self.multi_live() and not busy():
                got = multi_sol.items_due(self, pool)
                alt_items = alt_items if got is None else got       # kept while the main lands its own fish
                if alt_items:
                    self.between_fish(busy, 'multi', 'items on alts', lambda: multi_sol.items_now(
                        self, alt_items, busy, lambda m: note('multi', m), pool))
            if (self.equip_due is not None and time.monotonic() >= self.equip_due and not busy()):
                self.between_fish(busy, 'equip', 'putting %s back on' % self.equip_aura, self.equip_turn)
            if (self.memory_due is not None and time.monotonic() >= self.memory_due and not busy()
                    and self.memory_on.get()):                  # switched off mid-run: not played
                self.between_fish(busy, 'memory', 'Memory Match due', lambda: self.memory_turn(busy, halt))
            if (self.fischl_due is not None and time.monotonic() >= self.fischl_due and not busy()
                    and self.fischl_on.get()):
                self.between_fish(busy, 'fischl', 'Fischl shop due', lambda: self.fischl_turn(busy))
            if self.dailyq_on.get() and not busy() and dailyq_today() > self.dailyq_seen and not stays(self.biome_now):
                self.between_fish(busy, 'dailyq', 'new daily quests', self.dailyq_new_day)
            now = time.monotonic()
            if self.dailyq_on.get() and not busy() and now >= self.dailyq_look:
                if now >= self.dailyq_due or now >= self.dailyq_dot and game.roblox_in_front() and questboard.badge(2):
                    self.between_fish(busy, 'dailyq', 'Daily Quests', lambda: self.dailyq_turn(busy))
                else:                                   # not while due: it waits for the fish to land
                    self.dailyq_look = now + QUEST_LOOK_S
            if self.bless_on.get() and not busy():
                now = time.monotonic()                  # fewer minutes picked mid-run count at once
                self.bless_due = min(self.bless_due, now + game.load_settings().get('bless_every', 30) * 60)
                if now >= self.bless_due and self.bless_here():
                    self.between_fish(busy, 'bless', 'obby blessing due', lambda: self.bless_turn(busy))
            if self.chalice_on.get() and not busy() and self.chalice_wanted():
                self.between_fish(busy, 'chalice', 'Chalice boost', lambda: self.chalice_turn(busy))
            if self.quest_on.get() != self.quest_was_on:          # on at Start or switched on mid-run: go soon
                self.quest_was_on = self.quest_on.get()
                self.quest_due = time.monotonic() if self.quest_was_on else None
            if self.quest_on.get() and not busy() and time.monotonic() >= self.quest_look:
                self.quest_look = time.monotonic() + QUEST_LOOK_S
                if ((self.quest_due is None or self.quest_due > time.monotonic())
                        and game.roblox_in_front() and questboard.badge()):     # not another app's red badge
                    note('quest', 'quest_dot_seen')
                    self.quest_due, self.quest_look_board = time.monotonic(), True
                elif questboard.WAITING and questboard.waits_for(self.biome_now or grail.current_biome()):
                    note('quest', 'resonance_biome_started biome=%s' % (self.biome_now or grail.current_biome()))
                    self.grail_wait = None
                    self.quest_due = time.monotonic()
            if (self.quest_due is not None and time.monotonic() >= self.quest_due and not busy()
                    and self.quest_on.get()):
                held = self.board_wait()
                if held:                                # visit cap: due later
                    self.quest_due = time.monotonic() + held
                    note('quest', 'quest_board_capped wait_s=%d' % held)
                else:
                    self.between_fish(busy, 'quest', 'Quest Board due', lambda: self.quest_turn(busy))
            if self.crack_on and not busy():
                self.crack_back(halt)                   # after the walks due: they start in the main world
            if seer is not None and not self.need_rejoin and seer.seen():
                self.eden_found()
                self.moved_at = time.monotonic()
                afk_due = time.monotonic() + EDEN_AFK_REST_S
                self.nap(eden.COOLDOWN_S, busy)
                if self.fisher:
                    self.fisher.lost()
            if self.fisher is not None and not catching() and (not busy() or fishing_now()):
                if self.fisher.pause and not self.fisher.line_out:
                    self.fisher.pause, self.fisher.recast = False, self.fisher.at_spot
                walks = not self.fisher.rejoin          # a step walks to the spot or fishes there: off the pad
                try:
                    if pool:
                        pool.main_step(self.fisher)
                    self.fisher.step(busy if not fishing_now() else catching,
                                     multi_fish.LOOK_S if pool and pool.alts else LOOK_EVERY_S * 4)
                except Exception as e:
                    note('fishing', 'ERROR fishing_step_failed type=%s msg="%s"' % (type(e).__name__, e))
                    self.fisher.lost()
                    self.nap(LOOK_EVERY_S)
                if walks:
                    self.moved_at = time.monotonic()
                try:
                    if pool:
                        pool.turn(busy, catching, multi_sol._names(self))
                except Exception as e:
                    note('fishing', 'ERROR alt_turn_failed type=%s msg="%s"' % (type(e).__name__, e))
                if self.fisher.rejoin and not stays(self.biome_now):     # a rejoin would lose the biome
                    why, self.fisher.rejoin = self.fisher.rejoin, False
                    if self.reconnect_on:
                        game.close_roblox()
                        self.need_rejoin = why
                    else:
                        note('fishing', 'WARN rejoin_skipped why="%s" reconnect=false' % why)
                self.beat = time.monotonic()
                continue
            if self.anti_afk.get() and time.monotonic() >= afk_due and not self.need_rejoin:
                afk_due = time.monotonic() + (AFK_EVERY_S if self.jump() else AFK_RETRY_S)
            self.resting = True
            self.nap(LOOK_EVERY_S)
            with game.INPUT_LOCK:       # an alt's visit finishes first
                self.resting = False

        multi_fish.ON = False
        multi_fish.FISHING = set()
        fishing.SIDE = None
        game.release_all()
        self.stats_turn(final=True)
        STATS_HOOK = None
        if self.restart_run:
            note('run', 'run_end reason=stall')
            return
        note('run', 'run_end stop_pressed=%s' % str(bool(game.ABORT)).lower())
        multi_accounts.restore_login()

    def jump(self):
        """Jump in the background: waits for a pause in typing, brings Roblox forward for a second, then gives focus
        back. True once done. Never raises."""
        try:
            w = game.roblox_window()
            if w is None:
                note('run', 'WARN afk_jump_skipped why="no Roblox window"')
                return False
            end = time.monotonic() + AFK_WAIT_S
            while not game.roblox_in_front() and game.user_idle_s() < AFK_QUIET_S and time.monotonic() < end:
                if not self.nap(0.5, lambda: game.ABORT):
                    return False
            if multi_tools.poke(w.hwnd, 'jump'):
                note('run', 'afk_jump background=%s' % str(not game.roblox_in_front()).lower())
                return True
            note('run', 'WARN afk_jump_skipped why="Roblox would not come forward or keys were held" again_s=%d '
                 'front="%s" keys_held=%d' % (AFK_RETRY_S, game.front_exe(), len(game._down)))
        except Exception as e:
            note('run', 'WARN afk_jump_skipped type=%s msg="%s"' % (type(e).__name__, e))
        return False

    def eden_found(self):
        """Post Eden, then go sign the contract."""
        halt = lambda: game.ABORT or self.need_rejoin is not None
        ping = self.eden_ping.get()
        note('eden', 'eden_seen')
        self._set(phase='Eden on screen', colour=GOOD)
        game.take_foreground(tries=2)
        if self.eden_record.get():
            threading.Thread(target=eden.record, args=(eden.RECORD_S, halt), daemon=True).start()
        post_shot(self.url, 'Eden Detected', EMBED_GOOD, ping, area='Eden')
        if not self.nap(eden.SETTLE_S, halt):
            return
        path, began, go = self.eden_path.get(), time.monotonic(), 0
        while not halt():
            go += 1
            tried = time.monotonic()
            if self.eden_try(path, go, halt):
                note('eden', 'contract_signed attempt=%d' % go)
                post_shot(self.url, 'Eden Obtained', EMBED_GOLD, ping, area='Eden')
                return
            if halt():
                return
            if path and time.monotonic() - began >= EDEN_GIVE_UP_S:
                note('eden', 'ERROR contract_give_up waited_s=%d attempts=%d' % (EDEN_GIVE_UP_S, go))
                self.tell('Eden Contract not seen', 'Looked for %d minutes, so MMacro stopped trying' % (EDEN_GIVE_UP_S // 60), EMBED_BAD,
                          'Eden')
                return
            note('eden', 'WARN contract_missing attempt=%d retry_s=%d' % (go, EDEN_RETRY_S))
            if go == 1:
                self.tell('Eden Contract not seen', 'Trying again every %ds' % EDEN_RETRY_S, EMBED_BAD, 'Eden')
            if not self.nap(max(0.0, EDEN_RETRY_S - (time.monotonic() - tried)), halt):
                return

    def eden_try(self, path, go, halt):
        """One go at the contract. Later goes reset first, so a Portable Crack brings us back."""
        try:
            if path:
                if go > 1:
                    if not fishing.respawn(halt):
                        return False
                    self.in_dimension = False
                if not self.in_dimension and not self.use_crack(halt, 'the Eden walk starts at its spawn (go %d)' % go):
                    return False
                if not game.align_camera(halt):
                    note('eden', 'WARN camera_align_failed action=skip_walk')
                    return False
                eden.tilt()
                note('eden', 'eden_walk attempt=%d' % go)
                eden.walk(halt)
                time.sleep(0.5)
            if halt():
                return False
            game.down('e')
            time.sleep(0.1)
            game.up('e')
        except game.NotFocused as e:
            note('eden', 'WARN eden_attempt_skipped attempt=%d reason="%s"' % (go, e))
            return False
        if not self.nap(eden.TALK_S, halt):
            return False
        if not game.press_point('contract', settle=0.2):
            note('eden', 'ERROR contract_press_failed fix="Set Contract in Merchants and Eden"')
            return False
        return eden.signed(halt)

    def summary(self):
        """Run time, biome, stats and biomes seen: (title, description, fields)."""
        fields = [('Run time', span(time.time() - self.run_wall) if self.run_wall else '-', True)]
        if self.biome_now:
            fields.append(('Biome', '%s (%s)' % (pretty(base_biome(self.biome_now)),
                                                span(time.time() - self.biome_at) if self.biome_at else '-'), True))
        if self.stats is not None:
            tiles, _ = stats.layout(self.stats.summary(time.monotonic()))
            fields += [(k, v, True) for k, v in tiles if k != 'Running']
        seen = collections.Counter(n for _, n in self.history())
        if seen:
            fields.append(('Biomes seen (%d)' % sum(seen.values()),
                           ', '.join('%s %d' % (pretty(n), c) for n, c in seen.most_common(8)), False))
        return 'Summary', self.phase_text or 'Running', fields

    def _summary_due(self, last):
        """Send the summary to Discord when it is due. Returns the time it last went."""
        cfg = game.load_settings()
        if cfg.get('summary_on') is not True:
            return time.monotonic()
        if time.monotonic() - last < (cfg.get('summary_min') or 60) * 60:
            return last
        url = clean_url(self.webhook.get()) if cfg.get('summary_hook', True) is not False else ''
        try:
            title, text, fields = self.summary()
            post_event(url, title, text, EMBED_INFO, 'Summary', fields)
        except Exception as e:
            note('run', 'WARN summary_failed type=%s msg="%s"' % (type(e).__name__, e))
        return time.monotonic()

    def _watch_connection(self, run_id=0):
        """Flags disconnects, sleeps and stalls while a run is going."""
        last = time.time()
        summed = time.monotonic()
        while self.running and not self._closing and run_id == self.run_id:
            summed = self._summary_due(summed)
            gap, last = time.time() - last, time.time()
            if gap > SLEPT_S:
                # lid shut, Sleep, flat battery: not a stall
                self.beat = time.monotonic()
                note('run', 'WARN pc_slept slept_s=%d' % round(gap))
                self.tell('PC was asleep', 'MMacro could not run for %d minutes. It keeps the PC awake, but not if '
                                           'the lid is closed, Sleep is pressed or the battery runs out' % round(gap / 60), EMBED_BAD)
            watch = self.watch
            if watch is not None and not self.rejoining and self.need_rejoin is None and not self.hunting:
                try:
                    why = watch.trouble()
                except Exception:
                    why = None
                if getattr(watch, 'told_idle', False) and self.log_told is not watch and game.roblox_running():
                    self.log_told = watch                   # once per client
                    self._set(toast=LOG_IDLE_TOAST)
                    post_event(self.url, "MMacro can't see biomes or merchants", LOG_IDLE_TOAST, EMBED_BAD, 'Connection')
                if why:
                    self.need_rejoin = why
                    try:
                        game.release_all()
                    except Exception:
                        pass
            if time.monotonic() - self.beat > STALL_S * game.LIMIT and not self.restart_run and not game.ABORT:
                # never ends: abort, _guard restarts it
                mins = round(STALL_S * game.LIMIT / 60)
                note('run', 'ERROR run_stalled idle_s=%d action=restart' % round(STALL_S * game.LIMIT))
                self.tell('MMacro got stuck', 'Nothing happened for %d minutes, so MMacro is starting again' % mins, EMBED_BAD)
                self.restart_run = True
                self.stop_why = 'stuck, restarting'
                game.ABORT = True
            time.sleep(WATCH_EVERY)

    def connected(self, watch=None):
        """True if the log shows we're in game."""
        watch = watch or game.Watch()
        watch.poll()
        return game.roblox_running() and watch.state == 'joined' and game.in_game(watch)

    def ready_to_play(self):
        """Roblox open and connected? Rejoins if not."""
        watch = self.watch or game.Watch()
        why = watch.trouble(quiet_s=float('inf'))
        # old disconnect lines: no Play button = in game; a log quiet this long is not the open client's
        old = watch.path is not None and game._log_age(watch.path) > STALE_LOG_S
        if why and game.roblox_running() and not dropped_client(watch) and (old or game.find_play() is None):
            note('run', 'WARN stale_disconnect why="%s" in_game=%s action=start' % (why, str(not old).lower()))
            why = watch.state = watch.dropped = None        # else the watcher rejoins on the old line
        # started only now: it would flag the old line before the check above clears it
        threading.Thread(target=self._watch_connection, args=(self.run_id,), daemon=True).start()
        if why:
            self.need_rejoin = why
            if not self.reconnect():
                self.tell('Roblox is not ready', capital(why), EMBED_BAD, 'Connection')
                return False
            self.joined_at = self.spawn_at = time.monotonic()
            if self.crack_on:                           # a new server starts in the main world
                self.in_dimension, self.eden_back = False, 'back to Eden\'s dimension after the rejoin'
                self.crack_at = 0.0
        return True

    def idle_now(self):
        """Every switch that acts in game is off (the clip keys only press with clips on)."""
        return not any(getattr(self, k).get() for k in IDLE_OFF) and not (self.clip_on.get() and self.clip_key_on.get())

    def fit_roblox(self):
        """Resize a windowed Roblox to a known size; never raises."""
        if self.idle_only:
            return
        try:
            def say(m):
                note('window', m)
                if 'F11' in m:
                    self._set(toast=m)
            game.fit_window(say=say)
        except Exception as e:
            note('window', 'ERROR window_fit_failed type=%s msg="%s"' % (type(e).__name__, e))

    def reconnect(self):
        """Get back in game. True once in, False only on Stop; the connection watcher waits meanwhile."""
        self.rejoining = True
        out = time.monotonic()
        try:
            back = self._reconnect()
            if back:
                game.align_fails = 0            # a new game gets its own strikes, not a rejoin per miss
        finally:
            self.rejoining = False
            gone = time.monotonic() - out          # item cooldowns don't run while out of the game
            self.item_due = {t: due + gone for t, due in getattr(self, 'item_due', {}).items()}
        return back

    def _reconnect(self):
        why, self.need_rejoin = self.need_rejoin, None
        self.out_since = None
        if 'by itself' in (why or '') and self.connected() and self.wait_in_game():   # past Play before any crack
            note('connection', 'already_in_game why="%s"' % why)
            self.daily_later()
            self.watch = game.Watch()
            return True
        public = (why or '').startswith(STILL_PUBLIC)
        # frozen: closed and rejoined even with Auto reconnect off
        frozen = (why or '').startswith(game.FROZEN) and game.deeplink(self.server_link)
        if not self.reconnect_on and not public and not frozen:
            return self.wait_for_game(why or '')
        if (why or '').startswith('disconnected (') and not game.roblox_running():
            note('connection', 'closed_wait wait_s=%d' % CLOSED_WAIT_S)
            if not self.nap(CLOSED_WAIT_S):
                return False
        note('connection', 'reconnect_start reason="%s"' % (why or ''))
        self.tell('Reconnecting', capital(why), EMBED_BAD, 'Connection')
        k, no_window = -1, 0
        while True:
            k += 1
            self.beat = time.monotonic()
            if game.ABORT:
                return False
            failed = ''
            try:
                ok = game.rejoin(self.server_link, stop=lambda: game.ABORT, browser=self.browser_rejoin,
                                 frozen=why if why in (game.ASKED, DAILYQ_REJOIN) else k > 0 or public or (why or '').startswith(game.FROZEN),
                                 join_s=game.JOIN_SLOW_S if k > 0 else game.JOIN_S,
                                 say=lambda m: (note('connection', m), self._set(phase='reconnecting - %s' % m.split()[1 if m.split()[0] in LEVELS else 0].replace('_', ' '), colour=DIM)))
                self.beat = time.monotonic()
                if ok and not self.wait_in_game():
                    ok, failed = False, 'not in the game %d s after joining' % IN_GAME_S
            except Exception as e:
                ok, failed = False, '%s: %s' % (type(e).__name__, e)
            finally:
                self.watch = game.Watch()
            if game.ABORT:
                return False
            if ok:
                note('connection', 'reconnect_done attempt=%d' % (k + 1))
                if self.craft_list and self.craft_due is None and self.running:
                    self.craft_due = time.monotonic()   # a lone recipe's Auto is checked once more
                self.tell('Rejoined the private server', '', EMBED_GOOD, 'Connection')
                self.daily_later()
                return True
            no_window = no_window + 1 if game.roblox_window() is None else 0
            if no_window >= NO_WINDOW_TRIES:
                note('connection', 'ERROR roblox_never_opened tries=%d action=stop' % no_window)
                self.stop_why = 'Roblox would not open'
                self.gave_up = ('Roblox would not open after %d tries, so MMacro stopped. Check that Roblox opens on its own (it may need an update or a PC restart), then press Start' % no_window)
                self.tell('Roblox would not open', self.gave_up, EMBED_BAD, 'Connection')
                game.ABORT = True
                return False
            wait = REJOIN_WAITS[min(k, len(REJOIN_WAITS) - 1)]
            note('connection', 'WARN rejoin_failed attempt=%d reason="%s" retry_s=%d' % (k + 1, failed or 'see above',
                                                                                         wait))
            self.tell('Could not rejoin', '%sTrying again in %ds' % (capital(failed) + '\n' if failed else '', wait),
                      EMBED_BAD, 'Connection')
            if not self.nap(wait):
                return False

    def wait_for_game(self, why):
        """Reconnect off: wait for the game to come back, pressing Play. False on Stop."""
        note('connection', 'WARN reconnect_off action=wait_for_game reason="%s"' % why)
        self.tell('Disconnected', 'Auto Reconnect is off, so MMacro waits for a manual rejoin', EMBED_BAD, 'Connection')
        clicked, watch = 0.0, game.Watch()
        while self.nap(5):
            if self.reconnect_on:                       # turned on while waiting
                self.need_rejoin = why or 'disconnected'
                return self._reconnect()
            if not game.roblox_running():
                continue
            if self.connected(watch):
                note('connection', 'back_in_game')
                self.tell('Back in the game', '', EMBED_GOOD, 'Connection')
                self.daily_later()
                self.watch = game.Watch()
                return True
            if game.find_play() is not None and time.monotonic() - clicked > PLAY_EVERY_S:
                self.press_play()
                clicked = time.monotonic()
        return False

    def wait_in_game(self, limit=IN_GAME_S):
        """True once in game. Also True after 20 s with no log and no Play button."""
        end, clicked, clear_since = time.monotonic() + limit, 0.0, None
        watch = game.Watch()
        while time.monotonic() < end and not game.ABORT:
            if not game.roblox_running():
                return False
            watch.poll()
            if watch.state == 'joined' and game.in_game(watch):
                return True
            if game.find_play() is not None or (watch.in_menu and time.time() - watch.menu_at < game.MENU_S):
                clear_since = None
                if time.monotonic() - clicked > PLAY_EVERY_S:
                    self.press_play()
                    clicked = time.monotonic()
            elif watch.path is None or watch.state == 'joined':
                clear_since = clear_since or time.monotonic()
                if time.monotonic() - clear_since > 20:
                    return True
            time.sleep(2)
        return False

    def press_play(self):
        """Click Play where it's seen, else the calibrated spot. Never raises."""
        if self.idle_only:
            return
        try:
            at = game.find_play()
            if at is not None:
                game.click(*at)
            elif not game.press_point('play', settle=1.0):
                return
            note('connection', 'play_pressed via=%s' % ('seen' if at else 'set_play' if 'play' in game.load_points()
                                                        else 'built_in'))
        except Exception as e:
            note('connection', 'ERROR play_press_failed type=%s msg="%s"' % (type(e).__name__, e))

    def check_in_game(self):
        """Title screen or stuck load: click Play, and after OUT_S call it a disconnect."""
        now, mono = time.time(), time.monotonic()      # log times are wall clock
        if mono < self._look_at or self.need_rejoin:
            return
        self._look_at = mono + 5
        watch = self.watch
        logged_in = watch is not None and watch.path is not None and game.in_game(watch)
        menu = watch is not None and watch.in_menu and now - watch.menu_at < game.MENU_S
        out = game.roblox_running() and not logged_in and (menu or game.find_play() is not None)
        if not out:
            self.out_since = None
            if self.played and logged_in:
                self.played = False
                self.daily_later()
            return
        self.out_since = self.out_since or mono
        if mono - self._played > PLAY_EVERY_S:
            self.press_play()
            self._played = mono
            self.played = True
        if mono - self.out_since > OUT_S:
            note('connection', 'WARN not_in_game for_s=%d' % OUT_S)
            self.out_since = None
            self.need_rejoin = 'not in a game for %d minutes' % (OUT_S // 60)

    def daily_reset_turn(self):
        self.claim_daily()
        self.daily_at = next_daily()
        threading.Thread(target=self._sync_clock, daemon=True).start()

    def _sync_clock(self):
        try:
            off = sync_clock()
            if abs(off) >= 60:
                note('daily', 'WARN pc_clock_off off_s=%d clock=%s using=internet_time' % (
                    abs(off), 'behind' if off > 0 else 'ahead'))
        except Exception as e:
            note('daily', 'WARN clock_sync_failed using=pc_clock msg="%s"' % e)

    def daily_later(self):
        """Claim daily rewards after the first reset and camera squaring. The window shows late after joining."""
        game.after_align = self.claim_daily
        self.daily_by = time.monotonic() + DAILY_LATE_S

    def claim_daily(self):
        """Claim daily rewards, after every Play back into the game. Never raises."""
        if game.ABORT or self.idle_only:
            return
        try:
            game.paced(game.DAILY_WAIT_S)
            done = game.daily_by_clicks()
        except Exception as e:
            done = None
            note('daily', 'ERROR daily_failed type=%s msg="%s"' % (type(e).__name__, e))
        note('daily', {'claim': 'daily_claimed', 'claimed': 'daily_already_claimed action=closed',
                       False: 'daily_window_missing'}.get(done, 'WARN daily_check_failed'))

    def post_fishing(self, detail):
        """Fishing failsafe screenshot to the webhook. Never raises."""
        if not self.url:
            return
        try:
            post_shot(self.url, 'Fishing problem', EMBED_BAD, '', detail, 'Fishing')
        except Exception as e:
            note('fishing', 'ERROR webhook_failed type=%s msg="%s"' % (type(e).__name__, e))

    def collect_merchant(self, name, halt):
        """Teleport to the merchant, buy what's wanted, post the shop. False if the shop never opened."""
        say = lambda m: note('merchant', m)
        self._set(phase='going to %s' % name, colour=GOOD)
        moved, got = True, None
        try:
            if self.fisher is not None and not fishing.respawn(halt):
                moved = False
                if not halt() and getattr(self, 'merchant_tries', 0) >= MERCHANT_TRIES:
                    self.tell('Could not buy from the merchant', 'The Roblox window was not in front', EMBED_BAD, 'Merchant')
                return False
            game.tilt_up(halt)
            got = shop.collect(name, self.wanted.get(name, {}), halt, say)
            moved = got is not False                    # no teleport: no crack needed
            if not got:
                if got is None:                         # a teleporter went and no shop: one more teleport at most
                    self.merchant_tries = max(getattr(self, 'merchant_tries', 0), MERCHANT_TRIES - 1)
                if not halt() and getattr(self, 'merchant_tries', MERCHANT_TRIES) >= MERCHANT_TRIES:
                    self.tell("Could not open %s's shop" % name, shop.why or 'The shop did not open',
                              EMBED_BAD, 'Merchant')
                elif not halt():
                    say('WARN shop_retry name="%s" reason="%s"' % (name, shop.why or 'the shop did not open'))
                self.close_guis()
                return False
            found, bought = got
            items = ', '.join(found[s] for s in sorted(found)) or 'Could not read the items'
            post_shot(self.url, "%s's Shop" % name, MERCHANT_COLOURS.get(name, EMBED_GOLD),
                      area='Merchant', fields=[('For sale', items, False),
                                               ('Bought', '\n'.join(bought) or 'Nothing', False)])
            time.sleep(1.0)                             # screenshot is grabbed in the background
            shop.close_shop()
        except Exception as e:
            say('ERROR collect_failed type=%s msg="%s"' % (type(e).__name__, e))
            self.tell('Could not buy from the merchant', '`%s: %s`' % (type(e).__name__, e), EMBED_BAD, 'Merchant')
            self.merchant_tries = MERCHANT_TRIES                # errors get no second go
            try:
                shop.close_shop()
            except Exception:
                pass
            self.close_guis()
        finally:
            if not halt():
                if moved:
                    fishing.respawn(halt)
                fails = game.align_fails
                if not game.align_camera(halt) and moved and not halt():
                    game.screenshot('merchant_after.png')
                    say('WARN merchant_leftover shot=merchant_after.png action=close_and_retry')
                    game.align_fails = fails                    # not a strike till the cleanup is tried
                    try:
                        shop.close_shop()
                    except Exception:
                        pass
                    self.close_guis()
                    fishing.respawn(halt)
                    game.align_camera(halt)
            if moved:
                self.in_dimension = False
                if self.crack_on:                       # the crack waits while this merchant is retried
                    self.eden_back = 'back to Eden\'s dimension after %s' % name

    def _one_of(self, turned, other, name, both='Auto Fishing and Eden Detector'):
        """Two that can't both be on: fishing and Eden, or the two crafters."""
        if turned.get() and other.get():
            turned.set(False)
            messagebox.showerror(TITLE, '%s can\'t run together. Turn off %s first.' % (both, name),
                                 parent=self.root)

    def eden_biome_turn(self, halt):
        """A picked biome on: reset to the main world; the run loop cracks back once it changes."""
        away = rune_biome(self.biome_now, self.eden_leave)
        if away and self.in_dimension:
            note('eden', 'eden_leave biome="%s" action=reset' % pretty(away))
            if fishing.respawn(halt):
                self.in_dimension, self.eden_back = False, 'the biome changed'

    def crack_back(self, halt):
        """Portable Crack back to Eden's dimension once it is owed and no picked biome is on."""
        if (self.eden_back and time.monotonic() >= getattr(self, 'crack_at', 0.0)
                and not rune_biome(self.biome_now, self.eden_leave)):
            self.use_crack(halt, self.eden_back)

    def use_crack(self, halt, why):
        """Portable Crack back to Eden's spawn. True once used."""
        say = lambda m: note('eden', m)
        away = rune_biome(self.biome_now, self.eden_leave)
        if away:                                    # waited out in the main world: crack when it ends
            say('crack_held biome="%s" reason="%s"' % (pretty(away), why))
            self.eden_back = why
            return False
        say('crack_use reason="%s" biome="%s"' % (why, pretty(self.biome_now) or 'unknown'))
        self.eden_back = ''
        shop.why = ''
        try:
            self.moved_at = time.monotonic()            # to Eden's dimension: not on the spawn pad
            ok = shop.use_item(CRACK, halt, say) and self.nap(CRACK_S, halt)
        except Exception as e:
            say('ERROR crack_failed type=%s msg="%s"' % (type(e).__name__, e))
            self.close_guis()
            ok = False
        self.in_dimension = bool(ok)
        if ok:
            self.crack_fails = 0
        elif not halt():                                # tried again after 5 min, 10, 20... said once
            fails = getattr(self, 'crack_fails', 0)
            self.eden_back, self.crack_fails = why, fails + 1
            self.crack_at = time.monotonic() + EQUIP_RETRY_S * min(2 ** fails, 12)
            if not fails:
                self.tell('Could not use a Portable Crack', shop.why or 'Check for one in the inventory', EMBED_BAD, 'Eden')
        return self.in_dimension

    def drop_fishing(self, halt, why):
        """A merchant came or a pop is due: reel in or shut the catch window now, no waiting for the fish."""
        note('fishing', why)
        self.fisher.pause = self.fisher.hold = False
        try:
            if not self.fisher.at_spot:                             # may have been mid-sale at the shop
                fishing.fclick('fishingMinigameResultCloseButton', 0.2)    # a catch left up covers the shop too
                fishing.points.click('fishingShopCloseButton', 0.2)
                fishing.points.leave_dialogue(skip=True)
            else:
                if self.fisher.line_out:
                    self.fisher.reel_in(halt)
                # result window can show late
                end = time.monotonic() + LATE_RESULT_S
                while time.monotonic() < end and not halt():
                    st = fishing.window_state()
                    if st in ('catch', 'failed'):
                        fishing.close_catch(halt)
                        break
                    if st == 'fish':
                        break
                    time.sleep(0.2)
                else:
                    fishing.fclick('fishingMinigameResultCloseButton', 0.2)    # state not read: close the centred catch window
        except Exception as e:
            note('merchant', 'ERROR reel_in_failed type=%s msg="%s"' % (type(e).__name__, e))
        self.fisher.line_out = False

    def dropped(self):
        """'merchant' or 'pop' if one is waiting, else ''."""
        return 'merchant' if self.merchant_due is not None else 'pop' if self.pop_due is not None else ''

    def items_turn(self, halt):
        self.between_fish(halt, 'items', 'SC/BR due', self.spend_items)

    def between_fish(self, halt, tag, why, work):
        """Menu work between fish, never with a line out."""
        if self.fisher and self.fisher.at_spot and self.fisher.line_out:
            if not self.fisher.pause:
                self.fisher.pause = True
                note(tag, 'wait_for_catch task="%s"' % why)
            return
        if self.fisher:
            game.take_foreground(tries=2)               # an alt's window may be over it
        left = fishing.window_state() if self.fisher else None
        if left in ('catch', 'failed'):                 # a card the last run left covers every menu
            fishing.close_catch(halt)
        elif left == 'line' and not self.fisher.at_spot:        # its cast too: a bite would open one
            self.fisher.reel_in(halt)
        game.INTERRUPT = self.dropped
        self.beat = time.monotonic()
        try:
            work()
        finally:
            game.INTERRUPT = None
            if tag in WALKS:
                self.walked(tag)
            if self.dropped():
                note(tag, 'interrupted next=%s' % self.dropped())        # an open Inventory is reused
            if self.fisher:
                self.fisher.pause = False
                self.fisher.recast = self.fisher.at_spot and not self.fisher.line_out

    def walked(self, tag):
        self.moved_at = time.monotonic()                # off the spawn pad now: the next walk resets first
        if self.crack_on:                               # walks reset to the main world
            self.in_dimension, self.eden_back = False, 'back to Eden\'s dimension after %s' % tag

    def equip_turn(self):
        """Put the kept aura back on; backs off when it fails."""
        aura, say = self.equip_aura, lambda m: note('equip', m)
        halt = lambda: (game.ABORT or self.need_rejoin is not None or self.merchant_due is not None
                        or self.pop_due is not None)

        def logged(since):
            name, at = self.aura_logged
            return bool(name) and clipper.norm(name) == clipper.norm(aura) and at >= max(since, self.run_wall)

        def other(since):
            name, at = self.aura_logged
            same = clipper.norm(name or '') == clipper.norm(aura)
            return name if name and name != '_None_' and not same and at >= max(since, self.run_wall) else None

        self.equip_due = None
        self.equip_busy_at = time.monotonic()
        try:
            on = equip.equip(aura, halt, say, logged, other)
        except Exception as e:
            say('ERROR equip_failed type=%s msg="%s"' % (type(e).__name__, e))
            self.close_guis()
            on = False
        self.equip_busy_at = time.monotonic()
        if on:
            self.equip_fails = 0
        elif not halt():
            self.equip_fails += 1
            wait = min(EQUIP_RETRY_S * 2 ** (self.equip_fails - 1), 60 * 60)     # 5, 10, 20, 40, 60 minutes
            self.equip_due = time.monotonic() + wait
            say('WARN equip_retry attempt=%d retry_s=%d' % (self.equip_fails, wait))
            if self.equip_fails == EQUIP_TELL_AT:                    # once per losing streak
                self.tell('Could not put %s back on' % aura, 'Tried %d times, trying again in %d minutes'
                          % (self.equip_fails, wait // 60), EMBED_BAD, 'Aura', shot=game.shot_png())
        else:
            self.equip_due = time.monotonic()

    def _trim_memory(self):
        """Every minute: drop the idle screen reader, collect garbage, hand idle memory back to Windows."""
        while True:
            time.sleep(MEMORY_EVERY_TRIM_S)
            try:
                shop.drop_reader(OCR_IDLE_S)
                gc.collect()
                game.trim_memory()
            except Exception as e:
                note('memory', 'ERROR memory_trim_failed type=%s msg="%s"' % (type(e).__name__, e))

    def _watch_crafted(self):
        """Posts each "crafted" notification with its picture; a Heavenly Potion also starts the Lucky Potion buying."""
        up = heard = owed = False
        run = self.run_wall                             # a quick Stop and Start: the old one ends
        while self.running and run == self.run_wall and (self.craft_stage is not None or self.craft_list):
            try:
                if owed and self.craft_stage == 'wait':         # crafted while the last buy was still on its way
                    owed = False
                    note('craft', 'crafted_during_buy item="Heavenly Potion" luckies=%d' % CRAFT_LUCKIES)
                    self.want_luckies()
                name = None if self.at_cauldron else crafter.crafted_name()
                if name is None:
                    up = False
                    if crafter.last_words and not heard:
                        note('craft', 'DEBUG notification_not_crafted text="%s"' % crafter.last_words)
                    heard = bool(crafter.last_words)
                elif not up and time.monotonic() - self.craft_posted > CRAFT_POSTED_S:
                    up = True
                    shot = crafter.toast_png()
                    note('craft', 'crafted_notification item="%s"' % (name or 'unreadable'))
                    stage = self.craft_stage
                    if (name in ('Heavenly Potion', '') and stage == 'wait'     # its Auto is the only one on
                            or name == 'Heavenly Potion' and stage == 'cauldron'):  # Auto started before a failed visit
                        self.crafted(shot)
                    else:
                        owed = owed or (name in ('Heavenly Potion', '') and stage == 'buy')
                        self.tell('Crafted', name or 'a potion', EMBED_GOOD, 'Craft', shot=shot)
                        if self.craft_list and stage is None:
                            self.craft_again_for(name, 'crafted_notification')
            except Exception as e:
                note('craft', 'ERROR crafted_check_failed type=%s msg="%s"' % (type(e).__name__, e))
            time.sleep(0.5)

    def craft_again_for(self, name, why):
        """An Auto craft item was crafted: one item is visited again now; with several, the crafted one gets an extra
        visit to add everything if 'Add all after item crafted' is on."""
        if len(self.craft_list) == 1:
            self.craft_due = time.monotonic()
            note('craft', 'craft_revisit item="%s" reason=%s' % (self.craft_list[0], why))
            return
        item = next((n for n in self.craft_list if name and (n == name or crafter.base(n) == name)), None)
        if not self.craft_readd.get():
            return
        if item is None:
            note('craft', 'WARN craft_revisit_skipped crafted="%s" reason=not_in_list' % (name or 'unreadable'))
            return
        self.craft_again = item
        note('craft', 'craft_revisit item="%s" reason=%s' % (item, why))

    def readd_here(self, halt, name, say):
        """Add everything for `name` on this cauldron visit, up to 3 rounds if it crafts again on the spot.
        Posting marks the notification as ours, so the watcher sends no trip for it after we leave."""
        for _ in range(3):
            if halt():
                return
            got = crafter.auto_start(halt, name, say)
            say('craft_result item="%s" result=%s reason=add_all_after_crafted' % (name, got))
            if got != 'crafted':
                return
            self.tell('Crafted', name, EMBED_GOOD, 'Craft', shot=crafter.last_shot)
            self.craft_posted = time.monotonic()

    def crafted(self, shot=None):
        """A Heavenly Potion was crafted: Lucky Potions on a sell trip soon, else a buy trip."""
        note('craft', 'craft_done item="Heavenly Potion" luckies=%d sell_window_s=%d' % (CRAFT_LUCKIES,
                                                                                         CRAFT_SELL_SOON_S))
        self.tell('Heavenly Potion crafted', '', EMBED_GOOD, 'Craft', shot=shot)
        self.craft_posted = time.monotonic()
        self.want_luckies()

    def want_luckies(self):
        if not getattr(self, 'craft_buy', True):        # buying off: the cauldron uses the bag's Lucky Potions
            note('craft', 'lucky_buy_skipped reason="Buy Lucky Potions off"')
            self.craft_stage = 'wait'
            return
        if self.fisher:
            self.fisher.bought, self.fisher.to_buy = None, ('Lucky Potion', CRAFT_LUCKIES)
        self.craft_stage, self.craft_at = 'buy', time.monotonic() + CRAFT_SELL_SOON_S

    def lucky_turn(self, halt):
        self.fisher.bought = None
        note('craft', 'lucky_buy n=%d sell=false' % CRAFT_LUCKIES)
        self.fisher.buy_trip(halt, 'Lucky Potion', CRAFT_LUCKIES)
        self.lucky_done(halt)

    def lucky_done(self, halt):
        """After a buy: the cauldron's Auto takes them in. A short buy is retried later."""
        if self.fisher.bought:                          # even if a merchant cut the walk back short
            note('craft', 'lucky_bought n=%d' % self.fisher.bought)
            self.tell('Bought Lucky Potions', '%d at Captain Flarg, for the next Heavenly Potion' % self.fisher.bought,
                      EMBED_GOOD, 'Craft')
            self.craft_stage, self.craft_short = 'wait', 0
            self.fisher.bought = None
        elif not halt():
            short = type(self.fisher.bought) is int     # 0, not False
            self.craft_short = self.craft_short + 1 if short else 0
            wait = CRAFT_RETRY_S * min(2 ** max(0, self.craft_short - 1), 6)    # 10, 20, 40, 60 min
            note('craft', 'WARN lucky_buy_failed reason="%s" attempt=%d retry_s=%d'
                 % ('not enough fish points or sold out' if short else 'the shop did not answer', self.craft_short,
                    wait))
            self.craft_at = time.monotonic() + wait
            self.fisher.bought = self.fisher.to_buy = None

    def to_cauldron(self, halt):
        """Reset, walk to Stella and open her screen; a walk that ends somewhere else is walked once more."""
        route = craftpath.ROUTE if self.fish_vip.get() else craftpath.ROUTE_FREE
        if self.fish_vip.get() and self.wears_abyssal():
            self.abyssal_at = time.monotonic()
            # cut short: it may have gone on
            self.abyssal_on = equip.equip(ABYSSAL, halt, lambda m: note('equip', m)) or halt()
            self.abyssal_at = time.monotonic()
            if self.abyssal_on:
                route = craftpath.ROUTE_ABYSSAL
        elif not self.fish_vip.get():
            self.kept_off(halt)
        for go in (1, 2):
            if not fishing.respawn(halt):
                why = 'the reset did not go through'
            elif not game.align_camera(halt):
                why = 'the camera could not be set'
            elif not fishing.walk(route, halt):
                return False
            elif crafter.open_cauldron(halt):
                return True
            else:
                why = 'E at the end of the walk opened nothing (the walk went off course)'
                fishing.points.leave_dialogue(skip=True)    # E on Stella opens her talk
            if halt():
                return False
            note('craft', 'WARN cauldron_walk_failed attempt=%d/2 reason="%s"' % (go, why))
        return False

    def abyssal_off(self, halt):
        """After an Abyssal walk: your own aura back on, or Abyssal off if none is set."""
        if not getattr(self, 'abyssal_on', False) or halt():
            return
        if clipper.norm(self.equip_aura or '') == clipper.norm(ABYSSAL):     # your own kept aura: it stays on
            self.abyssal_on = False
            return
        say = lambda m: note('equip', m)
        self.abyssal_at = time.monotonic()
        try:
            if self.equip_aura:
                self.abyssal_on = not equip.equip(self.equip_aura, halt, say)
                if not self.abyssal_on:
                    self.equip_due = None               # it's on: no second trip for the swap in the log
            else:
                self.abyssal_on = not equip.unequip(ABYSSAL, halt, say)
        except game.NotFocused as e:
            say('WARN abyssal_off_skipped reason="%s"' % e)
        self.abyssal_at = time.monotonic()
        # a failed one is tried again later, not every pass
        self.abyssal_retry = self.abyssal_at + (300 if self.abyssal_on and not halt() else 0)

    def kept_abyssal(self):
        """Your own kept aura is Abyssal Hunter and it's on: every walk goes 1.5x as fast."""
        same = lambda aura: clipper.norm(aura or '') == clipper.norm(ABYSSAL)
        # an equip can be due with it on (after a swap or a hunt): Roblox's log tells
        return same(self.equip_aura) and (self.equip_due is None or same(self.aura_logged[0]))

    def kept_off(self, halt):
        """Take your kept Abyssal Hunter off for a walk timed without it. The main loop puts it back on. True if
        it was on."""
        if getattr(self, 'abyssal_on', False) or not self.kept_abyssal():    # on for a walk timed with it: it stays
            return False
        self.equip_due = self.abyssal_at = time.monotonic()
        say = lambda m: note('equip', m)
        if equip.unequip(ABYSSAL, halt, say) or not halt() and equip.unequip(ABYSSAL, halt, say):
            self.aura_logged = None, time.time()        # off, before the log says so
        return True

    @contextlib.contextmanager
    def kept_aside(self, halt):
        """The same, and back on right after the walk."""
        kept = self.kept_off(halt)
        yield
        if kept and not halt():
            self.equip_turn()

    def cauldron_turn(self, halt):
        say = lambda m: note('craft', m)
        hp = self.craft_stage == 'cauldron'
        if self.fisher:
            self.fisher.lost()
        self.at_cauldron = True
        try:
            if not self.to_cauldron(halt):
                if not halt():
                    say('WARN cauldron_closed retry_s=%d' % CRAFT_RETRY_S)
                    self.craft_at = time.monotonic() + CRAFT_RETRY_S
                    if self.craft_due is not None:
                        self.craft_due = time.monotonic() + CRAFT_RETRY_S
                return
            if hp:
                got = crafter.auto_start(halt, 'Heavenly Potion', say)
                say('craft_result item="Heavenly Potion" result=%s' % got)
                if got == 'crafted':
                    self.crafted(crafter.last_shot)
                elif got == 'added':                    # Auto adds the rest; no revisit
                    say('craft_pending item="Heavenly Potion" luckies=%d' % CRAFT_LUCKIES)
                    self.want_luckies()
                elif not halt():
                    self.craft_at = time.monotonic() + CRAFT_RETRY_S
            again, self.craft_again = getattr(self, 'craft_again', None), None
            if again:
                self.readd_here(halt, again, say)
            elif self.craft_list and self.craft_due is not None and time.monotonic() >= self.craft_due:
                name = self.craft_list[self.craft_turn % len(self.craft_list)]
                got = crafter.auto_start(halt, name, say)
                say('craft_result item="%s" result=%s next_min=%d' % (name, got, self.craft_minutes()))
                if got == 'crafted':
                    self.tell('Crafted', name, EMBED_GOOD, 'Craft', shot=crafter.last_shot)
                    self.craft_posted = time.monotonic()
                if got:
                    self.craft_turn += 1
                if got and len(self.craft_list) == 1 and self.craft_stage is None:
                    self.craft_due = None               # back once its crafted notification shows
                    say('craft_wait item="%s" until=crafted_notification' % name)
                elif got or not halt():                 # failed: waits its turn too
                    self.craft_due = time.monotonic() + self.craft_minutes() * 60
                if (got == 'crafted' and self.craft_stage is None
                        and (len(self.craft_list) == 1 or self.craft_readd.get())):
                    self.readd_here(halt, name, say)    # standing here: not a walk straight back
                if self.craft_stage is not None and name != 'Heavenly Potion' and not halt():
                    crafter.auto_back(halt, 'Heavenly Potion', say)     # its Auto took the cauldron's one Auto
        except game.NotFocused as e:
            say('WARN cauldron_skipped reason="%s"' % e)
        finally:
            try:                                        # a reset leaves it up
                crafter.close(lambda: game.ABORT or self.need_rejoin is not None)
                fishing.points.leave_dialogue(skip=True)    # and Stella's talk, if E opened that
            except Exception:
                pass
            self.at_cauldron = False
            self.abyssal_off(halt)
            if halt():                                  # cut off: not straight back
                later = time.monotonic() + CRAFT_RETRY_S
                if self.craft_due is not None:
                    self.craft_due = max(self.craft_due, later)
                if self.craft_stage == 'cauldron':
                    self.craft_at = max(self.craft_at, later)

    def quest_start(self):
        """The first Start since the app opened goes straight to the board. Later ones keep the board schedule."""
        if not self.quest_fresh:
            return
        self.quest_fresh = False
        self.quest_due, self.quest_was_on = None, False     # the main loop sends it to the board once it's on
        self.quest_tried = {}                           # delivery title -> clear fails (0 = may have gone through)
        self.quest_look_board = False                   # next visit walks the board even with every slot taken
        self.grail_wait = None                          # biome a Resonance quest waits for
        self.board_at = 0.0                             # last board visit, for the visit cap

    def board_wait(self):
        """Seconds the visit cap still holds the board off (0 = go). A quest ready to claim, or a Resonance
        quest's biome on, goes anyway."""
        cfg = game.load_settings()
        if not cfg.get('quest_cap_on') or self.quest_look_board or questboard.waits_for(self.biome_now or ''):
            return 0
        return max(0, self.board_at + cfg.get('quest_cap_min', 30) * 60 - time.monotonic())

    def at_spawn(self):
        """Joined and nothing walked since (Start counts as a walk): still on the spawn pad, so no reset first."""
        return self.spawn_at > self.moved_at and not (self.fisher and self.fisher.at_spot)

    def memory_turn(self, busy, halt):
        """Walk to Memory Match and play it, or read when it's back; a started game stops only for Stop or a rejoin."""
        say = lambda m: note('memory', m)
        if self.fisher:
            self.fisher.lost()
        route = craftpath.MEMORY if self.fish_vip.get() else craftpath.MEMORY_FREE
        if self.kept_abyssal():
            route = craftpath.slow(route, 2 / 3)
        got = None, 'the walk was cut short'
        fresh = self.at_spawn()                         # just joined: already where the walk starts
        if fresh:
            say('memory_walk reset=skipped why=just_joined')
        try:
            if (fresh or fishing.respawn(busy)) and game.align_camera(busy) and fishing.walk(route, busy):
                got = memmatch.play(halt, say, game.load_settings().get('memory_skip') or [])
        except game.NotFocused as e:
            got = None, str(e)
        if got[0] == 'played':
            self.memory_fails = 0
            self.memory_next(MEMORY_EVERY_S, keep=True)
            say('memory_done pairs=%d/10 reason=%s skipped_cards=%d' % (got[1], memmatch.last_why or 'unknown', memmatch.last_skipped))
            ended = {'all': 'every pair was found', 'halt': 'MMacro was stopped', 'time': 'it took too long',
                     'chances': 'there were no chances left', 'turns': 'it ran out of turns',
                     'turn_failed': 'a card could not be read'}.get(memmatch.last_why)
            self.tell('Memory Match finished', '%d of 10 pairs%s%s%s' % (
                got[1], ', stopped because ' + ended if ended else '',
                '\nSkipped: %d cards' % memmatch.last_skipped if memmatch.last_skipped else '',
                '\nWon: ' + ', '.join(memmatch.last_won) if memmatch.last_won else ''),
                EMBED_GOOD if got[1] == 10 else EMBED_INFO, 'Memory Match', shot=memmatch.last_shot)
        elif got[0] == 'wait':
            left = got[1]
            self.memory_fails = 0
            if left:
                self.memory_next(left + 60, keep=True)
            else:
                self.memory_next(MEMORY_RETRY_S)
            say('memory_not_ready retry_s=%s' % (int(left) if left else 'unread'))
        elif busy():
            self.memory_due = time.monotonic()
        else:
            self.memory_fails += 1
            wait = MEMORY_RETRY_S * min(2 ** (self.memory_fails - 1), 8)
            self.memory_next(wait)
            say('WARN memory_failed reason="%s" attempt=%d retry_s=%d' % (got[1], self.memory_fails, wait))

    def fischl_turn(self, busy):
        """Walk to Fischl and buy all but the skipped items; an hour later if the walk or shop failed."""
        say = lambda m: note('fischl', m)
        if self.fisher:
            self.fisher.lost()
        route = craftpath.FISCHL if self.fish_vip.get() else craftpath.FISCHL_FREE
        got, cut = None, False
        try:
            with self.kept_aside(busy):
                if fishing.respawn(busy) and game.align_camera(busy) and fishing.walk(route, busy):
                    cfg = game.load_settings()
                    got = fischl.shop(cfg.get('fischl_skip') or [], cfg.get('fischl_points') or [], busy, say,
                                     bool(self.fish_vip.get()), bool(cfg.get('vip_plus')))
                cut = busy()                    # not one that comes while the aura goes back on
        except game.NotFocused as e:
            say('WARN fischl_skipped reason="%s"' % e)
        if cut or got is None and busy():
            self.fischl_due = time.monotonic()
            return
        if got is None:
            self.fischl_due = time.monotonic() + 3600
            say('WARN fischl_failed retry_min=60')
            return
        got, left = got
        wait = left + 60 if left else FISCHL_EVERY_S
        self.fischl_due = time.monotonic() + wait
        try:
            game.save_settings({'fischl_at': int(time.time() + wait)})
        except Exception:
            pass
        say('fischl_done clicked=[%s] next_min=%d' % (','.join(got), wait // 60))
        if got:
            self.tell('Fischl shop', 'Bought: ' + ', '.join(got), EMBED_GOOD, 'Fischl')

    def dailyq_new_day(self):
        """New daily quests: rejoin once so the game shows them, then do them before going back to fishing."""
        self.dailyq_seen = dailyq_today()
        self.dailyq_due = self.dailyq_look = 0.0
        if self.reconnect_on and game.deeplink(self.server_link):
            note('dailyq', 'new_day action=rejoin')
            self.need_rejoin = DAILYQ_REJOIN
        else:
            note('dailyq', 'new_day action=look reason="a rejoin needs Auto reconnect and a private server link"')

    def dailyq_turn(self, busy):
        """Read Daily Quests and claim the finished ones, then do the ones MMacro can: use (or buy) Lucky and
        Speed Potions, craft at Stella's. Back soon after to claim them, or in a few minutes while potions are
        being picked up. A failed open waits a while."""
        say = lambda m: note('dailyq', m)
        try:
            found = dailyquests.visit(busy, say)
        except game.NotFocused as e:
            found = None
            say('WARN daily_quests_skipped reason="%s"' % e)
        if busy():
            return
        now = time.monotonic()
        self.dailyq_dot = now + DAILYQ_WAIT_S               # a dot that stays lit is not looked at every pass
        self.dailyq_due = now + (DAILYQ_EVERY_S if found is not None else DAILYQ_RETRY_S)
        if found is None:
            self.dailyq_look = self.dailyq_due
            return
        today = dailyq_today()
        if getattr(self, 'dailyq_day', None) != today:      # new quests: every task gets its tries again
            self.dailyq_day, self.dailyq_tries = today, {}
        # tries are kept by task: the same quest's name reads a little differently each time
        todo = [(t, goal - done) for name, done, goal in found if done < goal for t in [dailyquests.task(name)]
                if t and self.dailyq_tries.get(t, 0) < {'obby': DAILYQ_OBBY_RUNS, 'wait': DAILYQ_WAITS}.get(t[0], DAILYQ_TRIES)]
        buys = []
        for (kind, item), left in todo:
            if busy():                                  # cut off by a merchant or pop: the rest soon
                self.dailyq_due = now + DAILYQ_SOON_S
                return
            self.dailyq_tries[kind, item] = self.dailyq_tries.get((kind, item), 0) + 1
            if kind == 'use':
                try:
                    used = potions.use(item, left, busy, say)
                    if not used and not game.inventory_shown():
                        used = left                     # never opened: that doesn't mean none are left to use
                except game.NotFocused as e:
                    say('WARN daily_quest_use_skipped reason="%s"' % e)
                    used = left                         # nothing to buy: tried again next visit
                finally:
                    self.close_guis()
                if used < left:
                    buys.append((item, left - used))     # used next visit
            elif kind == 'wait':
                self.dailyq_due = min(self.dailyq_due, now + DAILYQ_WAIT_S)
            elif kind == 'obby':
                start = time.monotonic()
                got = self.obby_run(busy, say)
                if got == 'missed':                     # each walk counts as a go; fish a while before more
                    self.dailyq_tries[kind, item] += OBBY_TRIES - 1
                    self.dailyq_due = time.monotonic() + DAILYQ_RETRY_S
                elif got is not False:
                    self.dailyq_due = max(start + DAILYQ_OBBY_S, time.monotonic() + OBBY_REST_S)
            elif self.dailyq_craft(busy, item, say):
                self.dailyq_due = now + DAILYQ_SOON_S
        for item, n in buys:                            # last: a buy trip ends with a cast
            if busy():
                self.dailyq_due = now + DAILYQ_SOON_S
                return
            if not self.fisher:
                say('daily_quest_skipped item="%s" reason="buying needs Auto fishing on"' % item)
                continue
            if fishing.affords(item, n) is False:
                say('daily_quest_skipped item="%s" n=%d reason="not enough fish points"' % (item, n))
                continue
            say('daily_quest_buy item="%s" n=%d' % (item, n))
            mine = self.fisher.to_buy, self.fisher.bought   # the Heavenly Potion's own buy, still owed
            try:
                self.fisher.buy_trip(busy, item, n)
            finally:
                self.fisher.to_buy, self.fisher.bought = mine
        if any(k not in ('wait', 'obby') for (k, _), _ in todo):
            self.dailyq_due = min(self.dailyq_due, time.monotonic() + DAILYQ_SOON_S)

    def bless_here(self):
        """Auto obby blessing runs in the current biome."""
        if self.biome_stop is None:                     # nothing watched biomes at Start
            self.biome_now = grail.current_biome()
        return rune_biome(self.biome_now, game.load_settings().get('bless_biomes', EVERYONE)) is not None

    def bless_turn(self, busy):
        every = game.load_settings().get('bless_every', 30) * 60
        done = self.obby_run(busy, lambda m: note('bless', m))
        if not done and busy():                         # cut short by a merchant or pop: again after it
            return
        if done is False:
            self._set(toast='Obby blessing skipped: Abyssal Hunter did not go on.')
        self.bless_due = time.monotonic() + (min(every, BLESS_RETRY_S) if done is None else every)

    def obby_route(self):
        """The obby walk for these settings: with Abyssal Hunter it crosses the water, without it goes around."""
        if self.wears_abyssal():
            return craftpath.OBBY_ABYSSAL if self.fish_vip.get() else craftpath.OBBY_ABYSSAL_FREE
        return craftpath.OBBY_VIP if self.fish_vip.get() else craftpath.OBBY_FREE

    def wears_abyssal(self):
        """Abyssal Hunter is on for walks: "Abyssal for walks", or it's the player's own kept aura."""
        return self.walk_abyssal.get() or clipper.norm(self.equip_aura or '') == clipper.norm(ABYSSAL)

    def obby_run(self, halt, say, tries=OBBY_TRIES):
        """Run the Basic Blessing obby from a reset, up to `tries` times until the screen goes black (the blessing
        taken). 'arrived' if taken, 'missed' if every try walked without it, None if not now or cut short, False if
        it can't run."""
        route = self.obby_route()
        if time.monotonic() - getattr(self, 'obby_at', -1e9) < OBBY_REST_S:
            say('obby_skipped reason="just run, the blessing is not back yet"')
            return None
        walked = None
        try:
            if self.wears_abyssal():
                self.abyssal_at = time.monotonic()
                on = equip.equip(ABYSSAL, halt, lambda m: note('equip', m))
                self.abyssal_on = on or halt()          # cut short: it may have gone on
                self.abyssal_at, self.abyssal_retry = time.monotonic(), 0
                if not on:
                    say('obby_skipped reason="Abyssal Hunter did not go on"')
                    return None if halt() else False
            if halt():
                return None
            if self.fisher:
                self.fisher.lost()
            self.walked('obby')
            for i in range(tries):
                walked = None                           # a go that never starts counts as cut short
                if i and self.merchant_due is not None or not (fishing.respawn(halt) and game.align_camera(halt)):
                    break
                # the screen goes black once the blessing is taken: stop there, the leftover keys would walk on
                walked = fishing.walk(route, halt, game.blacked_out)
                end, seen = time.monotonic() + 1.5, 0
                while walked is True and time.monotonic() < end and not halt():     # taken on the last step
                    seen = seen + 1 if game.blacked_out() else 0
                    if seen >= 2:
                        walked = 'arrived'
                    time.sleep(0.1)
                say('obby_run try=%d/%d walked=%s' % (i + 1, tries, walked))
                if walked:
                    self.obby_at = time.monotonic()
                if walked != True:                      # taken, or cut short
                    break
            else:
                walked = 'missed'
            fishing.respawn(halt)                       # back to spawn, wherever the walk left it
        except game.NotFocused as e:
            say('WARN obby_skipped reason="%s"' % e)
        finally:
            self.abyssal_off(halt)
        return walked or None

    def dailyq_craft(self, halt, item, say):
        """Walk to Stella and craft `item`; the cauldron's own Auto craft is put back after. True if crafted."""
        if self.fisher:
            self.fisher.lost()
        self.at_cauldron = True
        got = False
        try:
            if self.to_cauldron(halt):
                got = crafter.auto_start(halt, item, say)
                say('daily_quest_craft item="%s" result=%s' % (item, got))
                # its Auto would take the claimed potions next: off again, even with a merchant waiting
                mine = ('Heavenly Potion' if self.craft_stage is not None
                        else self.craft_list[(self.craft_turn - 1) % len(self.craft_list)] if self.craft_list else None)
                cut, game.INTERRUPT = game.INTERRUPT, None
                hard = lambda: game.ABORT or self.need_rejoin is not None
                try:
                    if not mine:
                        say('daily_quest_auto_off item="%s" ok=%s' % (item, crafter.auto_off(hard, item, say)))
                    elif not crafter.auto_back(hard, mine, say):
                        self.craft_again = mine         # still owed: the next cauldron visit does it
                finally:
                    game.INTERRUPT = cut
        except game.NotFocused as e:
            say('WARN daily_quest_craft_skipped reason="%s"' % e)
        finally:
            try:
                crafter.close(lambda: game.ABORT or self.need_rejoin is not None)
                fishing.points.leave_dialogue(skip=True)
            except Exception:
                pass
            self.at_cauldron = False
            self.walked('dailyq')
            self.abyssal_off(halt)
        return got == 'crafted'

    def quest_turn(self, busy):
        """Walk to the Quest Board: claim, take, dismiss. Back in an hour while a slot is free, else on the dot."""
        say = lambda m: note('quest', m)
        if self.fisher:
            self.fisher.lost()
        picked = {k for k, v in self.quest_kinds.items() if v.get()}
        if self.merchant_on.get():                      # the merchant visit's talk does these
            picked |= {'mari', 'jester'}
        vip = self.fish_vip.get()
        got, open_ = None, []
        fresh = self.at_spawn()                         # just joined: already where the walk starts
        self.board_at = time.monotonic()
        try:
            look, self.quest_look_board = getattr(self, 'quest_look_board', False), False
            skip = questboard.skip_list(self.quest_skip.get())
            with self.kept_aside(busy):
                got, open_ = questboard.visit(busy, picked, vip, say,
                                              [t for t, n in self.quest_tried.items() if n >= 2], look,
                                              self.quest_dismiss.get(), skip,
                                              game.load_settings().get('quest_break_biomes') or [], fresh)
            board_shot, done = questboard.last_shot, {k: list(v) for k, v in questboard.last_done.items()}
            self.quest_tried = {t: n for t, n in self.quest_tried.items()
                                if got is None or any(questboard.same(t, o) for o, _ in open_)}
            for title, task in open_:
                if busy():
                    break
                k = questboard.kind(title, task)
                key = next((t for t in self.quest_tried if questboard.same(t, title)), title)
                if questboard.listed(title, task, skip):
                    if self.quest_tried.get(key) != 2:  # back soon to dismiss it, even with every slot taken
                        self.quest_due = time.monotonic() + QUEST_SOON_S
                    self.quest_tried[key] = 2           # on the dismiss list: never done, dismissed next visit
                    continue
                n = self.quest_tried.get(key)
                if k == 'delivery' and 'delivery' in picked and n != 0 and (n or 0) < 2:
                    who = questboard.npc(task)
                    if (vip and self.wears_abyssal() and not self.kept_abyssal()
                            and who in ('Lime', 'Jake')):     # Stella's keeps the current aura
                        self.abyssal_on = equip.equip(ABYSSAL, busy, lambda m: note('equip', m)) or busy()
                    try:
                        with self.kept_aside(busy):
                            how = questboard.deliver(who, busy, vip, say, abyssal=getattr(self, 'abyssal_on', False))
                    finally:
                        self.abyssal_off(busy)
                    if how:
                        # 0 = may have gone through: never walked again nor dismissed
                        # 2 clear fails = dismissed on the next visit
                        # ponytail: a delivery with no hand-over choice waits for the player
                        self.quest_tried[key] = (n or 0) + 1 if how == 'failed' else 0
                        self.quest_due = time.monotonic() + QUEST_SOON_S
                        self.quest_look_board = True
                elif k == 'resonance' and 'resonance' in picked and questboard.res_wanted(title, task):
                    biome = grail.biome_for(title, task)
                    if questboard.was_offered(biome):
                        say('resonance_offered biome=%s title="%s" then=claim' % (biome, title))
                    elif grail.biome_is(self.biome_now or grail.current_biome(), biome):
                        self.grail_wait = None
                        on = lambda: grail.biome_is(self.biome_now, biome)     # never up there once it's over
                        with self.kept_aside(busy):
                            sent = grail.offer(lambda: busy() or not on(), say, grail.item_for(task), vip=vip)
                        if sent:
                            self.quest_due = time.monotonic() + QUEST_SOON_S
                            if chalice.key(biome):              # the same offer is the Chalice boost
                                self.chalice_done(chalice.key(biome))
                        elif on():                              # interrupted or missed: again while the biome lasts
                            self.grail_wait = biome
                        else:
                            self.grail_wait = biome                 # biome over: waits for the next one
                            say('resonance_dropped biome=%s now="%s"' % (biome, pretty(self.biome_now) or 'unknown'))
                    else:
                        if biome:
                            self.grail_wait = biome             # the main loop calls us back when it starts
                        say('resonance_waits biome=%s title="%s" task="%s"' % (biome, title, task))
                elif k == 'player' and 'player' in picked and time.monotonic() < getattr(self, 'hunt_rest', 0):
                    say('hunt_rests left_s=%d' % (self.hunt_rest - time.monotonic()))
                elif k == 'player' and 'player' in picked:
                    if self.fisher:
                        self.fisher.lost()
                    # the hunt switches servers itself: only a Stop ends it, not the disconnect
                    self.hunting = True
                    try:                                # halt() also beats: the stall watchdog would end a hunt
                        why = questboard.hunt_players(lambda: setattr(self, 'beat', time.monotonic()) or game.ABORT,
                                                      self.hunt_aura.get().strip(), self.server_link, say,
                                                      news=lambda t, d: self.tell(t, d, EMBED_INFO, 'Quest Board'))
                    finally:
                        self.hunting, self.hunt_end = False, time.monotonic()
                        if self.watch is not None:
                            self.watch.dropped = None   # the hunt's server switches are not drops
                        if not questboard.last_hunt.get('back', True) and not game.ABORT:
                            self.need_rejoin = STILL_PUBLIC + ' after the Player Hunt'   # retried till home
                        if self.equip_aura:
                            self.equip_due = time.monotonic()
                    self.quest_look_board = why != 'stopped'   # the menu can miss it finished: the board's Claim tells
                    if why in ('timeout', 'join_failed'):   # gave up means gave up: not straight back after the board
                        self.hunt_rest = time.monotonic() + HUNT_REST_S
                    title, detail, colour = {
                        'done': ('Player Hunt finished', 'All kills done', EMBED_GOOD),
                        'dot': ('Player Hunt paused', 'A quest finished, checking the Quest Board', EMBED_INFO),
                        'timeout': ('Player Hunt gave up', 'Not finished after %d minutes, next try in %d minutes'
                                    % (questboard.HUNT_MIN, HUNT_REST_S // 60), EMBED_BAD),
                        'join_failed': ('Player Hunt stopped', 'Could not join a public server', EMBED_BAD),
                    }.get(why, ('Player Hunt stopped', 'MMacro was stopped', EMBED_INFO))
                    hunt = questboard.last_hunt
                    self.tell(title, '%s%s\nPublic servers tried: %d' % (detail, questboard.kills(hunt['progress']),
                                                                        hunt['servers']),
                              colour, 'Quest Board', shot=questboard.last_shot)
                    self.quest_due = time.monotonic() + QUEST_SOON_S
        except game.NotFocused as e:
            say('WARN quest_failed reason="%s"' % e)
        if got is None:
            self.quest_due = time.monotonic() + (0 if busy() and not game.ABORT else QUEST_RETRY_S)
            say('WARN quest_board_not_opened retry_s=%d' % QUEST_RETRY_S)
            return
        claimed, accepted, dismissed, active = got
        if self.quest_due is None or self.quest_due <= time.monotonic():
            self.quest_due = time.monotonic() + QUEST_EVERY_S if active < questboard.MAX_ACTIVE else None
        say('quest_done claimed=%d accepted=%d dismissed=%d active=%d' % got)
        if claimed or accepted or dismissed:
            lines = ['%s %d: %s' % (what, n, ', '.join(done[k]) or '-') for what, n, k in (
                ('Claimed', claimed, 'claim'), ('Took', accepted, 'accept'), ('Dismissed', dismissed, 'dismiss')) if n]
            self.tell('Quests claimed' if claimed else 'Quests taken' if accepted else 'Quests dismissed',
                      '\n'.join(lines + ['%d of %d quests active' % (active, questboard.MAX_ACTIVE)]),
                      EMBED_GOOD if claimed or accepted else EMBED_INFO, 'Quest Board', shot=board_shot if claimed else None)

    def chalice_wanted(self):
        """The biome on now if it still needs its Grail offer, else ''."""
        b = chalice.key(self.biome_now)
        picked = {n for n, v in self.chalice_pick.items() if v.get()}
        if not self.chalice.due(b, picked) or time.monotonic() < self.chalice_at:
            return ''
        k = (b, self.biome_at)
        late = time.time() - self.biome_at if self.biome_at else 0
        if b in CHALICE_SHORT and late > CHALICE_LATE_S and self.chalice_tries.get(k, 0) < CHALICE_TRIPS:
            self.chalice_tries[k] = CHALICE_TRIPS
            note('chalice', 'chalice_too_late biome="%s" since_s=%d' % (pretty(b), late))
        return b if self.chalice_tries.get(k, 0) < CHALICE_TRIPS else ''

    def chalice_turn(self, busy):
        """To the Grail with the biome's item; a missed offer goes again while the biome lasts."""
        say = lambda m: note('chalice', m)
        b = self.chalice_wanted()
        if not b:
            return
        if self.fisher:
            self.fisher.lost()
        item = chalice.BOOST[b][0]
        on = lambda: chalice.key(self.biome_now) == b
        say('chalice_trip biome="%s" item="%s"' % (pretty(b), item))
        try:
            with self.kept_aside(busy):
                got = grail.offer(lambda: busy() or not on(), say, grail.squash(item), vip=self.fish_vip.get())
        except game.NotFocused as e:
            got = False
            say('WARN chalice_skipped reason="%s"' % e)
        if got:
            self.chalice_done(b)
        elif not on():                                  # the biome ended on the way: no offer, no retry
            say('chalice_dropped biome="%s" now="%s"' % (pretty(b), pretty(self.biome_now) or 'unknown'))
        elif not busy():                                # cut short by a merchant or a rejoin: not counted
            k = (b, self.biome_at)
            self.chalice_tries[k] = self.chalice_tries.get(k, 0) + 1
            self.chalice_at = time.monotonic() + CHALICE_RETRY_S
            say('WARN chalice_missed biome="%s" trip=%d/%d' % (pretty(b), self.chalice_tries[k], CHALICE_TRIPS))

    def chalice_done(self, b):
        """An offer went in: the biome joins the boost and the hour starts again."""
        self.chalice.offered(b)
        questboard.offered(b)
        try:
            game.save_settings(self.chalice.saved())
        except Exception:
            pass
        names = ', '.join(pretty(n) for n in self.chalice.active)
        luck = chalice.BOOST[b][1]
        note('chalice', 'chalice_boost biome="%s" luck=%s active="%s"' % (pretty(b), luck, names))
        if self.grail_wait and grail.biome_is(b, self.grail_wait):
            self.grail_wait = None
            self.quest_due = time.monotonic()           # done: the board claims it
        self.tell('Chalice boost: %s (+%s luck)' % (pretty(b), chalice.pct(luck)),
                  'Active: %s\nTotal: +%s luck, +%s roll speed\nTime left: 60 min' % (
                      names, chalice.pct(self.chalice.luck()), chalice.pct(self.chalice.speed())),
                  EMBED_GOOD, 'Chalice')

    def memory_next(self, s, keep=False):
        self.memory_due = time.monotonic() + s
        if keep:
            try:
                game.save_settings({'memory_at': int(time.time() + s)})
            except Exception:
                pass

    def pop_biome_changed(self, name):
        """A picked biome started: pop now. Leaving it cancels a pop that hasn't started."""
        biome = rune_biome(name, self.pop_biomes)
        self.pop_due = biome if biome and any(self.pop_list.get(biome, {}).values()) else None
        self.pop_left = None
        if self.pop_due:
            note('pop', 'pop_due biome="%s" potions=[%s]' % (pretty(biome), ','.join(
                '%s x%d' % (n, a) for n, a in self.pop_list[biome].items() if a)))

    def pop_turn(self, halt):
        """Use each listed potion (or run the obby), in list order, while the biome lasts."""
        if self.pop_due is None:                        # the biome ended just before
            return
        biome, self.pop_due = self.pop_due, None
        left = getattr(self, 'pop_left', None)
        left = dict(left[1]) if left and left[0] == biome else dict(self.pop_list.get(biome, {}))
        left = {n: a for n, a in left.items() if a}      # 0 = off
        self.pop_left = None
        say = lambda m: note('pop', m)
        over = lambda: halt() or rune_biome(self.biome_now, {biome}) is None     # also stops mid-potion
        say('pop_start biome="%s" now="%s"' % (pretty(biome), pretty(self.biome_now) or 'unknown'))
        used = []
        try:
            for name, amount in list(left.items()):
                if over():
                    break
                if name == potions.BLESSING:
                    self.close_guis()                   # the Inventory may be open from the potion before
                    # one go if potions wait below it: the biome could end first
                    n = amount if self.obby_run(over, say, 1 if len(left) > 1 else OBBY_TRIES) == 'arrived' else 0
                    if n:
                        used.append('Obby blessing walk')
                else:
                    n = potions.use(name, amount, over, say)
                    if n:
                        used.append('%s x%d' % (name, n))
                left[name] = amount - n if halt() else 0        # done, or not in the Inventory
                if left[name] <= 0:
                    del left[name]
        except Exception as e:
            say('ERROR pop_failed type=%s msg="%s"' % (type(e).__name__, e))
        finally:
            self.close_guis()
        if left and rune_biome(self.biome_now, {biome}) is None:
            say('WARN pop_stopped reason=biome_over biome="%s" now="%s"' % (pretty(biome),
                                                                          pretty(self.biome_now) or 'unknown'))
        elif left and halt() and not game.ABORT and self.pop_due is None:
            self.pop_left, self.pop_due = (biome, left), biome      # rejoin cut it short: finish later
            say('WARN pop_interrupted left=[%s] resume=after_rejoin' % ','.join(left))
        if used:
            self.tell('Used potions in %s' % pretty(biome), ', '.join(used), biome_colour(biome), 'Potions')
        elif not over():
            self.tell('No potions used in %s' % pretty(biome), 'None of the picked items could be used', EMBED_BAD, 'Potions')

    def selector_landed(self):
        return base_biome(self.biome_now).replace(' ', '') == self.selector_biome.replace(' ', '')

    def selector_turn(self):
        say = lambda m: note('selector', m)
        halt = lambda: (game.ABORT or self.need_rejoin is not None or self.merchant_due is not None or self.pop_due
                        or self.item_hold())            # a held biome started mid-trip
        biome = self.selector_biome
        drive = selector.DRIVES[biome]
        try:
            outcome, wait = selector.use(biome, halt, say)
        except Exception as e:
            outcome, wait = 'refused', None
            say('ERROR selector_failed type=%s msg="%s"' % (type(e).__name__, e))
            self.close_guis()
        now = time.monotonic()
        self.selector_refused = self.selector_refused + 1 if outcome == 'refused' else 0
        missed = outcome in ('no selector', 'no drive')        # a lost key or a cutscene does this too
        self.selector_missed = getattr(self, 'selector_missed', 0) + 1 if missed else 0
        if missed:                                              # back off: 5-60 min, never give up
            wait = min(SELECTOR_RETRY_S * 2 ** (self.selector_missed - 1), 60 * 60)
            self.selector_due = now + wait
            what = 'No Biome Selector in the inventory' if outcome == 'no selector' else \
                '%s is not in its list (not unlocked yet?)' % drive
            say('WARN selector_missing reason="%s" attempt=%d retry_s=%d' % (what, self.selector_missed, wait))
            if self.selector_missed == SELECTOR_MISSES:
                self.tell('Could not use the Biome Selector', '%s. MMacro will keep trying, at least once an hour' % what, EMBED_BAD,
                          'Biome Selector')
        elif self.selector_refused >= SELECTOR_REFUSALS:
            self.selector_due = None
            self.tell('Biome Selector stopped', 'Failed %d times in a row. Check for %s in the inventory' % (SELECTOR_REFUSALS, drive),
                      EMBED_BAD, 'Biome Selector')
        elif outcome == 'used':
            self.selector_due = now + selector.EVERY_S
            for t in (game.BR, game.SC):                # the biome it set blocks them a while
                self.item_due[t] = max(self.item_due.get(t, 0.0), time.monotonic() + SELECTOR_ITEMS_S)
            self.tell('Biome Selector used', '%s (%s)' % (pretty(biome), drive), EMBED_GOOD, 'Biome Selector')
        elif outcome == 'recharging':
            self.selector_due = now + wait + ITEM_SPARE_S
            say('selector_recharging retry_s=%d' % (wait + ITEM_SPARE_S))
        elif outcome == 'stopped':
            self.selector_due = now
            self.selector_stray = 3                     # its window may still be up, hidden from the close
        elif outcome == 'refused':
            self.selector_due = now + SELECTOR_REFUSED_S
        elif outcome == 'unstable':
            self.selector_due = now + SELECTOR_RETRY_S
        else:
            self.selector_due = None
            self.tell('Biome Selector stopped', 'Unknown outcome: %s' % outcome, EMBED_BAD, 'Biome Selector')

    def br_landed(self):
        """A used BR starts a biome. If none did, it was a little early: one more go, then the normal wait."""
        if not self.br_used or time.time() - self.br_used[1] < BR_CHECK_S:
            return
        # ponytail: a biome from an SC in the same visit counts too
        self.br_retry = self.biome_at < self.br_used[0] and not self.br_retry
        self.br_used = None
        if self.br_retry:
            self.item_due[game.BR] = time.monotonic() + BR_AGAIN_S
            note('items', 'WARN br_no_biome_change again_s=%d' % BR_AGAIN_S)

    def item_hold(self):
        """The biome SC, BR and the Biome Selector wait out: a "Doesn't use in" one, or one Auto pop uses potions in."""
        pops = {b for b in self.pop_biomes if b != 'NORMAL' and any(self.pop_list.get(b, {}).values())}
        return rune_biome(self.biome_now, self.hold_biomes | pops)

    def items_due(self):
        """True when an item is due and no 'Doesn't use in' biome is on. A due use that a biome holds back posts once."""
        self.br_landed()
        now = time.monotonic()
        due = any(now >= self.item_due.get(t, 0.0) for t in (game.BR, game.SC))
        held = self.item_hold() if due else None
        if held and not self.items_held:
            self.items_held = True                      # until the next use
            self.tell('Not using SC or BR for now', '%s is active, so MMacro waits until it ends' % pretty(held), biome_colour(held),
                      'Auto SC + BR')
        return due and not held

    def spend_items(self):
        """Use whichever items are due. True if menus were opened."""
        say = lambda m: note('items', m)
        now = time.monotonic()
        due = tuple(t for t in (game.BR, game.SC) if now >= self.item_due.get(t, 0.0))
        if not due:
            return False
        try:
            held = self.item_hold                       # read live: a biome can start mid-trip
            began = time.time()                         # a biome from the BR can start before the pass ends
            got = game.item_pass(say=say, terms=due, held=held)
            done = time.monotonic()                     # cooldown starts at Use
            if got is None:                             # Inventory never seen (cutscene): nothing was missing
                for t in due:
                    self.item_due[t] = done + ITEM_RETRY_S
                return True
            cut = self.dropped() or held() and 'hold'   # held ones stay due: items_due waits the biome out
            tried = [t for t in due if t in got or not cut]
            for t in tried:                             # one not found again and again: longer waits, up to its cooldown
                self.item_miss[t] = 0 if t in got else self.item_miss.get(t, 0) + 1
                self.item_due[t] = done + (ITEM_EVERY_S[t] + ITEM_SPARE_S if t in got else
                                           min(ITEM_RETRY_S * 2 ** (self.item_miss[t] - 1), ITEM_EVERY_S[t]))
            if game.BR in got:
                self.br_used = began, time.time()
            for t in set(due) - set(tried):
                say('item_deferred item="%s" until=%s' % (t, cut))
        except Exception as e:
            for t in due:
                self.item_due[t] = now + ITEM_RETRY_S
            say('ERROR items_failed type=%s msg="%s"' % (type(e).__name__, e))
            self.tell('Auto SC + BR failed', '`%s: %s`' % (type(e).__name__, e), EMBED_BAD, 'Auto SC + BR')
            self.close_guis()
            return True
        if not tried:
            return False
        self.items_held = False
        missed = ', '.join(pretty(t) for t in tried if t not in got)
        if got:
            self.tell('Used a ' + ' and a '.join(pretty(t) for t in got), missed and "%s wasn't used" % missed,
                      EMBED_INFO, 'Auto SC + BR')
        else:
            self.tell('No SC or BR found in your inventory', missed, EMBED_INFO, 'Auto SC + BR')
        if missed:
            self.close_guis()
        return True

    def shut_selector(self):
        """Shut a Biome Selector window left up by a cut-short use; it covers the Inventory."""
        if getattr(self, 'selector_stray', 0):
            try:
                self.selector_stray = 0 if selector.shut() else self.selector_stray - 1
            except Exception:
                self.selector_stray -= 1

    def close_strays(self):
        """Shut any window, talk or Daily Rewards left open over what fishing, selling and items press."""
        if self.idle_only:
            return
        self.shut_selector()
        try:
            if fishing.points.dialogue_up():
                note('menus', 'stray_closed window=talk')
                fishing.points.leave_dialogue(skip=True)
            if fishing.points.skip_talk(lambda m: note('menus', m)):
                note('menus', 'stray_closed window=talk_box')
            if game.shut_daily():
                note('menus', 'stray_closed window=daily_rewards')
            if memmatch.shut_board():
                note('menus', 'stray_closed window=memory_match')
        except Exception as e:
            note('menus', 'ERROR stray_close_failed type=%s msg="%s"' % (type(e).__name__, e))
        try:
            if not game.inventory_open():
                return
        except Exception:
            return
        note('menus', 'stray_closed window=inventory')
        self.close_guis()
        if self.fisher:
            self.fisher.line_out = False
            self.fisher.recast = self.fisher.at_spot

    def close_guis(self):
        try:
            if self.fisher and fishing.window_state() in ('catch', 'failed'):
                fishing.close_catch(lambda: game.ABORT)          # it sits over the Inventory
            game.close_guis()
        except Exception as e:
            note('menus', 'ERROR close_menus_failed type=%s msg="%s"' % (type(e).__name__, e))

    def shut_roblox(self):
        try:
            gone, end = game.close_roblox(), time.monotonic() + (20 if getattr(self, 'reopening', False) else 0)
            while time.monotonic() < end:               # a rejoin was cut short: its launcher can still open Roblox
                time.sleep(1)
                gone = game.close_roblox()
            note('run', 'closed_roblox for=pause gone=%s' % str(gone).lower())
        except Exception as e:
            note('run', 'ERROR close_roblox_failed type=%s msg="%s"' % (type(e).__name__, e))
        self.reopening = False

    def close_alts(self):
        """Stop or quit: the alts close too when the setting says so."""
        try:
            if game.load_settings().get('multi_stop') == 'close':
                note('multi', 'alts_closed n=%d at=stop' % multi_launch.close_alts())
        except Exception as e:
            note('multi', 'ERROR close_alts_failed type=%s msg="%s"' % (type(e).__name__, e))

    def stop(self, why='Stop pressed', close=False):
        """close: Roblox closes too, once the run has ended (alts: see close_alts)."""
        if self.bg_outer() and not self.running:
            note('background', 'stop_sent close_roblox=%s' % str(close).lower())
            game.ABORT = True                           # a Start still opening the window gives up
            bgmode.send('stop_close' if close else 'stop')
            bgmode.take_back()
            return
        if close and not self.running:
            threading.Thread(target=self.shut_roblox, daemon=True).start()
            return
        if close:
            self.close_after, self.reopening = True, getattr(self, 'rejoining', False)
        if self.restart_run:
            self.stop_why = ''                          # Stop beats a restart that was about to happen
        note('run', 'stop_pressed why="%s"' % (getattr(self, 'stop_why', '') or why))
        self.stop_why = getattr(self, 'stop_why', '') or why
        self.start_again = False
        self.restart_run = False
        game.ABORT = True
        if self.biome_stop is not None:
            self.biome_stop.set()
        self.phase('stopping', BAD)
        self.stop_b.configure(state='disabled')
        threading.Thread(target=game.release_all, daemon=True).start()

    def bg_outer(self):
        """Background mode on here: Start and Stop go to the MMacro in the background session."""
        return not bgmode.WORKER and game.load_settings().get('bg_on') is True

    def _bg_start(self):
        link = game.tidy_link(self.server.get())
        if not game.deeplink(link):
            self.refused('Background Mode opens Roblox by itself, so it needs a private server link. Paste it '
                         'in Discord and Server.')
            return
        if self.collect_on.get() and not self.merchant_on.get():    # refused in there too, where nobody sees why
            self.refused('Auto Merchant Buying needs Merchant Detection. Turn it on in Merchants and Eden.')
            return
        self.auto_reconnect.set(True)
        game.ABORT = False
        from webui import settings as ws
        snap = {}
        for k in ws.SETTINGS:
            if not k.startswith(('bg_', 'bot_')):
                try:
                    snap[k] = ws.get(self, k)
                except Exception:
                    pass
        cfg = game.load_settings()
        if getattr(self, '_bg_busy', False):              # Start pressed again while this one runs
            return
        self._bg_busy = True
        self.phase('background: checking %s' % ('Windows' if plat.WIN else 'this computer'), DIM)

        def stopped():                                          # while it opened: what was lent comes back
            if game.ABORT:
                bgmode.take_back()
                self._set(phase='background: stopped')
            return game.ABORT

        def go():
            try:
                f = bgmode.facts()
                note('background', bgmode.start_facts(cfg, f))
                hard = [t for fix, t in bgmode.problems(cfg, f) if not fix]
                who = bgmode.needs_password(cfg)
                if who:                                         # F1 can't ask, so the window's Start does it
                    hard.insert(0, 'MMacro needs the password for %s once: press Start in the MMacro window' % who)
                if hard and not getattr(self, 'webui', None):    # no settings window to fix it in: never lock them out
                    note('background', 'WARN off_no_window why="%s"' % hard[0])
                    game.save_settings({'bg_on': False})
                    self.bg_switched()
                    self._set(call=self.start, toast='Background Mode was turned off because the main MMacro '
                                                     'window did not open. MMacro is starting on the desktop '
                                                     'instead.')
                    return
                if hard:
                    self._bg_refuse(hard[0])
                    return
                args = bgmode.needs_admin(cfg, True, f)
                if args:
                    self._set(phase='background: press Yes in the Windows permission window')
                    if not bgmode.elevate(args):
                        self._bg_refuse('Windows permission window closed, so Background Mode was not set up. '
                                        'Press Start to try again')
                        return
                    left = [t for _, t in bgmode.problems(cfg)]
                    if left:
                        self._bg_refuse(left[0] + ' If this stays, sign out of Windows and back in once.')
                        return
                bgmode.write(bgmode.SNAPSHOT, snap)
                here = multi_windows.clients()                  # main and alts open on this desktop hold the accounts
                opened = time.time()
                bgmode.open_windows(cfg)                        # first: if Windows refuses, the open Roblox stays
                ts = bgmode.targets(cfg)
                bgmode.take_back()                              # nothing stays lent from an earlier run or setting
                if len(ts) > 1 and cfg.get('bg_second_multi') is True:      # that window's accounts go over for the run
                    import bg_split
                    mine = multi_accounts.last_main()
                    n = bg_split.lend(bgmode.folder(), ts[1], [a for a in self.alts if str(a.get('user_id')) != mine
                                                               and not (a.get('bad') or a.get('cap'))],
                                      bgmode.name_sid(ts[1][4:]))
                    note('background', 'lent accounts=%d window=2' % n)
                self._set(phase='background: waiting for the Roblox window')
                asked = time.time()
                st = bgmode.wait_connected(ts[0], halt=lambda: game.ABORT, since=opened)     # the Roblox here closes only once the window shows
                if stopped():
                    return
                if st != 'connected':
                    note('background', 'WARN window_not_connected state="%s" waited_s=%.0f' % (st, time.time() - asked))
                    self._bg_refuse('The Background window did not connect (%s). %s' % (st or 'no answer',
                                    ('Restart the PC, sign in with the password (not PIN), then press Start again.'
                                     if ts[0] == 'child' else 'Restart the PC, and if it stays, reinstall RDPWrapKit.')
                                    if 'reason 516' in st else 'Press Start again once it shows.'))
                    return
                multi_launch.close_alts()
                for p in here:
                    try:
                        p.kill()
                    except Exception:
                        pass
                if here:
                    note('background', 'closed_roblox_here n=%d gone=%s' % (len(here), game.close_roblox()))
                if stopped():
                    return
                bgmode.send('start')
                note('background', 'start_sent targets=%s' % ','.join(bgmode.targets(cfg)))
                self._bg_why = ''
                self._set(phase='background: starting')
            except Exception as e:
                note('background', 'ERROR start_failed type=%s msg="%s"' % (type(e).__name__, e))
                self._bg_refuse('Background Mode could not start: %s' % e)
            finally:
                self._bg_busy = False
        threading.Thread(target=go, daemon=True).start()

    def _bg_refuse(self, why):
        note('background', 'WARN refused why="%s"' % why)
        self._bg_why = why
        self._set(phase='background: ' + why.split('.')[0], colour=BAD, toast=why)

    def bg_switched(self):
        """Background mode off: close the windows, the sessions sign out, Windows' settings go back (admin prompt)."""
        if game.load_settings().get('bg_on') is True or bgmode.WORKER:
            return
        bgmode.close_all()
        note('background', 'off')

        def undo():
            args = bgmode.needs_admin(game.load_settings(), False)
            if args:
                time.sleep(8)                       # the sessions sign out first
                if game.load_settings().get('bg_on') is not True:      # turned back on meanwhile: keep its settings
                    bgmode.elevate(args)
        threading.Thread(target=undo, daemon=True).start()

    def bg_swap_changed(self):
        """"Switch RDPWrapKit off" flipped: Windows' own Remote Desktop file goes in, or RDPWrapKit's comes back."""
        cfg = game.load_settings()
        want = cfg.get('bg_swap') is True
        back = lambda why: (game.save_settings({'bg_swap': not want}), self._set(toast=why))
        if not want and cfg.get('bg_on') is True:
            back('Turn Background Mode off first, because putting RDPWrapKit back closes its window')
            return

        def go():
            args = bgmode.needs_admin(cfg, want)
            note('background', 'rdpwrapkit_off=%s admin=%s' % (want, bool(args)))
            if args and not bgmode.elevate(args):
                back('Windows permission window closed, so nothing changed')
        threading.Thread(target=go, daemon=True).start()

    def bg_asked(self):
        """Another Windows account picked this one for its second window: ask once, by name, whether to follow it."""
        got = bgmode.asking()
        if not got:
            return
        who = bgmode.sid_name(got[1]) or got[1]
        yes = warn.sure(TITLE, 'The Windows account "%s" wants to use this account for its second Background Mode '
                               'window.\n\nAllow it? MMacro will then start by itself in this account whenever '
                               '"%s" opens that window, and play Roblox there.' % (who, who), self.root)
        if yes:
            bgmode.arm()
        game.save_settings({'bg_ready' if yes else 'bg_refused': got})
        note('background', 'second_window_for account="%s" allowed=%s' % (who, bool(yes)))

    def close(self):
        """X stops a run if one is going, else quits."""
        if self.running:
            self.stop()
            return
        self._closing = True
        if self.biome_stop is not None:
            self.biome_stop.set()
        self.remember()
        self.block_on = False
        try:            # the block stays: taken out, Roblox loads a merchant while closed and Start must reopen it
            with self.block_lock:
                self._unblock(merchant_cache.OLD_FILES)
        except Exception:
            pass
        try:
            game.ABORT = True
            game.disarm()
            game.release_all(focus=False)
        except Exception:
            pass
        try:
            if getattr(self, 'webui', None):
                from webui import server
                server.end_window(self.webui.proc)
        except Exception:
            pass
        multi_cpu._quit()             # no alt left paused
        if not getattr(self, 'updating', False):
            self.close_alts()
        self.root.destroy()
        os._exit(0)     # lingering threads would keep the exe alive


UNPACK_MARKS = ('auras.json', 'eden.png', 'gui_points.json')     # files only our own _MEI folders have


def clear_old_unpacks(temp=None, current=None, fresh_s=120):
    """Delete _MEI folders left by killed or crashed exes. A running exe's DLL can't be deleted, so it stays."""
    current = current or getattr(sys, '_MEIPASS', None)
    temp = temp or tempfile.gettempdir()
    gone = 0
    for d in glob.glob(os.path.join(temp, '_MEI*')):
        if current and os.path.normcase(os.path.abspath(d)) == os.path.normcase(os.path.abspath(current)):
            continue
        if not d.endswith('-old'):                          # -old: ours, half deleted
            if not all(os.path.isfile(os.path.join(d, f)) for f in UNPACK_MARKS):
                continue                                    # another program's
            core = sorted(glob.glob(os.path.join(d, 'python3*.dll')), key=len, reverse=True)[:1]
            try:
                if not core or time.time() - os.path.getmtime(d) < fresh_s:
                    continue
                os.remove(core[0])                          # fails while any MMacro has it loaded
                os.rename(d, d + '-old')
            except OSError:
                continue
            d += '-old'
        shutil.rmtree(d, ignore_errors=True)
        gone += not os.path.exists(d)
    return gone


def _clear_old_unpacks():
    try:
        n = clear_old_unpacks()
        if n:
            note('cleanup', 'old_unpacks_deleted n=%d dir=%%TEMP%%' % n)
    except Exception as e:
        note('cleanup', 'ERROR cleanup_failed type=%s msg="%s"' % (type(e).__name__, e))


def only_one():
    """None if we may run, else why not. One per session, one per Windows account (shared logs)."""
    global _one
    if not plat.WIN:
        return None if bgmode.WORKER or plat.lock('MMacro') else 'MMacro is already open.'
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    _one = [k.CreateMutexW(None, False, 'Local\\MMacro')]
    if ctypes.get_last_error() == 183:                  # ERROR_ALREADY_EXISTS
        return 'MMacro is already open.'
    if bgmode.WORKER:
        return None                                 # Background mode's own copy: the main MMacro drives it
    user = re.sub(r'[^\w.-]', '_', os.environ.get('USERDOMAIN', '') + '.' + os.environ.get('USERNAME', ''))
    _one.append(k.CreateMutexW(None, False, 'Global\\MMacro-' + user))
    if ctypes.get_last_error() == 183:
        return ('MMacro is already running for this Windows account in another Remote Desktop window.\n\nEach Remote Desktop window needs its own Windows account. Sign in to the second with another account, then open MMacro there')
    return None


def start_problems(app):
    """macOS: says once what still has to be allowed before the macro can press keys or see the screen."""
    if not plat.MAC:
        return
    try:
        import plat_mac
        bad = plat_mac.permissions()
    except Exception as e:
        bad = []
        note('start', 'ERROR permissions_not_read type=%s msg="%s"' % (type(e).__name__, e))
    if bad:
        note('start', 'WARN permissions missing="%s"' % ' | '.join(bad))
        app.phase(bad[0].split(':')[0], BAD)
        messagebox.showwarning(TITLE, '\n\n'.join(bad))


def _bot(app):
    try:
        import discord_bot
        discord_bot.start(app)
    except Exception as e:
        note('bot', 'ERROR bot_not_started type=%s msg="%s"' % (type(e).__name__, e))


def main():
    if len(sys.argv) > 3 and sys.argv[1] == '--webui-window':      # the web UI's window process
        from webui import window
        window.main(sys.argv[2], int(sys.argv[3]))
        return
    if len(sys.argv) > 1 and sys.argv[1] == '--web-browser':     # an alt's Roblox sign-in window
        import multi_web
        multi_web.browser_main()
        return
    global messagebox, simpledialog
    bgmode.WORKER = '--bg-worker' in sys.argv
    if bgmode.WORKER:                                   # nothing may pop up over Roblox in there
        found = bgmode.find_target()
        if not found:
            note('background', 'worker_exit reason="not a background session"')
            sys.exit(0)
        bgmode.RUN_LOCK = plat.WIN and ctypes.WinDLL('kernel32').CreateMutexW(None, False, r'Local\MMacroRun')    # held for good
        messagebox = simpledialog = bgmode.Quiet(note)
    root = tk.Tk()
    why = only_one()
    if why:
        root.withdraw()
        messagebox.showinfo(TITLE, why)
        sys.exit(0)
    temp = os.path.normcase(os.path.join(os.path.abspath(tempfile.gettempdir()), ''))
    if getattr(sys, 'frozen', False) and os.path.normcase(os.path.abspath(sys.executable)).startswith(temp):
        root.withdraw()                                 # Windows deletes that folder while it runs
        messagebox.showinfo(TITLE, 'Opened from the download, so MMacro runs from a temporary folder '
                                   'that Windows clears.\n\nUnzip it first (right-click the zip > Extract All), then open '
                                   'MMacro.exe from the new folder.')
        sys.exit(0)
    threading.Thread(target=_clear_old_unpacks, daemon=True).start()
    app = App(root)
    if bgmode.WORKER:
        root.withdraw()
        app.notice = lambda text, *a, **kw: note('background', 'notice text="%s"' % text)     # notices go to the log, not a pop-up
        try:
            import pyi_splash
            pyi_splash.close()
        except ImportError:
            pass
        _bot(app)
        app.bg_worker = bgmode.worker_main(sys.modules[__name__], app, found)
        root.mainloop()
        return
    if '--tk' not in sys.argv and os.environ.get('MMACRO_TK') != '1':
        try:
            from webui import server
            server.launch(app)                          # tk window stays as the fallback
        except Exception as e:
            note('webui', 'WARN webui_off reason="%s: %s" ui=tk' % (type(e).__name__, e))
            root.deiconify()
    _bot(app)
    try:
        import pyi_splash          # the exe's loading picture
        pyi_splash.close()
    except ImportError:
        pass
    root.after(4000, app.bg_asked)
    root.after(2000, lambda: start_problems(app))
    root.mainloop()


if __name__ == '__main__':
    main()
