// Discord and server settings. Secrets load only when Show is pressed.
import { h, card, row, button, swap, enter, toast, api, text, toggle, number, S, sureEveryone, sureOff, hookState, saveOnPaste } from '../app.js';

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

const PICKS = [['', 'Default'], ['off', 'Off'], ['post', 'Message'], ['everyone', '@everyone'], ['ids', 'Pick who']];
const cap = s => s[0].toUpperCase() + s.slice(1);

function pingRow(key, b, label, now, rare) {
  const kind = ['', 'off', 'post', 'everyone'].includes(now) ? now : 'ids';
  const ids = h('input', { class: 'in', spellcheck: 'false', autocomplete: 'off', 'aria-label': 'Discord Ping for ' + label,
    placeholder: 'User ID, or & and a role ID', style: 'width:200px;text-align:left', hidden: kind !== 'ids' });
  if (kind === 'ids') ids.value = now;
  const save = async v => {
    const all = { ...(S.settings[key] || {}) };
    if (v) all[b] = v; else delete all[b];
    try { await api.set(key, all); } catch (e) { toast(cap(e.message), 'bad', 5000); el.pingKey = null; }
  };
  const box = h('div', { class: 'chips', role: 'group', 'aria-label': label + ' ping' });
  const picks = PICKS.filter(([v]) => !(rare && v === 'off'));    // rare biomes are never off
  const btns = picks.map(([v, l]) => h('button', { class: 'ch', type: 'button', 'aria-pressed': String(v === kind),
    text: v ? l : 'Default (' + (rare ? '@everyone' : 'message') + ')',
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
  el.pings.replaceChildren(...biomes.map(([b, name]) => pingRow('biome_pings', b, name, bs[b] || '', rare.has(b.replace(/ /g, '')))));
  el.merchantPings.replaceChildren(...merchants.map(n => pingRow('merchant_pings', n, n, ms[n] || '', false)));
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

    saveOnPaste(hook.input);
    el.live = hookState();
    el.dot = h('span', { class: 'dt' });
    el.msg = h('span');
    el.st = h('div', { class: 'dc-st', role: 'status', hidden: true }, el.dot, el.msg);

    root.append(card({ title: 'Links', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Saved as you type' }),
      field('dc-hook', 'Discord Webhook', hook.input, 'Sends biomes, merchants and Eden to this channel, with your server link. In Discord: channel settings, Integrations, Webhooks', hook.eye, test),
      el.live,
      el.st,
      field('dc-server', 'Private Server Link', link, 'Used to rejoin after a disconnect. Sent with every biome')));
    root.append(card({ title: 'Game Passes and Walking', cls: 'dc-cd' },
      toggle('fish_vip', 'VIP', 'For the VIP game pass: faster walks. Keep off without it. VIP+ alone does not count'),
      toggle('vip_plus', 'VIP+', 'Only with VIP+ owned. Auto Fischl Shop also buys its cards'),
      toggle('walk_abyssal', 'Abyssal Hunter Walks', 'Worn for walks to Stella, Lime, Jake and the obby. All but the obby need VIP')));

    el.pings = h('div');
    el.merchantPings = h('div');
    root.append(el.pingCard = card({ title: 'Pings', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'When a biome starts or a merchant arrives. Message: sends without a ping. Off: sends nothing. '
        + 'Default pings @everyone only for Glitched, Dreamspace and Cyberspace' }),
      el.pings,
      h('p', { class: 'hp dc-sub', text: 'Merchants' }),
      el.merchantPings,
      h('p', { class: 'hp dc-hp', text: 'Pick who: type Discord user IDs, separated by commas. For a role, put & in front, like &123456789012345678. '
        + 'To get an ID: turn on Developer Mode in Discord, right-click the user or role, Copy ID' })));

    root.append(card({ title: 'Summary', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Discord message with run time, biome, fish and biomes seen' }),
      toggle('summary_on', 'Summary Messages', 'Minutes between messages, while MMacro runs', number('summary_min', { width: 64, label: 'Summary minutes' })),
      toggle('summary_hook', 'Send to Webhook', 'Uses the webhook at the top of this page'),
      toggle('summary_bot', 'Send to Discord Bot', 'To your DMs, or the channel set with /alerts')));

    const token = secret('bot_token', 'dc-bot', 'Bot token from the Discord Developer Portal', 'bot_token_set', true);
    el.botDot = h('span', { class: 'dt' });
    el.botMsg = h('span');
    el.botSt = h('div', { class: 'dc-st', role: 'status' }, el.botDot, el.botMsg);
    root.append(card({ title: 'Discord Bot', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Start, stop, screenshots, stats and settings from Discord. Type /help for every command' }),
      toggle('bot_on', 'Discord Bot', 'Works while MMacro is open'),
      el.botSt,
      field('dc-bot', 'Bot Token', token.input, 'In the Discord Developer Portal: your app, Bot, Reset Token. Never share it', token.eye),
      field('dc-owner', 'Allowed Users', text('bot_owner', { placeholder: 'Discord user IDs, with commas between them' }),
        'Empty: only the bot\'s owner. Alerts go to the first ID'),
      toggle('bot_stuck', 'Frozen Alert', 'Pings with a picture and a Rejoin button when Roblox looks frozen for this many minutes',
        number('bot_stuck_min', { width: 64, label: 'Stuck minutes' })),
      h('p', { class: 'hp dc-hp', text: 'To add the bot: open your app in the Developer Portal, then Installation. User Install: use it anywhere. '
        + 'For a server: tick Guild Install, add the scopes applications.commands and bot, then open the Install Link '
        + '(needs the Manage Server permission). Leave "Requires OAuth2 Code Grant" off on the Bot tab.' })));
  },

  tick(s) {
    pings(s);
    el.live._show(s.live.hook_state);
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
