"""The plain window's share of what the web page has: every setting kept only in the settings file, profiles,
Background mode, the remote bot and the alt tools. Drawn from webui.settings and saved through its checks."""
import json
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import plat

WIN, MAC = 'win', 'mac'             # a row only one system has
SKIP = {'bg_rdp', 'multi_hook_sinister'}        # the web page has no control for these either

# page -> [(card title, [row, ...])]. A row is (setting, label, hint[, system]) or ('!', label, action, args[, system]).
CARDS = {
    'macro': [
        ('Background mode', [
            ('bg_on', 'Background mode', 'MMacro plays Roblox in its own window, so you can use your PC at the same time'),
            ('!', 'Before you start', 'background.check', {}),
            ('!', 'Show Roblox window', 'background.show', {}),
            ('bg_rdp_user', 'Account', 'The second account of this Mac that plays Roblox', MAC),
            ('bg_self', 'Sign in myself', 'On: MMacro keeps no Windows password, and Windows asks you to sign in each '
             'time the Roblox window opens. Off: Start asks for the password once', WIN),
            ('!', 'Save Windows password', 'background.password', {'which': 'first', 'ask': ('text', 'Your Microsoft '
             'account password, not your PIN. Windows keeps it encrypted and it is never sent anywhere.', '•')}, WIN),
            ('bg_size', 'Window size', 'How big the Roblox window is'),
            ('bg_swap', 'Pause RDPWrapKit', 'An older way. Off: Background mode uses RDPWrapKit instead', WIN),
            ('bg_second_on', 'Second account', 'Plays another Roblox account in a second window. It needs a second '
             'Windows user on this PC with MMacro set up in it. Most people don\'t need this', WIN),
            ('bg_second', 'The other Windows account', None, WIN),
            ('!', 'Save its Windows password', 'background.password', {'which': 'second', 'ask': ('text', 'The Windows '
             'password of the other account.', '•')}, WIN),
            ('bg_second_multi', 'Multi macro in that window', 'On: the accounts you give that window on the Accounts '
             'page play there too. Off: that window plays one account', WIN),
            ('bg_per_window', 'Accounts per window', None, WIN),
            ('!', 'Split accounts over the windows', 'alts_split', {}, WIN),
        ]),
    ],
    'fishing': [
        ('Fishing shop and VIP+', [
            ('vip_plus', 'VIP+', 'Turn on if you own VIP+ (Auto Fischl buys its cards)'),
            ('fish_shop_on', 'Auto buy', 'Buys the items below from Flarg once per restock'),
            ('fish_shop', 'Items to buy', 'One per line: the item name, then "= amount" if not all of them'),
            ('!', 'Fish path: import .ahk', 'fishing.import_path', {'part': 'fish', 'ask': ('file',)}),
            ('!', 'Fish path: use built-in', 'fishing.clear_path', {'part': 'fish'}),
            ('!', 'Sell path: import .ahk', 'fishing.import_path', {'part': 'sell', 'ask': ('file',)}),
            ('!', 'Sell path: use built-in', 'fishing.clear_path', {'part': 'sell'}),
        ]),
    ],
    'items': [
        ('Crafting, quests and Fischl', [
            ('craft_buy_lucky', 'Buy Lucky Potions', 'After each Heavenly Potion, walks to Flarg and buys the next lot. '
             'Off: uses the Lucky Potions already in your bag, and Auto fishing is not needed'),
            ('quest_break_biomes', 'Breakthrough biomes', 'Quest Board'),
            ('quest_res_biomes', 'Resonance biomes', 'Quest Board'),
            ('quest_cap_on', 'Visit cap', 'Waits at least this long between board visits, unless a quest is ready to claim'),
            ('quest_cap_min', 'Minutes between visits', None),
            ('fischl_skip', 'Fischl: never buy', 'Buys every item he sells except these'),
            ('fischl_points', 'Fischl: pay with Points', 'These are paid with dark points, the rest with Coins'),
        ]),
    ],
    'merchant': [
        ('Eden', [('eden_leave', 'Leave limbo in', 'Biomes')]),
    ],
    'discord': [
        ('Biome pings', [
            ('biome_pings', 'Biome pings', 'Per biome: off, post, everyone, or user ids (commas, & before a role id). '
             'Unlisted: @everyone for Glitched, Dreamspace and Cyberspace, post the rest'),
            ('merchant_pings', 'Merchant pings', 'Per merchant (Rin, Mari, Jester, Boss, Sinister P.): off, post, '
             'everyone, or ids. Unlisted: post'),
        ]),
        ('Remote bot', [
            ('bot_on', 'Remote bot on', 'Runs while MMacro is open'),
            ('bot_token', 'Bot token', 'From the Discord Developer Portal'),
            ('bot_owner', 'Discord user ids', 'Blank = the bot\'s owner. Commas between ids'),
            ('summary_on', 'Send a summary', None),
            ('summary_min', 'Summary every', 'Minutes'),
            ('summary_hook', 'Summary to the webhook', None),
            ('summary_bot', 'Summary to the remote bot', 'Your DMs or the channel set with /alerts'),
            ('bot_stuck', 'Stuck alert', 'A ping with a picture and a Rejoin button when Roblox has not changed for '
             'this many minutes'),
            ('bot_stuck_min', 'Stuck minutes', None),
        ]),
    ],
    'accounts': [
        ('Starting alts', [
            ('multi_gate', 'Wait for each to join', 'The next alt starts once the last one is in the server'),
            ('multi_gate_s', 'Most seconds to wait', None),
            ('multi_first_s', 'Seconds before the first alt', None),
            ('multi_join_s', 'Seconds to get in', 'An alt that takes longer starts again'),
            ('multi_offline_s', 'Quiet seconds', 'Restarts an alt whose Roblox log is quiet this long, 0 = off. '
             'Careful: a quiet alt can still be fine'),
            ('multi_inactive_s', 'Seconds without status', 'Restarts an alt with no status this long, 0 = off'),
            ('multi_menu_min', 'Minutes in the menu', 'Restarts an alt left in the menu this long, 0 = off'),
            ('multi_one_server', 'One alt per public server', None),
            ('multi_cap_limit', 'Failed starts before a flag', '0 = never flag'),
            ('multi_close_h', 'Hours before closing', 'Closes every alt after this long, 0 = never'),
            ('multi_close_warn_min', 'Warn before', 'Minutes before closing to post a warning'),
            ('multi_close_ping', 'Discord user ID', 'Pinged in that warning'),
            ('!', 'Pause starting alts', 'launch_pause', {'on': True}),
            ('!', 'Go on starting alts', 'launch_pause', {'on': False}),
            ('!', 'Close every alt', 'launch_close_all', {'sure': 'Close every alt window?'}),
            ('!', 'Close leftover Roblox windows', 'launch_orphans', {'sure': 'Close Roblox windows no alt owns?'}),
        ]),
        ('One alt or all', [
            ('!', 'Start', 'admin_start', {'ask': ('alts',)}),
            ('!', 'Restart', 'admin_restart', {'ask': ('alts',)}),
            ('!', 'Close', 'admin_close', {'ask': ('alts',)}),
            ('!', 'Show window', 'admin_show', {'ask': ('alts',)}),
            ('!', 'Hide window', 'admin_hide', {'ask': ('alts',)}),
            ('!', 'Turn on', 'admin_enable', {'ask': ('alts',)}),
            ('!', 'Turn off', 'admin_disable', {'ask': ('alts',)}),
            ('!', 'Clear flags', 'admin_clear', {'ask': ('alts',)}),
            ('!', 'Back up the accounts', 'admin_backup', {}),
            ('!', 'Open the backups folder', 'admin_backups_open', {}),
        ]),
        ('Alts in Sol\'s RNG', [
            ('multi_sol_items', 'Auto SC + BR on alts', None),
            ('multi_sol_skip', 'Not on these alts', None),
            ('multi_sol_chat', 'Merchants from alt chat', None),
            ('multi_fish', 'Alts fish too', None),
            ('multi_fish_vip', 'Alts with VIP', 'The rest walk at the slower no-VIP speed'),
        ]),
        ('Alt windows', [
            ('multi_afk_accounts', 'Anti-AFK per alt', 'For each alt id: action, menu, hold_ms, alternate'),
            ('!', 'Test Anti-AFK on every alt', 'win_afk_test', {}),
            ('multi_trim_s', 'Trim every', 'Seconds between trims while Trim RAM is on'),
            ('multi_trim_mb', 'Trim above', 'MB an alt uses before it is trimmed, 0 for every alt'),
            ('multi_ram_cap', 'RAM cap', 'Holds each alt under this; past it Windows moves memory to disk', WIN),
            ('multi_ram_cap_mb', 'RAM cap MB', None, WIN),
            ('multi_win_place', 'Place new windows', None),
            ('multi_win_x', 'Left', None), ('multi_win_y', 'Top', None),
            ('multi_win_w', 'Width', None), ('multi_win_h', 'Height', None),
            ('!', 'Save where the windows are now', 'win_save_spot', {}),
            ('multi_win_bare', 'No title bar', 'Only the game picture, for the smallest windows', WIN),
            ('multi_one_window', 'One window per alt', 'An alt with a second game window is closed and starts again'),
            ('multi_strap_one', 'One launcher helper', 'Closes extra Bloxstrap or Fishstrap helpers, keeps the oldest', WIN),
            ('multi_popups', 'Close launcher errors', 'Closes Bloxstrap or Fishstrap "Connectivity error" popups', WIN),
            ('multi_logs_clean', 'Delete old logs', 'Every hour while alts run. Never a newest one or one in use'),
            ('multi_logs_h', 'Older than', 'Hours'),
            ('!', 'Delete old logs now', 'win_clean_logs', {}),
            ('multi_clock_start', 'Sync clock at start', 'Windows may ask for admin each time', WIN),
            ('!', 'Sync the clock now', 'win_clock_sync', {}, WIN),
            ('multi_fps_cap', 'FPS limit', '0 = no limit'),
            ('!', 'Check several Roblox windows can open', 'win_multi_check', {}, WIN),
            ('!', 'Fix it', 'win_multi_fix', {}, WIN),
        ]),
        ('Limit alt CPU', [
            ('multi_cpu_on', 'Limit alt CPU', 'Pauses alt windows for part of every tenth of a second. Your main '
             'account is never paused'),
            ('multi_cpu_game_pct', 'Percent paused in a server', None),
            ('multi_cpu_menu_pct', 'Percent paused on the menu', None),
            ('multi_cpu_min_fps', 'Lowest FPS', None),
            ('multi_cpu_exempt', 'Never limit', 'These alts always run at full speed'),
            ('multi_cpu_wait_name', 'Wait for sign-in', 'An alt runs free until its name shows in its Roblox log'),
            ('multi_cpu_hold_biome', 'Full speed in biomes', 'An alt runs free while its server has any biome but Normal'),
            ('multi_cpu_hold_merchant', 'Full speed for merchants', 'An alt runs free for 3 minutes after a merchant '
             'shows up in its server'),
            ('multi_cpu_edge', 'Close web helpers', 'Closes the Edge WebView2 helpers an alt window starts', WIN),
        ]),
        ('Alt webhooks', [
            ('multi_hooks', 'Webhooks', 'A list of webhooks, each with its link and what it gets'),
            ('multi_hook_merchant', 'Merchant webhook', 'Jester, Mari and Rin seen by any account'),
            ('!', 'Test the merchant webhook', 'hooks_test', {'key': 'multi_hook_merchant'}),
            ('multi_hook_players', 'Player tracker webhook', 'Who joins each server, one post a minute per server'),
            ('!', 'Test the player webhook', 'hooks_test', {'key': 'multi_hook_players'}),
            ('multi_hook_skip_unknown', 'Skip alerts with unknown context', 'Posts nothing when the account has no '
             'name or there is no private server link'),
            ('multi_hook_hourly', 'Hourly accounts report', 'Empty link = your Discord webhook'),
            ('multi_hook_report', 'Report webhook', None),
            ('!', 'Send the report now', 'hooks_report', {}),
            ('multi_found_window', 'Found list shows', None),
            ('multi_biomes', 'Your own biomes', 'For each biome name: its picture link and minutes'),
        ]),
        ('Alt actions', [
            ('multi_actions_on', 'Actions', 'Clicks, keys and text on alt windows on a timer, only while your main '
             'account rests'),
            ('multi_actions', 'Action rows', 'The list of actions'),
            ('multi_actions_key', 'Pause key', 'Pauses every row, press it again to go on'),
            ('!', 'Pause or go on', 'act_pause', {}),
        ]),
    ],
}
SECRET = ('bot_token', 'multi_hook_merchant', 'multi_hook_players', 'multi_hook_report')


def _here(row):
    system = row[4] if row[0] == '!' and len(row) > 4 else row[3] if row[0] != '!' and len(row) > 3 else None
    return system is None or (system == WIN and plat.WIN) or (system == MAC and plat.MAC)


def keys():
    """Every setting these cards draw, on any system."""
    return {r[0] for cards in CARDS.values() for _, rows in cards for r in rows if r[0] != '!'}


class More:
    def __init__(self, app):
        from webui import server, settings
        self.app, self.ws, self.actions = app, settings, server.ACTIONS
        self.m = sys.modules[type(app).__module__]
        self.fill = {}                  # setting -> shows its saved value
        self.loading = False
        for page, cards in CARDS.items():
            for title, rows in cards:
                self._card(app.pages[page], title, [r for r in rows if _here(r)])
        self._profiles(app.pages['macro'])
        self.refresh()

    # ------------------------------------------------------------------ saving
    def refresh(self):
        """Show what is saved now (the web page or another window may have changed it)."""
        cfg = self.m.game.load_settings()
        self.loading = True
        try:
            for key, show in self.fill.items():
                show(self.ws.get(self.app, key, cfg))
        finally:
            self.loading = False

    def put(self, key, v):
        if self.loading:
            return
        try:
            self.ws.put(self.app, key, v)
        except (ValueError, TypeError) as e:
            messagebox.showwarning(self.m.TITLE, str(e), parent=self.app.root)
        self.loading = True
        try:
            self.fill[key](self.ws.get(self.app, key))
        finally:
            self.loading = False

    def do(self, label, action, args):
        """A button: ask what it needs, run the web page's action, say how it went."""
        args, root = dict(args), self.app.root
        ask, sure = args.pop('ask', None), args.pop('sure', None)
        if sure and not messagebox.askyesno(self.m.TITLE, sure, parent=root):
            return
        if ask and ask[0] == 'text':
            args['text'] = simpledialog.askstring(self.m.TITLE, ask[1], show=ask[2], parent=root)
            if args['text'] is None:
                return
        elif ask and ask[0] == 'file':
            args['path'] = filedialog.askopenfilename(parent=root, filetypes=[('AutoHotkey', '*.ahk')])
            if not args['path']:
                return
        elif ask and ask[0] == 'alts':
            names = {str(a.get('user_id')): a.get('name') or str(a.get('user_id')) for a in self.app.alts}
            said = simpledialog.askstring(self.m.TITLE, '%s which alt? Type a name, or all.\n%s'
                                          % (label, ', '.join(names.values()) or 'No alts yet'), parent=root)
            if said is None:
                return
            said = said.strip().lower()
            args['ids'] = [i for i, n in names.items() if said in ('all', n.lower(), i)]
        try:
            got = self.actions[action](self.app, args)
        except (ValueError, TypeError, KeyError, OSError) as e:
            messagebox.showwarning(self.m.TITLE, str(e), parent=root)
            return
        self.refresh()
        if action == 'background.check':
            lines = [s['text'] for s in got['steps']] or ['Ready: turn Background mode on and press Start.']
            got = '\n\n'.join(lines)
        elif isinstance(got, dict):
            got = got.get('msg') or 'Done'
        elif got is True or got is None or isinstance(got, (list, int)):
            got = 'Done'
        messagebox.showinfo(self.m.TITLE, '%s: %s' % (label, got), parent=root)

    # ------------------------------------------------------------------ drawing
    def _card(self, parent, title, rows):
        m, app = self.m, self.app
        if not rows:
            return
        box = m.card(parent, fill='x', padx=16, pady=10)
        tk.Label(box, text=title, bg=m.PANEL, fg=m.TEXT, font=(m.UIB, 11), anchor='w').pack(fill='x', padx=22, pady=(12, 2))
        for r in rows:
            m.rule(box)
            if r[0] == '!':
                _, label, action, args = r[:4]
                app._row(box, label, None, lambda p, r=r: tk.Button(
                    p, text='Open' if r[2] == 'background.check' else 'Do it', padx=12,
                    command=lambda: self.do(r[1], r[2], r[3]), **m.SMALL_BUTTON))
            else:
                key, label, hint = r[:3]
                app._row(box, label, hint, lambda p, key=key: self._control(p, key))
        tk.Frame(box, bg=m.PANEL, height=6).pack()

    def _control(self, parent, key):
        m, kind = self.m, self.ws.SETTINGS[key]['kind']
        if kind == 'bool':
            var = tk.BooleanVar()
            var.trace_add('write', lambda *_: self.put(key, var.get()))
            self.fill[key] = var.set
            return m.Check(parent, var)
        if kind in ('int', 'float', 'text'):
            var = tk.StringVar()
            box = m.entry(parent, var, width=8 if kind != 'text' else 24, font=(m.MONO, 9),
                          show='•' if key in SECRET else '')
            self.fill[key] = lambda v: var.set('' if v is None else str(v))

            def save(_=None):
                text = var.get().strip()
                try:
                    v = text if kind == 'text' else int(text) if kind == 'int' else float(text)
                except ValueError:
                    v = None                    # the check says what it needs
                if str(v) != str(self.ws.get(self.app, key)):
                    self.put(key, v)
            box.bind('<FocusOut>', save)
            box.bind('<Return>', save)
            return box
        b = tk.Button(parent, padx=10, **m.SMALL_BUTTON)
        if kind == 'json':
            self.fill[key] = lambda v: b.configure(text='Edit (%d)' % len(v or ()))
            b.configure(command=lambda: self._edit(key))
            return b
        picked = []                     # choice: [value]; multi: the names

        def show(v):
            picked[:] = v if kind == 'multi' else [v]
            labels = dict(self.ws.SETTINGS[key]['choices'](self.app))
            text = ', '.join(str(labels.get(n, n)) for n in picked if n != '') or ('None' if kind == 'multi' else 'Pick')
            b.configure(text=(text if len(text) < 34 else '%d picked' % len(picked)) + ' ▾')

        def menu():
            if getattr(self.app, '_menu', None) is not None:
                self.app._menu.destroy()
            pop = self.app._menu = tk.Menu(self.app.root, tearoff=0, bg=m.SUNK, fg=m.TEXT, activebackground=m.ACCENT,
                                           activeforeground=m.BG, selectcolor=m.ACCENT, font=(m.UI, 9), relief='flat',
                                           borderwidth=0)
            for value, label in self.ws.SETTINGS[key]['choices'](self.app):
                if kind == 'multi':
                    on = tk.BooleanVar(value=value in picked)
                    pop.add_checkbutton(label=label, variable=on, command=lambda value=value: self.put(
                        key, [n for n in picked if n != value] + ([value] if value not in picked else [])))
                else:
                    pop.add_command(label=('● ' if [value] == picked else '   ') + str(label),
                                    command=lambda value=value: self.put(key, value))
            pop.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

        self.fill[key] = show
        b.configure(command=menu)
        return b

    def _edit(self, key):
        """A list setting as text. {name: amount} is one 'name = amount' per line, anything else is JSON."""
        m, now = self.m, self.ws.get(self.app, key)
        lines = key == 'fish_shop'
        win = tk.Toplevel(self.app.root, bg=m.BG)
        win.title(key.replace('_', ' ').capitalize())
        win.transient(self.app.root)
        if lines:
            tk.Label(win, text='You can buy: ' + ', '.join(self.ws.SETTINGS[key]['items'](self.app)), bg=m.BG, fg=m.DIM,
                     font=(m.UI, 9), wraplength=440, justify='left').pack(fill='x', padx=12, pady=(10, 0))
        text = tk.Text(win, width=64, height=16, bg=m.SUNK, fg=m.TEXT, insertbackground=m.TEXT, relief='flat',
                       font=(m.MONO, 9))
        text.pack(fill='both', expand=True, padx=12, pady=10)
        text.insert('1.0', '\n'.join('%s = %s' % (n, q) if q != '' else n for n, q in now.items()) if lines
                    else json.dumps(now, indent=2))

        def save():
            raw = text.get('1.0', 'end').strip()
            try:
                if lines:
                    v = {}
                    for line in filter(None, map(str.strip, raw.splitlines())):
                        name, _, q = line.partition('=')
                        v[name.strip()] = int(q) if q.strip() else ''
                else:
                    v = json.loads(raw or 'null')
                self.ws.put(self.app, key, v)
            except (ValueError, TypeError) as e:
                messagebox.showwarning(m.TITLE, str(e), parent=win)
                return
            win.destroy()
            self.refresh()
        tk.Button(win, text='Save', command=save, padx=16, **m.SMALL_BUTTON).pack(pady=(0, 12))

    def _profiles(self, parent):
        m, app = self.m, self.app
        box = m.card(parent, fill='x', padx=16, pady=10)
        tk.Label(box, text='Profiles', bg=m.PANEL, fg=m.TEXT, font=(m.UIB, 11), anchor='w').pack(fill='x', padx=22, pady=(12, 2))
        name = tk.StringVar()

        def run(action, label):
            self.do(label, 'profiles.' + action, {'name': name.get()})

        def pick(b):
            if getattr(app, '_menu', None) is not None:
                app._menu.destroy()
            pop = app._menu = tk.Menu(app.root, tearoff=0, bg=m.SUNK, fg=m.TEXT, activebackground=m.ACCENT,
                                      activeforeground=m.BG, font=(m.UI, 9), relief='flat', borderwidth=0)
            for n in self.actions['profiles.names'](app, {}):
                pop.add_command(label=n, command=lambda n=n: name.set(n))
            pop.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

        def row(p):
            f = tk.Frame(p, bg=m.PANEL)
            m.entry(f, name, width=16, font=(m.UI, 9)).pack(side='left', ipady=3)
            saved = tk.Button(f, text='▾', padx=6, **m.SMALL_BUTTON)
            saved.configure(command=lambda: pick(saved))
            saved.pack(side='left', padx=(4, 8))
            for text, action in (('Save', 'save'), ('Load', 'load'), ('Delete', 'delete')):
                tk.Button(f, text=text, padx=10, command=lambda a=action, t=text: run(a, t + ' profile'),
                          **m.SMALL_BUTTON).pack(side='left', padx=(0, 4))
            return f
        app._row(box, 'Your profiles', 'Named copies of your settings. Stop the macro before loading one', row)
        m.rule(box)

        def presets(p):
            f = tk.Frame(p, bg=m.PANEL)
            for n in ('Idle', 'Fishing', 'Eden'):
                tk.Button(f, text=n, padx=10, command=lambda n=n: self.do(n, 'profiles.preset', {'name': n}),
                          **m.SMALL_BUTTON).pack(side='left', padx=(0, 4))
            return f
        app._row(box, 'Built-in', 'Only the switches each one needs change', presets)
        tk.Frame(box, bg=m.PANEL, height=6).pack()
