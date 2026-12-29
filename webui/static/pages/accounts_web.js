// Accounts page: Roblox website tools, run as each account.
import { h, card, row, button, buttons, api, toast } from '../app.js';
import { ask } from './macro.js';

let el = {};

async function run(action, args) {
  const what = await api.do(action, args);
  toast(`Started ${what}`, 'good');
}

export default {
  build() {
    el.names = h('textarea', { class: 'in', rows: 3, spellcheck: 'false', autocomplete: 'off', 'aria-label': 'Players',
      placeholder: 'Usernames or user IDs, one per line', style: 'width:100%;text-align:left;resize:vertical' });
    const block = unblock => button(unblock ? 'Unblock' : 'Block', async () => {
      const n = el.names.value.split(/[\s,;]+/).filter(Boolean).length;
      if (!n) { toast('Add players first', 'bad'); return; }
      if (await ask(unblock ? 'Unblock players' : 'Block players',
        `${unblock ? 'Unblock' : 'Block'} ${n} player${n > 1 ? 's' : ''} on all alts? This takes a while.`,
        unblock ? 'Unblock' : 'Block')) await run('web_block', { names: el.names.value, unblock });
    });
    el.create = h('input', { class: 'sw', type: 'checkbox', 'aria-label': 'Buy one for alts without one' });
    el.price = h('input', { class: 'in n', inputmode: 'numeric', value: '0', 'aria-label': 'Private server price in Robux', style: 'width:72px' });
    const grab = button('Get links', async () => {
      const make = el.create.checked;
      const price = parseInt(el.price.value, 10);
      if (make && !(price >= 0)) { toast('Price must be a whole number of Robux', 'bad'); return; }
      if (make && !await ask('Buy private servers',
        `Each alt without a private server buys one for ${price} Robux. If the real price differs, nothing is bought. The Robux cannot be refunded.`,
        `Buy at ${price} Robux`)) return;
      await run('web_links', make ? { create: true, price } : {});
      el.create.checked = false;          // Untick after each run
    });
    el.out = h('div', { class: 'hp', style: 'white-space:pre-wrap;margin-top:8px' });
    return [card({},
      row('Block Players', 'Blocks them on all your alts', h('div', { class: 'sub' }, el.names, buttons(block(false), block(true)))),
      row('Private Server Links', "Finds each alt's own private server to join. Skips alts with a link",
        h('div', { class: 'sub' }, h('div', { class: 'line' }, el.create, 'Buy one for alts without one, for', el.price, 'Robux'), buttons(grab))),
      el.out)];
  },

  tick(s) {
    if (!el.out) return;
    const j = s.live.web_job || {};
    const text = [j.busy ? `Working: ${j.what}…` : '', ...(j.lines || [])].filter(Boolean).join('\n');
    if (el.out.textContent !== text) el.out.textContent = text;
  },
};
