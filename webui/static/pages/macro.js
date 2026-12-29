// Macro and core settings card. ask() and below() are shared with the Accounts page.
import { h, card, row, toggle, switchEl, text, select, when, sub, button, kbd, roll, swap, api, toast, modal, S, META } from '../app.js';

import background from './background.js';

const LO = 0.4, HI = 4.0;
const MARKS = [[0.4, 'Slowest'], [1.0, ''], [1.4, ''], [4.0, 'Fastest']];
let el = {};

export const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;

export const ask = (title, body, yes = 'OK', no = 'Cancel') =>   // a warning: 3 seconds before it can be agreed to
  modal({ title, text: body, safe: false, buttons: [[no, false], [yes, true]], wait: 3 });

export function below(key, ...kids) {    // a sub(...) block under a row's hint, shown while `key` is on
  const w = when(key, ...kids);
  w.classList.add('sub', 'below');
  return w;
}

function quality() {
  const s = select('clip_quality', { label: 'Clip quality' });
  const box = h('span', {}, s);
  box.addEventListener('change', async e => {     // capture: runs before the select's own commit
    const q = s.value;
    if (!(S.live.clip_big || []).includes(q)) return;
    e.stopPropagation();
    const first = META.settings.clip_quality.choices[0][0];
    const ok = await ask('Clip quality', 'Clips above 1080p use much more memory (up to 2 GB at 4K) and CPU. Can slow down Roblox ' +
      'and MMacro on weaker PCs.\n\nOnly helps if the Roblox window is bigger than 1080p, on ' +
      `a 1440p or 4K screen.\n\nUse ${q}?`, `Use ${q}`, `Keep ${first}`);
    try { s.value = await api.set('clip_quality', ok ? q : first); }
    catch (err) { toast(cap(err.message), 'bad', 5000); s.value = S.settings.clip_quality; }
  }, true);
  return box;
}

function keysBox() {
  el.keys = h('button', { class: 'b2 keys-b', type: 'button', title: 'Click, then press the clip key' });
  el.keys.addEventListener('click', async () => {
    try { await api.do('clip_keys_capture'); } catch (e) { toast(cap(e.message), 'bad', 5000); }
  });
  return el.keys;
}

function speedRow() {
  const r = h('input', { class: 'range', type: 'range', min: LO, max: HI, step: 0.1, 'aria-label': 'PC speed' });
  const out = h('output', { class: 'speed n' });
  const paint = () => {
    r.style.setProperty('--k', (r.value - LO) / (HI - LO));
    roll(out, Number(r.value).toFixed(1) + 'x');
  };
  r.addEventListener('input', paint);
  r.addEventListener('change', async () => {
    el.speedBusy = true;
    try { r.value = await api.set('pc_speed', Number(r.value)); }
    catch (e) { toast(cap(e.message), 'bad', 5000); r.value = S.settings.pc_speed; }
    el.speedBusy = false;
    paint();
  });
  const marks = h('div', { class: 'marks', 'aria-hidden': 'true' }, MARKS.map(([v, l]) =>
    h('span', { class: l ? 'mk named' : 'mk', style: `--at:${(v - LO) / (HI - LO)}`, text: l })));
  el.speed = r;
  el.paint = paint;
  return sub(h('div', { class: 'slide' }, r, marks), out);
}

function profiles() {
  const pick = h('select', { class: 'in', 'aria-label': 'Profile' });
  const fill = list => {
    const was = pick.value;
    pick.replaceChildren(...(list.length ? list.map(n => h('option', { value: n, text: n }))
      : [h('option', { value: '', text: 'No profiles yet' })]));
    if (list.includes(was)) pick.value = was;
  };
  const go = async (act, args) => {
    try { return await api.do(act, args); } catch (e) { toast(cap(e.message), 'bad', 5000); return null; }
  };
  const saveAs = async () => {
    const name = await modal({ title: 'Save profile', text: 'Saves all settings except webhook, private server link, Eden ping, Discord bot, Multi Macro, PC Speed and Background Mode',
      field: { value: pick.value || '' }, buttons: [['Cancel', null], ['Save', true]], safe: null });
    if (!name) return;
    const list = await go('profiles.save', { name });
    if (list) { fill(list); pick.value = name.trim(); toast(`Saved ${name.trim()}`); }
  };
  const load = async () => {
    if (!pick.value) return;
    const got = await go('profiles.load', { name: pick.value });
    if (got) toast(got.skipped.length ? `Loaded ${pick.value}. ${got.skipped.length} old setting${got.skipped.length > 1 ? 's' : ''} could not be loaded`
      : `Loaded ${pick.value}`, got.skipped.length ? 'bad' : '', 4000);
  };
  const del = async () => {
    if (!pick.value || !await ask('Delete profile', `Delete ${pick.value}? Current settings stay the same.`,
      'Delete')) return;
    const list = await go('profiles.delete', { name: pick.value });
    if (list) fill(list);
  };
  go('profiles.names').then(list => list && fill(list));
  const preset = name => button(name, async () => {
    const got = await go('profiles.preset', { name });
    if (got) toast(`Switched to ${name}`);
  });
  return card({ title: 'Profiles', cls: 'wide' },
    row('Quick Setup', 'Idle: only stops idle kicks. ' +
      'Fishing: Auto Fishing. Eden: Eden Detector. Both also turn on Anti-AFK, Auto Reconnect and Merchant Detection',
      sub(h('div', { class: 'line' }, preset('Idle'), preset('Fishing'), preset('Eden')))),
    row('Saved Profiles', 'Named copies of your settings',
      sub(h('div', { class: 'line' }, pick, button('Load', load), button('Save as', saveAs), button('Delete', del)))));
}

export default {
  render(root) {
    root.classList.add('cols', 'mm');
    el.equipHint = h('span', { class: 'note', 'aria-live': 'polite' });

    const stay = card({ title: 'Anti-AFK and Reconnect' },
      toggle('anti_afk', 'Anti-AFK', 'Jumps every 5 minutes so Roblox does not kick for idling'),
      toggle('auto_reconnect', 'Auto Reconnect', 'Rejoins your private server after a disconnect',
        button('Set Play button', 'calibrate', { args: { only: 'play' }, title: 'Only if MMacro misses the Play button' })),
      toggle('rejoin_browser', 'Rejoin Through Browser', 'For when Auto Reconnect can\'t open Roblox'),
      row('Fix Missed Clicks', 'Teaches MMacro where the buttons are. Only if it clicks the wrong place', button('Set buttons', 'calibrate')));

    const auras = card({ title: 'Auras' },
      toggle('equip_on', 'Auto Equip Aura', 'Puts the chosen aura back on after a new roll',
        below('equip_on', h('div', { class: 'line' },
          text('equip_aura', { width: 200, label: 'Aura', placeholder: 'Aura name' }), el.equipHint))),
      toggle('clip_on', 'Clip Rare Auras', 'Saves a video when a rare aura is rolled',
        below('clip_on',
          h('div', { class: 'line' },
            h('span', { class: 'grp' }, 'Rarer than 1 in', text('clip_min', { width: 124, mono: true, label: 'Only clip auras rarer than 1 in' })),
            h('span', { class: 'grp' }, 'Quality', quality())),
          h('div', { class: 'line' },
            h('label', { class: 'grp' }, switchEl('clip_key_on', 'Own Recorder'), 'Own Recorder'), keysBox()),
          h('span', { class: 'note', text: 'MMacro presses this key to save a clip. Click the box, then press the recorder key' })),
        button('Open clips', 'open_folder', { args: { what: 'clips' } })));

    const more = card({ title: 'Speed', cls: 'wide' },
      row('PC Speed', 'Slide left if the PC lags: MMacro moves slower and waits longer. ' +
        '1.0x is normal, 1.4x is fast', speedRow()));

    root.append(background.build(), profiles(), stay, auras, more);
  },

  tick(s) {
    const L = s.live;
    const keys = L.clip_capturing ? 'Press it now…' : s.settings.clip_keys || '';
    if (el.keys._was !== keys) {
      const fill = () => el.keys.replaceChildren(...(L.clip_capturing ? [keys]
        : keys.split('+').map(k => kbd(k.trim()))));
      el.keys._was === undefined ? fill() : swap(el.keys, fill);
      el.keys._was = keys;
    }
    if (el.equipHint.textContent !== (L.equip_hint || '')) el.equipHint.textContent = L.equip_hint || '';
    el.equipHint.classList.toggle('bad', !!L.equip_bad);
    if (!el.speedBusy && !el.speed.matches(':active') && s.settings.pc_speed != null
        && Number(el.speed.value) !== s.settings.pc_speed) {
      el.speed.value = s.settings.pc_speed;
      el.paint();
    } else if (!el.speed._painted) { el.paint(); }
    el.speed._painted = true;
    background.tick(s);
  },
};
