// Accounts page: set up, one list of accounts, what the alts do, how heavy they are. The rest is under Advanced.
import { h, card, row, toggle, number, button, buttons, dot, fold, swap, enterList, enter, modal, api, toast, S, META } from '../app.js';
import { ask, below, cap } from './macro.js';
import { importForm, plural, plain, sw } from './accounts_admin.js';
import p_launch from './accounts_launch.js';
import p_admin from './accounts_admin.js';
import p_windows from './accounts_windows.js';
import p_cpu from './accounts_cpu.js';
import p_hooks from './accounts_hooks.js';
import p_actions from './accounts_actions.js';
import p_web from './accounts_web.js';
import p_items from './accounts_items.js';
const PARTS = [p_items, p_launch, p_admin, p_windows, p_cpu, p_hooks, p_actions, p_web];

const TONES = { good: 'var(--good)', busy: '#d9a441', bad: 'var(--bad)', off: '#5b5b60' };
const LOADS = [['normal', 'Off'], ['balanced', 'Balanced'], ['max', 'Max']];
const LOAD_SAYS = {
  normal: 'Normal graphics on every account',
  balanced: 'Low graphics and 30 FPS on every account, main included. Alts not fishing run slower',
  max: 'For weak PCs or many alts. Low graphics and 20 FPS on every account, main included. Alts not fishing run much slower and use less memory',
  custom: 'Set in Custom Optimization, under Advanced. Picking one here replaces them',
};
const AFK = [['', 'Same as all alts'], ['jump', 'Jump'], ['ws', 'Walk'], ['zoom', 'Zoom'], ['off', 'Off']];
const AFK_MENU = [['', 'Same as in game'], ['skip', 'Do nothing'], ['jump', 'Jump'], ['ws', 'Walk'], ['zoom', 'Zoom']];
const picked = new Set();
let el = {}, openId = null, picking = false, onlyBad = false;

const bad = e => toast(cap(e.message), 'bad', 5000);
const span = s => s >= 3600 ? `${s / 3600 | 0}h ${String((s / 60 | 0) % 60).padStart(2, '0')}m` : `${s / 60 | 0}m`;
const ago = t => !t ? 'never' : Date.now() / 1000 - t < 60 ? 'just now' : span(Date.now() / 1000 - t) + ' ago';
const rowsNow = () => S.live.acc_rows || [];
const rowOf = id => rowsNow().find(a => a.id === id);

function seg(choices, label, now, pick) {      // One choice of a few. The thumb slides to the picked one
  const thumb = h('span', { class: 'sg-thumb', 'aria-hidden': 'true' });
  const btns = choices.map(([v, l]) => h('button', { class: 'sg-b', type: 'button', 'data-v': v, 'aria-pressed': 'false', text: l }));
  const box = h('div', { class: 'sg', role: 'group', 'aria-label': label, style: `--n:${choices.length}` }, thumb, btns);
  box._show = v => {
    if (box._busy) return;
    const i = choices.findIndex(c => c[0] === v);
    btns.forEach((b, j) => b.setAttribute('aria-pressed', String(j === i)));
    thumb.style.opacity = i < 0 ? 0 : 1;
    thumb.style.transform = `translateX(${Math.max(0, i) * 100}%)`;
  };
  box.addEventListener('click', async e => {
    const b = e.target.closest('.sg-b');
    if (!b) return;
    box._show(b.dataset.v);
    box._busy = true;
    try { await pick(b.dataset.v); } catch (err) { bad(err); }
    box._busy = false;
    box._show(now());
  });
  return box;
}
const segKey = (key, label) => seg(META.settings[key]?.choices || [], label, () => S.settings[key], v => api.set(key, v));

// ------------------------------------------------------------------ set up
function setupCard() {
  const link = h('input', { class: 'in', type: 'text', autocomplete: 'off', spellcheck: 'false', 'aria-label': 'Private server link',
    placeholder: 'https://www.roblox.com/share?code=...' });
  const save = button('Save', async () => {
    await api.do('background.link', { text: link.value });
    link.value = '';
    toast('Link saved', 'good');
  });
  link.addEventListener('keydown', e => e.key === 'Enter' && save.click());
  const step = (title, hint, ...kids) => {
    const r = h('li', { class: 'step' }, h('div', { class: 't' }, h('span', { text: title }), h('span', { class: 'hp', text: hint }), ...kids));
    r._done = on => r.classList.toggle('done', on);
    return r;
  };
  el.s1 = step('Private Server Link', 'The link used to invite friends. All accounts join this server',
    h('div', { class: 'line step-in' }, link, save));
  el.s2 = step('Add an Alt', 'Another Roblox account you own, not the main one', el.addFirst = h('div'));
  el.s3 = step('Press Start', 'Opens alts, and reopens one if it closes. Opens the main account too if Auto Reconnect is on');
  return card({ cls: 'setup' }, h('h2', { class: 'h', text: 'Set Up Multi Macro' }),
    h('ol', { class: 'steps' }, el.s1, el.s2, el.s3));
}

// ------------------------------------------------------------------ add an alt
function addPanel() {
  const cookie = h('input', { class: 'in n', type: 'password', autocomplete: 'off', spellcheck: 'false',
    'aria-label': '.ROBLOSECURITY cookie', placeholder: 'Paste the cookie', style: 'width:100%;text-align:left' });
  const said = h('p', { class: 'note bad', role: 'alert' });
  const go = h('button', { class: 'b2', type: 'submit', text: 'Add' });
  let job = null;
  const reset = () => { go.disabled = false; go.textContent = 'Add'; };
  const form = h('form', { class: 'line', autocomplete: 'off' }, h('div', { class: 'grow' }, cookie), go);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const value = cookie.value;
    cookie.value = '';               // Cleared the moment it is sent
    if (!value.trim()) { said.textContent = 'Paste the cookie first'; cookie.focus(); return; }
    said.textContent = '';
    go.disabled = true;
    go.textContent = 'Adding…';
    try { job = (await api.do('add_alt', { cookie: value })).id; }
    catch (err) { said.textContent = cap(err.message); reset(); }
  });
  const state = h('p', { class: 'hp', role: 'status' });
  const signin = button('Open the sign-in window', async () => { said.textContent = ''; await api.do('web_login', {}); panel._login = true; }, { kind: 'b2 yes' });
  const shut = h('button', { class: 'b2', type: 'button', text: 'Close', onclick: () => { panel.hidden = true; } });
  const panel = h('div', { class: 'add', hidden: true },
    h('p', { class: 'hp', text: 'Opens a Roblox sign-in page. Sign in to the alt there, not the main account. MMacro never sees your password. The sign-in stays on this PC' }),
    h('div', { class: 'line' }, signin, shut),
    state,
    fold('Cookie Sign-In', 'Advanced. Needs the .ROBLOSECURITY cookie of the alt', form),
    fold('Account Manager Import', 'Adds every account from Roblox Account Manager', importForm()),
    said);
  panel._open = () => {
    if (panel.hidden) { panel.hidden = false; enter(panel, -6); }
    signin.focus();
    panel.scrollIntoView({ block: 'nearest' });
  };
  panel._first = on => { shut.hidden = on; panel.hidden = !on; };      // the first alt: always open, as a set up step
  panel._tick = L => {
    const j = L.web_job || {}, a = L.acc_add || {};
    state.textContent = !panel._login ? '' : j.busy ? 'Waiting for sign-in in the window that just opened' : (j.lines || []).slice(-1)[0] || '';
    signin.disabled = !!j.busy;
    if (!job || a.id !== job || a.busy) return;
    job = null;
    reset();
    if (a.error) { said.textContent = cap(a.error); cookie.focus(); }
  };
  return panel;
}

// ------------------------------------------------------------------ one account
const FIXES = {
  signin: ['Sign in again', async a => { await api.do('web_login', { user_id: a.id }); toast('Sign in to ' + a.name + ' in the window that opened', '', 5000); }],
  browser: ['Open in a browser', openBrowser],
  open: ['Open it', a => api.do('admin_start', { ids: [a.id] })],
  link: ['Set server', setServer],
  resume: ['Resume', () => api.do('launch_pause', { on: false })],
  close: ['Close Roblox to fix', async () => {
    if (await ask('Close Roblox', 'Close every Roblox on this PC, main account included? MMacro then opens your alts again, and the main account if Auto Reconnect is on.', 'Close Roblox'))
      toast(cap(await api.do('win_multi_fix', { close: true })));
  }],
};

async function openBrowser(a) {
  await api.do('web_browser', { user_id: a.id });
  toast(`${a.name} opens in a browser window. Finish the check or join a game, then close it`, '', 7000);
}

async function setServer(a) {       // the saved link never comes back to the page
  const link = await modal({ title: `${a.name}'s server`, field: { value: '' }, safe: null,
    text: 'Private server link for this alt only. Leave empty to join the same server as the main account.',
    buttons: [['Cancel', null], ['Save', true]] });
  if (typeof link !== 'string') return;
  const own = await api.do('alt_link', { user_id: a.id, link: link.trim() });
  toast(own ? `${a.name} joins its own server` : `${a.name} joins the same server as the main account`, 'good');
}

async function removeAlt(a) {
  if (await ask('Remove alt', `Remove ${a.name}? Sign in again to add it back. MMacro makes a backup first.`, 'Remove'))
    await api.do('remove_alt', { user_id: a.id });
}

function facts(a) {                 // one short line under the name
  const said = [a.say, a.running && a.up >= 60 ? span(a.up) : '', a.fish,
    a.restarts ? `reopened ${a.restarts === 1 ? 'once' : a.restarts + ' times'}` : ''].filter(Boolean).join(' · ');
  return [h('span', { class: 'say', text: said }), ...(a.biome ? [h('span', { class: 'bio' }, dot(a.colour), a.biome)] : [])];
}

function altRow(a) {
  const on = sw('Use ' + a.name, a.on), tick = h('input', { type: 'checkbox', class: 'tick', 'aria-label': 'Pick ' + a.name });
  on.title = 'On: opens when Start is pressed. Off: stays closed';
  on.addEventListener('change', async () => {
    on._busy = true;
    try { await api.do('alt_on', { user_id: a.id, on: on.checked }); } catch (e) { on.checked = !on.checked; bad(e); }
    on._busy = false;
  });
  tick.addEventListener('change', () => { tick.checked ? picked.add(a.id) : picked.delete(a.id); page.tick(S); });
  const light = h('span', { class: 'dt' }), line = h('span', { class: 'status' });
  const fix = button('', async () => { const now = rowOf(a.id); if (now && FIXES[now.fix]) await FIXES[now.fix][1](now); }, { kind: 'b2 fix' });
  const more = h('button', { class: 'b2', type: 'button', 'aria-expanded': 'false', text: 'Options', 'aria-label': 'Options for ' + a.name });
  const box = h('div', { class: 'opts', hidden: true });
  more.addEventListener('click', () => { openId = openId === a.id ? null : a.id; page.tick(S); });
  const r = h('div', { class: 'acct' }, h('div', { class: 'acct-top' }, on, tick, light,
    h('div', { class: 'who' }, h('span', { class: 'name', text: a.name, title: a.name }), line), buttons(fix, more)), box);
  Object.assign(r, { _on: on, _tick: tick, _light: light, _line: line, _fix: fix, _more: more, _box: box });
  return r;
}

function fill(r, a) {
  if (!r._on._busy) r._on.checked = a.on;
  r._on.hidden = picking;
  r._tick.hidden = !picking;
  r._tick.checked = picked.has(a.id);
  r.classList.toggle('off', !a.on);
  r._light.style.background = TONES[a.tone];
  const now = JSON.stringify([a.say, a.running && span(a.up), a.fish, a.restarts, a.biome, a.colour]);
  if (r._line._was !== now) {
    const say = r._line._say === a.say || r._line._was === undefined;       // a clock tick needs no fade
    const put = () => r._line.replaceChildren(...facts(a));
    say ? put() : swap(r._line, put);
    r._line._was = now;
    r._line._say = a.say;
  }
  const f = FIXES[a.fix];
  r._fix.hidden = !f || picking;
  if (f && r._fix.textContent !== f[0]) r._fix.textContent = f[0];
  r._more.hidden = picking;
  const open = openId === a.id && !picking;
  r._more.setAttribute('aria-expanded', String(open));
  if (open && r._box.hidden) {
    const o = options(a);
    r._box.replaceChildren(o);
    r._box._fill = o._fill;
    r._box.hidden = false;
    enter(r._box, -4);
  } else if (!open) r._box.hidden = true;
  if (open) r._box._fill(a);
}

function inList(key, id, label, hint, invert = false) {     // this alt in a setting that lists alts
  const s = sw(label);
  s.addEventListener('change', async () => {
    const now = new Set(S.settings[key] || []);
    s.checked !== invert ? now.add(id) : now.delete(id);
    s._busy = true;
    try { S.settings[key] = await api.set(key, [...now]); } catch (e) { bad(e); }
    s._busy = false;
  });
  const r = row(label, hint, s);
  r._fill = () => { if (!s._busy) s.checked = (S.settings[key] || []).includes(id) !== invert; };
  return r;
}

function options(a) {               // everything about one alt, in one place
  const id = a.id, now = () => rowOf(id) || a;
  const act = (label, fn, props) => button(label, () => fn(now()), props);
  const one = (action, said) => async x => { await api.do(action, { ids: [id] }); if (said) toast(`${x.name} ${said}`, 'good'); };
  const openB = act('Open', one('admin_start')), restart = act('Restart', one('admin_restart'));
  const close = act('Close', one('admin_close', 'closed. Stays closed until Start is pressed'));
  const hide = act('Hide window', x => one(x.hidden ? 'admin_show' : 'admin_hide', x.hidden ? 'shown' : 'hidden, still running')(x));
  const info = h('p', { class: 'hp info' });
  const server = act('Change', setServer);
  const serverRow = row('Server', ' ', server), serverSays = serverRow.querySelector('.hp');

  const afk = () => (S.settings.multi_afk_accounts || {})[id] || {};
  const afkSet = async (k, v) => {      // defaults are left out
    const all = structuredClone(S.settings.multi_afk_accounts || {});
    const o = { ...(all[id] || {}), [k]: v };
    for (const [kk, vv] of Object.entries(o)) if (vv === '' || vv === false) delete o[kk];
    Object.keys(o).length ? all[id] = o : delete all[id];
    try { S.settings.multi_afk_accounts = await api.set('multi_afk_accounts', all); } catch (e) { bad(e); }
  };
  const pick = (list, label, k) => {
    const s = h('select', { class: 'in', 'aria-label': `${label} for ${a.name}` }, list.map(([v, l]) => h('option', { value: v, text: l })));
    s.value = afk()[k] || '';
    s.addEventListener('change', () => afkSet(k, s.value));
    return s;
  };
  const hold = plain(`Key hold for ${a.name}`, String(afk().hold_ms ?? 400), { width: 64 });
  hold.addEventListener('change', () => { const v = parseInt(hold.value, 10); if (!Number.isNaN(v)) afkSet('hold_ms', v); });
  const turns = sw('Mix Actions', !!afk().alternate);
  turns.addEventListener('change', () => afkSet('alternate', turns.checked));

  const lists = [inList('multi_fish_vip', id, 'VIP', 'Only if this alt owns the VIP game pass: faster walks. VIP+ alone does not count'),
    inList('multi_sol_skip_sc', id, 'Use Strange Controller', 'Only works when Auto Strange Controller (SC) is on', true), inList('multi_sol_skip_br', id, 'Use Biome Randomizer', 'Only works when Auto Biome Randomizer (BR) is on', true)];
  const free = sw('Always open this alt', a.exempt);
  free.addEventListener('change', () => api.do('admin_edit', { user_id: id, exempt: free.checked }).catch(bad));
  const field = (label, hint, k, width = 220) => {
    const e = plain(label, a[k], { width });
    e.addEventListener('change', () => api.do('admin_edit', { user_id: id, [k]: e.value }).then(() => toast('Saved', 'good'), bad));
    return row(label, hint, e);
  };
  const full = inList('multi_cpu_exempt', id, 'Always Full Speed', 'Optimization never slows this alt down');
  const win = h('select', { class: 'in', 'aria-label': 'Window for ' + a.name }, h('option', { value: 1, text: 'Window 1' }), h('option', { value: 2, text: 'Window 2' }));
  win.addEventListener('change', () => api.do('alt_window', { user_id: id, window: +win.value }).catch(bad));
  const winRow = row('Background Window', 'Window 1 or 2. Changes when Start is pressed again', win);
  const last = act('', async x => {
    const on = await api.do('launch_last_once', { user_id: id });
    toast(on ? `${x.name} opens last next time` : `${x.name} opens in its normal place`, 'good');
  });
  const test = button('Test', 'win_afk_test', { args: { user_id: id }, title: 'Runs the action once now' });
  const move = by => act(by === 'first' ? 'Move to top' : by < 0 ? 'Move up' : 'Move down', () => api.do('alt_move', { user_id: id, by }));
  const o = h('div', {},
    buttons(openB, restart, close, hide, act('Open in a browser', openBrowser), act('Remove', removeAlt, { kind: 'b2 danger' })), info,
    serverRow, lists,
    row('Anti-AFK', 'Stops Roblox kicking it for being idle', pick(AFK, 'Anti-AFK', 'action'), test),
    winRow,
    fold('More Options', 'Opening order, notes, Anti-AFK',
      row('Opening Order', 'Opens from the top of the list down', h('div', { class: 'btns wrap' }, move('first'), move(-1), move(1), last)),
      row('Always Open', 'Opens even when the open limit is reached', free), full,
      field('Note', 'Only you see this', 'note'), field('Group', 'Groups alts for Search. Shows with 8 or more alts', 'group'),
      row('Title Screen Anti-AFK', 'Used before the alt is in the game', pick(AFK_MENU, 'Anti-AFK on the title screen', 'menu')),
      row('Key Press Length', 'Milliseconds each key is held. 1000 = 1 second', hold),
      row('Mix Actions', 'Jumps, walks and zooms in turn, not one action', turns)));
  o._fill = x => {
    openB.hidden = x.running;
    restart.hidden = close.hidden = hide.hidden = !x.running;
    hide.textContent = x.hidden ? 'Show window' : 'Hide window';
    last.textContent = x.last_once ? 'Undo open last' : 'Open last next time';
    serverSays.textContent = x.link ? 'Its own private server' : 'Same server as the main account';
    test.hidden = !!S.live.acc_there;
    winRow.hidden = !S.live.acc_windows;
    if (document.activeElement !== win) win.value = x.window;
    if (document.activeElement !== free) free.checked = x.exempt;
    [...lists, full].forEach(r => r._fill());
    const say = [x.last && `Last reopened at ${x.last}`, !x.active ? 'Has not joined a server yet' : x.running ? 'In a server now' : `Last in a server ${ago(x.active)}`,
      x.running && `Anti-AFK ${x.afk ? ago(x.afk) : 'not needed yet'}`, x.server && `Server ID ${x.server}`].filter(Boolean).join(' · ');
    if (info.textContent !== say) info.textContent = say;
  };
  return o;
}

// ------------------------------------------------------------------ the list
async function bulk(action, said, question) {
  const ids = shown().map(a => a.id).filter(i => picked.has(i));       // never one that is out of sight
  if (!ids.length) { toast('Tick at least one alt first', 'bad', 4000); return; }
  if (question && !await ask(question[0], question[1](ids.length, ids.map(i => rowOf(i).name).join(', ')), question[2])) return;
  await api.do(action, { ids });
  toast(said(ids.length), 'good');
}

function bulkBar() {
  const all = button('All', () => {
    const ids = shown().map(a => a.id), every = ids.length && ids.every(i => picked.has(i));
    ids.forEach(i => every ? picked.delete(i) : picked.add(i));
    page.tick(S);
  });
  el.count = h('span', { class: 'hp', role: 'status' });
  return h('div', { class: 'bulk', hidden: true }, buttons(el.count, all,
    button('Open', () => bulk('admin_start', n => `Opening ${plural(n, 'alt')}`)),
    button('Restart', () => bulk('admin_restart', n => `Restarting ${plural(n, 'alt')}`, ['Restart alts', n => `Close and open ${plural(n, 'alt')} again?`, 'Restart'])),
    button('Close', () => bulk('admin_close', n => `Closed ${plural(n, 'alt')}`)),
    button('Hide', () => bulk('admin_hide', n => `${plural(n, 'window')} hidden, still running`)),
    button('Show', () => bulk('admin_show', n => `${plural(n, 'window')} shown`)),
    button('Turn on', () => bulk('admin_enable', n => `${plural(n, 'alt')} turned on`)),
    button('Turn off', () => bulk('admin_disable', n => `${plural(n, 'alt')} turned off and closed`)),
    button('Try again', () => bulk('admin_clear', n => `Trying ${plural(n, 'alt')} again`)),
    button('Remove', () => bulk('admin_delete', n => { picked.clear(); return `Removed ${plural(n, 'alt')}`; },
      ['Remove alts', (n, who) => `Remove ${plural(n, 'alt')}: ${who}? Sign in again to add them back. MMacro makes a backup first.`, 'Remove']))));
}

function shown() {
  const q = el.q.hidden ? '' : el.q.value.trim().toLowerCase();
  const rows = rowsNow().filter(a => !onlyBad || a.tone === 'bad');
  return q ? rows.filter(a => [a.name, a.id, a.say, a.biome, a.group, a.note].some(x => String(x || '').toLowerCase().includes(q))) : rows;
}

function listCard() {
  el.add = addPanel();
  el.list = h('div', { class: 'accts' });
  el.bulk = bulkBar();
  el.q = plain('Search alts', '', { width: 160 });
  el.q.placeholder = 'Search';
  el.q.addEventListener('input', () => page.tick(S));
  el.pick = button('Select', () => { picking = !picking; picked.clear(); page.tick(S); });
  el.pause = button('Pause', async () => {
    const on = !S.live.acc_paused;
    await api.do('launch_pause', { on });
    toast(on ? 'Paused: open alts stay open. No more open until Resume' : 'Alts resumed', 'good');
  });
  el.closeAll = button('Close alts', async () => {
    const ids = rowsNow().filter(a => a.running).map(a => a.id);
    if (ids.length > 1 && !await ask('Close alts', `Close ${plural(ids.length, 'alt')}? They stay closed until Start is pressed again.`, 'Close')) return;
    await api.do('admin_close', { ids });
    toast(`Closed ${plural(ids.length, 'alt')}. They open again on Start`, 'good');
  });
  el.split = row('Accounts per Window', 'Splits accounts between the two Background windows',
    number('bg_per_window', { width: 64, label: 'Accounts per window' }), button('Split', 'alts_split'));
  const main = h('div', { class: 'acct own' }, h('div', { class: 'acct-top' }, h('span', { class: 'lead', text: 'Main' }),
    h('div', { class: 'who' }, h('span', { class: 'name', text: 'Main Account' }),
      h('span', { class: 'status', text: 'Signed in to Roblox on this PC' })),
    buttons(button('Change server', async () => {
      const link = await modal({ title: 'Private Server', field: { value: '' }, safe: null, buttons: [['Cancel', null], ['Save', true]],
        text: 'Paste a private server link. The main account and every alt without its own server join it' });
      if (typeof link !== 'string' || !link.trim()) return;
      await api.do('background.link', { text: link });
      toast('Link saved. Used the next time Start is pressed', 'good');
    }))));
  return el.card = card({ cls: 'alts-card' },
    el.head = h('div', { class: 'head' }, h('h2', { class: 'h', text: 'Accounts' }),
      buttons(el.q, el.pick, el.pause, el.closeAll, button('Add an alt', () => el.add._open(), { kind: 'b2 yes' }))),
    el.bulk, main, el.list, el.split);
}

// ------------------------------------------------------------------ what they do, how heavy they are
function jobsCard() {
  el.fishSay = h('p', { class: 'hp' });
  el.itemSay = h('p', { class: 'hp' });
  el.seg = segKey('multi_afk_action', 'Anti-AFK action');
  el.fishNeeds = h('p', { class: 'hp warn', text: 'Needs Auto Fishing too. Alts only fish while the main account does' });
  el.merchNeeds = h('p', { class: 'hp warn', text: 'Needs Merchant Detection too, on the Merchants and Eden page' });
  el.mfix = button('Turn on', async () => {
    const on = !S.live.merchant_fix;
    if (on && !await ask('Turn on Missing Merchants Fix?', 'MMacro then sees every merchant visit. Some looks and effects may be missing '
      + 'until it is turned off. Windows asks for permission.', 'Turn on')) return;
    await api.do('merchant_fix', { on });
    toast(`Missing Merchants Fix is ${on ? 'on' : 'off'}. Restart Roblox for it to work`, 'good');
  });
  return card({ title: 'Alt Features' },
    toggle('multi_afk', 'Anti-AFK', 'Moves each alt now and then. Stops Roblox kicking it for idling',
      below('multi_afk', h('div', { class: 'line' }, 'every', number('multi_afk_min', { width: 56, label: 'Minutes between actions' }), 'min', el.seg))),
    toggle('multi_fish', 'Auto Fishing on Alts', 'Alts fish and sell while the main account fishes. For alts with VIP, turn on VIP in Options. '
      + 'Keep their windows at least 600 pixels tall and not minimized. Works from the next Start',
      below('multi_fish', el.fishNeeds, el.fishSay)),
    toggle('multi_sol_sc', 'Auto Strange Controller (SC)', 'Each alt uses one whenever it is ready'),
    toggle('multi_sol_br', 'Auto Biome Randomizer (BR)', 'Each alt uses one whenever it is ready'),
    el.itemRow = h('p', { class: 'hp', text: 'SC and BR are used when the main account is not busy (between catches if it fishes). Never in Biomes to Skip on the Items and Potions page. Each can be turned off for one alt in its Options' }),
    ...p_items.build(),
    el.itemSay,
    toggle('multi_merchants', 'Merchant Notification', 'Discord message when a merchant reaches an alt\'s server', below('multi_merchants', el.merchNeeds)),
    el.mfixRow = row('Missing Merchants Fix', 'Keep on, or only the first merchant visit is noticed', el.mfix));
}

function pcCard() {
  el.load = seg(LOADS, 'Optimization', () => S.live.acc_load, v => api.do('load_set', { level: v }));
  el.loadRow = row('Optimization', ' ', el.load);
  el.stop = segKey('multi_stop', 'Alts After Stop');
  return card({ title: 'PC and Windows' }, el.loadRow,
    row('Max Alts Open', 'Alts open at the same time. More alts need more memory', number('multi_limit', { width: 64, label: 'Max alts open' })),
    row('Alts After Stop', 'If left open, Anti-AFK stops and they can be kicked', el.stop),
    el.tile = row('Arrange Windows', 'Lines up alt windows side by side, big enough to fish', button('Arrange', 'tile_alts')));
}

function alertsCards() {
  el.servers = h('div', { class: 'servers' });
  return [card({ cls: 'pad' }, h('h2', { class: 'h', style: 'margin-top:0', text: 'Account Servers' }), el.servers)];
}

const page = {
  render(root, head) {
    root.classList.add('mm', 'acc');
    el = {};
    el.sum = h('button', { class: 'sum', type: 'button', onclick: () => { onlyBad = !onlyBad; page.tick(S); } });
    head.append(el.sum, h('label', { class: 'grp' }, 'Multi Macro', el.onSw = sw('Multi Macro')));
    el.onSw.addEventListener('change', async () => {
      el.onSw._busy = true;
      try { await api.set('multi_on', el.onSw.checked); } catch (e) { bad(e); }
      el.onSw._busy = false;
    });
    el.setup = setupCard();
    el.off = h('p', { class: 'hp off-note', });
    const w = p_windows.build();
    el.rest = h('div', { class: 'rest' }, jobsCard(), pcCard(),
      h('h2', { class: 'h adv', text: 'Advanced' }),
      fold('Opening and Restarting Alts', 'Waiting times, spare alts, stuck alts, closing on a timer', ...p_launch.build()),
      fold('Alt Windows', 'Place and size of each window', ...w.windows),
      fold('Custom Optimization', 'Set graphics, memory and CPU yourself', ...w.load, ...p_cpu.build()),
      fold('Discord Webhooks for Alts', 'What alts send, and what they find', ...alertsCards(), ...p_hooks.build()),
      fold('Custom Actions', 'Clicks and key presses in alts, on a timer', ...p_actions.build()),
      fold('Roblox Settings', 'FPS limit, saved settings, old log files', ...w.roblox),
      fold('Roblox Website Tools', 'Block players, find or buy private servers', ...p_web.build()),
      fold('Backups and Old Alts', 'Bring back an earlier list, remove alts you do not use', ...p_admin.build()),
      fold('Fix Alts Not Opening', 'Only one Roblox opens, wrong clock, too many windows', ...w.tools));
    root.append(el.setup, el.off, listCard(), el.rest);
  },

  tick(s) {
    const L = s.live, set = s.settings, rows = rowsNow(), on = !!set.multi_on;
    for (const p of PARTS) p.tick(s);
    if (!el.onSw._busy) el.onSw.checked = on;
    const open = rows.filter(a => a.running).length, need = rows.filter(a => a.tone === 'bad').length, use = rows.filter(a => a.on).length;
    el.sum.textContent = !rows.length ? '' : `${open} of ${plural(use, 'alt')} open` + (need ? ` · ${need} need${need > 1 ? '' : 's'} fixing` : '')
      + (L.acc_paused ? ' · paused' : '') + (L.acc_close_in == null ? '' : ` · alts close in ${span(L.acc_close_in)}`);
    el.sum.classList.toggle('bad', !!need);
    if (!need) onlyBad = false;
    el.sum.disabled = !need;
    el.sum.setAttribute('aria-pressed', String(onlyBad));
    el.sum.title = !need ? '' : onlyBad ? 'Show every alt' : 'Show only the alts that need fixing';

    el.s1._done(!!L.link_set);
    el.s2._done(rows.length > 0);
    el.setup.hidden = rows.length > 0 && (!!L.link_set || rows.every(a => a.link));
    const late = L.running && on !== !!L.acc_watched;       // the switch counts at Start
    el.off.hidden = !rows.length || on && !late;
    el.off.textContent = late ? `Press Stop, then Start, to turn Multi Macro ${on ? 'on' : 'off'}`
      : 'Alts will not open. Turn on Multi Macro at the top, then press Start';
    el.rest.hidden = el.card.hidden = el.onSw.parentNode.hidden = !rows.length;
    const home = rows.length ? el.head : el.addFirst;       // the add panel sits in the set up steps until there is an alt
    if (el.add.previousElementSibling !== home) { home.after(el.add); el.add._first(!rows.length); }
    el.add._tick(L);

    for (const id of [...picked]) if (!rowOf(id)) picked.delete(id);
    if (rows.length < 2) picking = false;
    el.pick.hidden = rows.length < 2;
    el.pick.textContent = picking ? 'Done' : 'Select';
    el.q.hidden = rows.length < 8;
    el.bulk.hidden = !picking;
    el.tile.hidden = !!L.acc_there;
    el.pause.hidden = !L.acc_watched && !L.acc_paused;
    el.pause.textContent = L.acc_paused ? 'Resume' : 'Pause';
    el.closeAll.hidden = !open;
    el.split.hidden = !L.acc_windows;
    const list = shown();
    el.count.textContent = `${list.filter(a => picked.has(a.id)).length} picked`;
    enterList(el.list, list.length ? list : [null], a => a ? a.id + '\n' + a.name : 'none', a => a ? altRow(a)
      : h('p', { class: 'empty', text: 'No alt matches the search' }));
    for (const r of el.list.children) {
      const a = list.find(x => x.id + '\n' + x.name === r._key);
      if (a) fill(r, a);
    }

    el.seg._show(set.multi_afk_action);
    el.stop._show(set.multi_stop);
    el.load._show(L.acc_load);
    el.loadRow.querySelector('.hp').textContent = LOAD_SAYS[L.acc_load] || '';
    el.itemRow.hidden = !set.multi_sol_sc && !set.multi_sol_br;
    el.itemSay.hidden = el.itemRow.hidden && !(set.multi_items || []).length;
    el.fishNeeds.hidden = !!set.fish_on;
    el.fishSay.textContent = L.sol_fish || '';
    el.merchNeeds.hidden = !!set.merchant_on;
    el.itemSay.textContent = [L.sol_items && 'Last: ' + L.sol_items, L.sol_due && 'Next: ' + L.sol_due].filter(Boolean).join('. ');
    el.mfixRow.hidden = !set.multi_merchants && !L.merchant_fix;
    el.mfix.textContent = L.merchant_fix ? 'Turn off' : 'Turn on';

    const at = L.acc_servers || [];
    enterList(el.servers, at.length ? at : [null], r => r ? JSON.stringify(r) : '', r => r
      ? h('div', { class: 'srv' }, h('span', { class: 'n id', text: r.server }),
        h('span', { class: 'biome' }, r.biome ? dot(r.colour) : null, r.biome || 'Biome unknown'),
        h('span', { class: 'who', text: [r.accounts, ...r.merchants.map(([n, t]) => `${n} ${t}`)].join('   '), title: r.accounts }))
      : h('p', { class: 'empty', text: 'No account is in a server yet' }));
  },
};
export default page;
