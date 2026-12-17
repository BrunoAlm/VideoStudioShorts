// Simple mode: a business makes Instagram videos. A brand is a channel with kind "brand".
// Home = the brand and its videos; "Novo vídeo" = one short form; the editor = live player, scene strip,
// inspector, music; export with a QR code for the phone. Claude talks in the app's own chat panel ("<brand>:<video>").
'use strict';
window.Simple = (() => {
  const KIND = { promo: ['Promoção', 'Oferta, desconto ou cupom'], produto: ['Produto', 'Um produto em destaque'],
    bastidores: ['Bastidores', 'Como é feito, a equipe'], dica: ['Dica', 'Ensine algo útil'],
    evento: ['Evento', 'Data, local e convite'], depoimento: ['Depoimento', 'Um cliente falando bem'],
    aula: ['Aula ou tutorial', 'Ensine um passo a passo, sem pressa'], institucional: ['Institucional', 'A história e os valores da empresa'],
    livre: ['Outro', 'Qualquer vídeo: descreva do seu jeito'] };
  const FMT = { reels: 'Reels 9:16', story: 'Story 9:16', feed: 'Feed 4:5', square: 'Quadrado 1:1', youtube: 'YouTube 16:9' };
  const LEN = s => s < 60 ? `${s} s` : `${s / 60} min`;
  const STATE = { making: 'Sendo feito', ready: 'Pronto para ajustar', exported: 'Exportado' };
  const MOVE = { none: 'Parada', 'zoom-in': 'Aproximar', 'zoom-out': 'Afastar', 'pan-left': 'Deslizar para a esquerda',
    'pan-right': 'Deslizar para a direita', 'pan-up': 'Subir' };
  const POS = { top: 'Em cima', middle: 'No meio', bottom: 'Embaixo' };
  const BLOCK = { hook: 'Chamada', title: 'Título', lower: 'Faixa de nome', price: 'Preço', cta: 'Chamada final', logo: 'Logo',
    list: 'Lista', quote: 'Depoimento', caption: 'Legenda' };
  const TYPE = { text: 'Texto', image: 'Foto', video: 'Vídeo', audio: 'Som', scene: 'Animação' };
  const FIELD = { text: 'Texto', sub: 'Texto menor', was: 'Preço antigo', now: 'Preço novo' };
  const IC = {
    back: '<path d="M15 18l-6-6 6-6"/>', plus: '<path d="M12 5v14M5 12h14"/>', play: '<path d="M8 5.5v13l10.5-6.5z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>', undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    redo: '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>', music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    up: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M5 20h14"/>', first: '<path d="M6 5v14M18 6l-8 6 8 6z"/>',
    trash: '<path d="M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3"/>', pen: '<path d="M4 20l4.5-1L19 8.5 15.5 5 5 15.5z"/><path d="M13.5 7l3.5 3.5"/>',
    arrow: '<path d="M5 19L19 5M10 5h9v9"/>', full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>', fullOff: '<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>', note: '<path d="M5 4h14a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-8l-5 4v-4H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M8 9h8M8 12.5h5"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    eyeOff: '<path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3 3.9M6.5 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7a9.6 9.6 0 0 0 4.4-1"/>', gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  };
  const ic = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${IC[n]}</svg>`;
  const q = s => $('#simple').querySelector(s);
  const enc = encodeURIComponent;
  const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

  let META = { formats: {} }, brand = null, V = null, sel = null, guides = false, playing = false, total = 0;
  let editT = 0, pending = {}, pendingFor = '', reqN = 0, reloadT = 0, preview = null, previewUrl = '';
  let notes = [], noting = null, pen = 'pen', framing = Promise.resolve();  // the video's notes for Claude; the one being written
  let io = [null, null];  // the I/O range on the timeline: a note made with it covers the whole stretch

  // ---------- server ----------
  async function call(url, body) {
    const r = await post(url, body), j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || 'O app não respondeu. Tente de novo.');
    return j;
  }
  async function get(url) {
    const r = await fetch(url), j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || 'O app não respondeu. Tente de novo.');
    return j;
  }
  async function upload(file, { slug, role } = {}) {
    const qs = `ch=${enc(brand.id)}&name=${enc(file.name)}${slug ? '&slug=' + enc(slug) : ''}${role ? '&role=' + role : ''}`;
    const r = await fetch('/api/brand/upload?' + qs, { method: 'POST', body: file }), j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(`${file.name}: ${j.error || 'não enviou.'}`);
    return j;
  }
  function say(msg, bad = false) {
    const t = document.createElement('div');
    t.className = 'sm-toast' + (bad ? ' bad' : ''); t.setAttribute('role', bad ? 'alert' : 'status'); t.textContent = msg;
    $('#simple').append(t); setTimeout(() => t.remove(), bad ? 6000 : 2600);
  }
  const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { say(e.message, true); } };

  async function load() {
    const j = await get('/api/brands');
    META = j;
    brand = j.brands.find(b => b.id === (brand?.id || cur)) || brand;
    return brand;
  }
  const kit = () => brand.kit;
  const fontOf = k => `'${k.font}', 'Montserrat', sans-serif`;
  const ratio = f => (META.formats[f] || [1080, 1920]).join(' / ');

  // ---------- entering and leaving ----------
  async function show(c) {
    brand = { id: c.id };
    document.body.classList.add('simple-on');
    for (const v of ['#studio', '#episodes', '#editor', '#crumbs', '#new-ep']) $(v).hidden = true;
    Editor.hide();
    $('#simple').hidden = false;
    $('#simple').innerHTML = '<p class="none loading">Carregando…</p>';
    await guard(load)();
    if (!brand.kit || cur !== c.id) return;  // the user went to another channel while this loaded
    const slug = store.get('ss.ep.' + c.id, '');
    if (slug && brand.videos.some(v => v.slug === slug)) open(slug); else home();
  }
  function hide() {
    if ($('#simple').hidden) return;
    $('#simple').hidden = true; $('#simple').innerHTML = '';
    document.body.classList.remove('simple-on');
    flushNow(); V = null; stopPreview();
  }
  const chatShown = on => { $('#chat').hidden = !on; $('#chat-toggle').hidden = !on; };

  // ---------- home ----------
  function sign(k, logo) {
    const mono = (k.name || '?').trim().split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase();
    return `<div class="sm-sign" style="--b1:${k.colors[0]};--b2:${k.colors[1] || '#1b1510'};--b3:${k.colors[2] || '#ffffff'}">
      ${logo ? `<img class="sm-logo" src="${esc(logo)}" alt="">` : `<span class="sm-logo sm-mono" aria-hidden="true">${esc(mono)}</span>`}
      <div class="sm-sign-t"><h1 class="sm-name" style="font-family:${esc(fontOf(k))}">${esc(k.name)}</h1>
        <p class="sm-handle">${esc(k.handle || k.about || '')}</p></div>
      <span class="sm-bands" aria-hidden="true">${k.colors.map(c => `<i style="background:${c}"></i>`).join('')}</span></div>`;
  }
  function tile(v) {
    return `<button class="sm-tile" data-open="${esc(v.slug)}">
      <span class="sm-thumb" style="aspect-ratio:${ratio(v.format)}">${v.thumb ? `<img src="${esc(v.thumb)}" alt="" loading="lazy">` : ''}
        <span class="sm-chip ${v.state}">${STATE[v.state]}</span></span>
      <strong>${esc(v.topic)}</strong><span class="sm-meta">${[KIND[v.kind]?.[0], FMT[v.format]].filter(Boolean).map(x => `<span>${x}</span>`).join(', ')}</span></button>`;
  }
  function home() {
    flushNow(); V = null; stopPreview();
    store.set('ss.ep.' + brand.id, '_marca');  // the brand page has its own chat: change the brand by talking to Claude
    showConv(); chatShown(true);
    const vids = brand.videos;
    $('#simple').innerHTML = `<div class="sm-home">
      <header class="sm-top">${sign(kit(), brand.logo)}
        <div class="sm-acts"><button class="ghost" data-act="settings">${ic('gear')}Ajustes</button>
          <button data-act="kit">Editar marca</button>
          <button class="primary large" data-act="new">${ic('plus')}Novo vídeo</button></div></header>
      <div class="sm-cols"><div class="sm-main">
        <section aria-label="Seus vídeos">
        ${vids.length ? `<h2 class="sec-h">Seus vídeos <span class="tabn">${vids.length}</span></h2><div class="sm-grid">${vids.map(tile).join('')}</div>`
          : `<button class="sm-first" data-act="new"><span class="sm-first-ph" aria-hidden="true">${ic('plus')}</span>
              <strong>Faça o primeiro vídeo da ${esc(kit().name)}</strong>
              <span>Conte a ideia em uma frase e escolha as fotos. O Claude monta o vídeo e você ajusta o que quiser.</span></button>`}
        </section>
        <section aria-label="Começar um vídeo"><h2 class="sec-h">Começar um vídeo</h2>
          <div class="sm-starts">${['promo', 'produto', 'bastidores', 'dica', 'evento', 'depoimento', 'institucional', 'livre'].map(id =>
            `<button class="sm-start" data-new="${id}"><strong>${KIND[id][0]}</strong><small>${KIND[id][1]}</small></button>`).join('')}</div></section>
      </div>${aside()}</div></div>`;
  }
  function aside() {  // the brand at a glance: what every video starts from
    const k = kit(), pics = brand.media.filter(m => m.kind !== 'audio');
    const row = (l, v) => v ? `<div><dt>${l}</dt><dd>${esc(v)}</dd></div>` : '';
    return `<aside class="sm-aside" aria-label="Sua marca">
      <section class="sm-panel"><div class="sm-panel-h"><h2 class="sec-h">Sua marca</h2><button class="ghost" data-act="kit">Editar</button></div>
        <div class="sm-swatches">${k.colors.map(c => `<span style="background:${esc(c)}" title="${esc(c)}"></span>`).join('')}</div>
        <p class="sm-font" style="font-family:${esc(fontOf(k))}">${esc(k.font || 'Montserrat')}</p>
        <dl class="sm-facts">${row('Instagram', k.handle)}${row('WhatsApp', k.whatsapp)}${row('Faz', k.about)}${row('Jeito de falar', k.tone)}</dl></section>
      <section class="sm-panel"><div class="sm-panel-h"><h2 class="sec-h">Fotos e vídeos <span class="tabn">${pics.length}</span></h2></div>
        <div class="sm-strip">${pics.slice(0, 8).map(m => m.kind === 'image' ? `<img src="${esc(m.url)}" alt="${esc(m.name)}" loading="lazy">`
          : `<video src="${esc(m.url)}" preload="metadata" muted></video>`).join('')}
          <label class="sm-add">${ic('up')}<span>Adicionar</span><input type="file" accept="image/*,video/*" multiple hidden data-up="home"></label></div>
        <p class="sm-hint">Ficam guardadas na marca para os próximos vídeos.</p></section></aside>`;
  }

  // ---------- new video ----------
  function newVideo(kind) {
    chatShown(false);
    const k = kit(), media = brand.media.filter(m => m.kind !== 'audio');
    $('#simple').innerHTML = `<div class="sm-new">
      <form class="sm-form" novalidate>
        <button type="button" class="ghost sm-back" data-act="home">${ic('back')}Vídeos</button>
        <div class="sm-new-head"><h1>Novo vídeo</h1>
          <div class="sm-go"><button class="primary large" type="submit">Criar vídeo</button>
            <span class="sm-hint">O Claude monta o vídeo em alguns minutos. Você acompanha e ajusta depois.</span></div>
          <p class="sm-err" role="alert"></p></div>
        <div class="sm-cola">
        <label class="sm-field"><span>Sobre o que é o vídeo?</span>
          <textarea name="topic" rows="3" maxlength="5000" required placeholder="Ex.: pão de queijo em dobro todo sábado até as 11h"></textarea></label>
        <fieldset class="sm-field"><legend>Tipo</legend><div class="sm-kinds">
          ${META.kinds.map((id, i) => `<label class="sm-opt"><input type="radio" name="kind" value="${id}" ${(META.kinds.includes(kind) ? id === kind : !i) ? 'checked' : ''}>
            <span><strong>${KIND[id][0]}</strong><small>${KIND[id][1]}</small></span></label>`).join('')}</div></fieldset>
        </div><div class="sm-colb">
        <div class="sm-row">
          <fieldset class="sm-field"><legend>Formato</legend><div class="sm-pills">
            ${Object.keys(META.formats).map((f, i) => `<label class="sm-pill"><input type="radio" name="format" value="${f}" ${i ? '' : 'checked'}>
              <span><i class="sm-shape" style="aspect-ratio:${ratio(f)}"></i>${FMT[f]}</span></label>`).join('')}</div></fieldset>
          <fieldset class="sm-field"><legend>Duração</legend><div class="sm-pills">
            ${META.lengths.map((s, i) => `<label class="sm-pill"><input type="radio" name="length" value="${s}" ${i ? '' : 'checked'}><span>${LEN(s)}</span></label>`).join('')}
            <label class="sm-pill sm-other"><input type="radio" name="length" value="other"><span>Outra
              <input type="number" name="mins" min="0.1" max="60" step="0.5" value="20" aria-label="Duração em minutos"> min</span></label></div></fieldset>
        </div>
        <div class="sm-row sm-switches">
          <label class="sm-switch"><input type="checkbox" name="captions" checked><span>Legendas na tela</span></label>
          <label class="sm-switch"><input type="checkbox" name="voice"><span>Narração com voz</span></label>
        </div>
        <fieldset class="sm-field"><legend>Fotos e vídeos <small>${media.length ? 'Toque para escolher' : 'Envie as fotos que o vídeo vai mostrar'}</small></legend>
          <div class="sm-media">${mediaGrid(new Set())}</div></fieldset></div>
      </form>
      <aside class="sm-preview" aria-label="Prévia do começo do vídeo">
        <div class="sm-phone" style="--b1:${k.colors[0]};--b2:${k.colors[1] || '#1b1510'};--b3:${k.colors[2] || '#fff'}">
          <div class="sm-screen"><img alt="" hidden><p class="sm-hook" style="font-family:${esc(fontOf(k))}">Sua ideia aparece aqui</p>
            <span class="sm-ph-brand">${brand.logo ? `<img src="${esc(brand.logo)}" alt="">` : ''}${esc(k.handle || k.name)}</span></div></div>
        <p class="sm-hint">Prévia do começo, nas cores da marca</p></aside></div>`;
    const f = q('.sm-form');
    f.oninput = () => phone(f);
    f.onsubmit = guard(async e => {
      e.preventDefault();
      const d = new FormData(f), topic = String(d.get('topic') || '').trim();
      if (topic.length < 3) { q('.sm-err').textContent = 'Conte em poucas palavras sobre o que é o vídeo.'; return f.elements.topic.focus(); }
      const btn = f.querySelector('[type=submit]'); btn.disabled = true; btn.textContent = 'Criando…';
      try {
        const j = await call('/api/video_new', { ch: brand.id, brief: { topic, kind: d.get('kind'), format: d.get('format'),
          length: d.get('length') === 'other' ? Math.round(60 * (+d.get('mins') || 1)) : +d.get('length'), captions: !!d.get('captions'), voice: !!d.get('voice'), media: d.getAll('media') } });
        await load(); open(j.slug); chatOff(false);
      } catch (err) { q('.sm-err').textContent = err.message; btn.disabled = false; btn.textContent = 'Criar vídeo'; }
    });
    f.elements.topic.focus();
  }
  function mediaGrid(on) {
    return brand.media.filter(m => m.kind !== 'audio').map(m => `<label class="sm-pick"><input type="checkbox" name="media" value="${esc(m.rel)}" ${on.has(m.rel) ? 'checked' : ''}>
        ${m.kind === 'image' ? `<img src="${esc(m.url)}" alt="${esc(m.name)}" loading="lazy">` : `<video src="${esc(m.url)}" preload="metadata" muted></video>`}</label>`).join('')
      + `<label class="sm-add">${ic('up')}<span>Adicionar</span><input type="file" accept="image/*,video/*" multiple hidden data-up="kit"></label>`;
  }
  function phone(f) {
    const d = new FormData(f), first = f.querySelector('.sm-pick input:checked')?.parentElement.querySelector('img');
    q('.sm-phone').style.aspectRatio = ratio(d.get('format'));
    q('.sm-hook').textContent = String(d.get('topic') || '').trim() || 'Sua ideia aparece aqui';
    const img = q('.sm-screen > img');
    img.hidden = !first; if (first && img.src !== first.src) img.src = first.src;
  }
  const upHome = guard(async input => {
    const files = [...input.files]; input.value = '';
    try { for (const f of files) await upload(f); } finally { await load(); if (!V && $('#simple .sm-home')) home(); }  // the owner may have opened a video meanwhile
    say(files.length > 1 ? `${files.length} arquivos enviados` : 'Arquivo enviado');
  });
  const upKit = guard(async input => {
    const files = [...input.files]; input.value = '';
    const on = new Set([...$('#simple').querySelectorAll('.sm-pick input:checked')].map(x => x.value));
    try { for (const f of files) { const j = await upload(f); on.add(j.rel); } }
    finally { await load(); if (q('.sm-media')) { q('.sm-media').innerHTML = mediaGrid(on); phone(q('.sm-form')); } }
    say(files.length > 1 ? `${files.length} arquivos enviados` : 'Arquivo enviado');
  });

  // ---------- editor: media | picture | inspector on top, the timeline below (timeline.js) ----------
  let tl = null, now = 0, dragM = null, binQ = '', openN = 0;
  const infos = new Map(), durs = new Map();
  function info(rel) {  // filmstrip, waveform and length of one file, asked once per file
    if (!infos.has(rel)) infos.set(rel, call('/api/media_info', { ch: brand.id, slug: V.slug, rel })
      .then(j => { durs.set(rel, j.dur); return j; }).catch(() => null));
    return infos.get(rel);
  }
  const tcode = s => { const m = Math.floor(s / 60), x = s - m * 60; return `${String(m).padStart(2, '0')}:${x.toFixed(1).padStart(4, '0')}`; };

  async function open(slug) {
    flushNow();
    store.set('ss.ep.' + brand.id, slug);
    showConv(); chatShown(true);
    const n = ++openN;  // a double click, or Back or another video while this loads: only the last one is shown
    const j = await get(`/api/project?ch=${enc(brand.id)}&slug=${enc(slug)}`).catch(e => { say(e.message, true); return null; });
    if (n !== openN) return;
    if (!j) return home();
    V = j; V.slug = slug; sel = null; playing = false; now = 0; binQ = ''; infos.clear(); durs.clear();
    const v = brand.videos.find(x => x.slug === slug) || {};
    $('#simple').innerHTML = `<div class="sm-ed">
      <header class="sm-bar">
        <button class="ghost" data-act="home">${ic('back')}Vídeos</button>
        <h1 class="sm-title" title="${esc(v.topic || slug)}">${esc(v.topic || slug)}</h1><span class="spacer"></span>
        <button class="ghost icon" data-act="undo" title="Desfazer (Ctrl+Z)" aria-label="Desfazer">${ic('undo')}</button>
        <button class="ghost icon" data-act="redo" title="Refazer (Ctrl+Shift+Z)" aria-label="Refazer">${ic('redo')}</button>
        <button class="ghost" data-act="chat" aria-pressed="${!document.body.classList.contains('chat-off')}" title="Mostrar ou esconder a conversa com o Claude">Claude</button>
        <button class="primary" data-act="export">Exportar</button></header>
      <div class="sm-work">
        <aside class="sm-bin" aria-label="Mídia do vídeo">
          <div class="sm-bin-h"><h2>Mídia</h2><span class="spacer"></span>
            <button class="ghost icon small" data-act="music" title="Escolher música" aria-label="Escolher música">${ic('music')}</button>
            <label class="sm-up" title="Enviar fotos, vídeos ou sons">${ic('up')}<span>Adicionar</span><input type="file" accept="image/*,video/*,audio/*" multiple hidden data-up="video"></label></div>
          <input type="search" class="sm-bin-q" placeholder="Buscar" aria-label="Buscar na mídia">
          <div class="sm-bin-g"></div>
          <p class="sm-hint sm-bin-tip">Arraste para a linha do tempo, ou clique duas vezes para pôr no cursor.</p></aside>
        <div class="sm-stage">
          <div class="sm-frame"><iframe id="sm-player" src="/player/player.html" title="Prévia do vídeo" allow="autoplay"></iframe>
            <canvas class="sm-draw" hidden aria-label="Desenhe no vídeo o que quer mudar"></canvas>
            <div class="sm-wait" hidden><span class="sm-dots" aria-hidden="true"><i></i><i></i><i></i></span>
              <strong>O Claude está montando o vídeo</strong><span>As cenas aparecem aqui sozinhas. Acompanhe e responda no painel ao lado.</span></div></div>
          <div class="sm-transport">
            <button class="ghost icon" data-act="start" aria-label="Voltar ao começo" title="Começo (Home)">${ic('first')}</button>
            <button class="sm-play" data-act="play" aria-label="Tocar" title="Tocar (espaço)">${ic('play')}</button>
            <span class="sm-time"><b>00:00.0</b> / 00:00.0</span><span class="spacer"></span>
            <select class="sm-fmt" aria-label="Formato do vídeo">${Object.keys(META.formats).map(f => `<option value="${f}">${FMT[f]}</option>`).join('')}</select>
            <button class="ghost small" data-act="note" title="Marque este momento e diga ao Claude o que mudar (N)">${ic('note')}Nota</button>
            <button class="ghost small" data-act="guides" aria-pressed="${guides}" title="Mostra onde os botões da rede social cobrem o vídeo">Área segura</button>
            <button class="ghost icon small sm-fullb" data-act="full" aria-pressed="false" aria-label="Tela cheia" title="Tela cheia: vídeo e notas (F)">${ic('full')}</button></div></div>
        <aside class="sm-side"><section class="sm-insp" aria-live="polite"></section><section class="sm-notes" hidden></section>
          <section class="sm-probs" hidden></section></aside></div>
      <div class="sm-tl"></div></div>`;
    tl = Timeline(q('.sm-tl'), { base: V.base, info, known: rel => durs.get(rel), seek, pick, commit, say: m => say(m),
      dragging: () => dragM, blockName: b => BLOCK[b], mark, menu: clipMenu, pin: m => seek(m.t) });
    io = [null, null];
    q('.sm-bin-q').oninput = e => { binQ = e.target.value.trim().toLowerCase(); bin(); };
    q('.sm-fmt').onchange = e => commit({ format: e.target.value });
    const dc = q('.sm-draw'), rel = e => { const b = dc.getBoundingClientRect(); return [(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height]; };
    dc.onpointerdown = e => { if (!noting) return; dc.setPointerCapture(e.pointerId); noting.cur = { kind: pen, pts: [rel(e)] }; };
    dc.onpointermove = e => { const s = noting?.cur; if (!s) return; if (s.kind === 'arrow') s.pts = [s.pts[0], rel(e)]; else s.pts.push(rel(e)); drawNote(); };
    dc.onpointerup = () => { if (noting?.cur) { noting.strokes.push(noting.cur); noting.cur = null; drawNote(); } };
    new ResizeObserver(() => noting && fitDraw()).observe(q('.sm-frame'));
    noting = null; notes = [];
    paint(); loadNotes();
  }
  const clips = () => V.project.tracks.flatMap(t => t.clips.map(c => ({ ...c, kind: t.kind, track: t.id })));
  const clipOf = id => clips().find(c => c.id === id);
  function paint(insp = true) {
    total = V.project.duration || 0;
    q('[data-act=undo]').disabled = !V.undo; q('[data-act=redo]').disabled = !V.redo;
    q('.sm-frame').style.aspectRatio = V.project.size.join(' / ');
    q('.sm-frame').classList.toggle('wide', V.project.size[0] > V.project.size[1]);
    q('.sm-wait').hidden = clips().some(c => c.kind === 'visual');
    q('.sm-fmt').value = V.project.format;
    times();
    bin(); tl.render(V.project, sel);
    if (insp) inspector();
    const pr = q('.sm-probs');
    pr.hidden = !V.errors.length;
    pr.innerHTML = `<h2>Avisos</h2><ul>${V.errors.map(e => `<li>${esc(e)}</li>`).join('')}</ul><p class="sm-hint">Peça ao Claude para corrigir.</p>`;
    send({ cmd: 'load', project: V.project, base: V.base, select: sel, keepPlaying: true });
    send({ cmd: 'guides', on: guides });
  }
  const times = () => { q('.sm-time').innerHTML = `<b>${tcode(now)}</b> / ${tcode(total)}`; };

  function bin() {
    const ms = V.media.filter(m => !binQ || m.name.toLowerCase().includes(binQ)), key = JSON.stringify([V.slug, ms]);
    if (q('.sm-bin-g').dataset.key === key) return;  // an edit leaves the media as they were: no reload, no flicker
    q('.sm-bin-g').dataset.key = key;
    q('.sm-bin-g').innerHTML = ms.map(m => `<button class="sm-card" draggable="true" data-media="${esc(m.rel)}" title="${esc(m.name)}">
        <span class="sm-card-p">${m.kind === 'image' ? `<img src="${esc(m.url)}" alt="" loading="lazy">`
          : m.kind === 'video' ? `<video src="${esc(m.url)}#t=0.5" preload="metadata" muted></video>` : ic('music')}
          <small class="sm-card-d" data-dur="${esc(m.rel)}"></small></span>
        <span class="sm-card-n">${esc(m.name)}</span></button>`).join('')
      || `<p class="sm-hint">${binQ ? 'Nada com esse nome.' : 'Envie fotos, vídeos ou sons para usar no vídeo.'}</p>`;
    for (const m of ms) if (m.kind !== 'image') info(m.rel).then(j => {
      const el = q(`[data-dur="${CSS.escape(m.rel)}"]`); if (el && j?.dur) el.textContent = clock(j.dur);
    });
  }
  const mediaOf = rel => V.media.find(m => m.rel === rel);
  async function addMedia(m) {  // double click in the media panel: at the playhead, on the first track that takes it
    const t = V.project.tracks.find(x => x.kind === (m.kind === 'audio' ? 'audio' : 'visual'));
    const j = m.kind === 'image' ? null : await info(m.rel);
    const clip = { type: m.kind, src: m.rel, at: Math.round(now * 100) / 100, dur: m.kind === 'image' ? 3 : Math.max(0.1, j?.dur || 5) };
    if (m.kind === 'video') clip.volume = 1;
    commit(t ? { add: [{ track: t.id, clip }] } : { newtrack: { kind: m.kind === 'audio' ? 'audio' : 'visual' }, add: [{ track: 'new', clip }] });
  }
  const upVideo = guard(async input => {
    const files = [...input.files]; input.value = '';
    for (const f of files) await upload(f, { slug: V.slug });
    const slug = V.slug, j = await get(`/api/project?ch=${enc(brand.id)}&slug=${enc(slug)}`);
    if (V?.slug === slug) { V = { ...j, slug }; bin(); }
    say(files.length > 1 ? `${files.length} arquivos enviados` : 'Arquivo enviado');
  });

  // ---------- inspector ----------
  const sec = (title, body) => body ? `<div class="sm-sec"><h3>${title}</h3>${body}</div>` : '';
  const num = (k, label, v, min, step, max = '') => `<label class="sm-field"><span>${label}</span>
    <input type="number" data-k="${k}" min="${min}" ${max !== '' ? `max="${max}"` : ''} step="${step}" value="${Math.round(v * 100) / 100}"></label>`;
  function inspector() {
    if (noting) return;  // the note form holds the panel until it is saved or cancelled
    const c = clipOf(sel), box = q('.sm-insp');
    if (!c) {
      const n = clips().length;
      box.innerHTML = `<h2>Vídeo</h2>
        ${sec('Resumo', `<dl class="sm-dl"><dt>Formato</dt><dd>${FMT[V.project.format] || V.project.format}</dd><dt>Duração</dt><dd>${tcode(total)}</dd>
          <dt>Trechos</dt><dd>${n}</dd></dl>`)}
        ${sec('Como editar', `<ul class="sm-tips"><li>Clique num trecho da linha do tempo ou num texto do vídeo para ajustar.</li>
          <li>Arraste trechos para mover; puxe as bordas para encurtar.</li><li>Arraste os textos no vídeo para mudar a altura.</li>
          <li><kbd>S</kbd> corta no cursor, <kbd>Delete</kbd> apaga, <kbd>Espaço</kbd> toca.</li>
          <li><kbd>N</kbd> faz uma nota: desenhe no vídeo e escreva o que o Claude deve mudar.</li>
          <li><kbd>I</kbd> e <kbd>O</kbd> marcam a entrada e a saída de um trecho: a nota vale para ele todo.</li>
          <li>Botão direito num trecho da linha do tempo: uma nota sobre ele.</li></ul>
          <p class="sm-hint">Para mudanças maiores, peça ao Claude: “deixe a chamada mais curta” ou “use a foto do bolo no começo”.</p>`)}`;
      return;
    }
    const name = c.type === 'block' ? BLOCK[c.block] : TYPE[c.type], media = c.type === 'video' || c.type === 'audio';
    const words = [];
    for (const k of ['text', 'sub', 'was', 'now']) if (k in c || (k === 'text' && c.type === 'text'))
      words.push(`<label class="sm-field"><span>${FIELD[k]}</span>${k === 'text' ? `<textarea data-k="text" rows="3" maxlength="1000">${esc(c.text || '')}</textarea>`
        : `<input type="text" data-k="${k}" value="${esc(c[k] || '')}" maxlength="1000">`}</label>`);
    if ('items' in c) words.push(`<label class="sm-field"><span>Itens, um por linha</span><textarea data-k="items" rows="4">${esc((c.items || []).join('\n'))}</textarea></label>`);
    if (/\*/.test(c.text || '')) words.push('<p class="sm-hint">A palavra entre *asteriscos* aparece em destaque.</p>');
    let look = '';
    if (c.type === 'text' || c.type === 'block') {
      look = `<div class="sm-row"><label class="sm-field"><span>Posição</span><select data-k="pos">${Object.entries(POS).map(([v, l]) =>
          `<option value="${v}" ${c.y == null && (c.pos || 'middle') === v ? 'selected' : ''}>${l}</option>`).join('')}
          ${c.y != null ? '<option value="" selected>Arrastado</option>' : ''}</select></label>
        <label class="sm-field sm-color"><span>Cor</span><input type="color" data-k="color" value="${esc(c.color || kit().colors[0])}"></label></div>
        <label class="sm-field"><span>Tamanho <output>${Math.round((c.size || 1) * 100)}%</output></span><input type="range" data-k="size" min="0.5" max="2" step="0.05" value="${c.size || 1}"></label>`;
      if (c.type === 'text') look += `<div class="sm-field"><span>Alinhar</span><div class="sm-seg">${[['left', 'Esquerda'], ['center', 'Centro'], ['right', 'Direita']].map(([v, l]) =>
        `<button data-set="align:${v}" aria-pressed="${(c.align || 'center') === v}">${l}</button>`).join('')}</div></div>`;
    }
    let pic = '';
    if (c.type === 'image' || c.type === 'video') {
      pic = `<label class="sm-field"><span>Movimento</span><select data-k="move">${Object.entries(MOVE).map(([v, l]) =>
          `<option value="${v}" ${(c.move || 'none') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
        <div class="sm-field"><span>Enquadrar</span><div class="sm-seg">${[['cover', 'Preencher'], ['contain', 'Inteira']].map(([v, l]) =>
          `<button data-set="fit:${v}" aria-pressed="${(c.fit || 'cover') === v}">${l}</button>`).join('')}</div></div>`;
      const alts = V.media.filter(m => m.kind === c.type);
      if (alts.length > 1) pic += `<div class="sm-field"><span>Trocar ${c.type === 'image' ? 'foto' : 'vídeo'}</span><div class="sm-swap">${alts.map(m =>
        `<button class="${m.rel === c.src ? 'on' : ''}" data-src="${esc(m.rel)}" aria-label="${esc(m.name)}">${m.kind === 'image'
          ? `<img src="${esc(m.url)}" alt="" loading="lazy">` : `<video src="${esc(m.url)}" preload="metadata" muted></video>`}</button>`).join('')}</div></div>`;
    }
    let sound = '';
    if (media) {
      const vol = c.volume ?? (c.type === 'video' ? 0 : 1);
      sound = `<label class="sm-field"><span>Volume <output>${Math.round(vol * 100)}%</output></span><input type="range" data-k="volume" min="0" max="1" step="0.05" value="${vol}"></label>`;
      if (c.type === 'audio') sound += `<div class="sm-row">${num('fade0', 'Entrada suave (s)', (c.fade || [0])[0], 0, 0.1, 10)}${num('fade1', 'Saída suave (s)', (c.fade || [0, 0])[1], 0, 0.1, 10)}</div>`;
    }
    if (words.length === 1 && !('sub' in c)) words[0] = words[0].replace(`<span>${FIELD.text}</span>`, '');
    box.innerHTML = `<div class="sm-insp-h"><h2>${esc(name)}</h2><span class="spacer"></span>
        <button class="ghost icon small" data-act="hide" aria-pressed="${!!c.hidden}" title="${c.hidden ? 'Mostrar no vídeo' : 'Esconder no vídeo'}" aria-label="Esconder no vídeo">${ic(c.hidden ? 'eyeOff' : 'eye')}</button>
        <button class="ghost icon small" data-act="del" title="Apagar (Delete)" aria-label="Apagar">${ic('trash')}</button></div>
      ${sec('Tempo', `<div class="sm-row">${num('at', 'Começa em (s)', c.at, 0, 0.1)}${num('dur', 'Dura (s)', c.dur, 0.1, 0.1)}</div>
        ${media ? `<div class="sm-row">${num('in', 'Começa do segundo', c.in || 0, 0, 0.1)}<span></span></div>` : ''}`)}
      ${sec('Texto', words.join(''))}${sec('Aparência', look)}${sec('Imagem', pic)}${sec('Som', sound)}`;
  }
  function value(el) {
    const k = el.dataset.k;
    if (k === 'items') return el.value.split('\n').map(s => s.trim()).filter(Boolean);
    if (['at', 'dur', 'volume', 'size', 'in'].includes(k)) return el.value.trim() === '' ? undefined : Number(el.value);
    return el.value;
  }

  // ---------- saving: typing waits 400 ms (one undo step a word), everything else goes at once ----------
  function change(id, kv) {
    if (pendingFor !== V.slug) { flushNow(); pendingFor = V.slug; }
    pending[id] = { ...pending[id], ...kv };
    clearTimeout(editT); editT = setTimeout(flush, 400);
  }
  // the edits go to the video they were typed in, even when the user has already left it; an answer older than the
  // newest request is dropped, so a slow reply never paints over a newer state
  const flush = guard(async () => {
    const changes = pending, slug = pendingFor, ch = brand.id; pending = {};
    if (!slug || !Object.keys(changes).length) return;
    const n = ++reqN, j = await call('/api/project_edit', { ch, slug, changes });
    if (n === reqN && V?.slug === slug) { V = { ...j, slug }; paint(false); }
  });
  function flushNow() { clearTimeout(editT); flush(); }
  const commit = guard(async op => {
    clearTimeout(editT); await flush();
    const slug = V.slug, before = new Set(clips().map(c => c.id)), n = ++reqN;
    const j = await call('/api/project_edit', { ch: brand.id, slug, ...op });
    if (n !== reqN || V?.slug !== slug) return;
    V = { ...j, slug };
    const added = clips().filter(c => !before.has(c.id));
    if (added.length === 1) sel = added[0].id;  // a split, a drop or a new text: the new piece is the one in hand
    if (!clipOf(sel)) sel = null;
    paint();
  });
  const undo = guard(async redo => {
    await flush();
    const slug = V.slug, n = ++reqN, j = await call('/api/project_undo', { ch: brand.id, slug, redo });
    if (n !== reqN || V?.slug !== slug) return;
    V = { ...j, slug }; if (!clipOf(sel)) sel = null; paint();
  });
  function pick(id) {
    if (id === sel) return;
    flushNow();
    sel = id; send({ cmd: 'select', id }); tl.select(id);
    inspector();
  }
  function seek(t) {
    now = Math.max(0, Math.min(t, total)); send({ cmd: 'seek', t: now }); tl.time(now); times();
  }

  // the player page in the iframe (same origin; it only takes commands from this page)
  const send = m => { const w = q('#sm-player')?.contentWindow; if (w && V) w.postMessage(m, location.origin); };
  addEventListener('message', e => {
    const fr = q('#sm-player');
    if (!fr || e.source !== fr.contentWindow || e.origin !== location.origin || !V) return;
    const m = e.data || {};
    if (m.ev === 'hello') return paint(false);
    if (m.ev === 'pick') return pick(m.id);
    if (m.ev === 'move') return commit({ changes: { [m.id]: { y: m.y } } });  // a text dragged on the picture
    if (m.ev === 'loaded') { total = m.duration; times(); }
    if (m.ev === 'time') {
      now = m.t; times(); tl.time(m.t);
      if (!m.playing && playing) setPlaying(false);
    }
  });
  function setPlaying(on) {
    playing = on;
    const b = q('[data-act=play]'); b.innerHTML = ic(on ? 'pause' : 'play'); b.setAttribute('aria-label', on ? 'Pausar' : 'Tocar');
  }
  function play() { setPlaying(!playing); send({ cmd: playing ? 'play' : 'pause' }); }

  // Claude changed project.json: the editor follows, a moment after the turn or a file write
  function onEvent(e) {
    if (!V && e.k === `${brand?.id}:_marca` && e.ev === 'result') {  // Claude may have changed brand.json: show it
      clearTimeout(reloadT); reloadT = setTimeout(guard(async () => { if (!V && $('#simple .sm-home')) { await load(); home(); } }), 700);
      return;
    }
    if (!V || e.k !== `${brand?.id}:${V.slug}` || !['tool_done', 'result'].includes(e.ev)) return;
    clearTimeout(reloadT);
    reloadT = setTimeout(guard(async () => {
      if (!V) return;
      loadNotes();  // Claude marks the notes it fixed
      const slug = V.slug, n = reqN, j = await get(`/api/project?ch=${enc(brand.id)}&slug=${enc(slug)}`);
      if (V?.slug !== slug || n !== reqN || JSON.stringify(j.project) === JSON.stringify(V.project) && j.errors.length === V.errors.length
        && j.media.length === V.media.length) return;
      V = { ...j, slug }; if (!clipOf(sel)) sel = null; paint(!$('#simple .sm-insp').contains(document.activeElement));
    }), 700);
  }

  // ---------- notes: mark a moment, draw on it, tell Claude (the channel editor's notes, on a brand video) ----------
  const loadNotes = guard(async () => {
    const slug = V.slug, j = await get(`/api/notes?ch=${enc(brand.id)}&slug=${enc(slug)}`);
    if (V?.slug === slug) { notes = j; paintNotes(); }
  });
  function paintNotes() {
    const box = q('.sm-notes'), open = notes.filter(n => n.status === 'aberta').length;
    tl.marks(notes.filter(n => n.status !== 'resolvida').map(n => ({ t: n.t0, t1: n.t1, on: n.status === 'aberta', title: n.text })));
    box.hidden = !notes.length;
    box.innerHTML = `<div class="sm-notes-h"><h2>Notas para o Claude</h2><span class="spacer"></span>
        ${open ? `<button class="primary small" data-act="notes-send">Mandar ${open === 1 ? '1 nota' : `${open} notas`}</button>` : ''}</div>
      <ol class="sm-note-l">${[...notes].sort((a, b) => a.t0 - b.t0).map(n => `<li class="${n.status === 'aberta' ? '' : 'sent'}">
        <button class="sm-note-t" data-note="${esc(n.id)}" title="Ir para este momento">${tcode(n.t0)}${n.t1 > n.t0 + 1e-3 ? '–' + tcode(n.t1) : ''}</button><span>${esc(n.text)}</span>
        <em>${{ enviada: 'Enviada', resolvida: 'Feita' }[n.status] || ''}</em>
        <button class="ghost icon small" data-note-del="${esc(n.id)}" title="Apagar a nota" aria-label="Apagar a nota">${ic('trash')}</button></li>`).join('')}</ol>`;
  }
  // ---------- I/O: the stretch a note covers (I, O, Alt+X, or the buttons on the timeline) ----------
  function mark(k) {
    io = k === 'i' ? [now, io[1]] : k === 'o' ? [io[0], now] : [null, null];
    tl.io(...io);
  }
  const ioRange = () => io[0] != null && io[1] != null && Math.abs(io[1] - io[0]) > 1e-3 ? [Math.min(...io), Math.max(...io)] : null;
  const clipName = c => c.type === 'block' ? BLOCK[c.block] || c.block : c.text || c.now || (c.src || '').split('/').pop() || TYPE[c.type] || c.type;
  function clipMenu({ clip, t }) {  // right click on the timeline: a note on that clip, on that instant, or on the I/O range
    const items = [];
    if (clip) items.push({ label: `Nota em “${clipName(clip)}”`, run: () => startNote([clip.at, clip.at + clip.dur], `${clipName(clip)}: `) });
    if (ioRange()) items.push({ label: `Nota no trecho ${tcode(ioRange()[0])}–${tcode(ioRange()[1])}`, run: () => startNote(ioRange()) });
    items.push({ label: `Nota neste ponto (${tcode(t)})`, run: () => startNote([t, t]) });
    return items;
  }
  function startNote(span = null, text = '') {
    if (noting) return q('.sm-note-text')?.focus();
    if (playing) play();
    const [t0, t1] = Array.isArray(span) ? span : ioRange() || [now, now];
    if (Math.abs(now - t0) > 1e-3) seek(t0);  // the picture under the drawing is the note's first frame
    noting = { t: t0, t1, strokes: [], cur: null };
    q('.sm-frame').classList.add('noting'); q('.sm-draw').hidden = false; fitDraw();
    q('.sm-insp').innerHTML = `<div class="sm-insp-h"><h2>Nota em ${tcode(t0)}${t1 > t0 + 1e-3 ? '–' + tcode(t1) : ''}</h2></div>
      <p class="sm-hint">Desenhe no vídeo onde quer a mudança, se ajudar, e escreva o que mudar. O Claude recebe o quadro com o desenho.</p>
      <div class="sm-field"><span>Desenhar</span><div class="sm-seg">${[['pen', 'Caneta'], ['arrow', 'Seta']].map(([v, l]) =>
        `<button data-brush="${v}" aria-pressed="${pen === v}">${ic(v)}${l}</button>`).join('')}
        <button data-act="stroke-undo" title="Apagar o último traço" aria-label="Apagar o último traço">${ic('undo')}</button></div></div>
      <label class="sm-field"><span>O que mudar</span><textarea class="sm-note-text" rows="4" maxlength="4000"
        placeholder="Ex.: o logo está pequeno, quero maior aqui"></textarea></label>
      <div class="sm-note-go"><button class="ghost" data-act="note-cancel">Cancelar</button><button class="primary" data-act="note-save">Salvar nota</button></div>`;
    const ta = q('.sm-note-text'); ta.value = text; ta.focus(); ta.setSelectionRange(text.length, text.length);
  }
  function endNote() {
    noting = null; q('.sm-frame').classList.remove('noting'); q('.sm-draw').hidden = true; inspector();
  }
  function fitDraw() {
    const c = q('.sm-draw'), r = c.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    c.width = r.width * dpr; c.height = r.height * dpr; c.getContext('2d').setTransform(dpr, 0, 0, dpr, 0, 0); c._w = r.width; c._h = r.height;
    drawNote();
  }
  const drawNote = () => { const c = q('.sm-draw'); if (noting) Sketch.paint(c.getContext('2d'), c._w, c._h, 3, [...noting.strokes, ...(noting.cur ? [noting.cur] : [])]); };
  const saveNote = guard(async () => {
    const text = q('.sm-note-text').value.trim();
    if (!text) { q('.sm-note-text').focus(); return say('Escreva o que mudar nesse momento.', true); }
    const nm = noting, slug = V.slug, [w, h] = V.project.size, frame = Math.round(nm.t * (V.project.fps || 30));
    const n = await call('/api/note', { ch: brand.id, slug, note: { video: 'project.json', t0: nm.t, t1: nm.t1, frame, text } });
    if (V?.slug !== slug) { noting = null; return; }
    endNote(); mark('x'); notes.push(n); paintNotes(); q('.sm-notes').scrollIntoView({ block: 'nearest' });
    // the picture Claude gets: this frame drawn from the layers, the strokes on top. Takes a few seconds; the note is already kept.
    framing = call('/api/note_frame', { ch: brand.id, slug, id: n.id, video: 'project.json', t: nm.t, frames: [frame],
      drawing: nm.strokes.length ? Sketch.url(Math.round(w / 2), Math.round(h / 2), nm.strokes) : null, strokes: { [frame]: nm.strokes } });
    await framing;
  });
  const sendNotes = guard(async () => {
    await framing.catch(() => {});  // a note still waiting for its picture goes with it
    const j = await call('/api/notes_send', { ch: brand.id, slug: V.slug });
    chatShown(true); say(j.sent === 1 ? '1 nota mandada ao Claude.' : `${j.sent} notas mandadas ao Claude.`);
    await loadNotes();
  });
  const delNote = guard(async id => { await call('/api/note_delete', { ch: brand.id, slug: V.slug, id }); await loadNotes(); });

  // ---------- dialogs: music, export, brand kit ----------
  function dialog(title, body, cls = '') {
    let d = $('#sm-dlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'sm-dlg'; document.body.append(d); d.addEventListener('close', () => { stopPreview(); d.innerHTML = ''; }); }
    d.className = cls;
    d.innerHTML = `<div class="dlg-head"><strong>${esc(title)}</strong><button class="ghost icon small" data-close aria-label="Fechar">✕</button></div>${body}`;
    d.querySelector('[data-close]').onclick = () => d.close();
    if (!d.open) d.showModal();
    return d;
  }
  function stopPreview() { if (preview) { preview.pause(); preview = null; previewUrl = ''; } }

  async function musicDialog() {
    const d = dialog('Escolher música', `<div class="sm-dlg-b"><input type="search" placeholder="Buscar: alegre, calma, piano…" aria-label="Buscar música">
      <ul class="sm-songs"><li class="sm-hint">Carregando…</li></ul></div>`, 'sm-music-dlg');
    const list = async qs => {
      const j = await get(`/api/library?kind=music&cleared=1&limit=80&q=${enc(qs)}`);
      d.querySelector('.sm-songs').innerHTML = j.items.length ? j.items.map(it => `<li>
          <button class="ghost icon small" data-hear="${esc(it.url)}" aria-label="Ouvir ${esc(it.name)}">${ic('play')}</button>
          <span class="sm-song-t"><strong>${esc(it.name.replace(/\.[^.]+$/, ''))}</strong><small>${it.dur ? clock(it.dur) : ''}${it.license ? ` · ${esc(it.license)}` : ''}</small></span>
          <button class="small" data-use="${esc(it.path)}">Usar</button></li>`).join('')
        : `<li class="sm-hint">${qs ? 'Nada com essa palavra.' : 'Ainda não há músicas liberadas para uso comercial.'} Peça ao Claude: “coloque uma música alegre e sem direitos autorais”.</li>`;
    };
    let t = 0;
    d.querySelector('input').oninput = e => { clearTimeout(t); t = setTimeout(guard(() => list(e.target.value)), 250); };
    d.querySelector('.sm-songs').onclick = guard(async e => {
      const hear = e.target.closest('[data-hear]'), use = e.target.closest('[data-use]');
      if (hear) {
        const same = previewUrl === hear.dataset.hear; stopPreview();
        d.querySelectorAll('[data-hear]').forEach(b => b.innerHTML = ic('play'));
        if (same) return;
        preview = new Audio(hear.dataset.hear); previewUrl = hear.dataset.hear; hear.innerHTML = ic('pause');
        const off = () => { if (previewUrl === hear.dataset.hear) stopPreview(); hear.innerHTML = ic('play'); };
        preview.onended = off; preview.play().catch(off);
      }
      if (use) {
        use.disabled = true;
        const slug = V.slug;
        try { const j = await call('/api/project_music', { ch: brand.id, slug, path: use.dataset.use }); if (V?.slug === slug) { V = { ...j, slug }; paint(); } }
        finally { use.disabled = false; }
        d.close(); say('Música trocada');
      }
    });
    await guard(list)('');
  }

  // export runs in the background (a server thread): a card in the sidebar follows it on every page, and the finished
  // video opens in a dialog from there. After a reload the cards come back from /api/export until closed.
  const exportVideo = guard(async () => {
    await flush();
    await call('/api/export', { ch: brand.id, slug: V.slug });
    say('Exportando em segundo plano. Pode continuar usando o app.');
  });
  function onExport(e, replay = false) {
    let t = $('#sm-exp-tray');
    if (!t) {
      t = document.createElement('div'); t.id = 'sm-exp-tray'; t.setAttribute('role', 'status');
      $('#side').insertBefore(t, $('#side .side-foot'));
    }
    const pct = e.stage === 'frames' ? e.frame / e.of : e.stage === 'audio' ? 1 : null;
    const text = { start: 'Começando…', proxy: 'Preparando os vídeos…', audio: 'Mixando o som…', done: 'Pronto',
      error: 'Não deu para exportar: ' + e.error }[e.stage] || `Desenhando o vídeo… ${Math.round(100 * pct)}%`;
    const end = e.stage === 'done' || e.stage === 'error';
    t.className = e.stage === 'error' ? 'bad' : '';
    t.innerHTML = `<div class="sm-exp-h"><strong title="${esc(e.title)}">${esc(e.title)}</strong>
        ${end ? '<button class="ghost icon small" data-x="close" aria-label="Fechar">✕</button>' : ''}</div>
      <span>${esc(text)}</span>${end ? '' : `<progress max="1"${pct == null ? '' : ` value="${pct}"`}></progress>`}
      ${e.stage === 'done' ? '<button class="primary small" data-x="see">Ver o vídeo</button>' : ''}`;
    t.onclick = ev => {
      const x = ev.target.closest('[data-x]')?.dataset.x;
      if (!x) return;
      t.remove(); call('/api/export_seen', { ch: e.ch, slug: e.slug }).catch(() => {});
      if (x === 'see') doneDialog(e);
    };
    if (e.stage === 'done' && !replay) { say('Vídeo exportado.'); guard(load)(); }
  }
  get('/api/export').then(l => l.forEach(e => onExport(e, true))).catch(() => {});
  function doneDialog(e) {
    const d = dialog('Vídeo exportado', `<div class="sm-dlg-b sm-exp"><div class="sm-exp-done"><video src="${esc(e.url)}" controls playsinline></video>
      <div class="sm-exp-acts"><button class="primary" data-x="phone">Mandar para o celular</button>
        <button data-x="folder">Mostrar na pasta</button><button data-x="copy">Copiar texto do post</button></div>
      <div class="sm-qr" hidden></div></div></div>`, 'sm-exp-dlg');
    const box = d.querySelector('.sm-exp-done'), name = e.mp4.split(/[\\/]/).pop();
    box.onclick = guard(async ev => {
      const x = ev.target.closest('[data-x]')?.dataset.x;
      if (x === 'folder') await call('/api/reveal', { p: e.mp4 });
      if (x === 'copy') {
        const post = V?.slug === e.slug ? V.post : (await get(`/api/project?ch=${enc(e.ch)}&slug=${enc(e.slug)}`)).post;
        if (!post) return say('Este vídeo ainda não tem texto de post.', true);
        await navigator.clipboard.writeText(post); say('Texto do post copiado');
      }
      if (x === 'phone') {
        const j = await call('/api/share', { ch: e.ch, slug: e.slug, name }), qr = qrcode(0, 'M');
        qr.addData(j.url); qr.make();
        const mins = Math.max(1, Math.round((j.until * 1000 - Date.now()) / 60000));
        const el = box.querySelector('.sm-qr'); el.hidden = false;
        el.innerHTML = `${qr.createSvgTag({ cellSize: 5, margin: 3, scalable: true })}<div><strong>Aponte a câmera do celular</strong>
          <p class="sm-hint">O celular precisa estar no mesmo Wi-Fi deste computador. O link para de funcionar em ${mins} minutos.</p>
          <code>${esc(j.url)}</code></div>`;
      }
    });
  }

  // a new brand is a page of its own: the owner pastes whatever the business already has (links, folders on this PC), the
  // app makes the brand from it at once and the brand page's Claude completes the rest (/api/brand_from). Or by hand.
  // Editing an existing brand is a dialog with every field.
  function newBrandPage() {
    hide(); brand = null;
    document.body.classList.add('simple-on');
    for (const v of ['#studio', '#episodes', '#editor', '#crumbs', '#new-ep', ...Object.keys(VIEWS).map(v => '#' + v)]) $(v).hidden = true;
    Editor.hide(); chatShown(false);
    document.querySelectorAll('#side .side-item').forEach(b => b.setAttribute('aria-current', String(b.id === 'new-brand')));
    $('#simple').hidden = false;
    $('#simple').innerHTML = `<section class="sm-newb"><h1>Nova marca</h1>
      <p class="sm-newb-p">Mande para o Claude o que a empresa já tem, o que for: o site, o Instagram, o Google Maps, o cardápio, uma pasta do computador com o logo e as fotos. Ele lê tudo e monta a marca: nome, cores, letra, logo, WhatsApp e jeito de falar.</p>
      <form class="sm-from" novalidate>
        <label class="sm-field"><span>Links e pastas <small>um por linha</small></span>
          <textarea name="sources" rows="6" spellcheck="false" placeholder="padariasol.com.br&#10;@padariasol&#10;C:\\Users\\voce\\Desktop\\Fotos da padaria"></textarea></label>
        <p class="sm-hint">Para colar o caminho de uma pasta: clique nela com o botão direito e escolha Copiar como caminho.</p>
        <p class="sm-err" role="alert"></p>
        <div class="sm-go"><button class="primary" type="submit">Criar marca</button>
          <button type="button" class="link sm-manual">Prefiro preencher à mão</button></div></form></section>`;
    const f = $('#simple .sm-from'), err = f.querySelector('.sm-err'), btn = f.querySelector('[type=submit]');
    f.querySelector('.sm-manual').onclick = () => { f.remove(); $('#simple .sm-newb-p').remove(); kitDialog(true, $('#simple .sm-newb')); };
    f.onsubmit = async e => {
      e.preventDefault();
      const sources = f.elements.sources.value.split('\n').map(x => x.trim()).filter(Boolean);
      if (!sources.length) { err.textContent = 'Cole pelo menos um link ou o caminho de uma pasta.'; return f.elements.sources.focus(); }
      btn.disabled = true; btn.textContent = 'Lendo…'; err.textContent = '';
      try {
        const b = await call('/api/brand_from', { sources });
        brand = { id: b.id };
        await refresh();
        const ch = DATA.channels.find(c => c.id === b.id);
        if (ch) { railItem(ch); LATE.splice(0).forEach(m => SSE.onmessage(m)); }  // as a new channel does (app.js)
        window.show(b.id);
        say('Marca criada. O Claude está lendo tudo e completa o resto no chat.');
      } catch (x) { err.textContent = x.message; btn.disabled = false; btn.textContent = 'Criar marca'; }
    };
    f.elements.sources.focus();
  }

  function kitDialog(fresh, page = null) {
    const k = fresh ? { name: '', handle: '', about: '', tone: '', whatsapp: '', colors: ['#F28C28', '#1B1510', '#FFF6EC'], font: 'Montserrat' } : kit();
    const fonts = META.fonts;
    const form = `<form class="sm-dlg-b sm-kit" novalidate>
      <div class="sm-kit-sign"></div>
      <div class="sm-field sm-scan"><label for="sm-link">Site e Instagram da empresa <small>um ou os dois</small></label>
        <div class="sm-scan-row"><input type="text" id="sm-link" name="link" maxlength="300" autocomplete="url" value="${esc(k.site || '')}" placeholder="Site: padariasol.com.br" aria-label="Site da empresa">
          <input type="text" name="link_ig" maxlength="300" value="${esc(k.handle || '')}" placeholder="Instagram: @padariasol" aria-label="Instagram da empresa">
          <button type="button" class="sm-scan-b">Buscar</button></div>
        <p class="sm-scan-msg" role="status">Cole o site, o Instagram ou os dois, e o app pega o nome, as cores, a letra, o telefone e o logo. Depois confira e corrija o que estiver errado.</p></div>
      <label class="sm-field"><span>Nome da empresa</span><input type="text" name="name" maxlength="40" required value="${esc(k.name)}" placeholder="Ex.: Padaria Sol"></label>
      <div class="sm-row"><label class="sm-field"><span>@ do Instagram</span><input type="text" name="handle" maxlength="31" value="${esc(k.handle)}" placeholder="@padariasol"></label>
        <label class="sm-field"><span>WhatsApp <small>opcional</small></span><input type="text" name="whatsapp" maxlength="25" value="${esc(k.whatsapp || '')}" placeholder="(19) 99999-0000"></label></div>
      <label class="sm-field"><span>O que a empresa faz</span><input type="text" name="about" maxlength="1000" value="${esc(k.about)}" placeholder="Padaria artesanal no centro de Campinas"></label>
      ${page ? '' : `<label class="sm-field"><span>Jeito de falar <small>opcional</small></span><input type="text" name="tone" maxlength="500" value="${esc(k.tone || '')}" placeholder="Alegre e próximo, sem gírias"></label>`}
      ${fresh ? '' : `<div class="sm-field sm-voice"><label for="sm-voice">Voz da narração <small>a mesma em todos os vídeos</small></label>
        <div class="sm-scan-row"><select id="sm-voice" name="voice" disabled><option value="">Carregando…</option></select>
          <button type="button" class="ghost icon small sm-voice-hear" aria-label="Ouvir a voz" disabled>${ic('play')}</button></div>
        <p class="sm-hint" hidden></p></div>`}
      <fieldset class="sm-field"><legend>Cores</legend><div class="sm-colors">${['Principal', 'Escura', 'Clara'].map((l, i) =>
        `<label><input type="color" name="c${i}" value="${esc(k.colors[i] || '#ffffff')}"><span>${l}</span></label>`).join('')}</div></fieldset>
      <fieldset class="sm-field"><legend>Letra</legend><div class="sm-fonts">${fonts.map(f =>
        `<label class="sm-pill"><input type="radio" name="font" value="${esc(f)}" ${k.font === f ? 'checked' : ''}><span style="font-family:'${esc(f)}'">${esc(f)}</span></label>`).join('')}</div></fieldset>
      <div class="sm-field"><span>Logo <small>PNG ou JPG</small></span>
        <label class="sm-file"><input type="file" name="logo" accept="image/png,image/jpeg,image/webp" hidden><span class="sm-file-b">Escolher arquivo</span>
          <span class="sm-file-n">${fresh || !brand.logo ? 'Nenhum logo ainda' : 'Logo atual mantido'}</span></label></div>
      <p class="sm-err" role="alert"></p>
      <div class="sm-go"><button class="primary" type="submit">${fresh ? 'Criar marca' : 'Salvar'}</button>
        ${fresh ? '' : '<button type="button" class="sm-del">Excluir marca</button>'}</div></form>`;
    let d;
    if (page) { page.insertAdjacentHTML('beforeend', form); d = page; } else d = dialog(fresh ? 'Nova marca' : 'Editar marca', form, 'sm-kit-dlg');
    const close = () => { if (!page) d.close(); };
    const f = d.querySelector('form');
    if (page) f.querySelector('.sm-scan').hidden = true;  // by hand: Nova marca's links already had their turn
    const vs = f.elements.voice;  // the brand's ElevenLabs voice: kept as it was until the list has loaded
    const read = () => { const x = new FormData(f); return { name: x.get('name').trim(), handle: x.get('handle'), whatsapp: x.get('whatsapp'), about: x.get('about'), site: f.dataset.site ?? k.site ?? '',
      tone: x.get('tone') ?? k.tone, colors: [x.get('c0'), x.get('c1'), x.get('c2')], font: x.get('font') || 'Montserrat',
      voice: !vs || vs.disabled ? k.voice : vs.value ? { id: vs.value, name: vs.selectedOptions[0].dataset.n } : null }; };
    if (vs) {
      const hear = f.querySelector('.sm-voice-hear');
      get('/api/voices').then(j => {
        vs.innerHTML = `<option value="">O Claude escolhe a cada vídeo</option>` + j.voices.map(v => `<option value="${esc(v.id)}" data-n="${esc(v.name)}" data-p="${esc(v.preview || '')}"
          ${k.voice?.id === v.id ? 'selected' : ''}>${esc([v.name, v.gender, v.accent].filter(Boolean).join(' · '))}</option>`).join('');
        vs.disabled = hear.disabled = false;
      }).catch(e => {
        const h = vs.closest('.sm-voice').querySelector('.sm-hint'); h.hidden = false;
        h.textContent = /chave/.test(e.message) ? 'Para escolher a voz, coloque a chave da ElevenLabs em Configuração.' : e.message;
        vs.innerHTML = `<option>${esc(k.voice?.name || 'Sem voz')}</option>`; });
      hear.onclick = () => {
        const p = vs.selectedOptions[0]?.dataset.p; stopPreview();
        if (p) { preview = new Audio(p); previewUrl = p; preview.play().catch(() => {}); }
      };
    }
    const live = () => { const n = read(); d.querySelector('.sm-kit-sign').innerHTML = sign({ ...n, name: n.name || 'Sua empresa' }, fresh ? null : brand.logo); };
    f.oninput = live; live();
    let found = null;  // the logo the scan brought, used when no file is picked
    let made = null;  // the new brand's id once created, so a retry saves it instead of making a second one
    BrandScan.attach(f, { call, changed: (file, url) => {  // a new page read: its logo (or none) replaces the last one
      found = file; live();
      if (url) d.querySelector('.sm-kit-sign .sm-logo')?.replaceWith(Object.assign(document.createElement('img'), { className: 'sm-logo', src: url, alt: '' }));
    } });
    const del = f.querySelector('.sm-del');
    if (del) del.onclick = () => { const ch = DATA.channels.find(c => c.id === brand.id); if (ch) { close(); delChannel(ch); } };
    f.elements.logo.onchange = e => { f.querySelector('.sm-file-n').textContent = e.target.files[0]?.name || ''; f.querySelector('.sm-file').closest('.sm-field').classList.remove('sm-miss'); };
    f.onsubmit = async e => {
      e.preventDefault();
      const n = read(), err = f.querySelector('.sm-err'), btn = f.querySelector('[type=submit]');
      if (!n.name) { err.textContent = 'Dê um nome à sua marca.'; f.elements.name.closest('.sm-field').hidden = false; return f.elements.name.focus(); }
      btn.disabled = true; err.textContent = '';
      try {
        if (fresh && made) await call('/api/brand_save', { ch: made, kit: n });  // a retry after the logo failed: the brand exists
        else if (fresh) {
          const b = await call('/api/brand_new', { name: n.name, about: n.about, handle: n.handle, kit: n });
          made = b.id;
          brand = { id: b.id };
          await refresh();
          const ch = DATA.channels.find(c => c.id === b.id);
          if (ch) { railItem(ch); LATE.splice(0).forEach(m => SSE.onmessage(m)); }  // as a new channel does (app.js)
        } else await call('/api/brand_save', { ch: brand.id, kit: { ...kit(), ...n } });
        const logo = f.elements.logo.files[0] || found;
        if (logo) await upload(logo, { role: 'logo' });
        close();
        if (fresh) window.show(brand.id); else { await load(); home(); }
        say(fresh ? 'Marca criada' : 'Marca salva');
      } catch (x) { err.textContent = x.message; btn.disabled = false; }
    };
    f.elements.name.focus();
  }

  // ---------- one click handler for the whole view ----------
  $('#simple').addEventListener('click', e => {
    const t = e.target.closest('[data-act], [data-open], [data-src], [data-set], [data-new], [data-note], [data-note-del], [data-brush]');
    if (!t) return;
    if (t.dataset.note) return seek(notes.find(n => n.id === t.dataset.note)?.t0 ?? now);
    if (t.dataset.noteDel) return delNote(t.dataset.noteDel);
    if (t.dataset.brush) { pen = t.dataset.brush; return t.parentNode.querySelectorAll('[data-brush]').forEach(b => b.setAttribute('aria-pressed', b === t)); }
    if (t.dataset.new) return newVideo(t.dataset.new);
    if (t.dataset.open) return guard(open)(t.dataset.open);
    if (t.dataset.src) return commit({ changes: { [sel]: { src: t.dataset.src } } });
    if (t.dataset.set) { const [k, v] = t.dataset.set.split(':'); return commit({ changes: { [sel]: { [k]: v } } }); }
    ({ home: () => guard(load)().then(home), new: () => newVideo(), kit: () => kitDialog(false), settings: () => window.ChannelSettings?.open(brand.id),
      play, start: () => seek(0), undo: () => undo(false), redo: () => undo(true), music: guard(musicDialog), export: exportVideo,
      hide: () => commit({ changes: { [sel]: { hidden: !clipOf(sel)?.hidden } } }), del: () => tl.del(),
      note: () => startNote(), 'note-save': saveNote, 'note-cancel': endNote, 'notes-send': sendNotes,
      'stroke-undo': () => { noting?.strokes.pop(); drawNote(); }, full: () => full(),
      guides: () => { guides = !guides; t.setAttribute('aria-pressed', guides); send({ cmd: 'guides', on: guides }); },
      chat: () => { const off = !document.body.classList.contains('chat-off'); chatOff(off); t.setAttribute('aria-pressed', !off); } })[t.dataset.act]?.();
  });
  $('#simple').addEventListener('dblclick', e => { const m = mediaOf(e.target.closest('[data-media]')?.dataset.media); if (m) addMedia(m); });
  $('#simple').addEventListener('dragstart', e => {
    const m = mediaOf(e.target.closest('[data-media]')?.dataset.media); if (!m) return;
    dragM = m; e.dataTransfer.effectAllowed = 'copy'; e.dataTransfer.setData('text/plain', m.name);
  });
  $('#simple').addEventListener('dragend', () => { dragM = null; });
  $('#simple').addEventListener('input', e => {
    const el = e.target, k = el.dataset.k;
    if (!k || !sel) return;
    const out = el.closest('.sm-field')?.querySelector('output');
    if (out) out.textContent = Math.round(el.value * 100) + '%';
    if (k === 'fade0' || k === 'fade1') {
      const c = clipOf(sel), f = [...(c.fade || [0, 0])]; f[k === 'fade0' ? 0 : 1] = Number(el.value) || 0;
      return change(sel, { fade: f });
    }
    if (k === 'pos') return change(sel, { pos: el.value || clipOf(sel).pos || 'middle', y: null });  // back to a fixed place
    const v = value(el); if (v !== undefined) change(sel, { [k]: v });  // an emptied number field waits for a number
  });
  $('#simple').addEventListener('change', e => {
    if (e.target.dataset.up === 'kit') upKit(e.target);
    if (e.target.dataset.up === 'home') upHome(e.target);
    if (e.target.dataset.up === 'video') upVideo(e.target);
  });
  addEventListener('keydown', e => {
    if ($('#simple').hidden || !V || !tl || e.target.closest('input, textarea, select, [contenteditable]') || document.querySelector('dialog[open]')) return;
    const k = e.key, mod = e.ctrlKey || e.metaKey, fps = V.project.fps || 30;
    const keys = {
      ' ': play, Home: () => seek(0), End: () => seek(total),
      ArrowLeft: () => seek(now - (e.shiftKey ? 1 : 1 / fps)), ArrowRight: () => seek(now + (e.shiftKey ? 1 : 1 / fps)),
      s: () => tl.split() || say('Selecione um trecho e ponha o cursor no meio dele para cortar.'), S: () => keys.s(),
      Delete: () => tl.del(), Backspace: () => tl.del(), '+': () => tl.zoom(1.5), '=': () => tl.zoom(1.5), '-': () => tl.zoom(1 / 1.5),
      Escape: () => noting ? endNote() : pick(null), n: () => startNote(), N: () => startNote(),
      i: () => mark('i'), I: () => mark('i'), o: () => mark('o'), O: () => mark('o'), f: () => full(), F: () => full(),
    };
    if (e.altKey && k.toLowerCase() === 'x') { e.preventDefault(); return mark('x'); }
    if (mod && k.toLowerCase() === 'z') { e.preventDefault(); return undo(e.shiftKey); }
    if (mod && k.toLowerCase() === 'y') { e.preventDefault(); return undo(true); }
    if (mod || !keys[k]) return;
    if (k === ' ' && e.target.closest('button')) e.target.blur();  // else the button's own click on keyup toggles play back
    e.preventDefault(); keys[k]();
  });

  // full screen: the picture and the side panel (the note being written, the notes, the inspector) fill the screen,
  // so drawing and notes work as before; the media bin and the timeline stay behind. Esc leaves.
  const fsEl = () => document.fullscreenElement || document.webkitFullscreenElement;
  function full(on = !fsEl()?.matches('.sm-work')) {
    const w = q('.sm-work'); if (!w) return;
    if (on) (w.requestFullscreen || w.webkitRequestFullscreen)?.call(w)?.catch?.(() => say('O navegador não deixou abrir em tela cheia.', true));
    else if (fsEl()?.matches('.sm-work')) (document.exitFullscreen || document.webkitExitFullscreen).call(document)?.catch?.(() => {});
  }
  const fullSync = () => { const b = q('.sm-fullb'); if (!b) return; const on = !!fsEl()?.matches('.sm-work');
    b.setAttribute('aria-pressed', on); b.setAttribute('aria-label', I18N.t(on ? 'Sair da tela cheia' : 'Tela cheia')); b.innerHTML = ic(on ? 'fullOff' : 'full'); };
  document.addEventListener('fullscreenchange', fullSync); document.addEventListener('webkitfullscreenchange', fullSync);

  return { show, hide, onEvent, onExport, newBrand: () => guard(async () => { META = await get('/api/brands'); newBrandPage(); })() };
})();
