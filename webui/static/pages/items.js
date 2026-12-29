// Items and potions: SC + BR and the Biome Selector, potions popped per biome, crafting, Memory Match, Quest Board.
import { h, card, row, sub, toggle, switchEl, number, text, select, chips, when, dot, enter, enterList, roll, clock, toast, api, modal, S, META } from '../app.js';
import { oneOf } from './fishing.js';

const el = {};
const open = new Set();            // pop biomes being edited
const BLESSING = 'Obby blessing';  // in a pop list: on or off, no amount
let info = { colours: {}, drives: {}, quest_hints: {}, luckies: 250 };
const pretty = (key, v) => (META.settings[key]?.choices || []).find(c => c[0] === v)?.[1] ?? v;
const blessOk = (biome, name) => ['GLITCHED', 'DREAMSPACE', 'CYBERSPACE'].includes(biome) || modal({ title: `Obby blessing in ${name}?`,
  text: 'Not recommended. The obby takes 1 to 3 minutes each time, and fishing and other features wait while it runs.', safe: false, buttons: [['Cancel', false], ['Use it anyway', true]], wait: 3 });
const colour = b => info.colours[b] || 'var(--muted)';

async function put(key, value) {
  try { await api.set(key, value); }
  catch (e) { toast(e.message[0].toUpperCase() + e.message.slice(1), 'bad', 5000); }
  drawPop(true);
  drawCraft();
  showSkips();
}

// ------------------------------------------------------------------ on a timer
function timerCard() {
  el.hold = chips('hold_biomes', { label: 'Biomes to skip' });
  el.holdHint = h('span', { class: 'hp' });
  const holdRow = row('Biomes to Skip', null, sub(el.hold));
  holdRow.querySelector('.t > span').after(el.holdHint);

  el.pick = select('selector_biome', { label: 'Biome' });
  el.pickDot = dot('var(--muted)');
  el.pickHint = h('span', { class: 'hp' });
  const pickRow = row('Biome', null, h('span', { class: 'pick' }, el.pickDot, el.pick));
  pickRow.querySelector('.t > span').after(el.pickHint);

  return card({ title: 'Biome Items' },
    toggle('auto_items', 'Auto SC + BR', 'Uses a Strange Controller and Biome Randomizer when ready. Skips biomes Auto Potions uses'),
    when('auto_items', holdRow),
    toggle('selector_on', 'Auto Biome Selector', 'Uses the Biome Selector every hour for the picked biome'),
    when('selector_on', pickRow),
    toggle('bless_on', 'Auto Obby Blessing', 'Runs the obby for the Basic Blessing on a timer'),
    when('bless_on',
      row('Run Every', 'Minutes. The blessing takes about 2 minutes to come back', number('bless_every', { width: 72, label: 'Minutes between runs' })),
      row('Only in These Biomes', '', sub(el.bless = chips('bless_biomes', { label: 'Blessing biomes', sure: blessOk })))));
}

// ------------------------------------------------------------------ auto pop
function popBlock(biome, items) {
  const names = Object.keys(items);
  const edit = open.has(biome);
  const setItems = next => put('pop_items', { ...S.settings.pop_items, [biome]: items = next });   // the next click builds on this one
  const head = h('div', { class: 'pr' },
    h('span', { class: 'pb-name' }, dot(colour(biome)), pretty('pop_items', biome)),
    h('span', { class: 'pt' }, names.length ? names.map((n, i) => [i ? ', ' : '', h('b', { text: n }), ' ',
      h('span', { class: 'n', text: n !== BLESSING ? '×' + items[n] : items[n] ? '' : 'off' })]) : 'No potions picked yet'),
    h('button', { class: 'b2 sm', type: 'button', 'aria-expanded': String(edit), text: edit ? 'Done' : 'Edit',
      onclick: () => { edit ? open.delete(biome) : open.add(biome); drawPop(true); } }));
  if (!edit) return h('div', { class: 'pb' }, head);

  const add = h('select', { class: 'in', 'aria-label': 'Add potion' }, h('option', { value: '', text: 'Add potion' }),
    (META.settings.pop_items?.items || []).filter(n => !(n in items)).map(n => h('option', { value: n, text: n })));
  const sure = () => blessOk(biome, pretty('pop_items', biome));
  add.addEventListener('change', async () => {
    if (add.value === BLESSING && !await sure()) { add.value = ''; return; }
    if (add.value) setItems({ ...items, [add.value]: 1 });
  });
  const move = (n, by) => {          // popped from the top down
    const to = Object.keys(items), i = to.indexOf(n);
    to.splice(i, 1);
    to.splice(i + by, 0, n);
    setItems(Object.fromEntries(to.map(k => [k, items[k]]))).then(() => {     // the list was drawn again: keep the focus
      const row = [...el.pop.querySelectorAll('.pp')].find(r => r._n === n && r._b === biome);
      const [up, down] = row ? row.querySelectorAll('.mv button') : [];
      (by < 0 && !up?.disabled || down?.disabled ? up : down)?.focus();
    });
  };
  const arrow = (n, by, off) => h('button', { class: 'b2 sm x', type: 'button', disabled: off, text: by < 0 ? '↑' : '↓',
    'aria-label': `Move ${n} ${by < 0 ? 'up' : 'down'}`, onclick: () => move(n, by) });
  const rows = names.map((n, i) => {
    const bless = n === BLESSING;
    const amount = bless ? h('input', { class: 'sw', type: 'checkbox', 'aria-label': n }) :
      h('input', { class: 'in n', inputmode: 'numeric', value: items[n], 'aria-label': n + ' amount', style: 'width:64px' });
    amount.checked = !!items[n];
    amount.addEventListener('keydown', e => e.key === 'Enter' && amount.blur());
    amount.addEventListener('change', async () => {
      if (bless && amount.checked && !await sure()) { amount.checked = false; return; }
      if (bless) { setItems({ ...items, [n]: amount.checked ? 1 : 0 }); return; }
      const v = parseInt(amount.value, 10);
      if (!(v >= 1 && v <= 9999)) { amount.value = items[n]; toast('Amount must be 1 to 9999', 'bad'); return; }
      setItems({ ...items, [n]: v });
    });
    return Object.assign(h('div', { class: 'pp' }, h('span', { text: n }), h('span', { class: 'mu', text: bless ? '' : 'Amount' }), amount,
      h('span', { class: 'mv' }, arrow(n, -1, i === 0), arrow(n, 1, i === names.length - 1)),
      h('button', { class: 'b2 sm x', type: 'button', 'aria-label': 'Remove ' + n, text: '✕',
        onclick: () => { const { [n]: _, ...rest } = items; setItems(rest); } })), { _n: n, _b: biome });
  });
  const body = h('div', { class: 'pe' }, rows, h('div', { class: 'pe-foot' }, add,
    h('button', { class: 'b2 sm', type: 'button', text: 'Remove biome', onclick: () => {
      const { [biome]: _, ...rest } = S.settings.pop_items;
      open.delete(biome);
      put('pop_items', rest);
    } })));
  return h('div', { class: 'pb open' }, head, body);
}

function drawPop(force) {
  const pop = S.settings.pop_items || {};
  if (!force && el.pop.contains(document.activeElement) && document.activeElement.matches('input')) return;
  const sig = JSON.stringify(pop) + [...open];
  if (!force && sig === el.pop._sig) return;
  el.pop._sig = sig;
  const had = new Map([...el.pop.children].map(c => [c._b, c]));
  const blocks = Object.entries(pop).map(([b, items]) => {
    const s = JSON.stringify(items) + open.has(b);
    const old = had.get(b);
    if (old && old._s === s) return old;
    const n = Object.assign(popBlock(b, items), { _b: b, _s: s });
    if (!old && el.pop._filled) enter(n, -6);
    else if (old && open.has(b) && !old.classList.contains('open')) enter(n.querySelector('.pe'), -4);
    return n;
  });
  el.pop._filled = true;
  el.pop.replaceChildren(...blocks);
  el.popEmpty.hidden = blocks.length > 0;
  const left = (META.settings.pop_items?.choices || []).filter(([b]) => !(b in pop));
  el.addBiome.replaceChildren(h('option', { value: '', text: 'Add a biome' }), ...left.map(([v, l]) => h('option', { value: v, text: l })));
  el.addBiome.disabled = !left.length;
}

function popCard() {
  el.pop = h('div', { class: 'pl' });
  el.popEmpty = h('p', { class: 'empty', text: 'No biomes yet. Add one, then choose its potions' });
  el.addBiome = h('select', { class: 'in', 'aria-label': 'Add a biome' });
  el.addBiome.addEventListener('change', () => {
    const b = el.addBiome.value;
    if (!b) return;
    open.add(b);
    put('pop_items', { ...S.settings.pop_items, [b]: {} });
  });
  return card({ title: 'Potions', cls: 'pop' },
    toggle('pop_on', 'Auto Potions', 'Uses picked potions when a biome starts, top of the list first. Add Obby blessing to a list to run the obby too (1 to 3 minutes)'),
    when('pop_on', el.pop, el.popEmpty, h('div', { class: 'pl-foot' }, el.addBiome)));
}

// ------------------------------------------------------------------ crafting
function craftCard() {
  const both = "Can't run with %s. Turn it off first";
  const hp = oneOf(toggle('craft_hp', 'Auto Heavenly Potion', ''), 'craft_on', both.replace('%s', 'Auto Craft'));
  el.hpHint = h('span', { class: 'hp' });
  hp.querySelector('.t > span').after(el.hpHint);
  const auto = oneOf(toggle('craft_on', 'Auto Craft', "Crafts picked items at Stella's cauldron, one by one"), 'craft_hp', both.replace('%s', 'Auto Heavenly Potion'));

  el.craft = h('div', { class: 'cl' });
  el.addCraft = h('select', { class: 'in', 'aria-label': 'Add an item' });
  el.addCraft.addEventListener('change', () => el.addCraft.value && put('craft_names', [...S.settings.craft_names, el.addCraft.value]));
  const buy = when('craft_hp', toggle('craft_buy_lucky', 'Buy Lucky Potions', 'Buys from Captain Flarg for the next Heavenly Potion. Needs Auto Fishing. Off: uses Lucky Potions already owned'));
  return card({ title: 'Crafting' }, hp, buy, auto,
    when('craft_on',
      row('Items to Craft', 'Top of the list first', sub(el.craft), el.addCraft),
      row('Time per Item', 'Minutes before the next item', number('craft_every', { width: 72, label: 'Each turn' })),
      toggle('craft_readd', 'Refill After Crafting', 'Adds all ingredients again right after each craft')));
}

function drawCraft() {
  const names = S.settings.craft_names || [];
  enterList(el.craft, names.length ? names : [null], n => n || '', n => n
    ? h('div', { class: 'ci' }, h('span', { text: n }), h('button', { class: 'b2 sm x', type: 'button', 'aria-label': 'Remove ' + n,
      text: '✕', onclick: () => put('craft_names', S.settings.craft_names.filter(x => x !== n)) }))
    : h('div', { class: 'empty', text: 'No items picked yet' }));
  const sig = names.join('|');
  if (el.addCraft._sig === sig) return;
  el.addCraft._sig = sig;
  const left = (META.settings.craft_names?.choices || []).filter(([v]) => !names.includes(v));
  el.addCraft.replaceChildren(h('option', { value: '', text: 'Add an item' }), ...left.map(([v, l]) => h('option', { value: v, text: l })));
  el.addCraft.disabled = !left.length;
}

// ------------------------------------------------------------------ chalice
function chaliceCard() {
  el.chPick = chips('chalice_biomes', { label: 'Biomes' });
  el.chList = h('div', { class: 'cb' });
  el.chSum = h('span', { class: 'hp' });
  el.chLeft = h('span', { class: 'n' });
  const now = row('Chalice Boost', 'Biomes this hour, total bonus and time left', sub(el.chList, el.chSum), el.chLeft);
  return card({ title: 'Grail' },
    row('Auto Chalice', "Gives the biome's item to the Grail when a picked biome starts. Each new "
      + 'biome adds to the boost and restarts its 1 hour timer',
      switchEl('chalice_on', 'Auto Chalice', () => modal({ title: 'Auto Chalice', text: 'Most players do not need Auto Chalice. '
        + 'It lowers fish points a lot, and is mostly worth it for the leaderboard.',
        buttons: [['Cancel', false], ['Turn on', true]], safe: false, wait: 3 }))),
    when('chalice_on', row('Biomes', null, sub(el.chPick)), now));
}

export function chaliceLine(c, list, sum, left) {   // shared with the dashboard
  const on = c && c.active.length;
  enterList(list, on ? c.active : [null], b => b ? b.name : '', b => b
    ? h('span', { class: 'cbi' }, dot(b.colour), b.name) : h('span', { class: 'dim', text: 'Nothing yet. Starts when a picked biome comes up' }));
  sum.textContent = on ? `+${c.luck}% luck, +${c.speed}% roll speed` : '';
  roll(left, on ? clock(c.left) : '');
}

// ------------------------------------------------------------------ memory match and quest board
function gameCard() {
  el.rewards = h('div', { class: 'rg', role: 'group', 'aria-label': 'Rewards to skip' });
  el.rewards.addEventListener('click', e => {
    const t = e.target.closest('.rt');
    if (!t) return;
    const skip = new Set(S.settings.memory_skip || []);
    skip.has(t.dataset.v) ? skip.delete(t.dataset.v) : skip.add(t.dataset.v);
    t.setAttribute('aria-pressed', String(skip.has(t.dataset.v)));
    put('memory_skip', [...skip].sort());
  });
  el.quests = h('div');
  el.qNext = h('span', { class: 'n' });
  el.brk = chips('quest_break_biomes', { label: 'Breakthrough biomes' });
  el.brkRow = row('Breakthrough Biomes', 'Biome Breakthrough quests for these only. All off = every biome', sub(el.brk));
  el.res = chips('quest_res_biomes', { label: 'Resonance biomes' });
  el.resRow = row('Resonance Biomes', 'Resonance quests for these only. All off = every biome', sub(el.res));
  return card({ title: 'Memory Match, Quests and Fischl', cls: 'wide' },
    toggle('memory_on', 'Auto Memory Match', 'Plays every 12 hours, when ready'),
    when('memory_on', row('Rewards to Skip', 'Click rewards to skip. Tries to match the rest', sub(el.rewards))),
    toggle('quest_on', 'Auto Quest Board', 'Takes, finishes and claims quests. Pick which below'),
    when('quest_on', row('Next Visit', 'Also when a quest is done or a new one is ready', el.qNext), el.quests,
      toggle('quest_dismiss', 'Dismiss Other Quests', 'Removes quests not turned on, so new ones show. Off: keeps them on the board'),
      el.brkRow,
      el.resRow,
      toggle('quest_cap_on', 'Limit Visits', 'Waits between visits, unless a quest is ready to claim'),
      when('quest_cap_on', row('Minutes Between Visits', null, number('quest_cap_min', { width: 72, label: 'Minutes between visits' }))),
      row('Quests to Dismiss', 'Quest names with commas between them, like Give Warp Potion to Jake. Tab fills in the name shown', questBox()),
      row('Player Hunt Aura', 'Aura for fights in the public server. MMacro keeps using its skills',
        text('hunt_aura', { width: 200, label: 'Player Hunt aura' }))),
    toggle('fischl_on', 'Auto Fischl Shop', 'Buys from Fischl\'s daily shop once a day'),
    when('fischl_on', toggle('fish_vip', 'VIP', 'Also buys the VIP card'),
      toggle('vip_plus', 'VIP+', 'Also buys the two VIP+ cards'),
      row('Never Buy', 'Buys everything Fischl sells except these', sub(chips('fischl_skip', { label: 'Never buy' }))),
      row('Pay with Points', 'These cost dark points. The rest cost coins', sub(chips('fischl_points', { label: 'Pay with Points' })))),
    toggle('dailyq_on', 'Auto Daily Quests', 'Finishes daily quests and claims them. Can use Lucky and Speed Potions, craft Fortune II or Haste I, '
      + 'and run the Basic Blessing obby. If potions run out and Auto Fishing is on, buys more at the fishing shop'));
}

// Quests to dismiss: Tab takes the suggested name; leaving the box (or Enter) fixes every name
const words = s => s.toLowerCase().match(/[a-z0-9]+/g) || [];

function closeness(a, b) {              // 0-1, edit distance against the longer string
  const d = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let prev = d[0];
    d[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const keep = d[j];
      d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
      prev = keep;
    }
  }
  return 1 - d[b.length] / Math.max(a.length, b.length, 1);
}

function guess(typed, fix) {            // the quest `typed` means, or null; `fix` also allows typos
  const t = typed.trim().toLowerCase();
  const names = META.settings.quest_skip?.items || [];
  if (!t) return null;
  const same = names.find(n => n.toLowerCase() === t);
  if (same) return same;
  const starts = names.filter(n => n.toLowerCase().startsWith(t));
  if (starts.length) return starts.sort((a, b) => a.length - b.length)[0];
  const tw = words(t);
  const has = names.filter(n => tw.every(w => words(n).some(x => x.startsWith(w))));
  if (has.length === 1 || (has.length && !fix)) return has[0];
  if (!fix || has.length) return null;
  const runs = n => words(n).map((_, i, ws) => ws.slice(i, i + tw.length).join(' '));      // same number of words
  const score = n => Math.max(closeness(t, n.toLowerCase()), ...runs(n).map(r => closeness(tw.join(' '), r)));
  const best = names.map(n => [score(n), n]).sort((a, b) => b[0] - a[0])[0];
  return best && best[0] >= 0.6 ? best[1] : null;
}

function questBox() {
  const box = text('quest_skip', { width: 260, label: 'Quests to dismiss' });
  const tip = h('div', { class: 'hp', style: 'min-height:1.2em;text-align:left' });
  const last = () => box.value.split(',').pop();
  const show = () => {
    const g = document.activeElement === box && guess(last(), false);
    tip.textContent = g && g.toLowerCase() !== last().trim().toLowerCase() ? 'Tab: ' + g : '';
  };
  box.addEventListener('input', show);
  box.addEventListener('focus', show);
  box.addEventListener('blur', () => { tip.textContent = ''; });
  box.addEventListener('keydown', e => {
    if (e.key !== 'Tab' || e.shiftKey) return;
    const g = guess(last(), false);
    if (!g) return;
    e.preventDefault();
    const parts = box.value.split(',');
    parts[parts.length - 1] = (parts.length > 1 ? ' ' : '') + g;
    box.value = parts.join(',');
    show();
  });
  box.addEventListener('change', () => {       // capture: runs before the box saves
    box.value = box.value.split(',').map(p => p.trim()).filter(Boolean).map(p => guess(p, true) || p).join(', ');
  }, true);
  return h('div', { style: 'display:flex;flex-direction:column;align-items:flex-end' }, box, tip);
}

function buildQuests() {
  el.kinds = (META.settings.quest_kinds?.choices || []).map(([k, label]) => {
    const sw = h('input', { class: 'sw', type: 'checkbox', 'aria-label': label });
    sw._k = k;
    sw.addEventListener('change', () => {
      const now = new Set(S.settings.quest_kinds || []);
      sw.checked ? now.add(k) : now.delete(k);
      put('quest_kinds', META.settings.quest_kinds.choices.map(c => c[0]).filter(c => now.has(c)));
    });
    el.quests.append(row(label, info.quest_hints[k] || null, sw));
    return sw;
  });
}

async function buildRewards() {
  let list = [];
  try { list = await api.do('items.rewards'); } catch (e) { /* the page still works without pictures */ }
  el.rewards.replaceChildren(...list.map(r => h('button', { class: 'rt', type: 'button', 'data-v': r.name, 'aria-pressed': 'false', title: r.label },
    r.pic ? h('img', { src: r.pic, alt: '', width: 48, height: 48 }) : h('span', { class: 'rt-pic' }),
    h('span', { class: 'rt-name', text: r.label }), h('span', { class: 'rt-skip', text: 'Skipped' }))));
  showSkips();
}

function showSkips() {
  const skip = new Set(S.settings.memory_skip || []);
  for (const t of el.rewards.children) t.setAttribute('aria-pressed', String(skip.has(t.dataset.v)));
}

// ------------------------------------------------------------------ page
function decorate() {
  for (const b of [...el.hold.querySelectorAll('.ch'), ...el.chPick.querySelectorAll('.ch'), ...el.brk.querySelectorAll('.ch'), ...el.bless.querySelectorAll('.ch'), ...el.res.querySelectorAll('.ch')])
    (b.querySelector('.dt') || b.insertBefore(dot(''), b.firstChild)).style.background = colour(b.dataset.v);
  el.hpHint.textContent = `Heavenly Potions at Stella's cauldron. Each needs ${info.luckies} Lucky Potions`;
  el.pop._sig = null;
  drawPop(true);
}

export default {
  render(root) {
    root.classList.add('cols', 'items');
    root.append(timerCard(), popCard(), craftCard(), chaliceCard(), gameCard());
    decorate();
    api.do('items.info').then(r => { info = r; }).catch(() => {}).finally(() => { decorate(); buildQuests(); this.tick(S); });
    buildRewards();
  },

  tick(s) {
    const st = s.settings;
    el.holdHint.textContent = (st.hold_biomes || []).length ? 'No SC, BR or Biome Selector until they end'
      : 'None picked: changes every biome';
    const pick = st.selector_biome;
    el.pickDot.style.background = colour(pick);
    el.pickHint.textContent = info.drives[pick] ? 'Uses the ' + info.drives[pick] : '';
    drawPop(false);
    drawCraft();
    showSkips();
    chaliceLine(s.live.chalice, el.chList, el.chSum, el.chLeft);
    const q = s.live.quest_next;
    el.qNext.textContent = q === false || q === undefined ? 'Soon after Start' : q === null ? 'When a quest is done'
      : q < 60 ? 'Now' : `In ${Math.ceil(q / 60)} min`;
    for (const sw of el.kinds || []) if (sw !== document.activeElement) sw.checked = (st.quest_kinds || []).includes(sw._k);
    el.brkRow.hidden = !(st.quest_kinds || []).includes('biome');     // only with Biome Breakthrough on
    el.resRow.hidden = !(st.quest_kinds || []).includes('resonance');
  },
};
