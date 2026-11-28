/* Puzzle Victim · a free murder mystery word search every day.
   No libraries, no cookies: progress is kept in this browser (localStorage) and nowhere else.
   Each page carries its own data in <script id="pv-data" type="application/json">:
     mode "today"  home page: the case for the visitor's local date, picked from a few embedded cases
     mode "day"    /case/YYYY-MM-DD/: one case; locked until local midnight of its date
     mode "zero"   /book/: Case Zero from the book, a single chapter */
(() => {
  'use strict';
  const DIRS = { E: [0, 1], S: [1, 0], SE: [1, 1], NE: [-1, 1], W: [0, -1], N: [-1, 0], NW: [-1, -1], SW: [1, -1] };
  const HINT_MS = 15000;
  const STORES = [
    // US: Amazon Attribution tag "Mini sito – caso del giorno – US" (27/11/2026). Other stores: plain links.
    { id: 'us', label: 'Amazon.com', short: 'US', url: 'https://www.amazon.com/dp/B0HNH7VDLL?maas=maas_adg_709D73D773F7E4614F29F5258C37FB84_afap_abs&ref_=aa_maas&tag=maas' },
    { id: 'uk', label: 'Amazon.co.uk', short: 'UK', url: 'https://www.amazon.co.uk/dp/B0HNH7VDLL' },
    { id: 'nl', label: 'Amazon.nl', short: 'NL', url: 'https://www.amazon.nl/dp/B0HNH7VDLL' },
    { id: 'be', label: 'Amazon.com.be', short: 'BE', url: 'https://www.amazon.com.be/dp/B0HNH7VDLL' },
  ];

  // ---------- helpers ----------
  function guessStore() {
    let tz = '', lang = '';
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; lang = (navigator.language || '').toLowerCase(); } catch (e) {}
    if (tz === 'Europe/Brussels' || lang === 'nl-be' || lang === 'fr-be') return 'be';
    if (tz === 'Europe/Amsterdam' || lang.startsWith('nl')) return 'nl';
    if (tz === 'Europe/London' || tz === 'Europe/Dublin' || lang === 'en-gb' || lang === 'en-ie') return 'uk';
    return 'us';
  }
  const store = guessStore();
  const mainStore = STORES.find(x => x.id === store);
  const otherStores = STORES.filter(x => x.id !== store);
  const localISO = d => { const z = n => String(n).padStart(2, '0'); return d.getFullYear() + '-' + z(d.getMonth() + 1) + '-' + z(d.getDate()); };
  const today = localISO(new Date());
  const fmt = ms => { const s = Math.floor(ms / 1000); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const longDate = iso => new Date(iso + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
  const shortDate = iso => new Date(iso + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  const plural = (n, w, ws) => n + ' ' + (n === 1 ? w : (ws || w + 's'));
  const unpack = x => { try { return JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(x), c => c.charCodeAt(0)))); } catch (e) { return {}; } };

  // ---------- storage (functional only: progress on this device) ----------
  const blank = () => ({ ch: {}, crossed: [], solved: false, wrong: 0, spaced: [] });
  const keyOf = date => 'pv-case-' + date;
  function readSave(key) {
    try { const s = JSON.parse(localStorage.getItem(key) || 'null'); return s && s.ch ? Object.assign(blank(), s) : blank(); } catch (e) { return blank(); }
  }
  function writeSave(key, s) { try { localStorage.setItem(key, JSON.stringify(s)); } catch (e) {} }
  const sumMs = (s, chs) => chs.reduce((a, c) => a + ((s.ch[c.id] || {}).ms || 0), 0);
  const sumHints = (s, chs) => chs.reduce((a, c) => a + ((s.ch[c.id] || {}).hints || 0), 0);

  // store links on static pages (book card, book page): the visitor's own Amazon first
  document.querySelectorAll('[data-store-main]').forEach(a => { a.href = mainStore.url; a.textContent = 'Get it on ' + mainStore.label; });
  document.querySelectorAll('[data-store-others]').forEach(p => {
    p.innerHTML = 'Other stores: ' + otherStores.map(o => `<a href="${o.url}" target="_blank" rel="noopener">${o.short}</a>`).join(' · ');
  });

  // archive: progress and today's badge, future cases hidden until local midnight
  document.querySelectorAll('[data-archive] li[data-date]').forEach(li => {
    const date = li.dataset.date;
    if (date > today) { li.hidden = true; return; }
    const s = readSave(keyOf(date)), n = Object.values(s.ch).filter(c => c.done).length;
    const el = li.querySelector('[data-status]');
    if (!el) return;
    if (s.solved) { el.className = 's solved'; el.textContent = 'Solved · ' + fmt(Object.values(s.ch).reduce((a, c) => a + (c.ms || 0), 0)); }
    else if (n) { el.className = 's part'; el.textContent = n + ' of 3 chapters'; }
    else if (date === today) { el.className = 's today'; el.textContent = 'Today'; }
  });

  const root = document.getElementById('app');
  const dataEl = document.getElementById('pv-data');
  if (!root || !dataEl) return;
  let DATA;
  try { DATA = JSON.parse(dataEl.textContent); } catch (e) { return; }
  const MODE = DATA.mode;
  const INDEX = DATA.index || [];

  let day = null, chs = [], chap = null, saved = null, saveKey = '', sol = {};
  let timer = null, runStart = 0, drag = null, tapStart = null, cursor = null;

  const save = () => writeSave(saveKey, saved);
  let rules = null;
  try { rules = localStorage.getItem('pv-rules'); } catch (e) {}
  function setRules(v) { rules = v; try { localStorage.setItem('pv-rules', v); } catch (e) {} }
  const cs = id => saved.ch[id] || (saved.ch[id] = { found: [], ms: 0, hints: 0, done: false });
  const chapter = id => chs.find(c => c.id === id);
  const shareUrl = () => location.origin + (MODE === 'zero' ? '/book/' : '/case/' + day.date + '/');

  // ---------- start ----------
  function start() {
    if (MODE === 'zero') return open(DATA.case);
    if (MODE === 'day') return DATA.case.date > today ? renderLocked(DATA.case) : open(DATA.case);
    const avail = INDEX.filter(d => d.date <= today);
    const pick = (avail.length ? avail[avail.length - 1] : INDEX[0] || {}).date;
    if (DATA.cases && DATA.cases[pick]) return open(DATA.cases[pick]);
    fetch('/puzzles/' + pick + '.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(open)
      .catch(() => { root.innerHTML = '<p class="err">Today\'s case didn\'t load. Check your connection and reload the page, or pick a case from <a href="/cases/">all cases</a>.</p>'; });
  }
  function open(c) {
    day = c; chs = c.chapters; sol = unpack(c.x);
    saveKey = MODE === 'zero' ? 'pv-case-zero' : keyOf(c.date);
    saved = readSave(saveKey);
    const first = chs.find(x => !cs(x.id).done);
    chap = first ? first.id : chs[chs.length - 1].id;
    render(true);
  }

  // ---------- locked: a case page opened before its local midnight ----------
  function renderLocked(c) {
    const at = new Date(c.date + 'T00:00:00');
    root.innerHTML = `<section class="locked">
      <p class="eyebrow">Daily #${c.number} · ${esc(longDate(c.date))}</p>
      <h1 class="title">This case opens at midnight</h1>
      <p>It isn't ${esc(new Date(c.date + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'long' }))} where you are yet. Case #${c.number} unlocks at midnight, your time.</p>
      <p class="countdown" id="cd" aria-live="off"></p>
      <p class="row"><a class="btn solid" href="/">Play today's case</a> <a class="btn" href="/cases/">All cases</a></p>
    </section>`;
    const el = root.querySelector('#cd');
    const tick = () => {
      const ms = at - Date.now();
      if (ms <= 0) { location.reload(); return; }
      const s = Math.floor(ms / 1000), z = n => String(n).padStart(2, '0');
      el.textContent = z(Math.floor(s / 3600)) + ':' + z(Math.floor(s / 60) % 60) + ':' + z(s % 60);
    };
    tick(); setInterval(tick, 1000);
  }

  // ---------- geometry ----------
  function cellsOf(w) { const [dr, dc] = DIRS[w.d]; return Array.from({ length: w.k.length }, (_, i) => [w.r + dr * i, w.c + dc * i]); }
  const endOf = w => cellsOf(w)[w.k.length - 1];
  function snap(a, b, n) {
    const dr = b[0] - a[0], dc = b[1] - a[1];
    if (!dr && !dc) return a;
    const k = Math.round(Math.atan2(dr, dc) / (Math.PI / 4));
    const y = Math.round(Math.sin(k * Math.PI / 4)), x = Math.round(Math.cos(k * Math.PI / 4));
    let len = Math.max(0, Math.round((dr * y + dc * x) / (x * x + y * y)));
    while (len > 0 && !(a[0] + y * len >= 0 && a[0] + y * len < n && a[1] + x * len >= 0 && a[1] + x * len < n)) len--;
    return [a[0] + y * len, a[1] + x * len];
  }
  const aligned = (a, b) => { const dr = b[0] - a[0], dc = b[1] - a[1]; return (dr || dc) && (!dr || !dc || Math.abs(dr) === Math.abs(dc)); };

  // ---------- the case view ----------
  function head() {
    if (MODE === 'zero') {
      return `<section class="casehead">
        <p class="eyebrow">From the book · ${esc(day.when || '')}</p>
        <h2 class="title">${esc(day.title)}</h2>
        ${day.story.map(p => `<p>${esc(p)}</p>`).join('')}
        ${rulesBox()}
      </section>`;
    }
    const i = INDEX.findIndex(d => d.date === day.date);
    const prev = i > 0 ? INDEX[i - 1] : null;
    const next = i >= 0 && INDEX[i + 1] && INDEX[i + 1].date <= today ? INDEX[i + 1] : null;
    const isToday = day.date === today;
    const h = MODE === 'today'
      ? `<h1 class="eyebrow">Today's murder mystery word search · ${esc(day.theme)}</h1><h2 class="title">${esc(day.title)}</h2>`
      : `<p class="eyebrow">${isToday ? 'Today\'s case' : 'Murder mystery word search'} · ${esc(day.theme)}</p><h1 class="title">${esc(day.title)}</h1>`;
    return `<nav class="daynav" aria-label="Choose a day">
        <a class="iconbtn" href="${prev ? '/case/' + prev.date + '/' : '#'}" aria-label="Previous case" ${prev ? '' : 'aria-disabled="true"'}>‹</a>
        <span class="when" title="${esc(longDate(day.date))}">Daily #${day.number} · ${esc(shortDate(day.date))}</span>
        <a class="iconbtn" href="${next ? '/case/' + next.date + '/' : '#'}" aria-label="Next case" ${next ? '' : 'aria-disabled="true" title="The next case opens at midnight"'}>›</a>
        <a class="all" href="/cases/">All cases</a>
      </nav>
      <section class="casehead">${h}<p>${esc(day.story)}</p>${rulesBox()}</section>`;
  }
  function rulesBox() {
    const one = chs.length === 1;
    return `<details class="rules${rules ? '' : ' blink'}"${rules === 'open' ? ' open' : ''} id="rules">
      <summary>How to solve it</summary>
      <ol>
        <li>${one ? 'Find the words in the grid.' : 'Play the three chapters. Each one is a word search.'}</li>
        <li>One word on ${one ? 'the' : 'each'} list is not in the grid. It's part of the story.</li>
        <li>The leftover letters, read row by row, give you a clue about the culprit's name.</li>
        <li>Use the ${one ? 'clue' : 'clues'} to cross out suspects until only one name is left.</li>
      </ol>
    </details>`;
  }

  function render(first) {
    stopClock();
    const c = chapter(chap), s = cs(chap), n = c.size;
    const placed = c.words.filter(w => !w.m);
    root.innerHTML = `${head()}
      ${chs.length > 1 ? `<div class="tabs" role="tablist" aria-label="Chapters">
        ${chs.map((x, k) => `<button class="tab" type="button" role="tab" id="tab-${x.id}" data-ch="${x.id}" aria-selected="${x.id === chap}"><b>${k + 1}. ${esc(x.label)}${cs(x.id).done ? '<span class="done" aria-label="solved">✓</span>' : ''}</b><span>${esc(x.place)}<i class="sz" style="font-style:normal"> · ${x.size}×${x.size}</i></span></button>`).join('')}
      </div>` : ''}
      <p class="howto">Drag across a word, or tap its first letter and then its last. Words run ${esc(c.howto)}.</p>
      <div class="main">
        <div class="boardbox">
          <div class="board${first ? ' enter' : ''}" id="board" style="--n:${n}" tabindex="0" role="application" aria-roledescription="word search grid"
            aria-label="Word search grid, ${n} by ${n}. With a keyboard: arrow keys move, Enter marks the first and then the last letter of a word.">
            <svg class="marks" id="marks" viewBox="0 0 ${n} ${n}" preserveAspectRatio="none" aria-hidden="true"></svg>
            <div class="cells" id="cells" style="grid-template-columns:repeat(${n},1fr);grid-template-rows:repeat(${n},1fr)" aria-hidden="true">
              ${c.grid.map((row, r) => [...row].map((ch, k) => `<span class="cell" data-r="${r}" data-c="${k}">${ch}</span>`).join('')).join('')}
            </div>
          </div>
          <div class="bar">
            <span class="clock" id="clock" aria-label="Time">${fmt(s.ms)}</span>
            <span class="count" id="count"></span>
            <button class="btn" id="hint" type="button">Hint <small>+15 s</small></button>
          </div>
          <p class="status" id="status" role="status" aria-live="polite"></p>
        </div>
        <div class="side">
          <div class="card">
            <p class="eyebrow">${esc(c.place)} · find ${placed.length} words</p>
            <ul class="words" id="words">${c.words.map(w => `<li data-k="${w.k}"><span class="wt">${esc(w.w)}</span></li>`).join('')}</ul>
            <p class="small" style="margin-top:10px">One more word on this list is not in the grid.</p>
          </div>
          <div id="notes"></div>
          <div class="card">
            <p class="eyebrow">Suspects · tap a name to cross it out</p>
            <ul class="suspects" id="suspects">${day.suspects.map(p => `<li><button type="button" data-name="${esc(p.name)}" aria-pressed="${saved.crossed.includes(p.name)}"><b>${esc(p.name)}</b>${p.role ? `<span>${esc(p.role)}</span>` : ''}</button></li>`).join('')}</ul>
          </div>
          <div id="verdict"></div>
          ${MODE === 'zero' ? '' : bookCard()}
        </div>
      </div>`;

    root.querySelectorAll('.tab').forEach(b => b.addEventListener('click', () => { chap = b.dataset.ch; cursor = null; tapStart = null; render(true); }));
    root.querySelector('#hint').addEventListener('click', hint);
    const det = root.querySelector('#rules');
    // saved on click (synchronous: survives an immediate reload or navigation); toggle is the safety net
    det.querySelector('summary').addEventListener('click', () => { setRules(det.open ? 'closed' : 'open'); det.classList.remove('blink'); });
    det.addEventListener('toggle', () => { setRules(det.open ? 'open' : 'closed'); det.classList.remove('blink'); });
    root.querySelectorAll('#suspects button').forEach(b => b.addEventListener('click', () => cross(b)));
    bindBoard();
    paint();
    renderNotes();
    renderVerdict();
  }

  function bookCard() {
    return `<div class="card"><div class="book">
      <a href="/book/"><img src="/img/cover.jpg" alt="Cover of No One by That Name" width="96" height="144" loading="lazy"></a>
      <div>
        <p class="series">Puzzle Victim · Book 1</p>
        <h2>No One by That Name</h2>
        <p>120 cases like this one, 12 murders, one long mystery. Find the words, eliminate the suspects, name the killer.</p>
        <a class="btn pink" href="${mainStore.url}" target="_blank" rel="noopener">Get it on ${mainStore.label}</a>
        <p class="stores">Other stores: ${otherStores.map(o => `<a href="${o.url}" target="_blank" rel="noopener">${o.short}</a>`).join(' · ')} · <a href="/book/">About the book</a></p>
      </div></div></div>`;
  }

  // ---------- drawing ----------
  const HL = ['var(--hl-1)', 'var(--hl-2)', 'var(--hl-3)'];
  function line(a, b, color, cls) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    el.setAttribute('x1', a[1] + .5); el.setAttribute('y1', a[0] + .5); el.setAttribute('x2', b[1] + .5); el.setAttribute('y2', b[0] + .5);
    el.setAttribute('stroke-width', .74);
    if (cls === 'draw') el.setAttribute('pathLength', 1);
    if (color) el.style.stroke = color;
    if (cls) el.setAttribute('class', cls);
    return el;
  }
  const cellEl = (r, c) => root.querySelector(`.cell[data-r="${r}"][data-c="${c}"]`);
  function paint(just) {
    const c = chapter(chap), s = cs(chap), svg = root.querySelector('#marks');
    svg.innerHTML = '';
    const placed = c.words.filter(w => !w.m);
    placed.forEach((w, i) => {
      const li = root.querySelector(`#words li[data-k="${w.k}"]`);
      if (s.found.includes(w.k)) {
        svg.appendChild(line([w.r, w.c], endOf(w), HL[i % 3], w.k === just ? 'draw' : null));
        li.className = 'found c' + (i % 3 + 1) + (w.k === just ? ' just' : '');
        if (w.k === just) cellsOf(w).forEach(([r, k], j) => fx(cellEl(r, k), 'pop', 800, j * 35));
      } else li.className = '';
    });
    root.querySelector('#count').textContent = `${s.found.length} of ${placed.length} found`;
    if (just) fx(root.querySelector('#count'), 'bump', 400);
    root.querySelector('#clock').textContent = fmt(s.ms);
    const all = s.found.length === placed.length;
    root.querySelector('#hint').hidden = all;
    if (all) chapterDone();
  }

  // ---------- clock ----------
  function startClock() {
    if (timer || cs(chap).done) return;
    runStart = Date.now() - cs(chap).ms;
    timer = setInterval(() => { cs(chap).ms = Date.now() - runStart; const el = root.querySelector('#clock'); if (el) el.textContent = fmt(cs(chap).ms); }, 500);
  }
  function stopClock() { if (timer) { clearInterval(timer); timer = null; save(); } }

  // ---------- input: drag, tap first and last letter, or keyboard ----------
  function bindBoard() {
    const board = root.querySelector('#board'), cells = root.querySelector('#cells'), svg = root.querySelector('#marks');
    const n = chapter(chap).size;
    let temp = null;
    const at = e => {
      const r = cells.getBoundingClientRect();
      return [Math.min(n - 1, Math.max(0, Math.floor((e.clientY - r.top) / (r.height / n)))),
              Math.min(n - 1, Math.max(0, Math.floor((e.clientX - r.left) / (r.width / n))))];
    };
    board.addEventListener('pointerdown', e => {
      if (cs(chap).done || (e.pointerType === 'mouse' && e.button !== 0)) return;
      e.preventDefault(); board.setPointerCapture(e.pointerId);
      drag = { a: at(e), moved: false }; startClock();
    });
    board.addEventListener('pointermove', e => {
      if (!drag) return;
      const b = snap(drag.a, at(e), n);
      if (b[0] !== drag.a[0] || b[1] !== drag.a[1]) drag.moved = true;
      if (!drag.moved) return;
      if (temp) temp.remove();
      unmarkStart(); temp = line(drag.a, b, null, 'sel'); svg.appendChild(temp); drag.b = b;
    });
    board.addEventListener('pointerup', () => {
      if (!drag) return;
      const d = drag; drag = null;
      if (d.moved) { missFx(temp, attempt(d.a, d.b)); temp = null; tapStart = null; return; }
      tap(d.a);
    });
    board.addEventListener('pointercancel', () => { drag = null; if (temp) { temp.remove(); temp = null; } });
    board.addEventListener('keydown', e => {
      if (cs(chap).done) return;
      const mv = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
      if (mv) {
        e.preventDefault();
        cursor = cursor ? [Math.min(n - 1, Math.max(0, cursor[0] + mv[0])), Math.min(n - 1, Math.max(0, cursor[1] + mv[1]))] : [0, 0];
        showCursor();
      } else if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        if (!cursor) { cursor = [0, 0]; showCursor(); return; }
        startClock(); tap(cursor);
      } else if (e.key === 'Escape') { tapStart = null; unmarkStart(); }
    });
    board.addEventListener('blur', () => root.querySelectorAll('.cell.cursor').forEach(x => x.classList.remove('cursor')));
    board.addEventListener('focus', () => { if (cursor) showCursor(); });
  }
  function tap(cell) {
    const svg = root.querySelector('#marks');
    if (!tapStart) { tapStart = cell; markStart(cell); return; }
    if (tapStart[0] === cell[0] && tapStart[1] === cell[1]) { tapStart = null; unmarkStart(); return; }
    if (aligned(tapStart, cell)) { const t = line(tapStart, cell, null, 'sel'); svg.appendChild(t); missFx(t, attempt(tapStart, cell)); tapStart = null; unmarkStart(); }
    else { unmarkStart(); tapStart = cell; markStart(cell); }
  }
  function showCursor() {
    root.querySelectorAll('.cell.cursor').forEach(x => x.classList.remove('cursor'));
    const el = cellEl(cursor[0], cursor[1]); if (el) el.classList.add('cursor');
  }
  function missFx(el, ok) { if (!el) return; if (ok) el.remove(); else { el.classList.add('miss'); setTimeout(() => el.remove(), 380); } }
  function markStart(c) { const el = cellEl(c[0], c[1]); if (el) el.classList.add('start'); }
  function unmarkStart() { root.querySelectorAll('.cell.start').forEach(x => x.classList.remove('start')); }

  function attempt(a, b) {
    const c = chapter(chap), s = cs(chap);
    const same = (p, q) => p[0] === q[0] && p[1] === q[1];
    const w = c.words.find(w => !w.m && !s.found.includes(w.k) &&
      ((same([w.r, w.c], a) && same(endOf(w), b)) || (same([w.r, w.c], b) && same(endOf(w), a))));
    if (!w) return false;
    s.found.push(w.k); save(); say(''); paint(w.k);
    return true;
  }

  function hint() {
    const c = chapter(chap), s = cs(chap);
    const left = c.words.filter(w => !w.m && !s.found.includes(w.k));
    if (!left.length) return;
    const w = left[Math.floor(Math.random() * left.length)];
    s.hints++; s.ms += HINT_MS;
    if (timer) runStart -= HINT_MS; else startClock();
    root.querySelector('#clock').textContent = fmt(s.ms);
    save();
    fx(root.querySelector('#clock'), 'minus', 750);
    const fl = document.createElement('span'); fl.className = 'float'; fl.textContent = '+15 s'; fl.setAttribute('aria-hidden', 'true');
    root.querySelector('.bar').appendChild(fl); setTimeout(() => fl.remove(), 1100);
    fx(cellEl(w.r, w.c), 'flash', 2500);
    say(`+15 s · ${w.w.toUpperCase()} starts at the flashing letter.`);
  }

  // ---------- chapter solved: missing word + leftover letters ----------
  function chapterDone() {
    stopClock();
    const c = chapter(chap), s = cs(chap);
    const first = !s.done;
    s.done = true; save();
    root.querySelector('#board').classList.add('reading');
    root.querySelectorAll('.cell.cursor').forEach(x => x.classList.remove('cursor'));
    const step = Math.min(45, 1100 / Math.max(1, c.leftover.length));
    c.leftover.forEach(([r, k], i) => {
      const el = cellEl(r, k);
      el.classList.add('left');
      if (first) { el.style.setProperty('--d', Math.round(450 + i * step) + 'ms'); el.classList.add('reveal'); }
    });
    const miss = c.words.find(w => w.m);
    root.querySelector(`#words li[data-k="${miss.k}"]`).className = first ? 'absent just' : 'absent';
    const t = root.querySelector('#tab-' + chap + ' b');
    if (t && !t.querySelector('.done')) t.insertAdjacentHTML('beforeend', `<span class="done${first ? ' pop' : ''}" aria-label="solved">✓</span>`);
    renderNotes(first ? chap : null);
    renderVerdict();
    if (first) {
      const nextCh = chs.find(x => !cs(x.id).done);
      say(nextCh ? `Solved. Read the yellow letters, then play ${nextCh.label}.` : chs.length > 1 ? 'All three chapters solved. Cross out the suspects.' : 'Solved. Read the yellow letters, then cross out the suspects.');
    }
  }

  function renderNotes(just, spacedNow) {
    const box = root.querySelector('#notes');
    if (!chs.some(x => cs(x.id).done)) { box.innerHTML = ''; return; }
    box.innerHTML = `<div class="card"><p class="eyebrow">Case notes</p><ul class="notes">${chs.map((x, k) => {
      const label = chs.length > 1 ? `Chapter ${k + 1} · ${esc(x.place)}` : esc(x.place);
      if (!cs(x.id).done) return `<li><span class="ch">${label}</span><br><span class="small">Not solved yet.</span></li>`;
      const raw = x.leftover.map(([r, q]) => x.grid[r][q]).join('');
      const spaced = saved.spaced.includes(x.id);
      return `<li class="got${x.id === just ? ' enter' : ''}"><span class="ch">${label}</span><br>
        Not in the grid: <span class="miss">${esc(x.missing)}</span>
        <span class="letters${x.id === spacedNow ? ' enter' : ''}">${spaced ? esc(x.message) : raw}</span>
        ${spaced ? '' : `<button class="linkbtn" type="button" data-space="${x.id}">Add the spaces for me</button>`}</li>`;
    }).join('')}</ul></div>`;
    box.querySelectorAll('[data-space]').forEach(b => b.addEventListener('click', () => {
      saved.spaced = [...saved.spaced, b.dataset.space]; save(); renderNotes(null, b.dataset.space);
    }));
  }

  // ---------- suspects: cross out until one is left ----------
  function cross(b) {
    if (saved.solved) return;
    const name = b.dataset.name;
    const on = saved.crossed.includes(name);
    saved.crossed = on ? saved.crossed.filter(x => x !== name) : [...saved.crossed, name];
    b.setAttribute('aria-pressed', String(!on));
    save();
    renderVerdict(true);
  }
  function renderVerdict(fromCross) {
    const box = root.querySelector('#verdict');
    root.querySelectorAll('#suspects button').forEach(x => x.classList.remove('last'));
    const left = day.suspects.map(p => p.name).filter(n => !saved.crossed.includes(n));
    const done = chs.every(x => cs(x.id).done);
    if (saved.solved) return closed(box);
    if (left.length !== 1) { box.innerHTML = ''; return; }
    const lastBtn = [...root.querySelectorAll('#suspects button')].find(x => x.dataset.name === left[0]);
    if (lastBtn) { lastBtn.classList.add('last'); if (fromCross) fx(lastBtn, 'pulse', 1900); }
    if (!done) {
      box.innerHTML = `<div class="card verdict${fromCross ? ' enter' : ''}"><p>Only <b>${esc(left[0])}</b> is left. Solve ${chs.length > 1 ? 'all three chapters' : 'the grid'} to close the case.</p></div>`;
      return;
    }
    if (left[0] === sol.culprit) {
      saved.solved = true; save();
      closed(box, fromCross);
      if (fromCross) box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      if (fromCross) { saved.wrong++; save(); }
      box.innerHTML = `<div class="card verdict${fromCross ? ' shake' : ''}"><p class="note-bad">${esc(left[0])} didn't do it.</p><p>One of your crossed-out names doesn't match the clues. Check your case notes and try again.</p></div>`;
    }
  }
  function closed(box, anim) {
    const ms = sumMs(saved, chs), hints = sumHints(saved, chs);
    const canShare = !!navigator.share && matchMedia('(pointer: coarse)').matches;
    box.innerHTML = `<div class="card verdict closed${anim ? ' enter' : ''}">
      <p class="eyebrow" style="color:var(--good)">Case closed · ${fmt(ms)}</p>
      <p class="big">${esc(sol.culprit || '')} did it.</p>
      <p>${esc(sol.ending || '')}</p>
      <p class="small">${hints ? `${plural(hints, 'hint')} (+${hints * 15} s)` : 'No hints'}${saved.wrong ? ` · ${plural(saved.wrong, 'wrong guess', 'wrong guesses')}` : ''}</p>
      <div class="row"><button class="btn solid" type="button" id="share">${canShare ? 'Share my result' : 'Copy my result'}</button>${MODE === 'zero' ? '' : '<a class="btn" href="/cases/">More cases</a>'}</div>
      <div class="more">
        <p>${MODE === 'zero' ? 'That was Case Zero. The book has 120 more cases, 12 murders and one long mystery.' : 'Liked it? <b>No One by That Name</b> has 120 cases like this one, 12 murders and one long mystery.'}</p>
        <a class="btn pink" href="${mainStore.url}" target="_blank" rel="noopener">Get the book on ${mainStore.label}</a>
      </div>
    </div>`;
    box.querySelector('#share').addEventListener('click', share);
  }

  async function share() {
    const hints = sumHints(saved, chs);
    const headline = MODE === 'zero' ? 'Puzzle Victim · Case Zero' : `Puzzle Victim Daily #${day.number}`;
    const text = `${headline} 🔎\n"${day.title}" closed in ${fmt(sumMs(saved, chs))}${hints ? `, ${plural(hints, 'hint')}` : ', no hints'}${saved.wrong ? `, ${plural(saved.wrong, 'wrong guess', 'wrong guesses')}` : ''}`;
    const url = shareUrl();
    const card = root.querySelector('#verdict .card');
    let el = card.querySelector('.sharemsg');
    if (!el) { el = document.createElement('p'); el.className = 'sharemsg'; el.setAttribute('role', 'status'); card.querySelector('.row').after(el); }
    if (navigator.share && matchMedia('(pointer: coarse)').matches) {
      try { await navigator.share({ title: headline, text, url }); return; } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    try { await navigator.clipboard.writeText(text + '\n' + url); el.textContent = 'Copied. Paste it anywhere.'; } catch (e) { el.textContent = text + '\n' + url; }
  }
  // one message line under the timer, never on top of the page
  function say(msg) { const el = root.querySelector('#status'); if (!el) return; el.textContent = msg; if (msg) fx(el, 'in', 350); }
  // replay a one-shot animation class on an element
  function fx(el, cls, ms, delay) {
    if (!el) return;
    el.classList.remove(cls); void el.offsetWidth;
    if (delay != null) el.style.setProperty('--d', delay + 'ms');
    el.classList.add(cls);
    clearTimeout(el['_fx' + cls]); el['_fx' + cls] = setTimeout(() => el.classList.remove(cls), ms + (delay || 0));
  }

  document.addEventListener('visibilitychange', () => { if (document.hidden) stopClock(); });
  window.addEventListener('pagehide', stopClock);
  start();
})();
