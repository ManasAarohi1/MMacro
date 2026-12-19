// Credits: who made MMacro and who tested it.
import { h, card, api, animate, toast } from '../app.js';

const rise = (node, i) => {
  animate(node, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
    { duration: 320, delay: i * 60, fill: 'backwards' });
  return node;
};

function person(p) {
  const top = h('div', { class: 'cr-top' }, h('span', { class: 'cr-name', text: p.name }),
    p.link ? h('button', { class: 'cr-link', type: 'button', text: p.link, onclick: () => api.do('open_link', { to: 'invite' }).catch(e => toast(e.message, 'bad', 5000)) }) : null);
  return h('div', { class: 'cr-person' },
    p.picture ? h('img', { class: 'cr-pfp', src: p.picture, alt: '', width: 72, height: 72 }) : null,
    h('div', { class: 'cr-text' }, top, p.lines.map((line, i) => h('p', { class: i ? 'cr-aside' : 'cr-what', text: line }))));
}

export default {
  async render(root) {
    const box = card({ cls: 'pad cr' });
    root.append(box);
    let c;
    try { c = await api.do('credits'); } catch (e) { box.append(h('p', { class: 'empty', text: 'Could not load the credits: ' + e.message })); return; }
    box.append(...c.people.map((p, i) => rise(person(p), i)),
      rise(h('div', { class: 'cr-testers' }, h('h2', { class: 'h', text: 'Testers' }),
        h('div', { class: 'cr-tags' }, c.testers.map((t, i) => rise(h('span', { class: 'cr-tag', text: t }), i + 2)))), c.people.length));
  },
};
