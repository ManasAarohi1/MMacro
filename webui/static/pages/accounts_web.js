// Accounts page: Roblox website tools, run as each account.
import { h, card, row, button, buttons, api, toast, S } from '../app.js';
import { ask } from './macro.js';

let el = {};

async function run(action, args) {
  const what = await api.do(action, args);
  toast(`Started ${what}`, 'good');
}

export default {
  build() {
    el.pick = h('select', { class: 'in', 'aria-label': 'Account to open' });
    el.names = h('textarea', { class: 'in', rows: 3, spellcheck: 'false', autocomplete: 'off', 'aria-label': 'Players',
      placeholder: 'Usernames or user ids, one per line or comma separated', style: 'width:100%;text-align:left;resize:vertical' });
    const block = unblock => button(unblock ? 'Unblock' : 'Block', async () => {
      const n = el.names.value.split(/[\s,;]+/).filter(Boolean).length;
      if (!n) { toast('Type some players first', 'bad'); return; }
      if (await ask(unblock ? 'Unblock players' : 'Block players',
        `${unblock ? 'Unblock' : 'Block'} ${n} player${n > 1 ? 's' : ''} on every account? One at a time, so it takes a while.`,
        unblock ? 'Unblock' : 'Block')) await run('web_block', { names: el.names.value, unblock });
    });
    el.create = h('input', { class: 'sw', type: 'checkbox', 'aria-label': 'Make a private server where there is none' });
    el.price = h('input', { class: 'in n', inputmode: 'numeric', value: '0', 'aria-label': 'Private server price in Robux', style: 'width:72px' });
    const grab = button('Get links', async () => {
      const make = el.create.checked;
      const price = parseInt(el.price.value, 10);
      if (make && !(price >= 0)) { toast('Price is a whole number of Robux', 'bad'); return; }
      if (make && !await ask('Make private servers',
        `Each alt with no private server buys one at ${price} Robux. Roblox refuses if the price is not exactly ${price}. Robux spent is not given back.`,
        `Buy at ${price} Robux`)) return;
      await run('web_links', make ? { create: true, price } : {});
      el.create.checked = false;          // Untick after each run
    });
    el.out = h('div', { class: 'hp', style: 'white-space:pre-wrap;margin-top:8px' });
    return [card({ title: 'Roblox website' },
      row('Sign in with a browser', 'Opens Roblox\'s sign-in page. You sign in there and the account is added. Nothing you type is kept',
        button('Sign in', () => run('web_login'))),
      row('Open in a browser', 'Roblox signed in as that account, in a private window. Logging out there signs it out everywhere',
        el.pick, button('Open', async () => {
          if (!el.pick.value) { toast('Add an account first', 'bad'); return; }
          toast(`Opening ${await api.do('web_browser', { user_id: el.pick.value })}`, 'good');
        })),
      row('Block players', 'On every account', h('div', { class: 'sub' }, el.names, buttons(block(false), block(true)))),
      row('Private server links', 'Finds each alt\'s own private server and saves its link, so the alt joins it. Alts with a link already are skipped',
        h('div', { class: 'sub' }, h('div', { class: 'line' }, el.create, 'Buy one where there is none, at', el.price, 'Robux'), buttons(grab))),
      el.out)];
  },

  tick(s) {
    if (!el.out) return;
    const j = s.live.web_job || {};
    const alts = s.live.web_alts || [];
    const key = alts.map(a => a.join('\n')).join('\n');
    if (el.pick._key !== key) {
      const was = el.pick.value;
      el.pick.replaceChildren(...alts.map(([id, name]) => h('option', { value: id, text: name })));
      if (alts.some(a => a[0] === was)) el.pick.value = was;
      el.pick._key = key;
    }
    const text = [j.busy ? `Working: ${j.what}…` : '', ...(j.lines || [])].filter(Boolean).join('\n');
    if (el.out.textContent !== text) el.out.textContent = text;
  },
};
