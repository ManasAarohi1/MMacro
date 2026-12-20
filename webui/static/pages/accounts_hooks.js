// Accounts page part: multi_hooks. Biome webhooks, other webhooks, finds, your biomes, detection speed.
import { h, card, row, toggle, text, select, button, buttons, dot, enterList, api, toast, S, sureEveryone, sureOff } from '../app.js';
import { ask, below, cap } from './macro.js';

let el = {};
const MODES = [['', 'Auto'], ['off', 'Off'], ['post', 'Post'], ['ping', 'Ping']];
const STAGES = [['detect', 'Log line to read'], ['cycle', 'One pass over every log'], ['webhook', 'Found to posted']];
const input = (label, props = {}) => h('input', { class: 'in', spellcheck: 'false', autocomplete: 'off', 'aria-label': label,
  style: 'width:100%;text-align:left', ...props });
const hex = n => '#' + n.toString(16).padStart(6, '0');

async function save(key, v, ok) {
  try { await api.set(key, v); if (ok) toast(ok, 'good'); return true; }
  catch (e) { toast(cap(e.message), 'bad', 5000); return false; }
}

function pick(choices, now, label) {
  const box = h('div', { class: 'chips', role: 'group', 'aria-label': label });
  box._v = now;
  const btns = choices.map(([v, l]) => h('button', { class: 'ch', type: 'button', text: l, 'aria-pressed': String(v === now),
    onclick: () => { box._v = v; btns.forEach((b, i) => b.setAttribute('aria-pressed', String(choices[i][0] === v))); } }));
  box.append(...btns);
  return box;
}

function editor() {                       // add or change one webhook
  const name = input('Name', { placeholder: 'Name' });
  const url = input('Webhook link', { type: 'password', placeholder: 'https://discord.com/api/webhooks/...' });
  const who = h('div', { class: 'chips', role: 'group', 'aria-label': 'Accounts' });
  const table = h('div');
  const sends = h('div');
  const form = h('form', { class: 'add', hidden: true, autocomplete: 'off' },
    name, url, sends, h('p', { class: 'hp', text: 'Accounts: none picked = every account' }), who,
    h('p', { class: 'hp', text: 'Biomes: Auto pings @everyone for Glitched, Dreamspace and Cyberspace and posts the rest. Ping uses the role id when given, else @everyone' }),
    table, buttons(h('button', { class: 'b2', type: 'button', text: 'Cancel', onclick: () => { form.hidden = true; } }),
      h('button', { class: 'b2 yes', type: 'submit', text: 'Save' })));
  let at = -1, rows = [];
  form._open = i => {
    at = i;
    const k = (S.settings.multi_hooks || [])[i] || {};
    name.value = k.name || '';
    url.value = k.url || '';
    sends.replaceChildren(row('Send', 'Off sends nothing to this webhook', pick([[false, 'On'], [true, 'Off']], !!k.off, 'Send')));
    const mine = new Set(k.accounts || []);
    who.replaceChildren(...(S.live.hooks_accounts || []).map(n => h('button', { class: 'ch', type: 'button', text: n,
      'aria-pressed': String(mine.has(n)), onclick: e => e.target.setAttribute('aria-pressed',
        String(e.target.getAttribute('aria-pressed') !== 'true')) })));
    rows = (S.live.hooks_biomes || []).map(b => {
      const rare = (S.live.hooks_everyone || []).includes(b.replace(/ /g, ''));
      const mode = pick(MODES.filter(([v]) => !(rare && v === 'off')), (k.modes || {})[b] || '', b + ' mode');
      const role = input(b + ' role id', { placeholder: 'Role id', inputmode: 'numeric', style: 'width:150px;text-align:left' });
      role.value = (k.roles || {})[b] || '';
      return { b, mode, role, el: row(cap(b.toLowerCase()), '', mode, role) };
    });
    table.replaceChildren(...rows.map(r => r.el));
    form.hidden = false;
    name.focus();
  };
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const k = { name: name.value.trim(), url: url.value.trim(), modes: {}, roles: {}, off: sends.querySelector('.chips')._v,
      accounts: [...who.children].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.textContent) };
    const old = ((S.settings.multi_hooks || [])[at] || {}).modes || {}, rare = new Set(S.live.hooks_everyone || []);
    for (const r of rows) {
      if (r.mode._v === 'ping' && !r.role.value.trim() && !rare.has(r.b.replace(/ /g, '')) && old[r.b] !== 'ping'
          && !await sureEveryone(cap(r.b.toLowerCase()))) return;
      if (r.mode._v === 'off' && old[r.b] !== 'off' && !await sureOff(cap(r.b.toLowerCase()))) return;
      if (r.mode._v) k.modes[r.b] = r.mode._v;
      if (r.role.value.trim()) k.roles[r.b] = r.role.value.trim();
    }
    const list = [...(S.settings.multi_hooks || [])];
    if (at < 0) list.push(k); else list[at] = k;
    if (await save('multi_hooks', list, 'Webhook saved')) { form.hidden = true; url.value = ''; }
  });
  return form;
}

function hookRow(k, i) {
  const pings = Object.entries(k.modes || {}).filter(([, m]) => m === 'ping').map(([b]) => cap(b.toLowerCase()));
  const offs = Object.values(k.modes || {}).filter(m => m === 'off').length;
  const facts = [k.off ? 'Off' : '', (k.accounts || []).length ? `${k.accounts.length} account${k.accounts.length > 1 ? 's' : ''}` : 'Every account',
    pings.length ? 'pings ' + pings.slice(0, 3).join(', ') + (pings.length > 3 ? ` and ${pings.length - 3} more` : '') : '',
    offs ? `${offs} off` : ''].filter(Boolean).join('   ');
  return h('div', { class: 'srv two' }, h('span', { class: 'name', text: k.name || 'Webhook ' + (i + 1) }),
    h('span', { class: 'line' }, h('span', { class: 'who', text: facts }), buttons(
      button('Edit', () => el.edit._open(i)),
      button('Test', async () => { await api.do('hooks_test', { index: i }); toast('Test sent', 'good'); }),
      button('Remove', async () => {
        if (!await ask('Remove webhook', `Remove ${k.name || 'this webhook'}?`, 'Remove')) return;
        await save('multi_hooks', (S.settings.multi_hooks || []).filter((_, j) => j !== i), 'Webhook removed');
      }))));
}

function biomeForm() {                    // add or change one of your own biomes
  const name = input('Biome name', { placeholder: 'Biome name' });
  const colour = h('input', { class: 'in', type: 'color', value: '#3ba55d', 'aria-label': 'Colour', style: 'width:64px' });
  const pic = input('Picture link', { placeholder: 'Picture link (https://), optional' });
  const mins = input('Minutes it lasts', { placeholder: 'Minutes it lasts, optional', inputmode: 'numeric' });
  const form = h('form', { class: 'add', autocomplete: 'off' }, h('div', { class: 'line' }, name, colour), pic, mins,
    buttons(h('button', { class: 'b2 yes', type: 'submit', text: 'Save biome' })));
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const key = name.value.trim().toUpperCase();
    if (!key) { toast('Type the biome name first', 'bad'); return; }
    const all = { ...(S.settings.multi_biomes || {}) };
    all[key] = { colour: colour.value, thumb: pic.value.trim(), timer: Math.round(60 * (parseFloat(mins.value) || 0)) };
    if (await save('multi_biomes', all, `${cap(key.toLowerCase())} saved`)) { name.value = pic.value = mins.value = ''; }
  });
  return form;
}

export default {
  build() {
    el.edit = editor();
    el.hooks = h('div', { class: 'servers' });
    const hooks = card({ cls: 'pad' },
      h('div', { class: 'head' }, h('h2', { class: 'h', text: 'Biome webhooks' }), buttons(button('Add', () => el.edit._open(-1)))),
      el.edit, el.hooks);

    const url = (key, label) => text(key, { secret: true, width: 260, placeholder: 'https://', label });
    const test = key => button('Test', async () => { await api.do('hooks_test', { key }); toast('Test sent', 'good'); });
    const other = card({},
      row('Merchant webhook', 'Jester, Mari and Rin seen by any account', url('multi_hook_merchant', 'Merchant webhook'), test('multi_hook_merchant')),
      row('Player tracker webhook', 'Who joins each server, one post a minute per server', url('multi_hook_players', 'Player tracker webhook'), test('multi_hook_players')),
      toggle('multi_hook_skip_unknown', 'Skip alerts with unknown context', 'Posts nothing when the account has no name or there is no private server link'),
      toggle('multi_hook_hourly', 'Hourly accounts report', 'Alts, running, servers and last hour finds. Empty link = your Discord webhook',
        below('multi_hook_hourly', url('multi_hook_report', 'Report webhook'),
          button('Send now', async () => { await api.do('hooks_report'); toast('Report sent', 'good'); }))));

    el.biomes = h('div', { class: 'servers' });
    el.merchants = h('div', { class: 'servers' });
    const found = card({ cls: 'pad' },
      h('div', { class: 'head' }, h('h2', { class: 'h', text: 'Found' }), buttons(select('multi_found_window', { label: 'Time' }))),
      el.biomes, el.merchants);

    el.own = h('div', { class: 'servers' });
    const own = card({ cls: 'pad' }, h('h2', { class: 'h', style: 'margin-top:0', text: 'Your biomes' }),
      h('p', { class: 'hp', text: 'Colour, picture and timer for new biomes or ones you want to look different in webhooks' }),
      biomeForm(), el.own);

    el.timing = h('div', { class: 'servers' });
    el.gate = h('p', { class: 'hp' });
    const speed = card({ cls: 'pad' }, h('h2', { class: 'h', style: 'margin-top:0', text: 'Detection speed' }), el.timing, el.gate);
    return [hooks, other, found, own, speed];
  },

  tick(s) {
    const L = s.live, hooks = s.settings.multi_hooks || [];
    enterList(el.hooks, hooks.length ? hooks : [null], k => k ? JSON.stringify(k) + hooks.indexOf(k) : '',
      k => k ? hookRow(k, hooks.indexOf(k)) : h('p', { class: 'empty', text: 'No webhook yet: Add one, then pick its accounts and biomes' }));

    const f = L.hooks_found || {};
    for (const [box, kind, none] of [[el.biomes, 'biome', 'No biome found in this time'], [el.merchants, 'merchant', 'No merchant found in this time']]) {
      const got = f[kind] || [];
      enterList(box, got.length ? [got] : [null], g => g ? g.map(x => x.join(' ')).join('\n') : '', g => g
        ? h('div', { class: 'srv two' }, h('span', { class: 'id', text: cap(kind) + 's' }),
          h('span', { class: 'who', text: g.map(([n, c]) => `${n} ${c}`).join('   ') }))
        : h('p', { class: 'empty', text: none }));
    }

    const own = Object.entries(s.settings.multi_biomes || {});
    enterList(el.own, own.length ? own : [null], b => b ? JSON.stringify(b) : '', b => b
      ? h('div', { class: 'srv two' }, h('span', { class: 'biome' }, dot(b[1].colour || hex(0x3ba55d)), cap(b[0].toLowerCase())),
        h('span', { class: 'line' }, h('span', { class: 'who', text: b[1].timer ? `lasts ${Math.round(b[1].timer / 60)} min` : '' }),
          button('Remove', async () => {
            const all = { ...(S.settings.multi_biomes || {}) };
            delete all[b[0]];
            await save('multi_biomes', all, 'Biome removed');
          })))
      : h('p', { class: 'empty', text: 'None yet' }));

    const t = L.hooks_timing || {};
    const rows = STAGES.filter(([k]) => t[k]);
    enterList(el.timing, rows.length ? rows : [null], r => r ? r[0] : '', r => r
      ? h('div', { class: 'srv two', 'data-k': r[0] }, h('span', { class: 'id', text: r[1] }), h('span', { class: 'who n' }))
      : h('p', { class: 'empty', text: 'Nothing timed yet: starts with the alts' }));
    for (const r of el.timing.querySelectorAll('[data-k]')) {
      const x = t[r.dataset.k];
      r.lastChild.textContent = `now ${x.last} ms   typical ${x.p50} ms   slow ${x.p95} ms   worst ${x.max} ms`;
    }
    const g = L.hooks_gate || {};
    el.gate.textContent = `Webhook posts: ${g.sent || 0} sent, ${g.failed || 0} failed, ${g.limited || 0} rate limited` +
      (g.queued ? `, ${g.queued} waiting` : '') + (g.paused > 0 ? `, paused ${g.paused} s` : '');
  },
};
