// in-page alert/prompt/confirm

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function toast(msg, { undo, action, ms } = {}) {
  document.querySelector('.de-toast')?.remove();
  const t = document.createElement('div'); t.className = 'de-toast'; t.setAttribute('role', 'status');
  t.appendChild(Object.assign(document.createElement('span'), { textContent: msg }));
  const btn = (label, fn) => { const b = document.createElement('button'); b.textContent = label;
    b.onclick = () => { t.remove(); fn(); }; t.appendChild(b); };
  if (action) btn(action.label, action.fn);
  if (undo) btn('Undo', undo);
  document.body.appendChild(t);
  setTimeout(() => t.remove(), ms || (undo || action ? 8000 : 4000));
}

// ask('Link URL', 'https://') -> string | null
// ask({ title, fields: [{ label, value, placeholder }], ok }) -> string[] | null
export function ask(opts, value = '') {
  const o = typeof opts === 'string' ? { title: opts, fields: [{ label: opts, value }], single: true } : opts;
  return sheet(o.title, o.fields.map((f, i) =>
    `<label class="de-field"><span>${esc(f.label)}</span><input data-i="${i}" value="${esc(f.value || '')}" placeholder="${esc(f.placeholder || '')}"></label>`).join(''),
    o.ok || 'OK', false,
    (root) => { const v = [...root.querySelectorAll('input')].map(i => i.value.trim()); return o.single ? (v[0] || null) : v; });
}

// sure('Delete tag "x"?', 'Delete') -> boolean
export function sure(text, ok = 'Delete') {
  return sheet(text, '', ok, true, () => true).then(v => !!v);
}

function sheet(title, body, ok, danger, read) {
  return new Promise((resolve) => {
    const back = document.createElement('div'); back.className = 'de-modal-back de-sheet-back';
    back.innerHTML = `<form class="de-modal de-sheet" role="dialog" aria-modal="true">
      <div class="de-modal-body"><h3>${esc(title)}</h3>${body}
      <div class="de-btn-row"><span style="flex:1"></span><button type="button" class="de-mini" data-x>Cancel</button>
      <button type="submit" class="de-mini ${danger ? 'de-danger' : 'de-primary'}">${esc(ok)}</button></div></div></form>`;
    document.body.appendChild(back);
    const form = back.querySelector('form');
    const done = (v) => { back.remove(); document.removeEventListener('keydown', onKey, true); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); done(null); } };
    document.addEventListener('keydown', onKey, true);
    form.onsubmit = (e) => { e.preventDefault(); done(read(form)); };
    back.querySelector('[data-x]').onclick = () => done(null);
    back.onclick = (e) => { if (e.target === back) done(null); };
    (form.querySelector('input') || form.querySelector('[type=submit]')).focus();
    form.querySelector('input')?.select();
  });
}

// save sel; call result to restore
export function keepSelection() {
  const s = getSelection(); const r = s.rangeCount ? s.getRangeAt(0).cloneRange() : null;
  return () => { if (r) { const t = getSelection(); t.removeAllRanges(); t.addRange(r); } };
}
