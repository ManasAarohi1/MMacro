// Accounts page, Advanced: alt windows, RAM, Roblox settings, logs, Windows tools.
import { h, card, row, toggle, number, select, button, buttons, modal, api, toast } from '../app.js';
import { ask, below, cap } from './macro.js';

let el = {};
const line = (...kids) => h('div', { class: 'line' }, ...kids);
const bad = e => toast(cap(e.message), 'bad', 5000);

function windowsCard() {
  const save = button('Copy', async () => {
    const g = await api.do('win_save_spot');
    toast(`Saved: ${g.multi_win_w} x ${g.multi_win_h}, ${g.multi_win_x} from the left and ${g.multi_win_y} from the top`, 'good');
  });
  return card({},
    row('Move New Windows', 'Places each new alt window at the spot below',
      select('multi_win_place', { label: 'Place new windows' })),
    row('Position', 'Pixels from the left and top of your screen', line(
      number('multi_win_x', { width: 72, label: 'Left' }), number('multi_win_y', { width: 72, label: 'Top' }))),
    row('Size', 'Width and height in pixels. Smaller is lighter on the PC', line(
      number('multi_win_w', { width: 72, label: 'Width' }), 'x', number('multi_win_h', { width: 72, label: 'Height' }))),
    row('Copy from a Window', 'Uses the position and size of the first alt window', save),
    toggle('multi_win_bare', 'Hide the Title Bar', 'Shows only the game. Windows can be smaller'),
    toggle('multi_one_window', 'One Window per Alt', 'Restarts an alt that opened two game windows'),
    toggle('multi_strap_one', 'Close Extra Launchers', 'Closes extra copies of Bloxstrap or Fishstrap left open'),
    toggle('multi_popups', 'Close Launcher Errors', 'Closes the "Connectivity error" message from Bloxstrap or Fishstrap'));
}

function memoryCard() {
  return card({ title: 'Memory and Graphics' },
      toggle('multi_lowcpu', 'Main Account First', 'Main account gets CPU power before alts'),
      toggle('multi_low', 'Low Graphics', 'Low quality and 30 FPS, main account too. Restart Roblox after'),
      toggle('multi_trim', 'Free Up Memory', 'Takes memory from heavy alts. Skips alts that are fishing'),
    row('Free Up Every', 'Seconds between runs, when Free Up Memory is on', number('multi_trim_s', { width: 72, label: 'Seconds between trims' })),
    row('Only Alts Using More Than', 'Memory in MB. 0 = every alt', number('multi_trim_mb', { width: 80, label: 'Trim above MB' })),
    toggle('multi_ram_cap', 'Memory Limit', 'Most memory per alt. A low limit can slow alts',
      below('multi_ram_cap', line(number('multi_ram_cap_mb', { width: 80, label: 'RAM cap MB' }), 'MB for each alt'))));
}

async function openEditor() {
  if (el.rs.style.display !== 'none') { el.rs.style.display = 'none'; return; }
  let rows;
  try { rows = await api.do('win_rs_read'); } catch (e) { bad(e); return; }
  const changed = {};
  const list = h('div', { style: 'max-height:360px;overflow:auto' }, rows.map(([name, kind, v]) => {
    const input = kind === 'bool'
      ? h('input', { class: 'sw', type: 'checkbox', 'aria-label': name })
      : h('input', { class: 'in n', style: 'width:160px', spellcheck: 'false', 'aria-label': name });
    if (kind === 'bool') input.checked = v === 'true'; else input.value = v;
    input.addEventListener('change', () => { changed[name] = kind === 'bool' ? String(input.checked) : input.value; });
    const r = h('div', { class: 'line', style: 'justify-content:space-between;padding:4px 0' }, h('span', { text: name }), input);
    r._name = name.toLowerCase();
    return r;
  }));
  const find = h('input', { class: 'in', placeholder: 'Find', 'aria-label': 'Find a setting', style: 'width:100%;text-align:left' });
  find.addEventListener('input', () => { for (const r of list.children) r.hidden = !r._name.includes(find.value.toLowerCase()); });
  const save = button('Save changes', async () => {
    if (!Object.keys(changed).length) { toast('Nothing changed'); return; }
    const n = await api.do('win_rs_write', { values: changed });
    for (const k of Object.keys(changed)) delete changed[k];
    toast(`${n} saved. Restart Roblox to use them`, 'good');
  }, { kind: 'b2 yes' });
  el.rs.replaceChildren(find, list, buttons(save));
  el.rs.style.display = 'flex';
}

function settingsCard() {
  el.lock = h('input', { class: 'sw', type: 'checkbox', 'aria-label': 'Lock Roblox settings' });
  el.lock.addEventListener('change', async () => {
    try { await api.do('win_rs_lock', { on: el.lock.checked }); } catch (e) { bad(e); el.lock.checked = !el.lock.checked; }
  });
  el.prof = h('select', { class: 'in', 'aria-label': 'Profile' });
  const name = () => el.prof.value || (toast('Nothing saved yet. Press Save as first', 'bad'), '');
  const prof = (what, n) => api.do('win_rs_profile', { do: what, name: n });
  const saveAs = button('Save as', async () => {
    const n = await modal({ title: 'Save Roblox settings', field: { value: '' }, safe: null,
      text: 'Name for this copy of Roblox settings', buttons: [['Cancel', null], ['Save', true]] });
    if (typeof n === 'string' && n.trim()) { await prof('save', n.trim()); toast(`Saved ${n.trim()}`, 'good'); }
  });
  const apply = button('Apply', async () => {
    const n = name();
    if (n && await ask('Use saved settings', `Use ${n} next time Roblox opens? Close Roblox first, or turn on Lock Settings: an open Roblox can undo this when it closes.`, 'Apply')) {
      await prof('apply', n); toast(`${n} applied`, 'good');
    }
  });
  const del = button('Delete', async () => {
    const n = name();
    if (n && await ask('Delete saved settings', `Delete ${n}?`, 'Delete')) await prof('delete', n);
  });
  el.rs = h('div', { style: 'display:none;flex-direction:column;gap:8px;padding-top:8px' });
  return card({ title: 'Roblox Settings' },
    h('p', { class: 'hp', text: 'Shared by all accounts, main included' }),
    row('FPS Limit', 'Max FPS for every account, from next Start. 20+ is best for fishing. 0 = no limit, else 10 and up',
      number('multi_fps_cap', { width: 64, label: 'FPS limit' })),
    row('Lock Settings', "Roblox can't change them back", el.lock),
    row('Saved Settings', 'Keep copies of Roblox settings and switch between them', line(el.prof, saveAs, apply, del)),
    row('Edit Settings', 'For experts: change any Roblox setting by hand', button('Open', openEditor)),
    el.rs);
}

function logsCard() {
  return card({ title: 'Roblox Log Files' },
    toggle('multi_logs_clean', 'Delete Old Log Files', 'Frees disk space, once an hour while alts run',
      below('multi_logs_clean', line('older than', number('multi_logs_h', { width: 64, label: 'Hours' }), 'hours'))),
    row('Delete Logs Now', 'Deletes the old log files right away', button('Delete', async () => toast(await api.do('win_clean_logs'), 'good'))));
}

function toolsCard() {
  el.multi = h('span', { class: 'hp' });
  const check = button('Check', async () => toast(await api.do('win_multi_check'), 'good'));
  const wait = button('Wait', async () => toast(cap(await api.do('win_multi_fix', { close: false }))), { title: 'Fixes it once every Roblox has closed' });
  const fix = button('Fix', async () => {
    if (await ask('Fix opening several Roblox', 'This closes every Roblox on this PC, main account included. After that, several can open again.', 'Close Roblox'))
      toast(cap(await api.do('win_multi_fix', { close: true })));
  });
  const sync = button('Fix clock', async () => {
    if (await ask('Fix the clock', 'Sets the Windows clock from the internet. Windows may ask for admin permission.', 'Fix clock'))
      toast(cap(await api.do('win_clock_sync')));
  });
  const raise = button('Allow more', async () => {
    if (await ask('Allow more windows', 'This raises a Windows limit so more Roblox windows can open. '
      + 'Windows asks for admin permission, and you need to restart the PC. Undo puts the old value back.', 'Allow more'))
      toast(cap(await api.do('win_heap')), 'good', 5000);
  });
  const undo = button('Undo', async () => {
    if (await ask('Undo', 'This puts the Windows limit back as it was. Windows asks for admin permission, and you need to restart the PC.', 'Undo'))
      toast(cap(await api.do('win_heap', { undo: true })), 'good', 5000);
  });
  return card({ title: 'Fix Alts Not Opening' },
    row('Only One Roblox Opens', 'Check if several can open. Fix closes Roblox. Wait fixes it once Roblox is closed by hand', el.multi, buttons(check, wait, fix)),
    toggle('multi_clock_start', 'Fix the Clock at Start', 'Sets the Windows clock each time alts start. Windows may ask for admin permission'),
    row('Fix the Clock Now', 'Roblox can fail to join if the PC clock is wrong', sync),
    row('Allow More Windows', 'Windows stops at about 15 Roblox windows. Needs admin permission and a PC restart', buttons(raise, undo)));
}

export default {
  build() {
    el = {};
    return { windows: [windowsCard()], load: [memoryCard()], roblox: [settingsCard(), logsCard()], tools: [toolsCard()] };
  },

  tick(s) {
    const L = s.live;
    el.multi.textContent = cap(L.win_multi || 'not checked');
    if (document.activeElement !== el.lock) el.lock.checked = !!L.win_rs_locked;
    const profs = L.win_rs_profiles || [];
    if (el.prof._key !== profs.join('\n')) {
      el.prof._key = profs.join('\n');
      const was = el.prof.value;
      el.prof.replaceChildren(...(profs.length ? profs.map(n => h('option', { value: n, text: n })) : [h('option', { value: '', text: 'None saved' })]));
      if (profs.includes(was)) el.prof.value = was;
    }
  },
};
