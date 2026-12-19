// Background mode page: Roblox runs on a hidden desktop, shown in one window.
// Plain words for UI text: no file names, no "session".
import { h, card, row, toggle, select, sub, button, buttons, api, S, text } from '../app.js';
import { below } from './macro.js';

let el = {};

const BAD = 'var(--bad, #e66)';
const PW_HINT = 'Your Microsoft account password, not your PIN (no Microsoft account: your Windows password). MMacro only uses ' +
  'it to open the Roblox window on this PC; Windows keeps it encrypted and it is never sent anywhere.';

function password(which, label) {
  const box = h('input', { class: 'in', type: 'password', autocomplete: 'off', 'aria-label': label, placeholder: 'Password, not PIN',
    style: 'width:180px' });
  const said = h('div', { class: 'hp', 'aria-live': 'polite' });
  const save = async () => {
    try {
      await api.do('background.password', { which, text: box.value });
      box.value = ''; said.style.color = ''; said.textContent = 'Saved.'; check();
    }
    catch (e) { said.style.color = BAD; said.textContent = e.message; }
  };
  box.addEventListener('keydown', e => e.key === 'Enter' && save());
  return [h('span', { class: 'grp' }, box, button('Save', save)), said];
}

let checked = 0;
async function check() {          // what is left before Start works
  checked = Date.now();
  try {
    const got = await api.do('background.check');
    const steps = (S.settings.bg_on ? [] : [{ text: 'Turn on Background mode (the switch at the top).' }]).concat(got.steps);
    const auto = steps.filter(p => p.auto), you = steps.filter(p => !p.auto);
    const list = items => h('ol', { style: 'margin:4px 0 8px 18px;padding:0' }, items.map(p =>
      h('li', { text: p.text }, /private server link/.test(p.text) ? h('div', { style: 'margin-top:4px' }, el.link) : null)));
    const asks = got.password ? [{ text: `Asks once for the password of your Windows account (${got.password}): your Microsoft account password, not your PIN.` }] : [];
    const key = JSON.stringify([steps, asks, S.settings.bg_on]);
    if (key !== el.shown) {                                     // same list: leave it, so typing in its box keeps going
      el.shown = key;
      el.check.replaceChildren(...[
      you.length ? h('div', { text: 'You need to:' }) : null, you.length ? list(you) : null,
      auto.length || asks.length ? h('div', { text: 'When you press Start, MMacro:' }) : null,
      auto.length || asks.length ? list(asks.concat(auto.map(p => ({ text: p.text + ' Windows asks "Allow changes?": click Yes.' })))) : null,
      !you.length ? h('div', { text: S.settings.bg_on ? 'Ready: press Start.' : '' }) : null,
    ].filter(Boolean));
    }
    el.swap.hidden = !S.settings.bg_swap;
    el.moreRow.hidden = el.selfRow.hidden = !got.second;
    el.accountRow.hidden = !got.account;
    if (!got.second) open(false);
    else if (S.settings.bg_second_on || S.settings.bg_swap) open(true);
  }
  catch (e) { el.check.textContent = e.message; }
}

function open(on) {
  el.more.hidden = !on;
  el.moreBtn.textContent = on ? 'Hide' : 'Show';
}

export default {
  build() {
    el.lines = h('div', { class: 'hp', style: 'white-space:pre-line', 'aria-live': 'polite' });
    el.check = h('div', { class: 'hp', 'aria-live': 'polite' });
    el.show = button('Show Roblox window', 'background.show');
    el.link = text('private_server', { placeholder: 'Paste it here', label: 'Private server link' });
    el.swap = toggle('bg_swap', 'Pause RDPWrapKit', 'An older way. Turn this off and Background mode uses RDPWrapKit ' +
      'instead; your RDPWrapKit shortcuts work again');          // shown only while on, so it can be turned off
    el.swap.hidden = true;
    el.more = h('div', { hidden: true }, el.swap,
      toggle('bg_second_on', 'Second account', 'Plays another Roblox account in a second window. It needs a second Windows ' +
        'user on this PC (Settings > Accounts > Other users, not a second Roblox account) with MMacro set up in it. ' +
        'Work or school accounts are not listed. Most people don\'t need this',
        below('bg_second_on', h('div', { class: 'line' },
          select('bg_second', { label: 'The other Windows account' }),
          password('second', 'Windows password of the other account')), h('div', { class: 'hp', text: PW_HINT }),
          toggle('bg_second_multi', 'Multi macro in that window', 'On: the accounts you give that window on the Accounts page ' +
            'play there too. Off: that window plays one account'))));
    el.moreBtn = button('Show', () => open(el.more.hidden));
    check();
    const c = card({ title: 'Background mode', cls: 'wide' },
      toggle('bg_on', 'Background mode', 'MMacro plays Roblox in its own window, so you can use your PC at the same time.',
        below('bg_on', el.lines, buttons(el.show))),
      row('Before you start', 'What is left to do. This list changes as you fix things', sub(el.check)),
      el.accountRow = row('Account', 'The second account of this Mac that plays Roblox',
        select('bg_rdp_user', { label: 'The second account' })),
      el.selfRow = toggle('bg_self', 'Sign in myself', 'On: MMacro keeps no Windows password, and Windows asks you to sign in each time the ' +
        'Roblox window opens (your PIN or face may not be offered there; your password works). Off: Start asks for the password once'),
      row('Window size', 'How big the Roblox window is', select('bg_size', { label: 'Window size' })),
      el.moreRow = row('More options', 'A second account in a second window', el.moreBtn),
      el.more);
    el.accountRow.hidden = true;                                  // check() shows it on a Mac
    c.addEventListener('click', () => setTimeout(check, 400));    // a switch flipped here: the list follows at once
    return c;
  },
  tick(s) {
    const mine = JSON.stringify(Object.entries(s.settings).filter(([k]) => k.startsWith('bg_')));
    if ((mine !== el.was || Date.now() - checked > 5000) && el.check.isConnected) { el.was = mine; check(); }  // a switch here: at once
    const b = s.live.background || {};
    const up = (b.lines || []).some(l => !l.endsWith('window closed'));
    el.show.hidden = !b.on || !up;
    const t = b.on && up ? [...b.lines, b.why || ''].filter(Boolean).join('\n') : (b.on && b.why) || '';
    if (el.lines.textContent !== t) el.lines.textContent = t;
  },
};
