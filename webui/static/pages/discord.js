// Discord and server: webhook and server link (sent to the page only on Show). Send a test shows its real answer.
import { h, card, button, swap, enter, toast, api, text } from '../app.js';

const COLOUR = { sending: 'var(--muted)', ok: 'var(--good)', bad: 'var(--bad)' };
let el = {};

function field(id, label, input, hint, ...btns) {
  input.id = id;
  return [h('label', { class: 'dc-lb', for: id, text: label }),
    h('div', { class: 'dc-line' }, input, btns),
    h('p', { class: 'hp dc-hp', text: hint })];
}

// Empty means unchanged, unless the user cleared a value Show filled in. Show fetches the saved value.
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

export default {
  render(root) {
    root.classList.add('dc');
    const hook = secret('webhook_url', 'dc-hook', 'https://discord.com/api/webhooks/…', 'webhook_set', true);
    const link = text('private_server', { placeholder: 'https://www.roblox.com/share?code=…' });
    const test = button('Send a test', async () => {
      await hook.save();                                    // save typed text first
      el.want = await api.do('hook_test');
    });

    el.dot = h('span', { class: 'dt' });
    el.msg = h('span');
    el.st = h('div', { class: 'dc-st', role: 'status', hidden: true }, el.dot, el.msg);

    root.append(card({ title: 'Where pings go', cls: 'dc-cd' },
      h('p', { class: 'hp dc-sub', text: 'Biomes you picked, merchants and Eden are sent here, with a link to your server' }),
      field('dc-hook', 'Discord webhook', hook.input, 'Gets biome and Eden pings', hook.eye, test),
      el.st,
      field('dc-server', 'Private server link', link, 'Used for reconnects and biome pings')));
  },

  tick(s) {
    for (const f of [el.webhook_url])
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
