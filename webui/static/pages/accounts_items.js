// Other Items: any item, used by the alts again and again. One line each, with an editor under the list.
import { h, row, button, buttons, enter, api, toast, S, META } from '../app.js';
import { cap } from './macro.js';
import { plain, plural, sw } from './accounts_admin.js';

let el = {}, was = '';
const rules = () => Array.isArray(S.settings.multi_items) ? S.settings.multi_items.filter(r => r?.item) : [];
const altNames = () => (S.live.acc_rows || []).map(a => [a.id, a.name]);
const biomes = () => META.settings.multi_items?.choices || [];
const label = (list, v, gone) => (list.find(c => c[0] === v) || [v, gone || v])[1];
const save = async list => { S.settings.multi_items = await api.set('multi_items', list); draw(); };

function says(r) {
  const every = r.every % 60 ? `${r.every} min` : r.every === 60 ? 'hour' : `${r.every / 60} hours`;
  return [`every ${every}`, (r.accounts || []).length ? 'on ' + r.accounts.map(a => label(altNames(), a, 'a removed alt')).join(', ') : 'all alts',
    (r.only || []).length && 'only in ' + r.only.map(b => label(biomes(), b)).join(', ')].filter(Boolean).join(', ');
}

function pick(list, on, name, gone) {        // on: a Set, changed in place. One that is no longer offered stays until unpicked
  const all = [...list, ...[...on].filter(v => !list.some(c => c[0] === v)).map(v => [v, gone || v])];
  return h('div', { class: 'chips', role: 'group', 'aria-label': name }, all.map(([v, l]) => {
    const b = h('button', { class: 'ch', type: 'button', 'aria-pressed': String(on.has(v)), text: l });
    b.addEventListener('click', () => { on.has(v) ? on.delete(v) : on.add(v); b.setAttribute('aria-pressed', String(on.has(v))); });
    return b;
  }));
}

function edit(r) {
  const item = plain('Item', r?.item || ''), amount = plain('Amount', r?.amount ?? 1, { width: 64 }), every = plain('Minutes', r?.every ?? 30, { width: 64 });
  item.placeholder = 'Lucky Potion';
  item.setAttribute('list', 'alt-items');
  const only = new Set(r?.only), accounts = new Set(r?.accounts), said = h('p', { class: 'note bad', role: 'alert' });
  const num = e => e.value.trim() === '' ? null : Number(e.value);
  const go = button(r ? 'Save' : 'Add', async () => {
    const now = rules().find(x => x.id === r?.id);
    const mine = { id: r?.id || Date.now().toString(36), on: now?.on ?? true, item: item.value, amount: num(amount), every: num(every),
      only: [...only], accounts: [...accounts] };
    said.textContent = '';
    try { await save(now ? rules().map(x => x === now ? mine : x) : [...rules(), mine]); } catch (e) { said.textContent = cap(e.message); return; }
    close();
  }, { kind: 'b2 yes' });
  [item, amount, every].forEach(e => e.addEventListener('keydown', k => k.key === 'Enter' && go.click()));
  el.edit.replaceChildren(
    row('Item', 'Exact name, as shown in Inventory', item, h('datalist', { id: 'alt-items' }, (META.settings.multi_items?.items || []).map(v => h('option', { value: v })))),
    row('Amount', 'Used each time', amount),
    row('Repeat Every', 'Minutes to wait between uses', every),
    row('Only in These Biomes', 'None picked = any biome except Biomes to Skip (Items and Potions page). Picked biomes always count',
      h('div', { class: 'sub' }, pick(biomes(), only, 'Only in these biomes'))),
    row('Alts', 'None picked = all alts', h('div', { class: 'sub' }, pick(altNames(), accounts, 'Alts', 'Removed alt'))),
    said, buttons(go, button('Cancel', close)));
  el.edit.dataset.id = r?.id || '';
  el.edit.hidden = false;
  el.add.hidden = true;
  enter(el.edit, -4);
  item.focus();
}

function close() { el.edit.hidden = true; el.edit.replaceChildren(); el.add.hidden = false; }

function line(r) {
  const on = sw('Use ' + r.item, r.on !== false);
  on.addEventListener('change', () => save(rules().map(x => x.id === r.id ? { ...x, on: on.checked } : x))
    .catch(e => { on.checked = !on.checked; toast(cap(e.message), 'bad', 5000); }));
  return row(`${r.item} x${r.amount}`, says(r), buttons(button('Edit', () => edit(rules().find(x => x.id === r.id) || r)),
    button('Remove', async () => { await save(rules().filter(x => x.id !== r.id)); if (el.edit.dataset.id === r.id) close(); })), on);
}

function draw() {
  const now = JSON.stringify([rules(), altNames(), biomes()]);
  if (now === was) return;
  was = now;
  el.list.replaceChildren(...rules().map(line));
}

export default {
  build() {
    was = '';
    el = { list: h('div'), edit: h('div', { class: 'opts', hidden: true }) };
    el.add = button('Add an item', () => edit(null));
    return [row('Other Items', 'Alts use these again and again when the main account is not busy (between catches if it fishes)', el.add), el.list, el.edit];
  },
  tick() { draw(); },
};
