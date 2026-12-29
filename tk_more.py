"""The plain window's share of what the web page has: every setting kept only in the settings file, profiles,
Background mode, the remote bot and the alt tools. Drawn from webui.settings and saved through its checks."""
import json
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import multi_hooks
import plat
import warn

WIN, MAC = 'win', 'mac'             # a row only one system has
SKIP = {'bg_rdp'}        # the web page has no control for this either

# page -> [(card title, [row, ...])]. A row is (setting, label, hint[, system]) or ('!', label, action, args[, system]).
CARDS = {
    'macro': [
        ('Background Mode', [
            ('bg_on', 'Background Mode', 'Roblox runs in its own window, so the PC stays free to use'),
            ('!', 'PC Check', 'background.check', {}),
            ('!', 'Show the Roblox Window', 'background.show', {}),
            ('bg_rdp_user', 'Mac Account', 'The second account on this Mac that plays Roblox', MAC),
            ('bg_self', 'Manual Sign-In', 'On: type the Windows password each time the Roblox window opens. Off: type '
                                          'it once and Windows remembers it', WIN),
            ('!', 'Save Windows Password', 'background.password', {'which': 'first', 'ask': ('text', 'Your Microsoft '
             'account password, not your PIN. Windows keeps it encrypted and it is never sent anywhere.', '•')}, WIN),
            ('bg_size', 'Window Size', 'Size of the Roblox window'),
            ('bg_swap', 'Pause RDPWrapKit', 'Only if you have RDPWrapKit. Off: Background Mode uses RDPWrapKit', WIN),
            ('bg_second_on', 'Second Roblox Window', "Plays another Roblox account in a second window. It needs a second "
                                               "Windows user on this PC with MMacro set up in it. Most people "
                                               "don't need this", WIN),
            ('bg_second', 'Second Windows Account', None, WIN),
            ('!', 'Save Its Windows Password', 'background.password', {'which': 'second', 'ask': ('text', 'The Windows '
             'password of the other account.', '•')}, WIN),
            ('bg_second_multi', 'Multi Macro in the Second Window', 'On: also plays the alts picked for it on the '
                                                                    'Accounts page. Off: plays one account', WIN),
            ('bg_per_window', 'Accounts per Window', None, WIN),
            ('!', 'Split Accounts Between the Windows', 'alts_split', {}, WIN),
        ]),
    ],
    'fishing': [
        ('Fishing Shop and VIP+', [
            ('vip_plus', 'VIP+', 'Only with VIP+ owned. Auto Fischl Shop also buys its cards'),
            ('fish_shop_on', 'Auto Buy From Flarg', 'Buys the items below on each restock'),
            ('fish_shop', 'Items to Buy', 'One item per line. Add "= amount" to buy only some of them'),
            ('!', 'Walk to the Fishing Spot: Use .ahk File', 'fishing.import_path', {'part': 'fish', 'ask': ('file',)}),
            ('!', 'Walk to the Fishing Spot: Use Default', 'fishing.clear_path', {'part': 'fish'}),
            ('!', 'Walk to Flarg: Use .ahk File', 'fishing.import_path', {'part': 'sell', 'ask': ('file',)}),
            ('!', 'Walk to Flarg: Use Default', 'fishing.clear_path', {'part': 'sell'}),
        ]),
    ],
    'items': [
        ('Crafting, Quests and Fischl', [
            ('craft_buy_lucky', 'Buy Lucky Potions', 'Buys from Captain Flarg for the next Heavenly Potion. Needs Auto '
                                                     'Fishing. Off: uses Lucky Potions already owned'),
            ('quest_break_biomes', 'Breakthrough Biomes', 'Quest Board: these quests for these biomes only. None = '
                                                          'every biome'),
            ('quest_res_biomes', 'Resonance Biomes', 'Quest Board: these quests for these biomes only. None = every '
                                                     'biome'),
            ('quest_cap_on', 'Limit Quest Board Visits', 'Waits between visits, unless a quest is ready to claim'),
            ('quest_cap_min', 'Minutes Between Visits', None),
            ('bless_every', 'Obby Blessing: Run Every', 'Minutes. The blessing takes about 2 minutes to come back'),
            ('bless_biomes', 'Obby Blessing: Only in These Biomes', 'None = never runs'),
            ('fischl_skip', 'Fischl Shop: Never Buy', 'Buys everything Fischl sells except these'),
            ('fischl_points', 'Fischl Shop: Pay With Points', 'These cost dark points. The rest cost coins'),
        ]),
    ],
    'merchant': [
        ('Eden', [('eden_leave', 'Leave Limbo for These Biomes', 'Rolls in the main world while one of these is on, '
                                                                 'then back to limbo')]),
    ],
    'discord': [
        ('Biome Pings', [
            ('biome_pings', 'Biome Pings', 'For each biome: off, post (a message without a ping), everyone, or '
                                           'Discord IDs with commas between them (& before a role ID). Not in the '
                                           'list: @everyone for Glitched, Dreamspace and Cyberspace, post for the '
                                           'rest'),
            ('merchant_pings', 'Merchant Pings', 'For each merchant (Rin, Mari, Jester): off, post, '
                                                 'everyone, or Discord IDs. Not in the list: post'),
        ]),
        ('Discord Bot', [
            ('bot_on', 'Discord Bot', 'Works while MMacro is open'),
            ('bot_token', 'Bot Token', 'From the Discord Developer Portal. Never share it'),
            ('bot_owner', 'Allowed Users', "Discord user IDs with commas between them. Empty = only the bot's owner"),
            ('summary_on', 'Summary Messages', None),
            ('summary_min', 'Summary Every', 'Minutes'),
            ('summary_hook', 'Send to Webhook', None),
            ('summary_bot', 'Send to Discord Bot', 'To your DMs, or the channel set with /alerts'),
            ('bot_stuck', 'Frozen Alert', 'Pings with a picture and a Rejoin button when Roblox looks frozen'),
            ('bot_stuck_min', 'Minutes Before the Frozen Alert', None),
        ]),
    ],
    'accounts': [
        ('Stop and Optimization', [
            ('multi_stop', 'Alts After Stop', 'If left open, Anti-AFK stops and they can be kicked'),
            ('!', 'Optimization: Off', 'load_set', {'level': 'normal'}),
            ('!', 'Optimization: Balanced', 'load_set', {'level': 'balanced'}),
            ('!', 'Optimization: Max', 'load_set', {'level': 'max'}),
        ]),
        ('Opening Alts', [
            ('multi_gate', 'Open One at a Time', 'Waits for each alt to join before the next'),
            ('multi_gate_s', 'Longest Wait (Seconds)', None),
            ('multi_first_s', 'Wait Before the First Alt (Seconds)', None),
            ('multi_join_s', 'Join Time Limit (Seconds)', 'Restarts an alt that has not joined in time'),
            ('multi_offline_s', 'No Activity Limit (Seconds)', 'Restarts an alt with no activity for this long. 0 = '
                                                               'off. Can also restart a working alt, so do not set it '
                                                               'too low'),
            ('multi_inactive_s', 'Loading Time Limit (Seconds)', 'Restarts an alt that joined but is not in game after '
                                                                 'this long. 0 = off'),
            ('multi_menu_min', 'Title Screen Time Limit (Minutes)', 'Restarts an alt stuck there this long. 0 = off'),
            ('multi_one_server', 'One Alt per Public Server', None),
            ('multi_cap_limit', 'Max Join Tries', 'Failed tries in a row before MMacro stops trying the alt. 0 = never'),
            ('multi_close_h', 'Close Alts After (Hours)', '0 = never'),
            ('multi_close_warn_min', 'Discord Warning', 'Minutes before closing to send a Discord message'),
            ('multi_close_ping', 'Discord Ping', 'Discord user ID for that message'),
            ('!', 'Pause Alts', 'launch_pause', {'on': True}),
            ('!', 'Resume Alts', 'launch_pause', {'on': False}),
            ('!', 'Close All Roblox', 'launch_close_all', {'sure': 'Close every Roblox window, main account included?'}),
            ('!', 'Close Leftover Roblox Windows', 'launch_orphans', {'sure': 'Close Roblox windows that are not one '
                                                                              'of your alts?'}),
        ]),
        ('One Alt or All', [
            ('!', 'Open', 'admin_start', {'ask': ('alts',)}),
            ('!', 'Restart', 'admin_restart', {'ask': ('alts',)}),
            ('!', 'Close', 'admin_close', {'ask': ('alts',)}),
            ('!', 'Show Window', 'admin_show', {'ask': ('alts',)}),
            ('!', 'Hide Window', 'admin_hide', {'ask': ('alts',)}),
            ('!', 'Turn On', 'admin_enable', {'ask': ('alts',)}),
            ('!', 'Turn Off', 'admin_disable', {'ask': ('alts',)}),
            ('!', 'Clear Problems', 'admin_clear', {'ask': ('alts',)}),
            ('!', 'Back Up Alts', 'admin_backup', {}),
            ('!', 'Open the Backups Folder', 'admin_backups_open', {}),
        ]),
        ('Alt Features', [
            ('multi_sol_sc', 'Auto Strange Controller (SC)', 'Each alt uses one whenever it is ready'),
            ('multi_sol_skip_sc', 'Alts Without SC', None),
            ('multi_sol_br', 'Auto Biome Randomizer (BR)', 'Each alt uses one whenever it is ready'),
            ('multi_sol_skip_br', 'Alts Without BR', None),
            ('multi_items', 'Other Items', 'Other items alts use. For each one: id (any word, different for each), '
                                           'item (its name), amount, every (minutes), only (biomes in capitals, empty '
                                           '= any), accounts (alt IDs in quotes, empty = all), on'),
            ('multi_fish', 'Auto Fishing on Alts', None),
            ('multi_fish_vip', 'Alts With VIP', 'Alts that own the VIP game pass. VIP+ alone does not count'),
        ]),
        ('Alt Windows', [
            ('multi_afk_accounts', 'Anti-AFK for Each Alt', 'For experts. For each alt ID: action (jump, ws = '
                                                            'walk, zoom or off), menu (the same, on the title '
                                                            'screen), hold_ms (key press length), alternate (true '
                                                            '= mix the actions)'),
            ('!', 'Test Anti-AFK on Every Alt', 'win_afk_test', {}),
            ('multi_trim_s', 'Free Up Every', 'Seconds, while Free Up Memory is on'),
            ('multi_trim_mb', 'Only Alts Using More Than', 'Memory in MB. 0 = every alt'),
            ('multi_ram_cap', 'Memory Limit', 'Most memory per alt. A low limit can slow alts', WIN),
            ('multi_ram_cap_mb', 'Memory Limit (MB)', None, WIN),
            ('multi_win_place', 'Move New Windows', None),
            ('multi_win_x', 'Left', None), ('multi_win_y', 'Top', None),
            ('multi_win_w', 'Width', None), ('multi_win_h', 'Height', None),
            ('!', 'Save Window Positions', 'win_save_spot', {}),
            ('multi_win_bare', 'Hide the Title Bar', 'Shows only the game. Windows can be smaller', WIN),
            ('multi_one_window', 'One Window per Alt', 'Restarts an alt that opened two game windows'),
            ('multi_strap_one', 'Close Extra Launchers', 'Closes extra Bloxstrap or Fishstrap processes and keeps one', WIN),
            ('multi_popups', 'Close Launcher Errors', 'Closes Bloxstrap or Fishstrap "Connectivity error" messages', WIN),
            ('multi_logs_clean', 'Delete Old Log Files', 'Every hour while alts are open. Logs in use are kept'),
            ('multi_logs_h', 'Delete Logs Older Than', 'Hours'),
            ('!', 'Delete Old Log Files Now', 'win_clean_logs', {}),
            ('multi_clock_start', 'Fix the Clock at Start', 'Windows may ask for permission each time', WIN),
            ('!', 'Fix the Clock Now', 'win_clock_sync', {}, WIN),
            ('multi_fps_cap', 'FPS Limit', '0 = no limit'),
            ('!', 'Check If Several Roblox Can Open', 'win_multi_check', {}, WIN),
            ('!', 'Fix', 'win_multi_fix', {}, WIN),
        ]),
        ('Limit Alt CPU', [
            ('multi_cpu_on', 'Limit Alt CPU', 'Slows alt windows to ease the PC. Main account is never slowed'),
            ('multi_cpu_game_pct', 'Slow Down in Game (%)', None),
            ('multi_cpu_menu_pct', 'Slow Down on the Title Screen (%)', None),
            ('multi_cpu_min_fps', 'Lowest FPS', None),
            ('multi_cpu_exempt', 'Always Full Speed', 'These alts are never slowed'),
            ('multi_cpu_wait_name', 'Full Speed While Signing In', 'Slowed only after signing in'),
            ('multi_cpu_hold_biome', 'Full Speed in Biomes', 'Full speed in any biome except Normal'),
            ('multi_cpu_hold_merchant', 'Full Speed for Merchants', 'Full speed for 3 minutes after a merchant arrives'),
            ('multi_cpu_edge', 'Close Extra Browser Processes', 'Closes browser windows Roblox leaves open. Saves '
                                                                'memory', WIN),
        ]),
        ('Discord Webhooks for Alts', [
            ('multi_hooks', 'Webhooks', 'A list of webhooks, each with its link and what it sends'),
            ('multi_hook_merchant', 'Merchant Webhook', 'Message when any account finds Jester, Mari or Rin'),
            ('!', 'Test the Merchant Webhook', 'hooks_test', {'key': 'multi_hook_merchant'}),
            ('multi_hook_players', 'Player Webhook', 'Who joins your servers, one message a minute at most'),
            ('!', 'Test the Player Webhook', 'hooks_test', {'key': 'multi_hook_players'}),
            ('multi_hook_skip_unknown', 'Skip Incomplete Messages', 'Sends nothing if account name or server link is '
                                                                    'missing'),
            ('multi_hook_hourly', 'Hourly Report', 'Uses the Discord webhook if Report Webhook is empty'),
            ('multi_hook_report', 'Report Webhook', None),
            ('!', 'Send the Report Now', 'hooks_report', {}),
            ('multi_found_window', 'Found List Shows', None),
            ('multi_biomes', 'Custom Biomes', 'For each biome name (in capitals): colour, thumb (picture link) and '
                                              'timer (seconds it lasts)'),
        ]),
        ('Custom Actions', [
            ('multi_actions_on', 'Custom Actions', 'Clicks, keys and typing on alts while the main account is not busy'),
            ('multi_actions', 'Action List', None),
            ('multi_actions_key', 'Pause Key', 'Pauses all actions. Press again to continue'),
            ('!', 'Pause or Resume', 'act_pause', {}),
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
        new = set(v) - set(self.ws.get(self.app, key)) if key == 'bless_biomes' else ()
        try:
            if all(self.app.bless_ok(b) for b in new):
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
        if sure and not warn.sure(self.m.TITLE, sure, root):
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
            said = simpledialog.askstring(self.m.TITLE, '%s: type an alt name, or all.\n%s'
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
            lines = [s['text'] for s in got['steps']] or ['Ready. Turn Background Mode on and press Start.']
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
            if key in multi_hooks.OTHER:
                self._hook_state(parent, key)
            return box
        b = tk.Button(parent, padx=10, **m.SMALL_BUTTON)
        if kind == 'json':
            self.fill[key] = lambda v: b.configure(text='Edit (%d)' % len(v or ()))
            b.configure(command=lambda: self._edit(key))
            if key == 'multi_hooks':
                self._hook_state(parent, key)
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

    def _hook_state(self, parent, key):
        """Whether the saved webhook, or each one in the list, is still there."""
        m = self.m
        label = tk.Label(parent, bg=m.PANEL, fg=m.DIM, font=(m.UI, 8), justify='left', wraplength=180)
        label.pack(side='right', padx=(12, 0))

        def tick():
            if label.winfo_viewable():
                v = self.ws.get(self.app, key)
                got = [(h.get('name') or 'Webhook %d' % (i + 1), multi_hooks.health(h.get('url')))
                       for i, h in enumerate(v or [])] if key == 'multi_hooks' else [('', multi_hooks.health(v))]
                label.configure(text='\n'.join((n + ': ' if n else '') + s['text'] for n, s in got),
                                fg=m.BAD if any(s['state'] == 'bad' for _, s in got) else m.DIM)
            label.after(1000, tick)
        tick()

    def _edit(self, key):
        """A list setting as text. {name: amount} is one 'name = amount' per line, anything else is JSON."""
        m, now = self.m, self.ws.get(self.app, key)
        lines = key == 'fish_shop'
        win = tk.Toplevel(self.app.root, bg=m.BG)
        win.title(next(r[1] for cards in CARDS.values() for _, rows in cards for r in rows if r[0] == key))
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
        app._row(box, 'Saved Profiles', 'Named copies of your settings. Stop the macro before loading one', row)
        m.rule(box)

        def presets(p):
            f = tk.Frame(p, bg=m.PANEL)
            for n in ('Idle', 'Fishing', 'Eden'):
                tk.Button(f, text=n, padx=10, command=lambda n=n: self.do(n, 'profiles.preset', {'name': n}),
                          **m.SMALL_BUTTON).pack(side='left', padx=(0, 4))
            return f
        app._row(box, 'Built-in', 'Only the switches each one needs change', presets)
        tk.Frame(box, bg=m.PANEL, height=6).pack()
