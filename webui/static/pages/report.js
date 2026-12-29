// Report a bug: the player's words plus logs and settings, with links and passwords taken out.
import { h, card, row, sub, api, toast } from '../app.js';

let said;

export default {
  render(root) {
    const wrong = h('textarea', { class: 'in rp-box', rows: 5, maxlength: 4000, 'aria-label': 'Problem',
      placeholder: 'Kept clicking the shop and never sold. Started after about an hour' });
    said = h('p', { class: 'hp rp-said', 'aria-live': 'polite' });
    const send = h('button', { class: 'b1', type: 'button', text: 'Send report', disabled: true, title: 'Needs at least 20 characters' });
    const ready = () => { send.disabled = wrong.value.trim().length < 20; };
    wrong.addEventListener('input', ready);
    send.addEventListener('click', async () => {
      send.disabled = true;
      try {
        const r = await api.do('report.make', { wrong: wrong.value });
        said.textContent = r.text;
        if (r.state !== 'saved') wrong.value = '';
      } catch (e) { toast(e.message, 'bad', 5000); }
      finally { ready(); }
    });
    root.append(card({ cls: 'pad' },
      row('Problem', 'What happened, what should have happened, and when it started', sub(wrong)),
      h('p', { class: 'hp rp-what', text: 'Also sends your MMacro version, screen size, logs and settings. ' +
        'Passwords, webhooks and sign-ins are not sent. Only Manas can read it.' }),
      h('div', { class: 'btns' }, send), said));
  },
  tick(S) {
    const r = S.live.report;
    if (r && r.text && said.textContent !== r.text) said.textContent = r.text;
  },
};
