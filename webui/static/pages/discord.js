// Discord and server settings. Secrets load only when Show is pressed.
import { h, card, row, button, swap, enter, toast, api, text, toggle, number, S, sureEveryone, sureOff } from '../app.js';

const COLOUR = { sending: 'var(--muted)', ok: 'var(--good)', bad: 'var(--bad)', wait: 'var(--muted)', off: 'var(--muted)' };
let el = {};

function field(id, label, input, hint, ...btns) {
  input.id = id;
  return [h('label', { class: 'dc-lb', for: id, text: label }),
    h('div', { class: 'dc-line' }, input, btns),
    h('p', { class: 'hp dc-hp', text: hint })];
}

// Empty means unchanged, unless the user cleared a value Show filled in.
function secret(key, id, placeholder, set, hide) {
  const input = h('input', { class: 'in n', type: hide ? 'password' : 'text', spellcheck: 'false', autocomplete: 'off',
    style: 'width:100%;text-align:left' });
  let shown = false;
  const save = async () => {
    if (!input.value && !shown) return;
    try { await api.set(key, input.value); } catch (e) { toast(e.message, 'bad', 5000); }
  };
  input.addEventListener('change', save);
  input.addEventListener('keydown', e => e.key === 'Enter' && input.blur());
  const eye = h('button', { class: 'b2 dc-eye', type: 'button', 'aria-controls': id, 'aria-pressed': 'false' }, 'Show');
  eye.addEventListener('click', async () => {
    const show = !shown;
    const v = show ? await api.do('discord.reveal', { key }).catch(e => (toast(e.message, 'bad', 5000), null)) : '';
    if (v === null) return;
    swap(eye, () => {
      shown = show;
      input.value = v;
      if (hide) input.type = show ? 'text' : 'password';
      eye.textContent = show ? 'Hide' : 'Show';
      eye.setAttribute('aria-pressed', String(show));
    });
  });
  el[key] = { input, placeholder, set };
  return { input, eye, save };
}

const PICKS = [['', 'Auto'], ['off', 'Off'], ['post', 'Post'], ['everyone', '@everyone'], ['ids', 'Ids']];
const cap = s => s[0].toUpperCase() + s.slice(1);
const nice = b => cap(b.toLowerCase());
const SHOWN = { Boss: 'Sinister S.' };

function pingRow(key, b, label, now, rare) {
  const kind = ['', 'off', 'post', 'everyone'].includes(now) ? now : 'ids';
  const ids = h('input', { class: 'in', spellcheck: 'false', autocomplete: 'off', 'aria-label': label + ' ping ids',
    placeholder: 'User ids, & before a role id', style: 'width:200px;text-align:left', hidden: kind !== 'ids' });
  if (kind === 'ids') ids.value = now;
  const save = async v => {
    const all = { ...(S.settings[key] || {}) };
    if (v) all[b] = v; else delete all[b];
    try { await api.set(key, all); } catch (e) { toast(cap(e.message), 'bad', 5000); el.pingKey = null; }
  };
  const box = h('div', { class: 'chips', role: 'group', 'aria-label': label + ' ping' });
  const picks = PICKS.filter(([v]) => !(rare && v === 'off'));    // rare biomes are never off
  const btns = picks.map(([v, l]) => h('button', { class: 'ch', type: 'button', 'aria-pressed': String(v === kind),
    text: v ? l : 'Auto (' + (rare ? '@everyone' : 'post') + ')',
    onclick: async () => {
      if (v === 'everyone' && !rare && now !== 'everyone' && !await sureEveryone(label)) return;
      if (v === 'off' && key === 'biome_pings' && now !== 'off' && !await sureOff(label)) return;
      btns.forEach((x, i) => x.setAttribute('aria-pressed', String(picks[i][0] === v)));
      ids.hidden = v !== 'ids';
      if (v === 'ids') return ids.focus();
      save(v);
    } }));
  box.append(...btns);
  ids.addEventListener('change', () => ids.value.trim() && save(ids.value.trim()));
  ids.addEventListener('keydown', e => e.key === 'Enter' && ids.blur());
  return row(label, '', box, ids);
}

function pings(s) {                 // rebuilt when the names or the saved picks change, not while typing in it
  const { ping_biomes: biomes, ping_merchants: merchants } = s.live;
  const key = JSON.stringify([biomes, merchants, s.settings.biome_pings, s.settings.merchant_pings]);
  if (!biomes || !merchants || key === el.pingKey || el.pingCard.contains(document.activeElement)) return;
  el.pingKey = key;
  const bs = s.settings.biome_pings || {}, ms = s.settings.merchant_pings || {}, rare = new Set(s.live.ping_everyone || []);
  el.pings.replaceChildren(...biomes.map(b => pingRow('biome_pings', b, nice(b), bs[b] || '', rare.has(b.replace(/ /g, '')))));
  el.merchantPings.replaceChildren(...merchants.map(n => pingRow('merchant_pings', n, SHOWN[n] || n, ms[n] || '', false)));
}

export default {
  render(root) {
    root.classList.add('dc');
    const hook = secret('webhook_url', 'dc-hook', 'https://discord.com/api/webhooks/…', 'webhook_set', true);
    const link = text('private_server', { placeholder: 'https://www.roblox.com/share?code=…' });
    const test = button('Send a test', async () => {
      await hook.save();
      el.want = await api.do('hook_test');
    });

    el.dot = h('span', { class: 'dt' });
    el.msg = h('span');
    el.st = h('div', { class: 'dc-st', role: 'status', hidden: true }, el.dot, el.msg);

    root.append(card({ title: 'Where pings go', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Biomes you picked, merchants and Eden are sent here, with a link to your server' }),
      field('dc-hook', 'Discord webhook', hook.input, 'Gets biome and Eden pings', hook.eye, test),
      el.st,
      field('dc-server', 'Private server link', link, 'Used for reconnects and biome pings'),
      toggle('fish_vip', 'VIP', "Only if you own the VIP pass (it walks faster). VIP+ alone doesn't count"),
      toggle('vip_plus', 'VIP+', 'Turn on if you own VIP+ (Auto Fischl buys its cards)'),
      toggle('walk_abyssal', 'Abyssal for walks', 'Wears Abyssal Hunter for the walks to Stella, Lime and Jake, then takes it off (VIP only)')));

    el.pings = h('div');
    el.merchantPings = h('div');
    root.append(el.pingCard = card({ title: 'Pings', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Who gets pinged when a biome starts or a merchant comes. Biomes: Auto pings @everyone for Glitched, '
        + 'Dreamspace and Cyberspace and posts the rest without a ping. Off sends nothing' }),
      el.pings,
      h('p', { class: 'hp dc-sub', text: 'Merchants: Auto posts without a ping' }),
      el.merchantPings,
      h('p', { class: 'hp dc-hp', text: 'Ids: Discord user ids, commas between. Put & in front of a role id, like &123456789012345678. '
        + 'Turn on Developer Mode in Discord, then right-click a user or role, Copy ID' })));

    root.append(card({ title: 'Summary', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Run time, biome, fish and biomes seen, sent every few minutes while running' }),
      toggle('summary_on', 'Send a summary every', 'Minutes', number('summary_min', { width: 64, label: 'Summary minutes' })),
      toggle('summary_hook', 'To the webhook', 'The webhook above'),
      toggle('summary_bot', 'To the remote bot', 'Your DMs or the channel set with /alerts')));

    const token = secret('bot_token', 'dc-bot', 'Bot token from the Discord Developer Portal', 'bot_token_set', true);
    el.botDot = h('span', { class: 'dt' });
    el.botMsg = h('span');
    el.botSt = h('div', { class: 'dc-st', role: 'status' }, el.botDot, el.botMsg);
    root.append(card({ title: 'Remote bot', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Start, stop, screenshots, stats, settings and alerts from Discord. Type /help to the bot.' }),
      toggle('bot_on', 'Remote bot on', 'Runs while MMacro is open'),
      el.botSt,
      field('dc-bot', 'Bot token', token.input, 'Developer Portal, your app, Bot, Reset Token. Keep it secret', token.eye),
      field('dc-owner', 'Discord user ids', text('bot_owner', { placeholder: 'Blank = the bot\'s owner. Commas between ids' }),
        'Only these accounts can use the bot. Alerts go to the first one'),
      toggle('bot_stuck', 'Stuck alert', 'A ping with a picture and a Rejoin button when Roblox has not changed for this many minutes',
        number('bot_stuck_min', { width: 64, label: 'Stuck minutes' })),
      h('p', { class: 'hp dc-hp', text: 'To add it: Developer Portal, your app, Installation. User Install works anywhere, no server needed. '
        + 'For a server, tick Guild Install, add the scopes applications.commands and bot, then open the Install Link '
        + '(you need Manage Server there). Leave Requires OAuth2 Code Grant off on the Bot tab.' })));
  },

  tick(s) {
    pings(s);
    const b = s.live.bot;
    if (b) {
      el.botDot.style.background = COLOUR[b.state] || 'var(--muted)';
      el.botMsg.textContent = b.text;
      el.botSt.dataset.state = b.state;
    }
    for (const f of [el.webhook_url, el.bot_token])
      f.input.placeholder = s.live[f.set] ? 'Saved. Press Show to see or change it' : f.placeholder;
    const t = s.live.hook_test;
    if (!t || !el.want || t.n < el.want) return;          // only this page's own test
    const key = t.n + t.state;
    if (key === el.key) return;
    const first = el.st.hidden;
    el.key = key;
    const change = () => {
      el.st.hidden = false;
      el.st.dataset.state = t.state;
      el.dot.style.background = COLOUR[t.state];
      el.msg.textContent = t.state === 'sending' ? 'Sending a test…' : t.text;
    };
    first ? (change(), enter(el.st, 4)) : swap(el.st, change);
  },
};
