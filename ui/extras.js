// Channel extras: YouTube (post, link, numbers), the episode queue, the Ideias and Configuração pages and "Exportar engine". Uses app.js globals (esc, post, cs, cur, DATA, refresh).
let YT = { client: false, channels: {} };  // channels: app channel id -> its YouTube channel name
const ytName = ch => YT.channels?.[ch];
const YTS = {};  // channel id -> { at, v: { video id: {views, likes, comments, avg_pct, avg_s} } }
const ytLoad = async () => { try { YT = await (await fetch('/api/yt')).json(); } catch {} paintTools(); ytPaint(); };
const fmtN = n => Number(n || 0).toLocaleString(I18N.locale);
async function ytStats(ch, fresh = false) {
  if (!ytName(ch)) return;
  const c = YTS[ch];
  if (!fresh && c && Date.now() - c.at < 600000) return;
  YTS[ch] = { at: Date.now(), v: c?.v || {} };
  try { const r = await fetch(`/api/yt/stats?ch=${ch}${fresh ? '&fresh=1' : ''}`); if (r.ok) YTS[ch].v = await r.json(); } catch {}
  ytPaint(); paintViews();
  if (cur === 'entregas') { prodPaint(); paint(); }
}
const usd = n => Intl.NumberFormat(I18N.locale, { style: 'currency', currency: 'USD' }).format(n || 0);
const statLine = s => s ? [`${fmtN(s.views)} views`, s.avg_pct != null && `${s.avg_pct}% assistido em média`, `${fmtN(s.likes)} likes`, s.revenue != null && `${usd(s.revenue)} de receita`].filter(Boolean).join(' · ') : '';
function paintViews() {  // the views badge on episode cards
  document.querySelectorAll('article.ep[data-slug]').forEach(a => {
    const id = STAT[a.dataset.ch]?.[a.dataset.slug]?.yt?.id, s = id && YTS[a.dataset.ch]?.v[id];
    let b = a.querySelector('.yt-views');
    if (!id) return b?.remove();
    if (!b) { b = document.createElement('p'); b.className = 'yt-views'; a.querySelector('.st')?.after(b); }
    b.textContent = s ? `▶ ${fmtN(s.views)} views${s.avg_pct != null ? ` · ${s.avg_pct}%` : ''}${s.revenue != null ? ` · ${usd(s.revenue)}` : ''}` : '▶ No YouTube';
  });
}

let UP = {}, upTimer = 0;  // "ch:slug" -> {running, pct, error, title}: uploads the app sends in the background

// ---------- Overview: the YouTube box of a delivered episode ----------
function ytPaint() {
  const box = $('#ov-yt'), st = cs();
  if (!box || !st?.ep) return;
  const es = STAT[st.ch.id]?.[st.ep], y = es?.yt, s = y && YTS[st.ch.id]?.v[y.id], on = ytName(st.ch.id);
  if (y?.id) {
    const when = y.publish_at && new Date(y.publish_at) > new Date() ? `Agendado para ${new Date(y.publish_at).toLocaleString(I18N.locale, { dateStyle: 'short', timeStyle: 'short' })}` : '';
    box.innerHTML = `<h3>YouTube</h3><p><a href="https://youtu.be/${esc(y.id)}" target="_blank" rel="noopener">youtu.be/${esc(y.id)}</a>${when ? ` · <span>${esc(when)}</span>` : ''}</p>
      ${on ? `<p class="yt-stat">${esc(statLine(s) || 'Números chegam alguns minutos depois de postar.')}</p>` : ''}
      ${y.thumb_error ? `<p class="nf-err">Thumbnail não enviada: ${esc(y.thumb_error)}</p>` : ''}
      <div class="acts">${on ? '<button class="ghost small" data-yt="refresh">Atualizar números</button>' : ''}<button class="ghost small" data-yt="unlink">Desvincular</button></div>`;
    if (on && !YTS[st.ch.id]) ytStats(st.ch.id);
    return;
  }
  const u = UP[`${st.ch.id}:${st.ep}`];
  if (u?.running) {
    box.innerHTML = `<h3>YouTube</h3><p class="yt-stat">${u.pct < 100 ? `Enviando… ${u.pct}%` : 'O YouTube está recebendo o vídeo…'}</p>
      <progress class="yt-prog" max="100" value="${u.pct}"></progress><p class="nf-help">Pode continuar usando o app.</p>`;
    return;
  }
  box.innerHTML = `<h3>YouTube</h3>${u?.error ? `<p class="nf-err">Não postou: ${esc(u.error)}</p>` : ''}<div class="acts">${on ? '<button class="primary" data-yt="post">Postar no YouTube</button>'
    : `<button class="${YT.client ? 'primary' : 'ghost'}" data-yt="setup">${YT.client ? 'Conectar YouTube' : 'Configurar YouTube'}</button>`}
    <button class="ghost small" data-yt="link">Já postei: colar o link</button></div>`;
}

const dlg = document.createElement('dialog');
dlg.id = 'ytd'; document.body.append(dlg);
const dlgHead = t => `<div class="dlg-head"><strong>${t}</strong><button type="button" class="ghost icon" data-x aria-label="Fechar" title="Fechar"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>`;
const dlgErr = t => { const p = dlg.querySelector('.nf-err'); p.textContent = t; };
let ytPoll = 0;
dlg.addEventListener('close', () => clearInterval(ytPoll));
dlg.addEventListener('click', e => { if (e.target.closest('[data-x]')) dlg.close(); });

function setupDlg(ch) {
  const was = ytName(ch.id), had = YT.money?.includes(ch.id);
  dlg.innerHTML = `<form method="dialog" novalidate>${dlgHead('Configurar YouTube')}
    <p class="dlg-note">Cada canal do app posta no seu próprio canal do YouTube. Na tela do Google, escolha o canal de ${esc(ch.name)}.</p>
    ${was ? '<p class="dlg-note">Para reconectar, deixe o JSON vazio e clique em Conectar. Na tela do Google, marque todas as permissões, inclusive a de receita.</p>' : ''}
    <p class="dlg-note">O app posta pelo seu próprio app do Google (gratuito). Faça uma vez:</p>
    <ol class="yt-steps"><li>Abra <a href="https://console.cloud.google.com/" target="_blank" rel="noopener">console.cloud.google.com</a> e crie um projeto.</li>
      <li>Em APIs e serviços, ative "YouTube Data API v3" e "YouTube Analytics API".</li>
      <li>Tela de consentimento OAuth: tipo Externo, e adicione o seu e-mail como usuário de teste.</li>
      <li>Credenciais › Criar ID do cliente OAuth › tipo "App para computador" › baixe o JSON.</li>
      <li>Cole o conteúdo do JSON abaixo e clique em Conectar.</li></ol>
    <label class="nf"><span>JSON do cliente</span><textarea name="j" rows="4" placeholder='{"installed":{"client_id":"…apps.googleusercontent.com","client_secret":"…"}}'></textarea></label>
    <p class="nf-help">${YT.client ? 'Já há um cliente salvo: deixe vazio para usar o mesmo.' : 'Fica salvo só neste PC, em youtube.json.'}${was ? ` Conectado a ${esc(was)}.` : ''}</p>
    <p class="nf-err" role="alert"></p>
    <div class="nf-acts">${was ? '<button type="button" class="ghost" data-forget style="margin-right:auto">Desconectar</button>' : ''}<button type="button" class="ghost" data-x>Cancelar</button><button class="primary">Conectar</button></div></form>`;
  dlg.querySelector('[data-forget]')?.addEventListener('click', async () => { await post('/api/yt/forget', { ch: ch.id }); delete YTS[ch.id]; dlg.close(); ytLoad(); });
  dlg.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    const j = dlg.querySelector('[name=j]').value.trim();
    if (j) { const r = await post('/api/yt/client', { text: j }); if (!r.ok) return dlgErr('Esse JSON não tem client_id e client_secret de um app do Google.'); }
    else if (!YT.client) return dlgErr('Cole o JSON do cliente OAuth.');
    const r = await post('/api/yt/connect', { ch: ch.id });
    if (!r.ok) return dlgErr('Não deu para abrir o login do Google.');
    dlgErr(''); dlg.querySelector('.nf-help').textContent = 'Uma aba do navegador abriu: entre na conta do canal e permita. Esta janela fecha sozinha.';
    clearInterval(ytPoll);
    ytPoll = setInterval(async () => { await ytLoad(); if (ytName(ch.id) && (ytName(ch.id) !== was || (!had && YT.money?.includes(ch.id)))) { dlg.close(); ytStats(ch.id, true); } }, 2500);
  };
  dlg.showModal();
}

function postDlg(st) {
  const info = st.assets?.info || {}, local = d => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const vis = [['private', 'Privado'], ['unlisted', 'Não listado'], ['public', 'Público'], ['schedule', 'Agendar']];
  dlg.innerHTML = `<form method="dialog" novalidate>${dlgHead('Postar no YouTube')}
    <p class="dlg-note">Envia o vídeo entregue para ${esc(ytName(st.ch.id) || 'o seu canal')}. Vídeos verticais de até 3 minutos viram Shorts.</p>
    <h3 class="nf-group">Detalhes</h3>
    <label class="nf"><span>Título <small class="nf-count" data-of="title"></small></span><input name="title" maxlength="100" value="${esc(info.title || st.ep.replace(/_/g, ' '))}"></label>
    <label class="nf"><span>Descrição <small class="nf-count" data-of="desc"></small></span><textarea name="desc" rows="4" maxlength="5000">${esc(info.desc || '')}</textarea></label>
    <label class="nf"><span>Tags</span><input name="tags" value="${esc((info.tags || []).join(', '))}" placeholder="separadas por vírgula"></label>
    <p class="nf-help">A capa é o arquivo thumb.jpg (ou thumb.png) da pasta entrega. Sem ele, o YouTube escolhe um quadro.</p>
    <h3 class="nf-group">Visibilidade</h3>
    <div class="nf seg nf-vis" role="radiogroup" aria-label="Visibilidade">${vis.map(([v, t], i) => `<label><input type="radio" name="privacy" value="${v}"${i ? '' : ' checked'}><span>${t}</span></label>`).join('')}</div>
    <label class="nf" hidden data-when><span>Data e hora</span><input type="datetime-local" name="at" min="${local(new Date())}"></label>
    <p class="nf-help" hidden data-when-note></p>
    <p class="nf-err" role="alert"></p>
    <div class="nf-acts"><button type="button" class="ghost" data-x>Cancelar</button><button class="primary">Postar agora</button></div></form>`;
  const f = dlg.querySelector('form'), sched = () => f.privacy.value === 'schedule';
  const sync = () => {
    for (const c of f.querySelectorAll('.nf-count')) { const n = f[c.dataset.of].value.length, m = f[c.dataset.of].maxLength; c.textContent = `${n}/${m}`; c.classList.toggle('full', n >= m); }
    f.querySelector('[data-when]').hidden = !sched();
    const at = sched() && f.at.value && new Date(f.at.value), note = f.querySelector('[data-when-note]');
    note.hidden = !at;
    if (at) note.textContent = I18N.t(`Fica privado até ${at.toLocaleString(I18N.locale, { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}. Depois vira público.`);
    f.querySelector('.primary').textContent = I18N.t(sched() ? 'Agendar postagem' : 'Postar agora');
  };
  f.oninput = sync; sync();
  f.onsubmit = async e => {
    e.preventDefault();
    const at = sched() && f.at.value && new Date(f.at.value);
    if (!f.title.value.trim()) return dlgErr('O título não pode ficar vazio.');
    if (sched() && !at) return dlgErr('Escolha a data e a hora da postagem.');
    if (at && at < new Date()) return dlgErr('A data do agendamento já passou.');
    const b = f.querySelector('.primary'); b.disabled = true; upHide.delete(`${st.ch.id}:${st.ep}`);
    const r = await post('/api/yt/upload', { ch: st.ch.id, slug: st.ep, title: f.title.value, desc: f.desc.value, tags: f.tags.value.split(',').map(t => t.trim()).filter(Boolean),
      privacy: at ? 'public' : f.privacy.value, publish_at: at ? at.toISOString().replace(/\.\d+Z$/, 'Z') : null }).catch(() => null);
    const j = r && await r.json().catch(() => ({}));
    if (!r?.ok) { b.disabled = false; sync(); return dlgErr(`Não postou: ${j?.error || 'sem resposta do app'}.`); }
    dlg.close(); upLoad();
  };
  dlg.showModal();
}

// ---------- uploads in the background: the progress in the episode's box and in a corner of the app ----------
const upHide = new Set();  // failures the user closed
async function upLoad() {
  const was = UP;
  try { UP = await (await fetch('/api/yt/uploads')).json(); } catch { return; }
  clearTimeout(upTimer);
  if (Object.values(UP).some(u => u.running)) upTimer = setTimeout(upLoad, 1500);
  upCorner(); ytPaint(); prodPaint();
  if (Object.keys(was).some(k => was[k].running && !UP[k]?.running)) { await refresh(); ytPaint(); }
}
function upCorner() {
  const box = $('#toasts');
  box.querySelectorAll('.toast.up').forEach(t => { if (!UP[t.dataset.up] || upHide.has(t.dataset.up)) t.remove(); });
  for (const [k, u] of Object.entries(UP)) {
    if (upHide.has(k) || (!u.running && !u.error)) continue;
    let t = box.querySelector(`.toast.up[data-up="${CSS.escape(k)}"]`);
    if (!t) { t = document.createElement('div'); t.className = 'toast up'; t.dataset.up = k; box.append(t); }
    const txt = u.running ? `YouTube: ${u.title} · ${u.pct < 100 ? u.pct + '%' : 'finalizando'}` : `Não postou ${u.title}: ${u.error}`;
    t.classList.toggle('err', !u.running);
    t.innerHTML = `<span class="toast-dot" aria-hidden="true"></span><button class="toast-go" title="${esc(txt)}">${esc(txt)}</button>
      ${u.running ? `<progress class="yt-prog" max="100" value="${u.pct}"></progress>` : '<button class="toast-x ghost icon" aria-label="Fechar aviso"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>'}`;
  }
}
$('#toasts').addEventListener('click', e => {
  const t = e.target.closest('.toast.up');
  if (!t) return;
  const k = t.dataset.up, i = k.indexOf(':'), ch = k.slice(0, i), slug = k.slice(i + 1);
  if (e.target.closest('.toast-x')) { upHide.add(k); return t.remove(); }
  if (e.target.closest('.toast-go')) { store.set('ss.ep.' + ch, slug); show(ch, 'studio'); setPage('ov'); }
});

function linkDlg(st) {
  dlg.innerHTML = `<form method="dialog" novalidate>${dlgHead('Vincular vídeo do YouTube')}
    <p class="dlg-note">Para um episódio que você postou fora do app. Ele vai para Postados e mostra os números.</p>
    <label class="nf"><span>Link</span><input name="url" placeholder="https://youtube.com/shorts/…"></label>
    <p class="nf-err" role="alert"></p>
    <div class="nf-acts"><button type="button" class="ghost" data-x>Cancelar</button><button class="primary">Vincular</button></div></form>`;
  dlg.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    const r = await post('/api/yt/link', { ch: st.ch.id, slug: st.ep, url: e.target.url.value });
    if (!r.ok) return dlgErr('Isso não parece um link do YouTube.');
    dlg.close(); await refresh(); ytStats(st.ch.id, true);
  };
  dlg.showModal();
}

$('#page').addEventListener('click', async e => {
  const b = e.target.closest('[data-yt]'), st = cs();
  if (!b || !st?.ep) return;
  const k = b.dataset.yt;
  if (k === 'setup') return setupDlg(st.ch);
  if (k === 'post') return postDlg(st);
  if (k === 'link') return linkDlg(st);
  if (k === 'refresh') { b.disabled = true; return ytStats(st.ch.id, true); }
  if (k === 'unlink' && confirm(I18N.t('Desvincular este vídeo do episódio? O vídeo continua no YouTube.'))) { await post('/api/yt/link', { ch: st.ch.id, slug: st.ep, url: '' }); await refresh(); ytPaint(); }
});

// ---------- the queue of topics: the channel starts the next one by itself when it is free ----------
const qNote = ch => I18N.t((ch.mode?.mode || 'review') === 'auto' ? 'Quando o canal fica livre, o próximo tema vai sozinho do roteiro até a postagem agendada.'
  : 'Quando o canal fica livre, o próximo tema começa sozinho e para no roteiro, esperando o seu OK.');
function qBox(box, ch, onq) {  // the list with ↑ and ✕ plus an add box; the channel home and the Ideias page both use it
  box.innerHTML = `<form class="qadd"><input name="t" maxlength="2000" placeholder="${esc(I18N.t('Tema do próximo episódio'))}" aria-label="${esc(I18N.t('Tema novo'))}">
    <button>${I18N.t('Adicionar à fila')}</button></form><ol class="qlist"></ol>`;
  const ol = box.querySelector('ol');
  let q = [];
  const paint = v => {
    if (!v) return;
    q = v; onq?.(q);
    const up = I18N.t('Passar para cima'), del = I18N.t('Tirar da fila');
    ol.innerHTML = q.length ? q.map((t, i) => `<li><span>${esc(t)}</span>${i ? `<button type="button" class="ghost icon" data-qup="${i}" title="${esc(up)}" aria-label="${esc(up)}">↑</button>` : ''}
      <button type="button" class="ghost icon" data-qdel="${i}" title="${esc(del)}" aria-label="${esc(del)}">✕</button></li>`).join('')
      : `<li class="none">${I18N.t('A fila está vazia. A IA usa o primeiro tema quando terminar um episódio.')}</li>`;
  };
  const op = async body => { const r = await post('/api/queue', { ch: ch.id, ...body }).catch(() => null); return r?.ok ? r.json() : null; };
  const load = () => fetch(`/api/queue?ch=${ch.id}`).then(r => r.json()).then(paint).catch(() => {});
  ol.onclick = async e => {
    const b = e.target.closest('button'); if (!b) return;
    const t = q[+(b.dataset.qup ?? b.dataset.qdel)];
    paint(await op(b.dataset.qup ? { up: t } : { remove: t }));
  };
  box.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    const i = e.target.t; if (!i.value.trim()) return;
    const v = await op({ add: i.value }); if (v) { i.value = ''; paint(v); }
  };
  load();
  return { load, op: async b => paint(await op(b)) };
}

// ---------- Episodes page: YouTube account, queue, export ----------
const tools = document.createElement('div');
tools.id = 'ep-tools'; tools.className = 'ep-tools';
$('#episodes .ch-main').prepend(tools);  // the top of the channel home: a settings bar, then the queue
let toolsQ = null;  // the channel home's queue box
function paintTools() {
  const ch = DATA.channels.find(c => c.id === cur);
  if (!ch) return tools.hidden = true;
  tools.hidden = false;
  const gen = ch.layout === 'generic' || ch.generic;
  if (tools.dataset.ch !== ch.id || !tools.innerHTML) {
    tools.dataset.ch = ch.id;
    tools.innerHTML = `<div class="ch-bar"><span>Automação <button class="pick" data-tool="mode" title="Quanto a IA faz sozinha neste canal"></button></span>
        <span>YouTube <button class="pick" data-tool="yt"></button></span>
        <button class="link" data-tool="hunt" title="Abre a página Ideias: vídeos do nicho que fizeram muito mais views que a média do próprio canal">Caçar ideias</button>
        <span class="ch-more">${moreMenu('chbar', mItem('data-tool="export" title="Cria um pacote .zip deste canal (skill + engine, sem episódios) que outra pessoa importa em Novo canal › Importar um canal pronto"', 'Exportar canal')
          + '<hr>' + mItem('data-tool="del"', 'Excluir canal', 'danger'))}</span></div>
      <details class="qline"><summary>Fila <span class="qn tabn"></span></summary><div class="qbox"></div><p class="q-note"></p></details>`;
    toolsQ = qBox(tools.querySelector('.qbox'), ch, q => { tools.querySelector('.qn').textContent = q.length || ''; });
  }
  tools.querySelector('[data-tool="yt"]').textContent = ytName(ch.id) || I18N.t(YT.client ? 'Conectar YouTube' : 'Configurar YouTube');
  tools.querySelector('.ch-more').hidden = !gen;  // only channels made in the app can be exported or deleted
  tools.querySelector('[data-tool="mode"]').textContent = I18N.t(MODE_L[ch.mode?.mode || 'review']);
  tools.querySelector('.q-note').textContent = qNote(ch);
}
tools.addEventListener('click', async e => {
  const b = e.target.closest('button[data-tool]'); if (!b) return;
  const ch = DATA.channels.find(c => c.id === cur);
  if (b.dataset.tool === 'yt') setupDlg(ch);
  if (b.dataset.tool === 'mode') modeDlg(ch);
  if (b.dataset.tool === 'del') return delChannel(ch);
  if (b.dataset.tool === 'hunt') { store.set('ss.ideas.ch', ch.id); show('ideas'); }
  if (b.dataset.tool === 'export') {
    b.disabled = true;
    const r = await post('/api/engine_export', { ch: ch.id, reveal: true }).catch(() => null), j = r && await r.json().catch(() => ({}));
    b.disabled = false;
    const warn = r?.ok && j.warnings?.length ? '\n\n' + I18N.t('Antes de mandar, confira:') + '\n• ' + j.warnings.join('\n• ') : '';
    alert(I18N.t(r?.ok ? `Engine exportado: ${j.path} (${j.files} arquivos). Mande esse .zip para quem vai importar.` : `Não exportou: ${j?.error || 'sem resposta do app'}.`) + warn);
  }
});
// ---------- automation per channel: Revisão / Misto / Automático ----------
const MODE_L = { review: 'Revisão', mixed: 'Misto', auto: 'Automático' };
const MODE_D = {
  review: 'Você aprova o roteiro e o teste v2, e posta quando quiser. Como sempre foi.',
  mixed: 'Você aprova só o roteiro. A IA faz o resto sozinha (testes, final, entrega) e o app posta agendado.',
  auto: 'Ninguém espera você: a IA escolhe o ângulo, aprova as próprias etapas depois das checagens e o app posta agendado. Use a fila de temas.',
};
function modeDlg(ch) {
  const m = ch.mode || { mode: 'review', times: ['18:00'] };
  dlg.innerHTML = `<form method="dialog" novalidate>${dlgHead(`Automação · ${esc(ch.name)}`)}
    <fieldset class="nf mode-opts">${Object.keys(MODE_L).map(k => `<label class="mode-opt"><input type="radio" name="mode" value="${k}"${m.mode === k ? ' checked' : ''}>
      <span><strong>${MODE_L[k]}</strong><small>${MODE_D[k]}</small></span></label>`).join('')}</fieldset>
    <label class="nf"><span>Horários de postagem</span><input name="times" value="${esc((m.times || ['18:00']).join(', '))}" placeholder="18:00, 12:00"></label>
    <p class="nf-help">Um vídeo por horário, no relógio deste PC. No Misto e no Automático, cada vídeo entregue vai para o próximo horário livre e fica público nessa hora.
      Só entra o que for entregue depois de ligar: os episódios antigos não são postados.${ytName(ch.id) ? '' : ' Conecte o YouTube deste canal para postar sozinho.'}</p>
    <p class="nf-help">No Misto e no Automático, o app aceita sozinho os pedidos de permissão do Claude neste canal, menos apagar arquivos, git push e desligar o PC: esses ainda esperam você (e avisam no celular, se o ntfy estiver ligado).</p>
    <p class="nf-err" role="alert"></p>
    <div class="nf-acts"><button type="button" class="ghost" data-x>Cancelar</button><button class="primary">Salvar</button></div></form>`;
  const f = dlg.querySelector('form');
  f.onsubmit = async e => {
    e.preventDefault();
    const times = f.times.value.split(/[,\s]+/).filter(Boolean);
    if (times.some(t => !/^([01]\d|2[0-3]):[0-5]\d$/.test(t))) return dlgErr('Use horários como 18:00, separados por vírgula.');
    const r = await post('/api/mode', { ch: ch.id, mode: f.mode.value, times }).catch(() => null);
    if (!r?.ok) return dlgErr('Não salvou.');
    ch.mode = await r.json(); dlg.close(); paintTools(); refresh();
  };
  dlg.showModal();
}

// ---------- Ideias page: the hunt (niche videos far above their own channel's average) beside the channel's queue ----------
const HUNT = {}, QD = new Set(), PICK = {};  // PICK: channel id -> Claude's picks ('busy' while it thinks)  // channel id -> last results, kept while the app is open; ids already sent to a queue
// Idiomas and Países: several at once; the hunt runs one YouTube search per language x country (each costs 1% of the daily quota)
const LANGS = [['pt', 'Português'], ['en', 'Inglês'], ['es', 'Espanhol'], ['fr', 'Francês'], ['de', 'Alemão'], ['it', 'Italiano'], ['ru', 'Russo'], ['tr', 'Turco'],
  ['ar', 'Árabe'], ['hi', 'Hindi'], ['id', 'Indonésio'], ['ja', 'Japonês'], ['ko', 'Coreano'], ['zh-Hans', 'Chinês'], ['vi', 'Vietnamita'], ['th', 'Tailandês'], ['pl', 'Polonês'], ['nl', 'Holandês']];
const REGIONS = [['BR', 'Brasil'], ['US', 'Estados Unidos'], ['GB', 'Reino Unido'], ['CA', 'Canadá'], ['AU', 'Austrália'], ['IN', 'Índia'], ['MX', 'México'], ['ES', 'Espanha'],
  ['PT', 'Portugal'], ['AR', 'Argentina'], ['CO', 'Colômbia'], ['FR', 'França'], ['DE', 'Alemanha'], ['IT', 'Itália'], ['JP', 'Japão'], ['KR', 'Coreia do Sul'],
  ['ID', 'Indonésia'], ['PH', 'Filipinas'], ['TR', 'Turquia'], ['RU', 'Rússia'], ['NG', 'Nigéria'], ['ZA', 'África do Sul']];
const PICKS = { lang: LANGS, region: REGIONS };
const picked = (f, k) => [...f.querySelectorAll(`input[name=${k}]:checked`)].map(i => i.value);
const pickTxt = (k, on) => on.length ? on.map(v => I18N.t(PICKS[k].find(l => l[0] === v)?.[1] || v)).join(', ') : I18N.t('Qualquer');
const pickSum = f => {
  for (const k in PICKS) f.querySelector(`[data-sum=${k}]`).textContent = pickTxt(k, picked(f, k));
  const n = Math.min(12, Math.max(1, picked(f, 'lang').length) * Math.max(1, picked(f, 'region').length));
  f.querySelector('.hunt-cost').textContent = n > 1 ? I18N.t(`${n} buscas · ${n}% da cota diária`) : '';
};
const multiPick = (k, label, on) => `<div class="nf multi-pick"><span>${I18N.t(label)}</span><button type="button" class="pick-btn" popovertarget="${k}-pop"><span class="pick-sum no-i18n" data-sum="${k}">${pickTxt(k, on)}</span></button>
  <div id="${k}-pop" class="pop pick-list" popover><p class="pop-title">${I18N.t('Uma busca para cada marcado')}</p>${PICKS[k].map(([v, t]) => `<label><input type="checkbox" name="${k}" value="${v}"${on.includes(v) ? ' checked' : ''}><span>${I18N.t(t)}</span></label>`).join('')}</div></div>`;
function ideasPaint() {
  const box = $('#ideas'), chs = DATA.channels;
  if (!chs.length) return box.innerHTML = `<p class="none">${I18N.t('Crie ou importe um canal primeiro.')}</p>`;
  const ch = chs.find(c => c.id === store.get('ss.ideas.ch', '')) || chs[0];
  store.set('ss.ideas.ch', ch.id);
  const opt = (v, t, sel) => `<option value="${v}"${sel ? ' selected' : ''}>${I18N.t(t)}</option>`;
  const P = store.get('ss.huntp', {}), o = (k, def) => (v, t) => opt(v, t, String(P[k] ?? def) === String(v));  // last choices, kept between visits
  const sel = (k, def, label, opts) => { const f = o(k, def); return `<label class="nf"><span>${I18N.t(label)}</span><select name="${k}">${opts.map(([v, t]) => f(v, t)).join('')}</select></label>`; };
  const yt = !!ytName(ch.id);
  box.innerHTML = `<details class="qline"><summary>${I18N.t('Fila')} <span class="qn tabn"></span></summary><div class="qbox"></div><p class="q-note">${esc(qNote(ch))}</p></details>
    <form class="ideas-bar" novalidate><label class="nf"><span>${I18N.t('Canal')}</span><select name="ch">${chs.map(c => `<option value="${esc(c.id)}"${c.id === ch.id ? ' selected' : ''}>${esc(c.name)}</option>`).join('')}</select></label>
      ${yt ? `<label class="nf ideas-q"><span>${I18N.t('Nicho')}</span><input name="q" value="${esc(store.get('ss.hunt.' + ch.id, ''))}" placeholder="${esc(I18N.t('ex.: história da China, economia'))}"></label>
        ${sel('kind', 'short', 'Formato', [['short', 'Shorts (até 4 min)'], ['medium', '4 a 20 min'], ['long', 'Mais de 20 min'], ['any', 'Todos']])}
        ${sel('days', 90, 'Período', [[7, '7 dias'], [30, '30 dias'], [90, '90 dias'], [365, '1 ano'], [0, 'Qualquer data']])}
        ${multiPick('lang', 'Idiomas', P.langs || [])}
        ${multiPick('region', 'Países', P.regions || [])}
        ${sel('order', 'viewCount', 'Busca por', [['viewCount', 'Mais vistos'], ['relevance', 'Mais relevantes'], ['date', 'Mais recentes']])}
        <button class="primary">${I18N.t('Caçar ideias')}</button><span class="hunt-cost"></span>`
      : `<p class="ideas-yt">${I18N.t('A busca usa o login do YouTube deste canal.')}</p><button type="button" class="primary" data-yt>${I18N.t(YT.client ? 'Conectar YouTube' : 'Configurar YouTube')}</button>`}</form>
    <p class="ideas-help">${I18N.t('Busca no YouTube os vídeos do nicho que tiveram muito mais views que a média do próprio canal. Cada busca gasta 1% da cota diária do YouTube.')}</p>
    ${yt ? `<form class="ideas-filt" novalidate><span class="ideas-filt-t">${I18N.t('Filtrar resultados')}</span>
      ${sel('x', 0, 'Vezes a média', [[0, 'Qualquer'], [2, '2× ou mais'], [5, '5× ou mais'], [10, '10× ou mais']])}
      ${sel('views', 0, 'Views', [[0, 'Qualquer'], [10000, '10 mil ou mais'], [100000, '100 mil ou mais'], [1000000, '1 milhão ou mais']])}
      ${sel('subs', 0, 'Inscritos do canal', [[0, 'Qualquer'], [10000, 'Até 10 mil'], [100000, 'Até 100 mil'], [1000000, 'Até 1 milhão']])}
      ${sel('sort', 'x', 'Ordenar', [['x', 'Vezes a média'], ['views', 'Views'], ['day', 'Views por dia'], ['new', 'Mais novos']])}
      <label class="chk"><input type="checkbox" name="one"${P.one ? ' checked' : ''}><span>${I18N.t('Um vídeo por canal')}</span></label>
      <span class="ideas-n"></span></form>` : ''}
    <details class="ideas-ai" hidden></details>
    <div class="ideas-chips" hidden></div>
    <section class="ideas ideas-res"><p class="nf-err" role="alert"></p><ol class="hunt-list"></ol></section>`;
  if (yt) {  // the last niches of this channel, one click searches again
    const rec = store.get('ss.huntr.' + ch.id, []);
    if (rec.length) box.querySelector('.ideas-help').insertAdjacentHTML('beforebegin', `<p class="ideas-recent"><span>${I18N.t('Buscas recentes')}</span>${rec.map(r => `<button type="button" class="hchip no-i18n" data-recent="${esc(r)}">${esc(r)}</button>`).join('')}</p>`);
  }
  const err = box.querySelector('.nf-err'), list = box.querySelector('.hunt-list'), f = yt && box.querySelector('form.ideas-bar'), flt = box.querySelector('form.ideas-filt');
  box.querySelector('form.ideas-bar').addEventListener('submit', e => e.preventDefault());
  const qb = qBox(box.querySelector('.qbox'), ch, q => { box.querySelector('.qn').textContent = q.length || ''; });
  const save = () => store.set('ss.huntp', { ...store.get('ss.huntp', {}), ...Object.fromEntries([f, flt].filter(Boolean).flatMap(x => [...x.elements]).filter(e => e.name && !['q', 'ch', 'lang', 'region'].includes(e.name)).map(e => [e.name, e.type === 'checkbox' ? e.checked : e.value])), ...(f ? { langs: picked(f, 'lang'), regions: picked(f, 'region') } : {}) });
  // the filters work on the loaded results at once, without a new search (and without spending quota)
  const num = n => Number(n || 0).toLocaleString(I18N.locale, { notation: 'compact' });
  const age = v => Math.max(1, (Date.now() - Date.parse(v.published)) / 864e5);
  const KEY = { x: v => v.x, views: v => v.views, day: v => v.views / age(v), new: v => Date.parse(v.published) };
  // click to narrow: words that repeat in the titles, and one channel (from a card)
  const S = { words: new Set(), chan: null }, chips = box.querySelector('.ideas-chips');
  const STOP = new Set('this that with from your what when have will they them their about into than then just were been more most very only also some here there like what which would could should como para pela pelo mais muito sobre quando porque uma umas numa isso esse essa esta este você voce eles elas entre depois antes sobre cada para para todo toda todos todas nunca sempre pero esto esta como cuando donde porque sobre entre desde hasta muy más shorts short video videos #shorts'.split(' '));
  const words = t => [...new Set(t.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(w => w.length > 3 && !STOP.has(w) && !/^\d+$/.test(w)))];
  const paintChips = got => {
    const n = {}; for (const v of got) for (const w of words(v.title)) n[w] = (n[w] || 0) + 1;
    const top = Object.entries(n).filter(([, c]) => c > 1).sort((a, b) => b[1] - a[1]).slice(0, 16);
    chips.hidden = !got.length || (!top.length && !S.chan && !S.words.size);
    chips.innerHTML = `<span>${I18N.t('Palavras nos títulos')}</span>${top.map(([w, c]) => `<button type="button" class="hchip no-i18n${S.words.has(w) ? ' on' : ''}" data-word="${esc(w)}" aria-pressed="${S.words.has(w)}">${esc(w)} <small>${c}</small></button>`).join('')}
      ${S.chan ? `<button type="button" class="hchip on" data-chan-x><span class="no-i18n">${esc(S.chan)}</span> ✕</button>` : ''}
      ${S.chan || S.words.size ? `<button type="button" class="link" data-clear>${I18N.t('Limpar')}</button>` : ''}`;
  };
  // "Escolher com o Claude": the shown results, the channel's style and its own numbers, 3 ideas to replicate
  const ai = box.querySelector('.ideas-ai');
  ai.open = store.get('ss.ideas.ai', true); ai.ontoggle = () => store.set('ss.ideas.ai', ai.open);
  let last = [];
  const aiPaint = () => {
    const p = PICK[ch.id], got = HUNT[ch.id] || [];
    ai.hidden = !got.length;
    const card = (k, n) => {
      const i = got.findIndex(x => x.id === k.id), v = got[i];
      return v ? `<li><a class="hunt-th" href="https://youtu.be/${esc(v.id)}" target="_blank" rel="noopener" data-prev="${i}"><img src="${esc(v.thumb)}" alt="" loading="lazy"><span class="hunt-play" aria-hidden="true"></span><b class="hunt-x">${v.x}×</b></a>
        <div class="ai-b"><span class="ai-n">${n + 1}</span><strong class="no-i18n">${esc(k.title)}</strong><small>${I18N.t('Inspirado em')} <span class="no-i18n">"${esc(v.title)}" · ${esc(v.channel)}</span></small>
          <p><b>${I18N.t('Por quê')}</b><span class="no-i18n">${esc(k.why)}</span></p><p><b>${I18N.t('Nosso ângulo')}</b><span class="no-i18n">${esc(k.angle)}</span></p>
          ${QD.has(v.id) ? `<button class="small" disabled>${I18N.t('Na fila')}</button>` : `<button type="button" class="small" data-aiq="${n}">${I18N.t('+ Fila')}</button>`}</div></li>` : '';
    };
    ai.innerHTML = `<summary><div><h3>${I18N.t('Escolha do Claude')}${p?.picks ? ` <span class="tabn">${p.picks.length}</span>` : ''}</h3><p>${I18N.t('O Claude lê os números dos resultados abaixo, o estilo deste canal e o que já funciona nele, e escolhe as 3 ideias que mais valem replicar.')}</p></div>
      <button type="button" class="primary" data-ai${p === 'busy' ? ' disabled' : ''}>${I18N.t(p === 'busy' ? 'Analisando…' : p?.picks ? 'Escolher de novo' : 'Escolher com o Claude')}</button></summary>
      ${p?.error ? `<p class="nf-err" role="alert">${esc(p.error)}</p>` : ''}${p?.picks ? `<ol class="ai-picks">${p.picks.map(card).join('')}</ol>` : ''}`;
  };
  const paint = got => {
    const F = flt ? Object.fromEntries(new FormData(flt)) : { sort: 'x' }, seen = new Set();
    paintChips(got);
    const rows = got.map((v, i) => ({ ...v, i })).filter(v => v.x >= +(F.x || 0) && v.views >= +(F.views || 0) && (!+F.subs || (v.subs ?? Infinity) <= +F.subs)
        && (!S.chan || v.channel === S.chan) && [...S.words].every(w => words(v.title).includes(w)))
      .sort((a, b) => KEY[F.sort || 'x'](b) - KEY[F.sort || 'x'](a)).filter(v => !F.one || (!seen.has(v.channel) && seen.add(v.channel)));
    last = rows; aiPaint();
    if (flt) flt.querySelector('.ideas-n').textContent = got.length ? I18N.t(`${rows.length} de ${got.length} vídeos`) : '';
    list.innerHTML = rows.length ? rows.map(v => `<li><a class="hunt-th" href="https://youtu.be/${esc(v.id)}" target="_blank" rel="noopener" data-prev="${v.i}" title="${esc(I18N.t('Assistir aqui'))}"><img src="${esc(v.thumb)}" alt="" loading="lazy"><span class="hunt-play" aria-hidden="true"></span>
      <b class="hunt-x" title="${esc(I18N.t('views deste vídeo / média de views por vídeo do canal'))}">${v.x}×</b></a>
      <div class="hunt-b"><strong>${esc(v.title)}</strong><small><button type="button" class="hunt-ch no-i18n" data-chan="${esc(v.channel)}" title="${esc(I18N.t('Mostrar só este canal'))}">${esc(v.channel)}</button>${v.subs != null ? ` · <span>${I18N.t(`${num(v.subs)} inscritos`)}</span>` : ''}</small>
      <small>${num(v.views)} views · ${num(v.views / age(v))}/${I18N.t('dia')} · ${esc(v.published)}</small></div>
      ${QD.has(v.id) ? `<button type="button" class="small" disabled>${I18N.t('Na fila')}</button>` : `<button type="button" class="small" data-addq="${v.i}">${I18N.t('+ Fila')}</button>`}</li>`).join('')
      : `<li class="nf-help">${I18N.t(got.length ? 'Nenhum vídeo passa nesses filtros.' : 'Nada acima de 1.000 views nesse período.')}</li>`;
  };
  if (flt) flt.onchange = () => { save(); if (HUNT[ch.id]) paint(HUNT[ch.id]); };
  if (f) { pickSum(f); f.onchange = e => { if (e.target.name in PICKS) pickSum(f); if (e.target.name !== 'ch' && e.target.name !== 'q') save(); }; }
  if (HUNT[ch.id]) paint(HUNT[ch.id]);
  else if (f) list.innerHTML = `<li class="empty-state"><h3>${I18N.t('Nenhuma busca ainda')}</h3><p>${I18N.t('Escolha um nicho e clique em Caçar ideias. O app procura vídeos que tiveram muito mais views que a média do canal deles.')}</p></li>`;
  box.querySelector('select[name=ch]').onchange = e => { store.set('ss.ideas.ch', e.target.value); ideasPaint(); };
  box.querySelector('[data-yt]')?.addEventListener('click', () => setupDlg(ch));
  if (f) f.onsubmit = async e => {
    e.preventDefault();
    const q = f.q.value.trim(); if (!q) return err.textContent = I18N.t('Escreva o nicho.');
    store.set('ss.hunt.' + ch.id, q); store.set('ss.huntr.' + ch.id, [q, ...store.get('ss.huntr.' + ch.id, []).filter(x => x !== q)].slice(0, 6));
    S.words.clear(); S.chan = null; delete PICK[ch.id]; err.textContent = ''; list.innerHTML = `<li class="nf-help">${I18N.t('Buscando…')}</li>`;
    const ps = new URLSearchParams({ ch: ch.id, q, kind: f.kind.value, days: f.days.value, lang: picked(f, 'lang').join(','), region: picked(f, 'region').join(','), order: f.order.value });
    const r = await fetch(`/api/yt/outliers?${ps}`).catch(() => null), j = r && await r.json().catch(() => null);
    if (!r?.ok) { list.innerHTML = ''; return err.textContent = I18N.t(`Não buscou: ${j?.error || 'sem resposta do app'}.`); }
    paint(HUNT[ch.id] = j);
  };
  const QL = (pt, en, es) => ({ en, es }[I18N.lang] || pt);  // a queue line is data (never re-translated): write it in the UI language
  const addQ = async v => {
    await qb.op({ add: QL(`Inspirado em "${v.title}" (youtu.be/${v.id}, ${v.x}x a média do canal ${v.channel}): mesma promessa, nosso ângulo`,
      `Inspired by "${v.title}" (youtu.be/${v.id}, ${v.x}x the average of the channel ${v.channel}): same promise, our angle`,
      `Inspirado en "${v.title}" (youtu.be/${v.id}, ${v.x}x el promedio del canal ${v.channel}): misma promesa, nuestro ángulo`) });
    QD.add(v.id); paint(HUNT[ch.id]);
    if (tools.dataset.ch === ch.id) toolsQ?.load();
  };
  const preview = v => {  // the video plays here; Esc or Fechar stops it
    const d = document.createElement('dialog'), tall = (v.duration_s || 0) <= 180;
    d.className = 'hunt-prev';
    d.innerHTML = `<div class="hp-v${tall ? ' tall' : ''}"><iframe src="https://www.youtube-nocookie.com/embed/${esc(v.id)}?autoplay=1&rel=0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen title="${esc(v.title)}"></iframe></div>
      <div class="hp-b"><h3 class="no-i18n">${esc(v.title)}</h3><p><span class="no-i18n">${esc(v.channel)}</span>${v.subs != null ? ` · ${I18N.t(`${num(v.subs)} inscritos`)}` : ''}</p>
        <dl><div><dt>${I18N.t('Vezes a média')}</dt><dd>${v.x}×</dd></div><div><dt>Views</dt><dd>${num(v.views)}</dd></div><div><dt>${I18N.t('Views por dia')}</dt><dd>${num(v.views / age(v))}</dd></div><div><dt>${I18N.t('Média do canal')}</dt><dd>${num(v.avg)}</dd></div></dl>
        <p class="hp-date">${esc(v.published)}</p>
        <div class="hp-acts">${QD.has(v.id) ? `<button disabled>${I18N.t('Na fila')}</button>` : `<button class="primary" data-hp="q">${I18N.t('Adicionar à fila')}</button>`}
          <a class="btn" href="https://youtu.be/${esc(v.id)}" target="_blank" rel="noopener">${I18N.t('Abrir no YouTube')}</a><button class="ghost" data-hp="x">${I18N.t('Fechar')}</button></div></div>`;
    document.body.append(d); d.showModal();
    d.onclose = () => d.remove();
    d.onclick = async e => {
      if (e.target === d || e.target.closest('[data-hp=x]')) return d.close();
      if (e.target.closest('[data-hp=q]')) { await addQ(v); d.close(); }
    };
  };
  list.onclick = async e => {
    const pv = e.target.closest('[data-prev]');
    if (pv && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); return preview(HUNT[ch.id][+pv.dataset.prev]); }
    const c = e.target.closest('[data-chan]'); if (c) { S.chan = c.dataset.chan; return paint(HUNT[ch.id]); }
    const b = e.target.closest('[data-addq]'); if (!b) return;
    b.disabled = true; await addQ(HUNT[ch.id][+b.dataset.addq]);
  };
  ai.onclick = async e => {
    const pv = e.target.closest('[data-prev]');
    if (pv && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); return preview(HUNT[ch.id][+pv.dataset.prev]); }
    const q = e.target.closest('[data-aiq]');
    if (q) {
      const k = PICK[ch.id].picks[+q.dataset.aiq], v = HUNT[ch.id].find(x => x.id === k.id);
      q.disabled = true;
      await qb.op({ add: QL(`${k.title}: ${k.angle} (inspirado em youtu.be/${v.id}, ${v.x}x a média do canal ${v.channel})`,
        `${k.title}: ${k.angle} (inspired by youtu.be/${v.id}, ${v.x}x the average of the channel ${v.channel})`,
        `${k.title}: ${k.angle} (inspirado en youtu.be/${v.id}, ${v.x}x el promedio del canal ${v.channel})`) });
      QD.add(v.id); if (tools.dataset.ch === ch.id) toolsQ?.load();
      return paint(HUNT[ch.id]);
    }
    if (!e.target.closest('[data-ai]') || !last.length) return;
    e.preventDefault(); ai.open = true;  // the button sits in the toggle's summary
    const videos = last.slice(0, 40).map(({ id, title, channel, views, x, subs, duration_s, published }) => ({ id, title, channel, views, x, subs, duration_s, published }));
    PICK[ch.id] = 'busy'; aiPaint();
    const r = await post('/api/yt/pick', { ch: ch.id, videos, lang: I18N.lang }).catch(() => null), j = r && await r.json().catch(() => null);
    PICK[ch.id] = r?.ok && j?.picks?.length ? j : { error: I18N.t(`O Claude não respondeu: ${j?.error || (r ? 'resposta vazia' : 'sem resposta do app')}.`) };
    if (ai.isConnected) aiPaint();
  };
  chips.onclick = e => {
    const w = e.target.closest('[data-word]')?.dataset.word;
    if (w) S.words.has(w) ? S.words.delete(w) : S.words.add(w);
    if (e.target.closest('[data-chan-x]')) S.chan = null;
    if (e.target.closest('[data-clear]')) { S.words.clear(); S.chan = null; }
    paint(HUNT[ch.id]);
  };
  box.querySelector('.ideas-recent')?.addEventListener('click', e => {
    const r = e.target.closest('[data-recent]'); if (!r || !f) return;
    f.q.value = r.dataset.recent; f.requestSubmit();
  });
}
window.ideasPaint = ideasPaint;

// ---------- Configuração page: what this PC needs, one button per missing piece, and the first steps ----------
const TOOL_L = {  // name, what it does, button, official page
  claude: ['Claude Code', 'O app conversa com o Claude por ele: roteiro, voz, render, tudo.', 'Instalar', 'https://docs.anthropic.com/en/docs/claude-code/setup'],
  login: ['Login no Claude', 'Sua conta do Claude (assinatura Pro ou Max) neste PC.', 'Entrar', ''],
  ffmpeg: ['FFmpeg', 'Corta, junta e mostra os vídeos e as miniaturas.', 'Instalar', 'https://www.gyan.dev/ffmpeg/builds/'],
  codex: ['ChatGPT (Codex)', 'O Codex da sua conta ChatGPT conversa no lugar do Claude nos canais e episódios que o usam.', '', 'https://developers.openai.com/codex/cli'],
  ytdlp: ['yt-dlp (opcional)', 'Baixa vídeos de referência quando você cola um link no chat.', 'Instalar', 'https://github.com/yt-dlp/yt-dlp#installation'],
};
let SETUP = null, setupPoll = 0, setupStorage = null, storageDraft = null, storageSaving = false, storageMessage = '', storageError = false;
const setupMiss = s => s.tools.filter(t => t.need && !t.ok).length + s.channels.reduce((a, c) => a + c.programs.filter(p => !p.ok).length + c.keys.filter(k => !k.ok).length, 0);
async function setupCheck(open = false, fresh = false) {  // boot: the red dot, and the page itself when something is missing
  try {
    const [s, storage] = await Promise.all([fetch('/api/setup' + (fresh ? '?fresh=1' : '')).then(r => r.json()), fetch('/api/storage').then(r => r.ok ? r.json() : null).catch(() => null)]);
    SETUP = s;
    if (storage) setupStorage = storage;
  } catch { return; }
  const miss = setupMiss(SETUP);
  $('#setup-badge').className = 'badge' + (miss ? ' wait' : ''); $('#setup-badge').textContent = miss || '';
  $('#setup-badge').title = miss ? I18N.t(`${miss} coisa${miss > 1 ? 's' : ''} faltando neste PC`) : '';
  if (open && !SETUP.ok) show('setup');
  else if (cur === 'setup') setupDraw();
}
const ICON_OK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const ICON_MISS = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 7v6M12 16.5v.5"/></svg>';
// API keys by what they do; the variable name stays below in mono. ponytail: unknown keys show the variable name only
const KEY_L = { ELEVENLABS_API_KEY: 'ElevenLabs, a voz final', FRED_API_KEY: 'FRED, dados da economia', PIXABAY_API_KEY: 'Pixabay, imagens e vídeos', PEXELS_API_KEY: 'Pexels, vídeos' };
const keyName = n => KEY_L[n] ? `${I18N.t(KEY_L[n])}<code class="setup-var">${esc(n)}</code>` : `<code>${esc(n)}</code>`;
const setupLine = (ok, name, desc, act = '', help = '') => `<li class="${ok ? 'done' : 'miss'}"><span class="s-ic">${ok ? ICON_OK : ICON_MISS}</span>
  <span class="setup-txt"><strong>${name}</strong><small>${desc}</small>${help}</span>${act ? `<span class="setup-act">${act}</span>` : ''}</li>`;
// the steps under a red program: install it here, get it from its site, read the channel's README, then check again
function howTo(s, { fix = '', url = '', readme = '', hint = '', label = 'Instalar' }) {
  const f = s.fixes[fix] || {}, run = f.state === 'running';
  const steps = [
    !fix && hint && `<li><span>${I18N.t('Rode no Terminal:')}</span><code class="setup-var">${esc(hint)}</code></li>`,
    fix && `<li><span>${I18N.t(fix === 'login' ? 'Abra o login do Claude neste PC.' : 'Instale por aqui: o app usa o winget, o instalador do Windows.')}</span>
      ${run ? `<span class="setup-run">${I18N.t(fix === 'login' ? 'Abrindo o login…' : 'Instalando… pode levar alguns minutos')}</span>`
        : `<button class="primary small" data-fix="${esc(fix)}">${I18N.t(f.state === 'fail' ? 'Tentar de novo' : label)}</button>`}
      ${f.state === 'fail' ? `<small class="nf-err">${esc(f.log || I18N.t('Não deu certo.'))}</small>` : ''}</li>`,
    url && `<li><span>${I18N.t(fix || hint ? 'Ou baixe do site oficial e instale como qualquer programa.' : 'Baixe do site oficial e instale como qualquer programa.')}</span>
      <a class="btn small" href="${esc(url)}" target="_blank" rel="noopener">${I18N.t('Abrir o site')}</a></li>`,
    readme && `<li><span>${I18N.t('O README do canal explica o que ele precisa e onde instalar.')}</span>
      <button class="small" data-readme="${esc(readme)}">${I18N.t('Abrir o README')}</button></li>`,
    fix !== 'login' && `<li><span>${I18N.t('Instalou? Confira se ficou verde.')}</span><button class="small" data-go="recheck">${I18N.t('Verificar de novo')}</button></li>`,
  ].filter(Boolean);
  return `<div class="howto"><p>${I18N.t('Como resolver')}</p><ol>${steps.join('')}</ol></div>`;
}
function storagePanel() {
  if (!setupStorage) return '';
  const projects = DATA.channels.filter(c => setupStorage.channels[c.id]);
  return `<section class="panel setup-storage"><h3>${I18N.t('Armazenamento de vídeos')}</h3>
    <p class="cs-note">${I18N.t('Pasta base para novos canais e marcas. Cada projeto terá sua própria subpasta.')}</p>
    <form class="setup-storage-form">
      <label class="cs-note" for="setup-storage-root">${I18N.t('Pasta de geração padrão')}</label>
      <div class="cs-row"><input type="text" id="setup-storage-root" name="root" value="${esc(storageDraft ?? setupStorage.root)}" autocomplete="off" spellcheck="false" required${storageSaving ? ' disabled' : ''}>
        <button class="small"${storageSaving ? ' disabled' : ''}>${I18N.t('Salvar')}</button></div>
      <button type="button" class="link small" data-go="storage-default"${storageSaving ? ' disabled' : ''}>${I18N.t('Usar pasta padrão do app')}</button>
      <p class="cs-note${storageError ? ' cs-err' : ''}" role="status">${esc(storageMessage)}</p>
    </form>
    ${projects.length ? `<div class="setup-storage-projects"><h4>${I18N.t('Projetos existentes')}</h4>
      ${projects.map(c => `<div class="cs-item"><span><strong>${esc(c.name)}</strong><code class="cs-path">${esc(setupStorage.channels[c.id])}</code></span><button class="small" data-storage-project="${esc(c.id)}">${I18N.t('Alterar pasta')}</button></div>`).join('')}</div>` : ''}</section>`;
}
function setupDraw() {
  const s = SETUP, box = $('#setup'); if (!s) return;
  const anyMp4 = DATA.channels.some(c => c.episodes.some(e => e.files.some(f => f.name.endsWith('.mp4'))));
  const ytAny = DATA.channels.some(c => ytName(c.id));
  const first = [
    [s.ok, 'Programas e login prontos', 'A lista abaixo fica toda verde.'],
    [DATA.channels.length > 0, 'Um canal no app', 'Comece pelo canal de exemplo: ele faz um vídeo simples só com o que já está neste PC.',
      DATA.channels.length ? '' : `<button class="primary small" data-go="example">${I18N.t('Instalar o exemplo')}</button><button class="small" data-go="newch">${I18N.t('Criar canal')}</button>`],
    [anyMp4, 'O primeiro vídeo', 'No canal, clique em + Novo episódio e escreva um tema. A IA escreve o roteiro e para esperando o seu OK. Depois vêm voz, teste e final.',
      !anyMp4 && DATA.channels.length ? `<button class="small" data-go="ch">${I18N.t('Abrir o canal')}</button>` : ''],
    [ytAny, 'YouTube conectado (opcional)', 'Para postar e agendar direto do app e ver os números de cada vídeo.',
      !ytAny && DATA.channels.length ? `<button class="small" data-go="yt">${I18N.t('Conectar')}</button>` : ''],
  ];
  const miss = setupMiss(s), nFirst = first.filter(x => x[0]).length;
  const toolDesc = t => I18N.t(t.id === 'login' && t.ok && t.who ? `Conectado como ${t.who}.` : TOOL_L[t.id][1]);
  const chMiss = c => c.programs.filter(p => !p.ok).length + c.keys.filter(k => !k.ok).length;
  box.innerHTML = `<div class="setup">
    <div class="setup-sum ${miss ? 'miss' : 'done'}"><span class="s-ic">${miss ? ICON_MISS : ICON_OK}</span>
      <span class="setup-txt"><strong>${I18N.t(miss ? `${miss} coisa${miss > 1 ? 's' : ''} faltando neste PC` : 'Este PC está pronto para fazer vídeos')}</strong>
      <small>${I18N.t(miss ? 'Cada item em vermelho mostra como resolver, passo a passo.' : 'Programas, login e chaves de todos os canais estão no lugar.')}</small></span>
      <button class="small" data-go="recheck">${I18N.t('Verificar de novo')}</button></div>
    ${s.winget ? '' : `<p class="nf-err">${I18N.t('Falta o winget (o instalador do Windows). Instale "App Installer" pela Microsoft Store e volte aqui.')}</p>`}
    ${storagePanel()}
    <details class="panel"${nFirst < first.length ? ' open' : ''}><summary><h3>${I18N.t(nFirst < first.length ? 'Primeiros passos' : 'Primeiros passos concluídos')}<span class="count${nFirst < first.length ? '' : ' done'}">${I18N.t(`${nFirst} de ${first.length}`)}</span></h3></summary>
      <ol class="setup-list">${first.map(([ok, n, d, a]) => setupLine(ok, I18N.t(n), I18N.t(d), a)).join('')}</ol></details>
    <section class="panel"><h3>${I18N.t('Programas deste PC')}</h3>
      <ul class="setup-list">${s.tools.map(t => setupLine(t.ok, I18N.t(TOOL_L[t.id][0]), esc(toolDesc(t)), '',
        t.ok ? '' : howTo(s, { fix: t.fix, url: TOOL_L[t.id][3], hint: t.hint, label: TOOL_L[t.id][2] }))).join('')}</ul></section>
    ${s.channels.length ? `<h2 class="setup-h">${I18N.t('Por canal')}</h2><p class="setup-sub">${I18N.t('O que cada canal usa além do app: programas próprios e chaves de API.')}</p>` : ''}
    ${s.channels.map(c => `<details class="panel" data-ch="${esc(c.id)}"${chMiss(c) ? ' open' : ''}><summary><h3>${esc(c.name)}<span class="count ${chMiss(c) ? 'miss' : 'done'}">${I18N.t(chMiss(c) ? `${chMiss(c)} faltando` : 'Tudo certo')}</span></h3></summary><ul class="setup-list">
      ${c.programs.filter(p => !(p.ok && /^ff(mpeg|probe)(\.exe)?$/i.test(p.name))).map(p => setupLine(p.ok, esc(p.name), p.ok ? (p.at ? I18N.t(`Instalado em ${p.at}.`) : I18N.t('Instalado.')) : I18N.t('Este canal usa esse programa e ele não foi achado neste PC.'), '',
        p.ok ? '' : howTo(s, { fix: p.fix, url: p.url, hint: p.hint, readme: c.readme ? c.id : '' }))).join('')}
      ${c.keys.map(k => setupLine(k.ok, keyName(k.name), I18N.t(k.saved ? 'Salva neste PC, em keys.json. O valor não aparece aqui.' : k.ok ? 'Vem das variáveis do Windows.' : 'Chave de API que este canal usa. Fica só neste PC.'),
        (k.ok ? `<details class="setup-swap"><summary>${I18N.t('Trocar')}</summary>` : '') + `<form class="setup-key" data-key="${esc(k.name)}"><input type="password" name="v" autocomplete="off" placeholder="${esc(I18N.t(k.ok ? 'Nova chave' : 'Cole a chave'))}" aria-label="${esc(k.name)}">
          <button class="${k.ok ? '' : 'primary '}small">${I18N.t('Salvar')}</button>${k.saved ? `<button type="button" class="ghost small" data-unkey="${esc(k.name)}">${I18N.t('Apagar')}</button>` : ''}</form>` + (k.ok ? '</details>' : ''))).join('')}
      </ul></details>`).join('')}
    <p class="nf-err setup-err" role="alert"></p></div>`;
  clearTimeout(setupPoll);  // while a step runs, or the login window waits, the page asks again
  const busy = Object.values(s.fixes).some(f => f.state === 'running') || s.fixes.login?.state === 'ok' && !s.tools.find(t => t.id === 'login').ok;
  if (busy) setupPoll = setTimeout(() => cur === 'setup' && setupCheck(false, true), 4000);
}
$('#setup').addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  const go = b.dataset.go, ch = DATA.channels.find(c => c.id === cur) || DATA.channels[0];
  if (go === 'example') $('#wel-example').click();
  if (go === 'newch') $('#new-ch').click();
  if (go === 'ch') show(ch.id);
  if (go === 'yt') setupDlg(ch);
  if (go === 'recheck') { b.disabled = true; await setupCheck(false, true); }
  if (go === 'storage-default') { const input = $('#setup-storage-root'); input.value = setupStorage.defaultRoot; input.dispatchEvent(new Event('input', { bubbles: true })); input.focus(); }
  if (b.dataset.storageProject) window.ChannelSettings.open(b.dataset.storageProject);
  if (b.dataset.readme) post('/api/setup/readme', { ch: b.dataset.readme });
  if (b.dataset.fix) { b.disabled = true; await post('/api/setup/fix', { step: b.dataset.fix }); setupCheck(false, b.dataset.fix === 'login'); }
  if (b.dataset.unkey) { await post('/api/setup/key', { name: b.dataset.unkey, value: '' }); setupCheck(); }
});
$('#setup').addEventListener('input', e => {
  if (!e.target.matches('#setup-storage-root')) return;
  storageDraft = e.target.value;
  storageMessage = ''; storageError = false;
  const status = e.target.form.querySelector('[role="status"]');
  status.textContent = ''; status.classList.remove('cs-err');
});
$('#setup').addEventListener('submit', async e => {
  e.preventDefault();
  if (e.target.matches('.setup-storage-form')) {
    if (storageSaving) return;
    const root = e.target.elements.root.value.trim().replace(/^"(.*)"$/, '$1');
    if (!root) return;
    storageDraft = root; storageSaving = true; storageError = false;
    storageMessage = I18N.t('Salvando pasta de geração…'); setupDraw();
    try {
      const r = await post('/api/storage', { root }), data = await r.json();
      if (!r.ok) throw new Error(data.error || I18N.t('Não salvou a pasta.'));
      setupStorage = data; storageDraft = null;
      storageMessage = I18N.t('Pasta de geração salva.');
    } catch (err) { storageMessage = err.message; storageError = true; }
    finally { storageSaving = false; if (cur === 'setup') setupDraw(); }
    return;
  }
  const f = e.target.closest('.setup-key'), v = f.v.value.trim(); if (!v) return;
  const r = await post('/api/setup/key', { name: f.dataset.key, value: v }).catch(() => null);
  if (!r?.ok) return $('#setup .setup-err').textContent = I18N.t('Não salvou a chave.');
  setupCheck();
});
window.setupCheck = setupCheck;
window.setupPaint = () => SETUP ? (setupDraw(), setupCheck()) : setupCheck();

ytLoad();
upLoad();
