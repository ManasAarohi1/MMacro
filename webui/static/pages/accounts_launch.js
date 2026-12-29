// Accounts page, Advanced: opening alts, stuck alts, close timer, leftovers.
import { h, card, row, toggle, number, text, button, api, toast } from '../app.js';
import { ask, below } from './macro.js';

let el = {};

const left = s => s >= 3600 ? `${s / 3600 | 0}h ${String((s / 60 | 0) % 60).padStart(2, '0')}m` : `${Math.max(1, s / 60 | 0)}m`;

export default {
  build() {
    const launch = card({ title: 'Opening Alts' },
      row('Wait Between Alts', 'Seconds between each alt opening',
        number('multi_stagger', { width: 64, label: 'Seconds between starts' })),
      toggle('multi_spares', 'Spare Alts', 'If an alt stops working, a waiting one takes its place'),
      row('Restart Alts Every', 'Hours open before a restart. 0 = never',
        number('multi_age_h', { width: 64, label: 'Hours before a fresh start' })),
      toggle('multi_gate', 'Open One at a Time', 'Waits for each alt to join before the next',
        below('multi_gate', h('div', { class: 'line' }, 'wait at most',
          number('multi_gate_s', { width: 64, label: 'Most seconds to wait' }), 'seconds'))),
      row('Wait Before the First Alt', 'Seconds after pressing Start',
        number('multi_first_s', { width: 64, label: 'Seconds before the first alt' })),
      row('Join Time Limit', 'Restarts an alt that has not joined after this many seconds',
        number('multi_join_s', { width: 64, label: 'Seconds to get in' })),
      toggle('multi_one_server', 'One Alt per Public Server',
        'Public servers only. Restarts an alt that joins a server another alt is in'));

    const idle = card({ title: 'Stuck Alts' },
      row('No Activity Limit', 'Restarts after this many seconds. 0 = off. '
        + 'Can also restart a working alt', number('multi_offline_s', { width: 64, label: 'Quiet seconds' })),
      row('Loading Time Limit', 'Restarts an alt that joined but is not in game after this many seconds. 0 = off',
        number('multi_inactive_s', { width: 64, label: 'Seconds without status' })),
      row('Title Screen Time Limit', 'Restarts an alt stuck there this many minutes. 0 = off', number('multi_menu_min', { width: 64, label: 'Minutes in the menu' })),
      row('Max Join Tries', 'Failed tries in a row before MMacro stops and asks to check the alt. 0 = never',
        number('multi_cap_limit', { width: 64, label: 'Failed tries in a row' })));

    el.close = h('span', { class: 'hp' });
    const close = card({ title: 'Closing on a Timer' },
      row('Close Alts After', 'Hours after Start. Reopen on next Start. 0 = never',
        number('multi_close_h', { width: 64, label: 'Hours before closing' })),
      row('Discord Warning', 'Minutes before closing', number('multi_close_warn_min', { width: 64, label: 'Warning minutes' })),
      row('Discord Ping', 'Discord user ID to ping before and when alts close',
        text('multi_close_ping', { width: 200, label: 'Discord user ID', mono: true })),
      el.close);

    const tidy = card({ title: 'Close Roblox Windows' },
      row('Leftover Alt Windows', 'Closes alt windows MMacro lost track of', button('Close', async () => {
        const n = await api.do('launch_orphans');
        toast(n ? `Closed ${n} leftover alt window${n > 1 ? 's' : ''}` : 'No leftover alt windows found', 'good');
      })),
      row('Close All Roblox', 'Includes main account. Alts stay closed until Start again', button('Close all', async () => {
        if (!await ask('Close all Roblox', 'Close every Roblox window, main account included? Alts stay closed until Start is pressed again.', 'Close all')) return;
        const n = await api.do('launch_close_all');
        toast(n == null ? 'Closing every Roblox in the Background window' : `Closed ${n} Roblox window${n === 1 ? '' : 's'}`, 'good');
      })));
    return [launch, idle, close, tidy];
  },

  tick(s) {
    const L = s.live;
    el.close.textContent = L.acc_close_in == null ? '' : `Alts close in ${left(L.acc_close_in)}`;
  },
};
