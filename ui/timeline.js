// The editor's timeline: ruler, tracks with eye/lock/mute, clips with filmstrips and waveforms, a playhead.
// Drag a clip to move it (also to another track of the same kind), drag its edges to trim, S splits at the playhead,
// Delete removes. Every change is one call to opts.commit(op), op = the body of /api/project_edit; one op = one undo step.
// It knows nothing about the server: opts.info(src) gives {strip, peaks, per_s, dur} for a media file.
// Shared by the brand editor (simple.js) and Revisar (editor.js). A track or clip with ro is read only (a click scrubs),
// a clip with fixed only moves; t.label names a track, t.lite shows only its mute button; opts.tools {text, split, newTrack} hides tools. I/O marks a range
// (opts.mark('i'|'o'|'x')), a right click asks opts.menu({clip, track, t}) for [{label, run}] and shows them.
'use strict';
window.Timeline = (root, opts) => {
  const IC = {
    split: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12"/>',
    trash: '<path d="M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3"/>',
    magnet: '<path d="M6 3v8a6 6 0 0 0 12 0V3"/><path d="M6 7h4M14 7h4"/>',
    text: '<path d="M5 5h14M12 5v14M9 19h6"/>', minus: '<path d="M5 12h14"/>', plus: '<path d="M12 5v14M5 12h14"/>',
    fit: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    eyeOff: '<path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3 3.9M6.5 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7a9.6 9.6 0 0 0 4.4-1"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    unlock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
    sound: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/>',
    mute: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/>',
  };
  const ic = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${IC[n]}</svg>`;
  const HEAD = 116, SNAP = 8, MIN = 0.1;
  const STEPS = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800];
  const LETTER = { visual: 'V', overlay: 'T', audio: 'A' };
  const ACCEPT = { visual: ['image', 'video'], overlay: [], audio: ['audio'] };
  const TOOLS = { text: true, split: true, newTrack: true, ...opts.tools };
  let P = null, sel = null, notes = [], now = 0, pps = 40, fitted = true, snap = true, drag = null, io = [null, null];
  const locked = new Set();  // a lock only guards against slips of the mouse: it lives in this page, not in the project

  root.classList.add('tl');
  root.innerHTML = `<div class="tl-tools" role="toolbar" aria-label="Ferramentas da linha do tempo">
      ${TOOLS.split ? `<button class="ghost icon" data-tl="split" title="Cortar no cursor (S)" aria-label="Cortar no cursor">${ic('split')}</button>` : ''}
      <button class="ghost icon" data-tl="del" title="Apagar (Delete)" aria-label="Apagar">${ic('trash')}</button>
      <button class="ghost icon" data-tl="snap" aria-pressed="true" title="Grudar nas bordas e no cursor" aria-label="Grudar">${ic('magnet')}</button>
      <span class="tl-sep"></span>
      <button class="ghost icon tl-mk" data-tl="mi" title="Marca a entrada do trecho (I)" aria-label="Marca a entrada">I</button>
      <button class="ghost icon tl-mk" data-tl="mo" title="Marca a saída do trecho (O)" aria-label="Marca a saída">O</button>
      <span class="tl-io" hidden><span class="tl-io-t"></span><button class="ghost icon small" data-tl="mx" title="Limpa entrada e saída (Alt+X)" aria-label="Limpa o trecho">✕</button></span>
      ${TOOLS.text ? `<span class="tl-sep"></span><button class="ghost" data-tl="text">${ic('text')}Texto</button>` : ''}
      <span class="spacer"></span>
      <button class="ghost icon" data-tl="out" title="Afastar (-)" aria-label="Afastar">${ic('minus')}</button>
      <input type="range" class="tl-zoom" min="0" max="1000" value="0" aria-label="Zoom da linha do tempo">
      <button class="ghost icon" data-tl="in" title="Aproximar (+)" aria-label="Aproximar">${ic('plus')}</button>
      <button class="ghost icon" data-tl="fit" title="Ver o vídeo inteiro" aria-label="Ver o vídeo inteiro">${ic('fit')}</button></div>
    <div class="tl-scroll"><div class="tl-inner"></div></div>`;
  const scroller = root.querySelector('.tl-scroll'), inner = root.querySelector('.tl-inner'), zoomEl = root.querySelector('.tl-zoom');

  // ---------- helpers ----------
  const tracks = () => {  // top layers on top, like every editor; sound below
    const t = P.tracks.filter(x => x.kind !== 'audio');
    return [...t].reverse().concat(P.tracks.filter(x => x.kind === 'audio'));
  };
  const clipById = id => { for (const t of P.tracks) for (const c of t.clips) if (c.id === id) return [c, t]; return [null, null]; };
  const span = () => Math.max(P.duration || 0, 5);
  const fitPps = () => Math.max(0.05, (scroller.clientWidth - HEAD - 40) / span());
  const toZoom = v => fitPps() * Math.pow(400 / fitPps(), v / 1000);  // the slider is logarithmic: fit .. 400 px a second
  const fromZoom = p => Math.round(1000 * Math.log(p / fitPps()) / Math.log(400 / fitPps()));
  const tc = s => { const m = Math.floor(s / 60), x = s - m * 60; return `${m}:${x.toFixed(1).padStart(4, '0')}`; };
  const name = c => c.type === 'block' ? (opts.blockName?.(c.block) || c.block) : c.text || c.now || (c.src || '').split('/').pop() || c.type;
  const names = () => {
    const n = { visual: 0, overlay: 0, audio: 0 }, out = {};
    for (const t of P.tracks) out[t.id] = t.label || LETTER[t.kind] + (++n[t.kind]);
    return out;
  };
  const ro = (c, t) => t?.ro || c?.ro || locked.has(t?.id);  // read only: a click scrubs, nothing moves

  // ---------- paint ----------
  function render(project, selected) {
    P = project; sel = selected;
    if (fitted) pps = fitPps();
    zoomEl.value = fromZoom(pps);
    const W = span() * pps + 160, label = names();
    let step = STEPS.find(s => s * pps >= 64) || 3600;
    const ticks = [];
    for (let t = 0; t <= span() + step; t += step) ticks.push(`<span style="left:${t * pps}px">${tc(t).replace(/\.0$/, '')}</span>`);
    const rows = tracks().map(t => {
      const lk = locked.has(t.id);
      const cs = [...t.clips].sort((a, b) => a.at - b.at), ends = [];
      for (const c of cs) { let r = ends.findIndex(e => e <= c.at + 0.01); if (r < 0) r = ends.length; ends[r] = c.at + c.dur; rowOf.set(c, r); }
      return `<div class="tl-row k-${t.kind}${t.hidden ? ' t-off' : ''}${lk || t.ro ? ' t-lock' : ''}${t.ro ? ' t-ro' : ''}" data-track="${esc(t.id)}" style="--rows:${Math.max(1, ends.length)}">
        <div class="tl-h"><strong title="${esc(label[t.id])}">${esc(label[t.id])}</strong>
          ${t.ro || t.lite ? (t.kind === 'audio' ? `<button class="ghost icon small" data-th="muted" aria-pressed="${!!t.muted}" title="${t.muted ? 'Ligar o som' : 'Tirar o som'}" aria-label="Tirar o som da trilha ${label[t.id]}">${ic(t.muted ? 'mute' : 'sound')}</button>` : '') + '</div>' : `<button class="ghost icon small" data-th="hidden" aria-pressed="${!!t.hidden}" title="${t.hidden ? 'Mostrar a trilha' : 'Esconder a trilha'}" aria-label="Esconder a trilha ${label[t.id]}">${ic(t.hidden ? 'eyeOff' : 'eye')}</button>
          ${t.kind !== 'overlay' ? `<button class="ghost icon small" data-th="muted" aria-pressed="${!!t.muted}" title="${t.muted ? 'Ligar o som' : 'Tirar o som'}" aria-label="Tirar o som da trilha ${label[t.id]}">${ic(t.muted ? 'mute' : 'sound')}</button>` : ''}
          <button class="ghost icon small" data-th="lock" aria-pressed="${lk}" title="${lk ? 'Destravar a trilha' : 'Travar a trilha'}" aria-label="Travar a trilha ${label[t.id]}">${ic(lk ? 'lock' : 'unlock')}</button></div>`}
        <div class="tl-lane" style="width:${W}px">${cs.map(clipHtml).join('')}</div></div>`;
    }).join('');
    const pins = notes.map((m, i) => `<i class="tl-note${m.on ? ' on' : ''}${m.cls ? ' ' + m.cls : ''}" data-pin="${i}" style="left:${m.t * pps}px" title="${esc(m.title)}"></i>`
      + (m.t1 > m.t + 1e-3 ? `<i class="tl-span${m.on ? ' on' : ''}${m.cls ? ' ' + m.cls : ''}" style="left:${m.t * pps}px;width:${(m.t1 - m.t) * pps}px"></i>` : '')).join('');
    inner.innerHTML = `<div class="tl-ruler"><div class="tl-h tl-corner"><span class="tl-tc">${tc(now)}</span></div>
        <div class="tl-marks" style="width:${W}px;--minor:${step * pps / 5}px">${ticks.join('')}${pins}</div></div>
      ${rows}
      ${TOOLS.newTrack ? `<div class="tl-row tl-new" data-track="new"><div class="tl-h"><span>Nova trilha</span></div>
        <div class="tl-lane" style="width:${W}px"><span class="tl-drop">Solte uma foto, vídeo ou som aqui para criar uma trilha</span></div></div>` : ''}
      <i class="tl-iob" aria-hidden="true" hidden></i><i class="tl-ph" aria-hidden="true"></i>`;
    for (const el of inner.querySelectorAll('.tl-clip')) decorate(el);
    time(now); paintIO();
  }
  // the I/O range: a band over every track, I and O flags on the ruler, its length in the toolbar
  function paintIO() {
    const [a, b] = io, box = root.querySelector('.tl-io'), band = inner.querySelector('.tl-iob');
    inner.querySelectorAll('.tl-iof').forEach(x => x.remove());
    box.hidden = a == null && b == null;
    if (box.hidden || !band) { if (band) band.hidden = true; return; }
    const lo = Math.min(a ?? b, b ?? a), hi = Math.max(a ?? b, b ?? a);
    box.querySelector('.tl-io-t').textContent = [a != null && `I ${tc(a)}`, b != null && `O ${tc(b)}`, a != null && b != null && hi > lo && `${(hi - lo).toFixed(1)} s`].filter(Boolean).join(' · ');
    band.hidden = false; band.style.left = HEAD + lo * pps + 'px'; band.style.width = Math.max(2, (hi - lo) * pps) + 'px';
    const marks = inner.querySelector('.tl-marks');
    for (const [t, l] of [[a, 'I'], [b, 'O']]) if (t != null) marks.insertAdjacentHTML('beforeend', `<b class="tl-iof ${l}" style="left:${t * pps}px">${l}</b>`);
  }

  const rowOf = new WeakMap();  // clip -> its stacked row (render sets it); kept off the clip, which is the page's own project
  function clipHtml(c) {
    const kind = c.type === 'image' || c.type === 'video' || c.type === 'scene' ? 'media' : c.type === 'audio' ? 'sound' : 'words';
    const trim = !c.ro && !c.fixed;
    return `<div class="tl-clip c-${kind}${c.id === sel ? ' sel' : ''}${c.hidden ? ' off' : ''}${c.ro ? ' ro' : ''}${c.cls ? ' ' + c.cls : ''}" data-id="${esc(c.id)}" tabindex="-1"
        style="left:${c.at * pps}px;width:${Math.max(4, c.dur * pps)}px;--row:${rowOf.get(c)}" title="${esc(c.title || name(c))}: ${tc(c.at)} a ${tc(c.at + c.dur)}">
      ${trim ? '<i class="tl-trim l"></i>' : ''}<span class="tl-name">${esc(name(c))}</span><span class="tl-len">${c.dur.toFixed(1)} s</span>${trim ? '<i class="tl-trim r"></i>' : ''}</div>`;
  }

  // filmstrip under a video, the photo repeated under an image, a waveform under anything with sound
  function decorate(el) {
    const [c] = clipById(el.dataset.id);
    if (!c?.src) return;
    if (c.type === 'image') { el.style.backgroundImage = `url("${opts.base + c.src}")`; el.classList.add('strip'); return; }
    opts.info(c.src).then(i => {
      if (!i || !el.isConnected) return;
      if (i.strip) {
        el.classList.add('strip');
        el.style.backgroundImage = `url("${/^\//.test(i.strip) ? i.strip : opts.base + i.strip}")`;
        el.style.backgroundSize = `${(i.dur || c.dur) * pps}px 100%`;
        el.style.backgroundPosition = `${-(c.in || 0) * pps}px 0`;
      }
      if (i.peaks?.length && (c.type === 'audio' || (c.volume ?? 0) > 0)) wave(el, c, i);
    });
  }

  function wave(el, c, i) {
    const cv = document.createElement('canvas'), w = Math.min(4000, Math.max(4, Math.round(c.dur * pps))), h = 40;
    // ponytail: one canvas per clip, at most 4000 px wide; draw the visible part only if hour-long zoomed clips look soft
    cv.width = w; cv.height = h; cv.className = 'tl-wave';
    const g = cv.getContext('2d'), from = (c.in || 0) * i.per_s, n = c.dur * i.per_s;
    g.fillStyle = getComputedStyle(el).getPropertyValue('--wave').trim() || '#7fd1a6';
    for (let x = 0; x < w; x++) {
      const a = Math.floor(from + n * x / w), b = Math.max(a + 1, Math.floor(from + n * (x + 1) / w));
      let v = 0; for (let k = a; k < b && k < i.peaks.length; k++) v = Math.max(v, i.peaks[k]);
      const y = Math.max(1, v * h * (c.volume ?? 1));
      g.fillRect(x, (h - y) / 2, 1, y);
    }
    el.append(cv);
  }

  function time(t) {
    now = t;
    const ph = inner.querySelector('.tl-ph');
    if (ph) ph.style.left = HEAD + t * pps + 'px';
    const tcEl = inner.querySelector('.tl-tc'); if (tcEl) tcEl.textContent = tc(t);
    if (drag || !ph) return;
    const x = HEAD + t * pps, v0 = scroller.scrollLeft + HEAD, v1 = scroller.scrollLeft + scroller.clientWidth - 20;
    if (x < v0 || x > v1) scroller.scrollLeft = Math.max(0, x - HEAD - 60);  // keep the playhead in view while playing
  }

  function zoomTo(p, anchorT = now) {
    const x = HEAD + anchorT * pps - scroller.scrollLeft;
    pps = Math.max(fitPps(), Math.min(400, p)); fitted = pps <= fitPps() * 1.001;
    render(P, sel);
    scroller.scrollLeft = Math.max(0, HEAD + anchorT * pps - x);
  }

  // ---------- pointer: scrub, move, trim ----------
  const tAt = clientX => Math.max(0, (clientX - inner.getBoundingClientRect().left - HEAD) / pps);
  function snapT(t, skip) {
    if (!snap) return t;
    let best = t, d = SNAP / pps;
    const pts = [0, now];
    for (const tr of P.tracks) for (const c of tr.clips) if (c.id !== skip) pts.push(c.at, c.at + c.dur);
    for (const p of pts) if (Math.abs(p - t) < d) { d = Math.abs(p - t); best = p; }
    return best;
  }

  inner.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('button')) return;
    const el = e.target.closest('.tl-clip'), pin = e.target.closest('[data-pin]');
    if (pin) { const m = notes[+pin.dataset.pin]; return opts.pin ? opts.pin(m) : opts.seek(m.t); }
    const [c0, t0] = el ? clipById(el.dataset.id) : [];
    if (!el || ro(c0, t0)) {  // the ruler, an empty spot or a read-only clip: move the playhead, and keep following the mouse
      if (!e.target.closest('.tl-marks, .tl-lane')) return;
      e.preventDefault();
      const go = ev => opts.seek(Math.min(tAt(ev.clientX), P.duration || 0));
      go(e); opts.pick(c0?.id || null);
      const up = () => { removeEventListener('pointermove', go); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); };
      addEventListener('pointermove', go); addEventListener('pointerup', up); addEventListener('pointercancel', up);
      return;
    }
    const [c, t] = clipById(el.dataset.id);
    if (!c) return;
    opts.pick(c.id);
    e.preventDefault();
    const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
    drag = { el, c, t, mode, x0: e.clientX, y0: e.clientY, at: c.at, dur: c.dur, in: c.in || 0, to: t, moved: false };
    el.setPointerCapture(e.pointerId);
  });

  inner.addEventListener('pointermove', e => {
    if (!drag) return;
    const d = drag, dt = (e.clientX - d.x0) / pps;
    if (!d.moved && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 3) return;  // a click is not a drag
    d.moved = true;
    const media = d.c.type === 'video' || d.c.type === 'audio', srcDur = media ? opts.known(d.c.src) : null;
    let at = d.at, dur = d.dur, inn = d.in;
    if (d.mode === 'move') {
      at = Math.max(0, d.at + dt);
      const s1 = snapT(at, d.c.id), s2 = snapT(at + dur, d.c.id) - dur;
      at = Math.abs(s1 - at) <= Math.abs(s2 - at) ? s1 : Math.max(0, s2);
      const row = document.elementFromPoint(e.clientX, e.clientY)?.closest('.tl-row');
      const target = row && P.tracks.find(x => x.id === row.dataset.track);
      if (target && target.kind === d.t.kind && !ro(null, target) && target !== d.to) {
        d.to = target; row.querySelector('.tl-lane').append(d.el); d.el.style.setProperty('--row', 0);
      }
    } else if (d.mode === 'l') {
      let a = snapT(d.at + dt, d.c.id);
      a = Math.min(Math.max(a, 0, d.at - (media ? d.in : Infinity)), d.at + d.dur - MIN);
      at = a; dur = d.dur - (a - d.at); inn = media ? d.in + (a - d.at) : d.in;
    } else {
      let end = snapT(d.at + d.dur + dt, d.c.id);
      if (srcDur) end = Math.min(end, d.at + srcDur - d.in);
      dur = Math.max(MIN, end - d.at);
    }
    Object.assign(d, { nat: at, ndur: dur, nin: inn });
    d.el.style.left = at * pps + 'px'; d.el.style.width = Math.max(4, dur * pps) + 'px';
    d.el.querySelector('.tl-len').textContent = dur.toFixed(1) + ' s';
    d.el.classList.add('dragging');
  });

  const end = () => {
    const d = drag; drag = null;
    if (!d || !d.moved || d.nat === undefined) { if (d) d.el.classList.remove('dragging'); return; }
    const r = x => Math.round(x * 100) / 100;
    const ch = { at: r(d.nat), dur: r(d.ndur) };
    if (d.c.type === 'video' || d.c.type === 'audio') ch.in = r(d.nin);
    if (ch.at === r(d.at) && ch.dur === r(d.dur) && d.to === d.t) return render(P, sel);
    if (d.to !== d.t) {  // another track: the same clip, same id, in its new place
      const clip = { ...d.c, ...ch };
      return opts.commit({ remove: [d.c.id], add: [{ track: d.to.id, clip }] });
    }
    opts.commit({ changes: { [d.c.id]: ch } });
  };
  inner.addEventListener('pointerup', end);
  inner.addEventListener('pointercancel', () => { drag = null; render(P, sel); });
  inner.addEventListener('dblclick', e => { const el = e.target.closest('.tl-clip'); if (el) { const [c] = clipById(el.dataset.id); if (c) opts.dbl ? opts.dbl(c, tAt(e.clientX)) : opts.seek(c.at); } });

  // ---------- right click: what opts.menu offers for that clip or instant ----------
  let menu = document.querySelector('.tl-menu');  // one for every timeline: each opened video makes a new Timeline
  if (!menu) {
    menu = document.createElement('div'); menu.className = 'pop menu tl-menu'; menu.popover = 'auto'; document.body.append(menu);
    menu.addEventListener('click', e => { const b = e.target.closest('[data-mi]'); if (!b) return; menu.hidePopover(); menu._items[+b.dataset.mi].run(); });
  }
  inner.addEventListener('contextmenu', e => {
    if (!opts.menu || !P || !e.target.closest('.tl-lane, .tl-marks')) return;
    e.preventDefault();
    const el = e.target.closest('.tl-clip'), row = e.target.closest('.tl-row');
    const [c] = el ? clipById(el.dataset.id) : [null], t = Math.min(tAt(e.clientX), P.duration || 0);
    const items = opts.menu({ clip: c, track: P.tracks.find(x => x.id === row?.dataset.track) || null, t }) || [];
    if (!items.length) return;
    menu.innerHTML = `<p class="pop-title">${esc(c ? name(c) : (window.I18N?.t || (x => x))('Linha do tempo'))} · ${tc(t)}</p>`
      + items.map((it, i) => `<button class="menu-item" data-mi="${i}">${esc(it.label)}</button>`).join('');
    menu._items = items;
    menu.style.cssText = `left:${Math.min(e.clientX, innerWidth - 300)}px;top:${Math.min(e.clientY, innerHeight - 40 - 34 * items.length)}px;right:auto;bottom:auto;margin:0`;
    menu.showPopover();
  });

  // ---------- drop a file from the media panel ----------
  inner.addEventListener('dragover', e => {
    const row = e.target.closest('.tl-row'), m = opts.dragging?.();
    if (!row || !m) return;
    const t = P.tracks.find(x => x.id === row.dataset.track);
    if (row.dataset.track !== 'new' && (!t || !ACCEPT[t.kind].includes(m.kind) || ro(null, t))) return;
    e.preventDefault(); e.dataTransfer.dropEffect = 'copy';
    inner.querySelectorAll('.tl-row.drop').forEach(x => x !== row && x.classList.remove('drop'));
    row.classList.add('drop');
  });
  inner.addEventListener('dragleave', e => { const row = e.target.closest('.tl-row'); if (row && !row.contains(e.relatedTarget)) row.classList.remove('drop'); });
  inner.addEventListener('drop', async e => {
    const row = e.target.closest('.tl-row'), m = opts.dragging?.();
    inner.querySelectorAll('.tl-row.drop').forEach(x => x.classList.remove('drop'));
    if (!row || !m) return;
    e.preventDefault();
    const info = m.kind === 'image' ? null : await opts.info(m.rel);
    const clip = { type: m.kind, src: m.rel, at: Math.round(snapT(tAt(e.clientX)) * 100) / 100, dur: m.kind === 'image' ? 3 : Math.max(MIN, Math.round((info?.dur || 5) * 100) / 100) };
    if (m.kind === 'video') clip.volume = 1;
    if (row.dataset.track === 'new') return opts.commit({ newtrack: { kind: m.kind === 'audio' ? 'audio' : 'visual' }, add: [{ track: 'new', clip }] });
    opts.commit({ add: [{ track: row.dataset.track, clip }] });
  });

  // ---------- tools ----------
  function split() {
    const [c, t0] = clipById(sel);
    if (!TOOLS.split || ro(c, t0) || c?.fixed) return false;
    if (!c || now <= c.at + MIN || now >= c.at + c.dur - MIN) return false;
    const r = x => Math.round(x * 100) / 100, cut = r(now - c.at);
    const rest = { ...c, at: r(now), dur: r(c.dur - cut) }; delete rest.id;
    if (c.type === 'video' || c.type === 'audio') rest.in = r((c.in || 0) + cut);
    const [, t] = clipById(sel);
    opts.commit({ changes: { [c.id]: { dur: cut } }, add: [{ track: t.id, clip: rest }] });
    return true;
  }
  function del() { const [c, t] = clipById(sel); if (c && !ro(c, t)) { opts.commit({ remove: [sel] }); return true; } return false; }
  function addText() {
    let t = P.tracks.find(x => x.kind === 'overlay' && !locked.has(x.id));
    const clip = { type: 'text', text: (window.I18N?.t || (x => x))('Seu texto'), at: Math.round(now * 100) / 100, dur: 3 };
    if (!t) return opts.commit({ newtrack: { kind: 'overlay' }, add: [{ track: 'new', clip }] });
    opts.commit({ add: [{ track: t.id, clip }] });
  }

  root.querySelector('.tl-tools').addEventListener('click', e => {
    const b = e.target.closest('[data-tl]'); if (!b) return;
    const a = b.dataset.tl;
    if (a === 'split' && !split()) opts.say('Selecione um trecho e ponha o cursor no meio dele para cortar.');
    if (a === 'del' && !del()) opts.say('Selecione um trecho para apagar.');
    if (a === 'snap') { snap = !snap; b.setAttribute('aria-pressed', snap); }
    if (a === 'text') addText();
    if (a === 'mi' || a === 'mo' || a === 'mx') opts.mark?.(a[1]);
    if (a === 'in') zoomTo(pps * 1.5);
    if (a === 'out') zoomTo(pps / 1.5);
    if (a === 'fit') { fitted = true; render(P, sel); scroller.scrollLeft = 0; }
  });
  zoomEl.addEventListener('input', () => zoomTo(toZoom(+zoomEl.value)));
  scroller.addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault(); zoomTo(pps * (e.deltaY < 0 ? 1.2 : 1 / 1.2), tAt(e.clientX));
  }, { passive: false });
  inner.addEventListener('click', e => {
    const b = e.target.closest('[data-th]'); if (!b) return;
    const id = b.closest('.tl-row').dataset.track, t = P.tracks.find(x => x.id === id), k = b.dataset.th;
    if (k === 'lock') { locked.has(id) ? locked.delete(id) : locked.add(id); return render(P, sel); }
    opts.commit({ tracks: { [id]: { [k]: !t[k] } } });
  });
  // refit on a real width change only: a render that adds or drops the scrollbar must not start another one
  let seenW = 0;
  new ResizeObserver(() => {
    const w = scroller.clientWidth; if (Math.abs(w - seenW) < 24) return; seenW = w;
    if (P && fitted) render(P, sel);
  }).observe(scroller);

  return { render, time, split, del, zoom: k => zoomTo(pps * k), marks: list => { notes = list; if (P) render(P, sel); },
    io: (a, b) => { io = [a, b]; if (P) paintIO(); },
    fit: () => { fitted = true; render(P, sel); scroller.scrollLeft = 0; },
    view: (a, b) => { zoomTo((scroller.clientWidth - HEAD - 40) / Math.max(0.5, b - a), a); scroller.scrollLeft = Math.max(0, a * pps - 20); },
    select: id => {
    sel = id; inner.querySelectorAll('.tl-clip').forEach(x => x.classList.toggle('sel', x.dataset.id === id));
  } };
};
