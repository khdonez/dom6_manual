(() => {
  const $ = s => document.querySelector(s), root = document.documentElement;
  const here = location.pathname.split('/').pop() || 'index.html';
  const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

  // theme + mobile menu
  $('#theme').onclick = () => {
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches;
    root.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.theme = root.dataset.theme; } catch (e) {}
  };
  const side = $('#side');
  $('#menu').onclick = () => side.classList.toggle('open');
  side.addEventListener('click', e => { if (e.target.closest('a')) side.classList.remove('open'); });

  // hover previews
  const main = $('main'), PV = new Map(IDX.map(d => [d[2], d]));
  const cut = (s, n) => s.length <= n ? s : s.slice(0, n).replace(/\s\S*$/, '') + ' …';
  const pv = $('#pv'); let timer;
  const hide = () => { clearTimeout(timer); pv.hidden = true; };
  const show = a => {
    let k = a.getAttribute('href') || '';
    if (k[0] === '#') k = here + k;
    const d = PV.get(k); if (!d) return;
    let text = cut(d[5] || d[3], 340);
    if (a.dataset.len) text = text.replace(/\blength \d+/, `$& (${a.dataset.len} for this unit)`);  // big units reach further
    pv.innerHTML = (a.dataset.k ? `<p class="k">${esc(a.textContent)}: ${esc(a.dataset.k)}</p>` : '')
      + `<b>${esc(d[0])}</b><small>${esc(d[1])}</small><div>${esc(text)}</div>`;
    pv.hidden = false;
    const r = a.getBoundingClientRect(), h = pv.offsetHeight;
    pv.style.left = Math.max(8, Math.min(r.left, innerWidth - pv.offsetWidth - 8)) + scrollX + 'px';
    pv.style.top = (r.bottom + h + 12 < innerHeight ? r.bottom + 8 : Math.max(60, r.top - h - 8)) + scrollY + 'px';
  };
  main.addEventListener('mouseover', e => {
    const a = e.target.closest('a'); hide();
    if (a && !a.matches('.anchor,.src')) timer = setTimeout(show, 220, a);
  });
  main.addEventListener('mouseleave', hide);
  main.addEventListener('focusin', e => { if (e.target.matches('a:focus-visible')) show(e.target); });
  main.addEventListener('focusout', hide);
  addEventListener('scroll', hide, {passive: true});

  // sidebar follows the reader
  const links = new Map([...side.querySelectorAll('a[href*="#"]')].filter(a => a.getAttribute('href').startsWith(here + '#'))
    .map(a => [a.getAttribute('href').split('#')[1], a]));
  const heads = [...document.querySelectorAll('h2[id],h3[id]')].filter(h => links.has(h.id));
  let on;
  const spy = () => {
    let cur; for (const h of heads) { if (h.getBoundingClientRect().top < 120) cur = h; else break; }
    const a = cur && links.get(cur.id);
    if (a !== on) {
      on && on.classList.remove('on'); on = a;
      if (a) { a.classList.add('on'); const t = a.offsetTop - side.clientHeight / 2; if (Math.abs(side.scrollTop - t) > side.clientHeight / 3) side.scrollTop = t; }
    }
  };
  if (heads.length) { addEventListener('scroll', spy, {passive: true}); spy(); }

  // sortable tables
  const num = s => { const m = s.replace(/,/g, '').match(/^[+-]?\d+(\.\d+)?/); return m ? +m[0] : null; };
  document.querySelectorAll('thead th:not(.no)').forEach(th => th.onclick = () => {
    const i = th.cellIndex, body = th.closest('table').tBodies[0], was = th.getAttribute('aria-sort');
    const up = th.matches('.n') ? was === 'descending' : was !== 'ascending';  // numbers start with the highest
    th.parentNode.querySelectorAll('th').forEach(x => x.removeAttribute('aria-sort'));
    th.setAttribute('aria-sort', up ? 'ascending' : 'descending');
    const key = r => { const c = r.cells[i], w = c && c.querySelector('[data-w]'); return w ? w.dataset.w : c ? c.textContent.trim() : ''; };
    // creature stats and descriptions stay under the row they belong to
    const groups = [];
    for (const r of body.rows) r.matches('.u,.d') && groups.length ? groups.at(-1).push(r) : groups.push([r]);
    groups.sort(([a], [b]) => {
      const x = key(a), y = key(b), m = num(x), n = num(y);
      return (m !== null && n !== null ? m - n : x.localeCompare(y)) * (up ? 1 : -1);
    }).forEach(g => body.append(...g));
  });

  // unit charts: what a colour means, and the filters on the comparison page
  main.addEventListener('mouseover', e => {
    const c = e.target.closest('[data-l]'), b = c && BELOW[c.dataset.l];
    if (!b || c.title) return;
    const v = c.lastChild.textContent, up = Object.keys(b).map(Number).filter(x => x >= +v);
    c.title = `${c.dataset.l} ${v}: higher than ${up.length ? b[Math.min(...up)] : 100}% of recruitable units`;
  });
  const uf = $('#uf');
  if (uf) {
    const all = [...$('#all').tBodies[0].rows].filter(r => !r.matches('.u')), ua = $('#ua'), ut = $('#ut');
    const plain = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f'’]/g, '').replace(/[^a-z0-9+-]+/g, ' ');
    const has = (list, s) => !s.value || list.split(' ').includes(s.value);
    all.forEach(r => { r.x = ' ' + plain(r.dataset.x); r.more = r.nextElementSibling?.matches('.u') ? r.nextElementSibling : null; });
    const filter = () => {
      const w = plain(uf.value).split(' ').filter(Boolean); let n = 0;
      for (const r of all) {
        const ok = (r.dataset.a === '0' || has(r.dataset.a, ua)) && has(r.dataset.t, ut) && w.every(t => r.x.includes(' ' + t));
        r.hidden = !ok; if (r.more) r.more.hidden = !ok; n += ok;
      }
      $('#uc').textContent = n + ' shown';
    };
    uf.oninput = ua.onchange = ut.onchange = filter; filter();
  }

  // search
  const q = $('#q'), box = $('#results'); let sel = -1;
  const norm = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/['’]/g, '');
  let docs;
  const mark = (s, w) => { let h = esc(s); for (const t of w) h = h.replace(new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')(?![^<]*>)', 'gi'), '<mark>$1</mark>'); return h; };
  const run = () => {
    const s = norm(q.value.trim()), w = s.split(/\s+/).filter(Boolean); sel = -1;
    if (!w.length) { box.hidden = true; return; }
    docs = docs || IDX.map(d => ({d, t: norm(d[0]), x: norm(d[3]), c: norm(d[1])}));
    const hits = [];
    for (const o of docs) {
      let n = o.t === s ? 100 : o.t.startsWith(s) ? 50 : 0, ok = true;
      for (const t of w) {
        if (o.t.includes(t)) n += 20; else if (o.c.includes(t)) n += 6; else if (o.x.includes(t)) n += 1 + Math.min(o.x.split(t).length - 1, 8) / 2; else { ok = false; break; }
      }
      if (o.x.includes(s)) n += 4;
      n -= o.d[2].startsWith('the-origins') ? 15 : 0;  // a nation's data before its history
      n -= o.d[4] === 2 ? 3 : 0;  // unit rosters after rules and spells
      if (ok) hits.push([n, o]);
    }
    hits.sort((a, b) => b[0] - a[0]);
    box.innerHTML = hits.slice(0, 25).map(([, o]) => {
      const at = Math.max(0, Math.min(...w.map(t => { const i = o.x.indexOf(t); return i < 0 ? 1e9 : i; })));
      const from = at > 1e8 ? 0 : Math.max(0, at - 50), snip = (from ? '… ' : '') + o.d[3].slice(from, from + 150);
      return `<a href="${o.d[2]}"><b>${mark(o.d[0], w)}</b> <small>${esc(o.d[1])}</small><br>${mark(snip, w)}</a>`;
    }).join('') || '<p>No matches. Try fewer or shorter words.</p>';
    box.hidden = false;
  };
  q.oninput = run; q.onfocus = run;
  q.onkeydown = e => {
    const a = [...box.querySelectorAll('a')];
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); if (!a.length) return;
      sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + a.length) % a.length;
      a.forEach((x, i) => x.classList.toggle('on', i === sel)); a[sel].scrollIntoView({block: 'nearest'});
    } else if (e.key === 'Enter' && a.length) a[Math.max(sel, 0)].click();
    else if (e.key === 'Escape') { box.hidden = true; q.blur(); }
  };
  box.onclick = e => { if (e.target.closest('a')) box.hidden = true; };
  addEventListener('keydown', e => {
    if (e.key === '/' && !e.metaKey && !e.ctrlKey && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); q.select(); }
  });
  addEventListener('click', e => { if (!e.target.closest('#sb')) box.hidden = true; });
})();
