// Accounts page part: CPU limit for alt windows.
import { h, card, row, toggle, number } from '../app.js';
import { below } from './macro.js';

let el = {};

export default {
  build() {
    el.status = h('span', { class: 'hp' });
    return [card({ title: 'CPU Limit' },
      toggle('multi_cpu_on', 'Limit Alt CPU', 'Slows alt windows to ease the PC. Main account is never slowed',
        below('multi_cpu_on', el.status)),
      row('Slow Down in Game', 'Percent. Higher uses less CPU',
        number('multi_cpu_game_pct', { width: 64, label: 'Percent paused in a server' })),
      row('Slow Down on the Title Screen', 'Percent. Also while an alt joins',
        number('multi_cpu_menu_pct', { width: 64, label: 'Percent paused on the menu' })),
      row('Lowest FPS', 'Alts never go below this. 0 = no limit',
        number('multi_cpu_min_fps', { width: 64, label: 'Lowest FPS' })),
      toggle('multi_cpu_wait_name', 'Full Speed While Signing In', 'Slowed only after signing in'),
      toggle('multi_cpu_hold_biome', 'Full Speed in Biomes', 'Full speed in any biome except Normal'),
      toggle('multi_cpu_hold_merchant', 'Full Speed for Merchants', 'Full speed for 3 minutes after a merchant arrives'),
      toggle('multi_cpu_edge', 'Close Extra Browser Processes', 'Closes browser windows Roblox leaves open. Saves memory'))];
  },
  tick(s) {
    el.status.textContent = s.live.cpu_status || '';
  },
};
