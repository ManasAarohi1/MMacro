// Accounts page: Account Manager import (in the Add panel); under Advanced, removing old alts and backups.
import { h, card, row, button, buttons, enterList, api, toast } from '../app.js';
import { ask } from './macro.js';

const el = {};
const FLAGS = [['nolink', 'No server of its own'], ['bad', 'Signed out'], ['off', 'Turned off']];

export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

export function plain(label, value = '', { type = 'text', width = 220 } = {}) {
  const e = h('input', { class: 'in', type, spellcheck: 'false', autocomplete: 'off', 'aria-label': label,
    style: `width:${width}px;text-align:left` });
  e.value = value;
  return e;
}

export function sw(label, on = false) {
  const e = h('input', { class: 'sw', type: 'checkbox', 'aria-label': label });
  e.checked = on;
  return e;
}

export function importForm() {
  const port = plain('Port', '7963', { width: 90 }), group = plain('Group'), pwd = plain('Password', '', { type: 'password' });
  const merge = sw('Keep Current Alts', true), cookies = sw('Update sign-ins'), links = sw('Update servers');
  merge.addEventListener('change', () => { cookies.disabled = links.disabled = !merge.checked; });
  const go = button('Import', async () => {
    if (!merge.checked && !await ask('Replace alts', 'Remove every current alt and add the imported ones? MMacro makes a backup first.', 'Replace')) return;
    await api.do('admin_import', { port: parseInt(port.value, 10) || 0, group: group.value.trim(), password: pwd.value,
      merge: merge.checked, cookies: cookies.checked, links: links.checked });
    pwd.value = '';
    toast('Asking Account Manager…');
  });
  return h('div', {},
    h('p', { class: 'hp', style: 'margin-bottom:12px', text: 'First open the Account Manager settings and turn on "Allow external connections" and "Allow GetCookie"' }),
    row('Port', 'Must match Account Manager. Restart it after a change', port),
    row('Group', 'Empty imports every group', group),
    row('Password', 'Only if set in Account Manager', pwd),
    row('Keep Current Alts', 'Off replaces alts with the imported ones', merge),
    row('Update Sign-ins', 'Existing alts take their sign-in from Account Manager', cookies),
    row('Update Servers', 'Existing alts take their private server link from Account Manager', links),
    buttons(go));
}

function cleanCard() {
  const days = plain('Days', '30', { width: 72 }), useDays = sw('Not opened for', true), never = sw('Include alts never opened');
  const every = sw('Match All Filters');
  const flags = FLAGS.map(([v, l]) => h('button', { class: 'ch', type: 'button', 'aria-pressed': 'false', 'data-v': v, text: l }));
  const found = h('div', { class: 'servers' });
  let ids = [];
  const reset = () => { ids = []; found.replaceChildren(); del.hidden = true; };
  const del = button('Delete', async () => {
    if (!ids.length || !await ask('Delete alts', `Delete ${plural(ids.length, 'alt')}? Sign in again to add them back. MMacro makes a backup first.`, 'Delete')) return;
    const n = await api.do('admin_delete', { ids });
    reset();
    toast(`Deleted ${plural(n, 'alt')}`, 'good');
  });
  del.hidden = true;
  const chips = h('div', { class: 'chips' }, flags);
  chips.addEventListener('click', e => {
    const b = e.target.closest('.ch');
    if (b) { b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true')); reset(); }
  });
  [days, useDays, never, every].forEach(x => x.addEventListener('change', reset));
  const look = button('Find', async () => {
    const got = await api.do('admin_match', { days: parseInt(days.value, 10) || 0, use_days: useDays.checked, never: never.checked,
      all: every.checked, flags: flags.filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.v) });
    ids = got.map(a => a.id);
    found.replaceChildren(...(got.length ? got.map(a => h('div', { class: 'srv two' }, h('span', { class: 'n id', text: a.id }),
      h('span', { class: 'who', text: a.name }))) : [h('p', { class: 'empty', text: 'No alt matches' })]));
    del.hidden = !ids.length;
    del.textContent = `Delete ${ids.length}`;
  });
  return card({ cls: 'pad' }, h('h2', { class: 'h', style: 'margin-top:0', text: 'Remove Old Alts' }),
    row('Not Opened For', 'Finds alts not opened for this many days', h('span', { class: 'line' }, days, ' days '), useDays),
    row('Include Alts Never Opened', '', never),
    row('Alt Status', 'Leave all off to find any alt', chips),
    row('Match All Filters', 'Off: matching one is enough', every),
    buttons(look, del), found);
}

function backupCard() {
  el.backups = h('div', { class: 'servers' });
  return card({ cls: 'pad' }, h('h2', { class: 'h', style: 'margin-top:0', text: 'Backups' }),
    h('p', { class: 'hp', text: 'Saves alts and settings once a day, and before import, remove or restore. '
      + 'Never share a backup: it holds webhooks, bot token and server link. Sign-ins only work on this Windows account' }),
    buttons(button('Back up now', async () => toast('Saved ' + await api.do('admin_backup'), 'good')),
      button('Open folder', 'admin_backups_open')),
    el.backups);
}

function backupRow(name) {
  return h('div', { class: 'srv two', style: 'grid-template-columns:minmax(0, 1fr) auto' },
    h('span', { class: 'who', text: name.replace(/\.zip$/, '') }),
    button('Restore', async () => {
      if (!await ask('Restore backup', `Go back to the alts and settings from ${name}? Only use a backup you made. `
        + 'MMacro backs up what you have now first. Discord bot settings do not change.', 'Restore')) return;
      const skipped = await api.do('admin_restore', { name });
      toast(skipped ? `Restored. ${plural(skipped, 'setting')} could not be restored` : 'Restored', 'good');
    }));
}

export default {
  build() { return [cleanCard(), backupCard()]; },
  tick(s) {
    const names = s.live.acc_backups || [];
    enterList(el.backups, names.length ? names : [null], n => n || '', n => n ? backupRow(n) : h('p', { class: 'empty', text: 'No backup yet' }));
  },
};
