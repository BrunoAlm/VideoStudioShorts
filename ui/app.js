// Video Studio UI: channel sidebar, episode pages (Visão geral and the steps) + Claude chat, episodes and deliveries.
const $ = s => document.querySelector(s);
// opened from another device (the phone, over Tailscale): download buttons instead of the PC's folder buttons
if (!['127.0.0.1', 'localhost'].includes(location.hostname)) document.documentElement.classList.add('remote');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const md = s => esc(s).replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
// small markdown documents (STYLE.md): headings, bullets and paragraphs; everything else stays plain text
const mdDoc = s => String(s).split(/\n{2,}/).map(b => b.split('\n').map(l => {
  const h = l.match(/^(#{1,4})\s+(.*)/), li = l.match(/^\s*[-*]\s+(.*)/), n = h && Math.min(h[1].length + 2, 5);
  return h ? `<h${n}>${md(h[2])}</h${n}>` : li ? `<li>${md(li[1])}</li>` : l.trim() ? `<p>${md(l)}</p>` : '';
}).join('').replace(/(?:<li>.*?<\/li>)+/g, m => `<ul>${m}</ul>`)).join('');
const money = v => I18N.lang === 'en' ? '$' + Math.max(0, v).toFixed(2) : 'US$ ' + Math.max(0, v).toLocaleString(I18N.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const shortModel = m => (m || '').startsWith('codex:') ? m : (m || '').replace(/^claude-/, '').replace(/-\d.*$/, '');
const isCodex = st => (st?.nodes?.get('claude')?.model || st?.model || '').startsWith('codex:');
const PROVIDER_NAMES = { claude: 'Claude', codex: 'ChatGPT', chatgpt: 'ChatGPT', deepseek: 'DeepSeek', gemini: 'Gemini', openrouter: 'OpenRouter' };
const assistantName = (st = cs()) => isCodex(st) ? PROVIDER_NAMES.codex : PROVIDER_NAMES[st?.provider] || PROVIDER_NAMES.claude;
const assistantText = (s, st = cs()) => I18N.t(s).replace(/\bClaude\b/g, assistantName(st));
const assistantMarkup = (s, st = cs()) => `<span data-assistant-text="${esc(s)}">${esc(assistantText(s, st))}</span>`;
const claudeOnly = st => st.ch.kind === 'brand' || ((st.ep || '').startsWith('_') && st.ep !== '_style');
function conversationIdentity(ch, ep) {
  const key = `${ch.id}:${ep || 'new'}`, configured = DATA.channelProviders?.[ch.id];
  const live = S[key], selected = live?.nodes.get('claude');
  if (selected) return { provider: live.provider, model: selected.model };
  let provider = claudeOnly({ ch, ep }) ? 'claude' : DATA.conversationProviders?.[key] || configured?.provider || 'claude';
  const model = DATA.models[key] || (provider === 'codex' ? `codex:${configured?.model || 'default'}` : 'opus');
  if (!model.startsWith('codex:') && provider === 'codex') provider = 'claude';
  return { provider, model };
}
// the model select's value; a Codex model it does not list (from the channel's provider) gets its own option
function setModel(st) {
  const v = shortModel(st.nodes.get('claude').model) || 'opus', sel = $('#model');
  // Analyses, Ideas, the brand chat and brand channels are Claude only: no ChatGPT to pick there (sessions.claude_only)
  sel.querySelector('optgroup').hidden = sel.querySelector('optgroup').disabled = claudeOnly(st);
  if (v.startsWith('codex:') && ![...sel.options].some(o => o.value === v)) sel.querySelector('optgroup').append(new Option(v.slice(6), v));
  sel.value = v;
  $('#effort').closest('label').hidden = v.startsWith('codex:');  // Codex takes no effort
  $('#open-conv').hidden = isCodex(st);  // importing an outside conversation is a Claude-only feature
  $('#chat-more').title = I18N.t(isCodex(st) ? 'Modelo, som de aviso e custo' : 'Modelo, esforço, som de aviso e custo');
  $('#chat-name').textContent = assistantName(st);
  $('#chat-name').title = sel.selectedOptions[0]?.textContent || v;
  for (const el of document.querySelectorAll('[data-assistant-text]')) el.textContent = assistantText(el.dataset.assistantText, st);
  for (const attr of ['title', 'aria-label']) {
    const key = 'data-assistant-' + attr;
    for (const el of document.querySelectorAll(`[${key}]`)) el.setAttribute(attr, assistantText(el.getAttribute(key), st));
  }
}
const post = (url, body = {}) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};

let DATA = { stages: [], channels: [], models: {} };
// every video or picture sets the shape of its box (--arw/--arh, read by the CSS) from the file itself,
// so 9:16 Shorts and 16:9 videos sit side by side in any channel; the editor follows its main video or still
for (const ev of ['loadedmetadata', 'load']) document.addEventListener(ev, e => {
  const el = e.target, w = el.videoWidth || el.naturalWidth, h = el.videoHeight || el.naturalHeight;
  if (!w || !h) return;
  const box = ['ed-video', 'ed-img'].includes(el.id) ? $('#editor') : el.id === 'ed-video2' ? $('#ed-frame2') : el.parentElement;
  for (const t of [el, box]) if (t) { t.style.setProperty('--arw', w); t.style.setProperty('--arh', h); t.classList.toggle('wide', w > h); }
}, true);
const S = {};               // "channel:slug" or "channel:new" -> one episode's conversation, agents and chat
let cur = null, tab = 'episodes';  // tab: episodes = channel home, studio = one episode, editor = Revisar
let STAT = {};              // channel id -> slug -> {done, next, delivered, render, gates}, read from the episode files
let dragged = null; // episode card being dragged (episodes tab)
const OPEN = new Set(store.get('ss.open', []));  // conversations kept as tabs in the sidebar, busy or not
const keepOpen = () => store.set('ss.open', [...OPEN]);
// a tab key joins OPEN, right after the tab on screen (like a browser); every video page gets its own tab
let tabDrag = null, tabMoved = false;  // a tab being dragged to a new place; the click that ends the drag
let lastBg = null;  // {from, k}: tabs opened in the background from one tab line up in click order
function addOpen(k, after = activeKey()) {
  if (OPEN.has(k)) return;
  if (lastBg?.from === after && OPEN.has(lastBg.k)) after = lastBg.k;
  lastBg = { from: activeKey(), k };
  const a = [...OPEN], i = a.indexOf(after);
  a.splice(i < 0 ? a.length : i + 1, 0, k); OPEN.clear(); a.forEach(x => OPEN.add(x));
  keepOpen(); sideAll();
}
const sideAll = () => DATA.channels.forEach(ch => sideAgents({ ch }));

// ---------- per-conversation state: each episode has its own Claude, and several can work at once ----------
function mkState(ch, key) {
  const msgs = document.createElement('div');
  msgs.className = 'msgs'; msgs.hidden = true;
  $('#msgs-wrap').appendChild(msgs);
  const st = {
    ch, key, ep: key.split(':')[1] === 'new' ? null : key.split(':')[1], msgs, nodes: new Map(),
    perms: {}, costBase: 0, procCost: 0, tokBase: 0, procTok: 0, status: 'stopped',
    draft: store.get('ss.draft.' + key, ''),
  };
  S[key] = st;
  const { provider, model } = conversationIdentity(ch, st.ep);
  st.provider = provider;
  addNode(st, 'claude', { kind: 'main', model });
  st.nodes.get('claude').title = assistantName(st);
  emptyChat(st);
  return st;
}
function emptyChat(st) {
  if (st.msgs.childElementCount && !st.msgs.querySelector('.empty')) return;
  const text = st.ch.kind === 'brand' ? 'Peça qualquer mudança no vídeo, com suas palavras. O Claude muda os arquivos deste vídeo sozinho; qualquer outra coisa aparece aqui para você aprovar.' : anEp(st.ep) ? 'Pergunte sobre os números desta aba: esta conversa é só dela. Tudo que o Claude quiser rodar aparece aqui para você aprovar.' : 'Peça um episódio novo ou continue um da aba Episódios. Tudo que o Claude quiser rodar aparece aqui para você aprovar.';
  st.msgs.innerHTML = `<p class="empty"><strong>${esc(st.ch.name)}</strong>${esc(assistantText(text, st))}</p>`;  // inside .msgs, which the page translator skips
}
const isCh = id => DATA.channels.some(c => c.id === id);
const keyOf = ch => `${ch}:${epOf(ch) || 'new'}`;
const stOf = k => S[k] || mkState(DATA.channels.find(c => c.id === k.split(':')[0]), k);
const cs = () => isCh(cur) ? stOf(keyOf(cur)) : null;  // the conversation on screen
const isCur = st => isCh(cur) && S[keyOf(cur)] === st;
// Analytics (_numbers), Análises (_analytics: Claude's channel analysis), one video (_an_<id>) or a comparison (_cmp_<id>.<id>...): each its own tab and chat
const anEp = ep => ep === '_analytics' || ep === '_numbers' || /^_an_[\w-]{11}$|^_cmp_[\w-]{11}(\.[\w-]{11}){1,7}$/.test(ep || '');
const epName = st => st.ep === '_style' ? 'Estilo do canal' : st.ep === '_marca' ? 'Marca' : st.ep === '_numbers' ? 'Analytics' : st.ep === '_analytics' ? 'Análises' : st.ep?.startsWith('_cmp_') ? 'Comparar vídeos' : anEp(st.ep) ? window.anTitle?.(st) || 'Vídeo' : st.ep ? st.ep.replace(/_/g, ' ') : 'Episódio novo';
const api = (url, body = {}, st = cs()) => post(url, { ch: st.ch.id, ep: st.ep || 'new', ...body });
function resetState(k) {
  const st = S[k];
  DATA.models[k] = st.nodes.get('claude').model;
  (DATA.conversationProviders ||= {})[k] = st.provider;
  ATTN.delete(k);
  titleMark();
  $('#toasts').querySelector(`[data-k="${CSS.escape(k)}"]`)?.remove();
  st.msgs.remove();
  delete S[k];
  const fresh = stOf(k);
  fresh.draft = st.draft; fresh.opened = st.opened;
  if (isCur(fresh)) showConv();
  badge(fresh);
}

// ---------- Claude, its agents and background processes: the chat, the work popover and the Agora box read them ----------
function addNode(st, id, o) { const n = { id, st, ...o }; st.nodes.set(id, n); return n; }
const setNode = (n, o) => { for (const k in o) if (o[k] !== undefined) n[k] = o[k]; };
// the chat column: drag its left edge to resize; the width is kept, double click goes back to the default
const chatW = w => { $('#chat').style.width = w ? w + 'px' : ''; };
chatW(store.get('ss.chatW', 0));
$('#c-grip').addEventListener('pointerdown', e => {
  e.preventDefault();
  const x0 = e.clientX, w0 = $('#chat').offsetWidth, max = innerWidth - $('#side').offsetWidth - 420;
  let w = w0;
  document.body.classList.add('resizing');
  const move = ev => chatW(w = Math.round(Math.min(max, Math.max(320, w0 + x0 - ev.clientX))));
  const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); document.body.classList.remove('resizing'); store.set('ss.chatW', w); };
  addEventListener('pointermove', move); addEventListener('pointerup', up);
});
$('#c-grip').ondblclick = () => { chatW(0); store.set('ss.chatW', 0); };
for (const k of ['ss.adv', 'ss.pos', 'ss.drawerH']) try { localStorage.removeItem(k); } catch {}  // the old Avançado view's settings
// shared by the pages and the chat
document.addEventListener('click', e => {
  const r = e.target.closest('[data-reveal]'), cp = e.target.closest('.copy');
  if (r) post('/api/reveal', { p: r.dataset.reveal });
  const ed = e.target.closest('[data-editor]');
  if (ed) { Editor.open(ed.dataset.editor); setTab('editor'); }
  if (cp) {
    const m = cp.parentElement.cloneNode(true); m.querySelector('.copy').remove();
    navigator.clipboard.writeText(m.innerText.trim()).then(() => { cp.textContent = I18N.t('Copiado'); setTimeout(() => cp.textContent = I18N.t('Copiar'), 1200); });
  }
});
const secs = t => isFinite(t) ? t.toLocaleString(I18N.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' s' : '';
document.addEventListener('timeupdate', e => {
  const v = e.target, t = v.parentElement?.querySelector('.vt');
  if (t) t.textContent = `${secs(v.currentTime)} / ${secs(v.duration)}`;
}, true);

// ---------- chat ----------
// the chat follows the newest line, unless you scrolled up to read; opening a conversation always goes to the end
const atEnd = el => el.scrollTop + el.clientHeight >= el.scrollHeight - 40;
const toEnd = (st, force) => { if (force || st.stick !== false) st.msgs.scrollTop = st.msgs.scrollHeight; };
function addMsg(st, html, cls) {
  if (!st.msgs.onscroll) st.msgs.onscroll = () => { st.stick = atEnd(st.msgs); };
  st.msgs.querySelector('.empty')?.remove();
  const d = document.createElement('div');
  d.className = cls; d.innerHTML = html;
  if (cls.startsWith('msg')) d.insertAdjacentHTML('beforeend', `<button class="ghost small copy" title="${I18N.t('Copiar')}">${I18N.t('Copiar')}</button>`);
  st.msgs.appendChild(d);
  toEnd(st);
  return d;
}
// Claude's tool calls in a row fold into one line that opens: "6 ações" and the newest one
function workChip(st, html) {
  let g = st.msgs.lastElementChild;
  if (g && g === st.liveEl) g = g.previousElementSibling;
  if (!g?.classList.contains('work')) g = addMsg(st, '<details><summary></summary><div class="work-list"></div></details>', 'work');
  const list = g.querySelector('.work-list'), n = list.childElementCount + 1;
  list.insertAdjacentHTML('beforeend', html);
  g.querySelector('summary').innerHTML = `<b>${esc(I18N.t(n === 1 ? '1 ação' : `${n} ações`))}</b><span>${esc(list.lastElementChild.textContent)}</span>`;
  toEnd(st);
}
function askCard(st, p) {
  return `<div class="perm ask" data-rid="${p.rid}" data-k="${st.key}">
    ${(p.input?.questions || []).map((q, i) => `<div class="q" data-i="${i}" data-multi="${q.multiSelect ? 1 : ''}">
      <p>${q.header ? `<span class="tag">${esc(q.header)}</span> ` : ''}<strong>${esc(q.question)}</strong>${q.multiSelect ? ' <em>(pode marcar várias)</em>' : ''}</p>
      <div class="opts">${(q.options || []).map(o => `<button class="ghost opt" data-label="${esc(o.label)}"><b>${esc(o.label)}</b>${o.description ? `<small>${esc(o.description)}</small>` : ''}</button>`).join('')}</div>
      <input class="other" placeholder="Outra resposta (opcional)">
    </div>`).join('')}
    <div class="row"><button class="primary" data-ask="1">Responder</button><button class="ghost" data-allow="0">Pular</button></div>
    <span class="verdict"></span></div>`;
}
// what a tool call wants, in one plain pt-BR phrase: "rodar um comando: renderizar o teste"
const fname = s => String(s || '').split(/[\\/]/).pop();
const lc = s => /^\p{Lu}\p{Ll}/u.test(s) ? s[0].toLowerCase() + s.slice(1) : s;  // "Render the test" -> "render the test", "GPU" stays
const cut = (s, n = 90) => { s = String(s || '').trim().split('\n')[0]; return s.length > n ? s.slice(0, n - 1) + '…' : s; };
// the chat's one-line tool chips, in plain words (the tool name stays in the tooltip)
const TOOL_WORD = { Bash: 'Comando', PowerShell: 'Comando', Read: 'Lendo', Edit: 'Editando', MultiEdit: 'Editando', Write: 'Escrevendo', Grep: 'Procurando', Glob: 'Procurando',
  WebSearch: 'Pesquisando', WebFetch: 'Abrindo página', Skill: 'Skill', Agent: 'Agente', Task: 'Agente', TodoWrite: 'Lista de tarefas', Monitor: 'Vigiando', ScheduleWakeup: 'Esperando' };
const toolWord = t => TOOL_WORD[t] ? I18N.t(TOOL_WORD[t]) : t;
function permWhat(p) {
  const i = p.input || {}, t = p.tool || '', d = i.description && lc(cut(i.description));
  if (t === 'Bash' || t === 'PowerShell') {
    if (/(^|[\s;&|(])(rm|del|erase|rmdir|rd|Remove-Item|ri)\s/i.test(i.command || '')) return 'apagar arquivos' + (d ? ': ' + d : '');
    return 'rodar um comando: ' + (d || `“${cut(i.command, 70)}”`);
  }
  const f = fname(i.file_path || i.notebook_path);
  const known = {
    Edit: `editar o arquivo ${f}`, MultiEdit: `editar o arquivo ${f}`, NotebookEdit: `editar o notebook ${f}`, Write: `escrever o arquivo ${f}`, Read: `ler o arquivo ${f}`,
    Glob: 'procurar arquivos', Grep: `procurar “${cut(i.pattern, 40)}” nos arquivos`, WebSearch: `pesquisar na web: ${cut(i.query, 60)}`,
    WebFetch: `abrir a página ${(String(i.url || '').match(/^\w+:\/\/([^/]+)/) || [])[1] || ''}`.trim(), Skill: `usar a skill ${i.skill || ''}`.trim(),
    Agent: `criar um agente: ${d || 'ajudante'}`, Task: `criar um agente: ${d || 'ajudante'}`, ExitPlanMode: 'seguir com o plano que escreveu',
    TaskStop: 'parar um processo em segundo plano', KillShell: 'parar um processo em segundo plano', KillBash: 'parar um processo em segundo plano',
  }[t];
  if (known) return known;
  const m = t.match(/^mcp__(.+?)__(.+)$/);  // mcp__elevenlabs__text_to_speech -> "usar text to speech (elevenlabs)"
  return m ? `usar ${m[2].replace(/_/g, ' ')} (${m[1].replace(/^claude_ai_/, '').replace(/_/g, ' ')})` : `usar a ferramenta ${t}`;
}
const permSay = (st, p) => `${p.agent && p.agent !== 'claude' && st.nodes.get(p.agent)?.title ? `O agente “${st.nodes.get(p.agent).title}”` : `O ${assistantName(st)}`} quer ${permWhat(p)}`;
function permCard(st, p) {
  if (p.tool === 'AskUserQuestion') return askCard(st, p);
  const body = p.input?.command || JSON.stringify(p.input, null, 2);
  return `<div class="perm" data-rid="${p.rid}" data-k="${st.key}">
    <p>${esc(permSay(st, p))}</p>
    <details class="perm-more"><summary>Detalhes</summary><p class="perm-tool">Ferramenta: ${esc(p.tool)}</p><pre>${esc(body)}</pre></details>
    <div class="row"><button class="primary" data-allow="1">Permitir</button><button class="ghost" data-allow="0">Negar</button></div>
    <span class="verdict"></span></div>`;
}
document.addEventListener('click', e => {
  const opt = e.target.closest('.perm .opt');
  if (opt) {
    if (!opt.closest('.q').dataset.multi) opt.parentNode.querySelectorAll('.opt.on').forEach(x => x !== opt && x.classList.remove('on'));
    return opt.classList.toggle('on');
  }
  const ask = e.target.closest('.perm button[data-ask]');
  if (ask) {
    const card = ask.closest('.perm'), st = S[card.dataset.k], rid = card.dataset.rid;
    const qs = st?.perms[rid]?.input?.questions || [], answers = {};
    card.querySelectorAll('.q').forEach(d => {
      const got = [...d.querySelectorAll('.opt.on')].map(x => x.dataset.label), other = d.querySelector('.other').value.trim();
      if (other) got.push(other);
      if (got.length) answers[qs[d.dataset.i].question] = got.join(', ');
    });
    if (!Object.keys(answers).length) return card.querySelector('.verdict').textContent = 'Escolha uma opção ou escreva uma resposta.';
    document.querySelectorAll(`.perm[data-rid="${rid}"] :is(button, input)`).forEach(x => x.disabled = true);
    return api('/api/perm', { rid, allow: true, answers }, st);
  }
  const b = e.target.closest('.perm button[data-allow]');
  if (b) {
    const rid = b.closest('.perm').dataset.rid;
    document.querySelectorAll(`.perm[data-rid="${rid}"] button`).forEach(x => x.disabled = true);
    return api('/api/perm', { rid, allow: b.dataset.allow === '1' }, S[b.closest('.perm').dataset.k]);
  }
});

const input = $('#input');
$('#composer').onsubmit = e => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || !cs()) return;
  input.value = ''; cs().draft = ''; store.set('ss.draft.' + cs().key, '');
  const [, cmd, args] = text.match(/^\/([\w:-]+)\s*([\s\S]*)$/) || [];
  // terminal commands open in a terminal on a copy of this conversation, so they answer even while Claude works
  if (SIDE.includes(cmd) || (TERM.includes(cmd) && !args)) {
    api('/api/terminal', { text });
    return addMsg(cs(), `Abri ${esc(text)} num terminal, numa cópia desta conversa.`, 'sep');
  }
  api('/api/say', { text });
};
const SIDE = ['usage', 'context', 'cost', 'status', 'help', 'skills', 'stats', 'release-notes'];
const TERM = ['mcp', 'config', 'agents', 'permissions', 'hooks', 'plugin', 'plugins', 'theme', 'login', 'logout', 'resume', 'ide',
  'statusline', 'terminal-setup', 'keybindings', 'doctor', 'memory', 'vim', 'rewind', 'export'];
// Ctrl+C stops Claude like in the terminal; with text selected it still copies
addEventListener('keydown', e => {
  if (!(e.ctrlKey && e.key.toLowerCase() === 'c') || !cs()) return;
  if (getSelection().toString() || (document.activeElement === input && input.selectionStart !== input.selectionEnd)) return;
  const st = cs();
  if (st.status === 'running' || st.status === 'starting') { e.preventDefault(); api('/api/interrupt', { }); st.doing = 'Parando'; st.stopped = true; live(st); }
  else if (document.activeElement === input && input.value) { input.value = ''; input.dispatchEvent(new Event('input')); }
});
// on a touch screen Enter is a new line, like any chat app; Enviar sends
input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !matchMedia('(pointer: coarse)').matches) { e.preventDefault(); $('#composer').requestSubmit(); } });
input.addEventListener('input', () => { const st = cs(); if (st) { st.draft = input.value; store.set('ss.draft.' + st.key, input.value); } });
$('#stop').onclick = () => { cs().stopped = true; api('/api/interrupt', { }); };
$('#model').onchange = async e => {
  const st = cs(), sel = e.target, model = sel.value === 'fable' ? 'claude-fable-5-2' : sel.value;
  sel.disabled = true;
  try {
    const r = await api('/api/model', { model }, st), j = await r.json();
    if (!r.ok) throw new Error(j.error || I18N.t('Sem resposta do app.'));
    if (j.model && S[st.key]) H.model(S[st.key], j);
  } catch (err) {
    alert(err.message);
  } finally {
    if (cs()) setModel(cs());
    sel.disabled = false;
  }
};
$('#ch-settings').onclick = () => { $('#chat-menu').hidePopover(); ChannelSettings.open(cur); };
$('#effort').onchange = e => api('/api/effort', { effort: e.target.value });
$('#open-conv').onclick = async () => {
  $('#work-pop').hidePopover();
  $('#convs-list').innerHTML = '<li class="none loading">Carregando conversas…</li>'; $('#convs').showModal();
  const list = await (await fetch('/api/conversations')).json();
  const ago = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 60 ? `há ${m} min` : m < 1440 ? `há ${Math.round(m / 60)} h` : `há ${Math.round(m / 1440)} d`; };
  $('#convs-list').innerHTML = list.map(c => `<li><button data-id="${c.id}">
    <strong>${esc(c.title)}</strong><span>${esc(c.cwd)}, ${ago(c.at)}</span></button></li>`).join('') || '<li class="none">Nenhuma conversa encontrada.</li>';
  $('#convs').showModal();
};
$('#convs-close').onclick = () => $('#convs').close();
$('#convs-list').onclick = async e => {
  const b = e.target.closest('button[data-id]');
  if (!b) return;
  $('#convs').close(); cs().msgs.dataset.loading = I18N.t('Abrindo a conversa…');
  const r = await api('/api/attach', { id: b.dataset.id }).finally(() => delete cs().msgs.dataset.loading);
  if (r.ok) setTab('studio');
  else alert(I18N.t(r.status === 409 ? 'O Claude deste canal está esperando uma aprovação. Responda antes de trocar de conversa.' : 'Não achei essa conversa.'));
};
// the first time an episode is shown, the backend makes its conversation (its saved one, or a copy of the one that made it)
async function openEp(st) {
  if (st.opened) return;
  st.opened = true;
  st.msgs.dataset.loading = I18N.t(`Abrindo a conversa de ${epName(st)}…`);
  const r = await api('/api/episode', {}, st).finally(() => delete st.msgs.dataset.loading);
  if (!r.ok) st.opened = false;
}
// a new episode already under way is shown again; "Nova conversa" starts it over
$('#new-ep').onclick = async () => {
  store.set('ss.ep.' + cur, '');
  const st = cs(), r = await (await api('/api/new_episode', {}, st)).json();
  if (!r.kept && !st.draft) { st.draft = `Vamos fazer um ${st.ch.name} novo sobre: `; store.set('ss.draft.' + st.key, st.draft); }
  showConv(); setTab('studio'); input.focus();
};
$('#reset').onclick = () => {
  $('#work-pop').hidePopover();
  if (cs().status === 'running' && !confirm(assistantText('O Claude ainda está trabalhando. Começar uma conversa nova mesmo assim?'))) return;
  api('/api/reset', { });
};

function setTally(st) {
  const busy = Object.keys(st.perms).length ? 'wait' : st.status;
  badge(st);
  if (!isCur(st)) return;
  const label = { idle: 'pronto', stopped: 'pronto', starting: 'iniciando', running: 'trabalhando', wait: 'esperando você' }[busy];
  $('#state').className = 'tally ' + busy; $('#state').textContent = label;
  $('#stop').hidden = !(busy === 'running' || busy === 'wait');
  const unread = st.unread && document.body.classList.contains('chat-off');
  $('#chat-toggle').dataset.state = busy === 'wait' ? 'wait' : unread ? 'unread' : { running: 'running', starting: 'running' }[busy] || '';
  $('#chat-toggle-l').textContent = assistantText('Painel do Claude', st) + (busy === 'wait' ? I18N.t(', esperando você') : unread ? I18N.t(', resposta nova') : '');
  paintAuth(st);
  ovClaude(st);
}
const ofCh = id => Object.values(S).filter(s => s.ch.id === id);
const busy = s => Object.keys(s.perms).length ? 'wait' : s.status === 'running' || s.status === 'starting' ? 'running' : '';
function badge(st) {
  sideAgents(st);
  const b = document.querySelector(`#chlist [data-ch="${st.ch.id}"] .badge`);
  if (!b) return;
  const all = ofCh(st.ch.id), n = all.reduce((a, s) => a + Object.keys(s.perms).length, 0), run = all.some(s => busy(s) === 'running');
  b.className = 'badge' + (n ? ' wait' : run ? ' running' : '');
  b.textContent = n || '';
  const working = [...new Set(all.filter(s => busy(s) === 'running').map(s => assistantName(s)))];
  b.title = n ? `${n} pedido${n > 1 ? 's' : ''} esperando você` : run ? I18N.t('Claude trabalhando').replace('Claude', working.join(' / ')) : '';
}

// ---------- events from the backend ----------
const nodeOf = (st, agent) => st.nodes.get(agent) || st.nodes.get('claude');

const dur = ms => { const s = Math.round(ms / 1000); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`; };
function live(st) {
  if (!st.liveEl?.isConnected) { st.liveEl = addMsg(st, '', 'live'); }
  st.msgs.appendChild(st.liveEl);  // stays last
  const T = window.I18N?.t || (x => x);
  const tk = st.thinkTok ? T(`, ${st.thinkTok >= 1000 ? (st.thinkTok / 1000).toLocaleString(I18N.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' mil' : st.thinkTok} tokens de raciocínio`) : '';
  st.liveEl.innerHTML = `<div class="live-head">✻ ${esc(st.doing ? T(st.doing) : st.booting ? assistantText('Iniciando o Claude', st) : T('Pensando'))}… ${dur(Date.now() - st.since)}${tk}</div>` +
    (st.draftText ? `<div class="msg">${md(st.draftText)}</div>` : '');
  toEnd(st);
}
function endLive(st) { st.liveEl?.remove(); st.liveEl = null; st.draftText = ''; }
setInterval(() => {
  for (const st of Object.values(S)) if (st.since) live(st);
  const tm = $('#ov-reply .rp-time'), c = cs();
  if (tm && c?.since) tm.textContent = mins(Date.now() - c.since);
}, 1000);
const mins = ms => { const s = Math.max(0, Math.round(ms / 1000)); return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min`; };
// events made before this page loaded come again as history: they must not chime, toast or count as unread
const BOOT = Date.now();
const fresh = e => e.t * 1000 > BOOT;
function paintAuth(st) {
  const a = $('#auth');
  a.textContent = st?.auth ? (st.auth === 'chatgpt' ? I18N.t('ChatGPT conectado') : st.auth === 'none' ? assistantText('Claude conectado pelo seu plano', st) : `${assistantText('Claude conectado', st)} (${st.auth})`) : assistantText('O Claude conecta na primeira mensagem', st);
  a.classList.toggle('ok', !!st?.auth);
}

const H = {
  effort(st, e) { st.effort = e.effort; if (isCur(st)) $('#effort').value = e.effort; },
  thinking(st, e) { if (st.since) { st.thinkTok = e.tokens; st.doing = 'Pensando'; live(st); } },
  delta(st, e) { if (st.since) { st.draftText += e.text; st.doing = 'Escrevendo'; live(st); } },
  init(st, e) {
    st.booting = false;
    st.auth = e.auth;
    if (isCur(st)) paintAuth(st);
  },
  status(st, e) {
    st.status = e.state;
    if (e.state === 'starting') st.booting = true;
    if ((e.state === 'running' || e.state === 'starting') && !st.since) { st.since = e.t * 1000; st.thinkTok = 0; st.draftText = ''; st.doing = ''; live(st); }
    if (e.state === 'stopped' || e.state === 'idle') { st.since = 0; endLive(st); }
    setTally(st);
  },
  shell_start(st, e) {
    addNode(st, e.id, { kind: 'shell', title: e.desc || 'Processo', sub: e.cmd || 'em segundo plano', state: 'running' });
    sideAgents(st);
  },
  model(st, e) {
    const n = st.nodes.get('claude'), oldName = assistantName(st), oldModel = n.model;
    n.model = DATA.models[st.key] = e.model;
    st.provider = e.provider || (isCodex(st) ? 'codex' : 'claude');
    (DATA.conversationProviders ||= {})[st.key] = st.provider;
    n.title = assistantName(st);
    if (oldName !== n.title) st.auth = null;
    emptyChat(st);
    if (isCur(st)) {
      setModel(st);
      if (oldModel !== n.model || oldName !== n.title) {
        Editor.agentChanged?.(st.ch.id, st.ep);
        renderPage();
      }
    }
    if (st.ch.id === cur && tab === 'episodes' && isCh(cur)) paintHomeCopy(DATA.channels.find(c => c.id === cur));
    setTally(st);
  },
  user(st, e) { addMsg(st, md(e.text), 'msg user' + (e.hist ? ' hist' : '')); },
  attached(st, e) { addMsg(st, esc(I18N.t(`Conversa aberta de ${e.cwd.split(/[\\/]/).filter(Boolean).pop()}. As mensagens mais claras abaixo são o fim dela.`)), 'sep'); },
  text(st, e) {
    const n = nodeOf(st, e.agent);
    if (n.id === 'claude') {
      st.draftText = ''; addMsg(st, md(e.text), 'msg' + (e.hist ? ' hist' : '')); if (st.since) live(st);
      st.lastReply = { text: e.text, t: e.t };
      if (fresh(e) && (!isCur(st) || document.body.classList.contains('chat-off'))) st.unread = true;
      setTally(st);
    }
    else setNode(n, { sub: e.text.split('\n')[0] });
  },
  tool(st, e) {
    const n = nodeOf(st, e.agent);
    if (n.id === 'claude') { workChip(st, `<div class="chip" title="${esc(e.name)}: ${esc(e.summary)}">${esc(toolWord(e.name))} · ${esc(String(e.summary).split('\n')[0])}</div>`); st.doing = `Usando ${e.name}`; if (st.since) live(st); }
    else setNode(n, { sub: `${e.name}: ${e.summary}` });
  },
  agent_start(st, e) {
    addNode(st, e.id, { kind: 'agent', title: e.desc, sub: 'começando', state: 'running', model: e.model || e.kind });
    if (!e.parent) addMsg(st, `Agente: ${esc(e.desc)}`, 'chip agent').dataset.id = e.id;
    sideAgents(st);
  },
  agent_model(st, e) { const n = st.nodes.get(e.id); if (n) n.model = e.model; },
  agent_progress(st, e) {
    const n = st.nodes.get(e.id);
    if (!n) return;
    if (e.tokens) n.tokens = e.tokens;
    setNode(n, { sub: e.desc && e.desc !== n.title ? e.desc.replace(/^Running /, '') : undefined });
    sideAgents(st);
  },
  agent_end(st, e) {
    const n = st.nodes.get(e.id);
    if (!n) return;
    const state = { completed: 'done', stopped: 'stopped', killed: 'stopped' }[e.status] || 'fail';
    setNode(n, { state, sub: { done: 'Terminou', stopped: 'Parado por você', fail: 'Terminou com erro' }[state] });
    sideAgents(st);
  },
  perm(st, e) {
    st.perms[e.rid] = e;
    const n = nodeOf(st, e.agent);
    addMsg(st, permCard(st, e), 'perm-wrap');
    setNode(n, { state: 'wait', sub: e.tool === 'AskUserQuestion' ? 'Tem uma pergunta para você.' : `Quer ${permWhat(e)}.` });
    sideAgents(st);
    setTally(st);
    // Claude needs you: the chat opens by itself (not saved as your choice); a history replay waits a moment, its answer may follow
    setTimeout(() => { if (st.perms[e.rid] && isCur(st)) chatOff(false, true); }, 300);
    attention(st, e);
  },
  perm_done(st, e) {
    const p = st.perms[e.rid]; delete st.perms[e.rid];
    document.querySelectorAll(`.perm[data-rid="${e.rid}"]`).forEach(c => {
      c.classList.add('answered');
      c.querySelector('.verdict').textContent = e.answers ? 'Resposta: ' + Object.values(e.answers).join(' · ') : e.allow ? 'Permitido' : c.classList.contains('ask') ? 'Pulada' : 'Negado';
    });
    if (!p) return;
    const n = nodeOf(st, p.agent);
    if (!Object.values(st.perms).some(q => q.agent === p.agent)) setNode(n, { state: 'running', sub: 'trabalhando' });
    setTally(st); sideAgents(st);
  },
  result(st, e) {
    // e.cost adds up over one claude process; costBase holds earlier processes.
    // init comes on every turn, so a new process shows as the running total going down:
    // the backend reports the first turn after a --resume as 0
    if ((e.cost || 0) < st.procCost) { st.costBase += st.procCost; st.procCost = 0; st.tokBase += st.procTok; st.procTok = 0; }
    const turn = (e.cost || 0) - st.procCost;
    st.procCost = e.cost || st.procCost;
    st.procTok = e.tok_out || st.procTok;
    if (isCur(st)) $('#cost').textContent = spentText(st);
    spent(st);
    const at = new Date(e.t * 1000).toLocaleTimeString(I18N.locale, { hour: '2-digit', minute: '2-digit' });
    st.since = 0; endLive(st);
    addMsg(st, `✻ ${I18N.t(st.stopped ? 'Parado por você depois de' : e.is_error ? 'Parou com erro depois de' : 'Trabalhou por')} ${dur(e.duration_ms || 0)}, ${at}, ${e.sub === 'chatgpt' ? I18N.t('assinatura ChatGPT') : money(turn)}`, 'result');
    st.stopped = false;
    if (tab !== 'studio' && isCur(st)) refresh();
    if (fresh(e) && st.ep) gateCheck(st, e);
  },
  reset(st) { resetState(st.key); },
  // the new episode's conversation made its folder: it is that episode's now (the dispatcher moved it to the new key)
  episode(st, e) {
    if (store.get('ss.ep.' + st.ch.id) === '') store.set('ss.ep.' + st.ch.id, e.slug);
    if (OPEN.has(st.key)) { const a = [...OPEN].map(x => x === st.key ? e.k : x); OPEN.clear(); a.forEach(x => OPEN.add(x)); keepOpen(); }
    if (TP[st.key]) { TP[e.k] = TP[st.key]; delete TP[st.key]; store.set('ss.tabpg', TP); }
    DATA.models[e.k] = st.nodes.get('claude').model;
    delete DATA.models[st.key];
    (DATA.conversationProviders ||= {})[e.k] = st.provider;
    delete DATA.conversationProviders[st.key];
    st.ep = e.slug; st.key = e.k;
    refresh().then(() => { loadAssets(st); paint(); });
  },
  limits(st, e) { limits(e.limits); },
};

// ---------- attention: Claude waits for you while you look elsewhere: a toast, a soft chime and "● " in the title ----------
const ATTN = new Set();  // conversation keys waiting for a look
const onScreen = st => isCur(st) && (tab === 'studio' || !document.body.classList.contains('chat-off'));
const titleMark = () => { document.title = (ATTN.size ? '● ' : '') + 'Video Studio'; };
function attention(st, e) {
  if (!fresh(e) || (onScreen(st) && document.hasFocus())) return;
  ATTN.add(st.key); titleMark(); chime();
  const box = $('#toasts');
  box.querySelector(`[data-k="${CSS.escape(st.key)}"]`)?.remove();
  box.insertAdjacentHTML('beforeend', `<div class="toast" data-k="${esc(st.key)}"><span class="toast-dot" aria-hidden="true"></span>
    <button class="toast-go" title="Abrir ${esc(st.ch.name)} · ${esc(epName(st))}">${esc(epName(st))}: ${esc(assistantText('o Claude espera você', st))}</button>
    <button class="toast-x ghost icon" aria-label="Fechar aviso"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>`);
  const t = box.lastElementChild;
  setTimeout(() => t.remove(), 20000);
}
// a finished turn needs you when a step's gate now waits for your OK; the files say so, so read the status first
async function gateCheck(st, e) {
  try { STAT = await (await fetch('/api/status')).json(); track(); paint(); } catch { return; }
  if (Object.values(stepStates(STAT[st.ch.id]?.[st.ep], st.ep, st.ch.id)).includes('wait')) attention(st, e);
}
function seen() {
  if (!document.hasFocus()) return;
  for (const k of ATTN) if (!S[k] || onScreen(S[k])) { ATTN.delete(k); $('#toasts').querySelector(`[data-k="${CSS.escape(k)}"]`)?.remove(); }
  titleMark();
}
addEventListener('focus', seen);
document.addEventListener('visibilitychange', seen);
$('#toasts').onclick = e => {
  const t = e.target.closest('.toast');
  if (!t || t.classList.contains('up')) return;  // uploads: extras.js
  t.remove();
  const st = S[t.dataset.k];
  if (!e.target.closest('.toast-go') || !st) return;
  store.set('ss.ep.' + st.ch.id, st.ep ?? ''); show(st.ch.id, 'studio'); setPage('ov');
  if (Object.keys(st.perms).length) chatOff(false, true);
  seen();
};
let AC;
function chime() {
  if (store.get('ss.mute', false)) return;
  try {
    AC ??= new AudioContext();
    AC.resume();
    const t = AC.currentTime;
    for (const [f, d] of [[660, 0], [990, 0.13]]) {  // two soft sine notes, 0.6 s in all
      const o = AC.createOscillator(), g = AC.createGain();
      o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t + d); g.gain.exponentialRampToValueAtTime(0.07, t + d + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.45);
      o.connect(g).connect(AC.destination); o.start(t + d); o.stop(t + d + 0.5);
    }
  } catch {}
}
$('#chime-on').checked = !store.get('ss.mute', false);
$('#chime-on').onchange = e => { store.set('ss.mute', !e.target.checked); if (e.target.checked) chime(); };

// ---------- plan limits (Claude and Codex) and spend per channel ----------
let LIM = {};  // {claude, codex}: each {five_hour, seven_day, seen} or null
const PLANS = [['claude', 'Claude'], ['codex', 'Codex']];
function limits(L) {
  if (!L) return;
  if ('five_hour' in L || 'seven_day' in L) L = { claude: L };  // a Claude session's own event
  LIM = { ...LIM, ...L };
  const hm = d => d.toLocaleTimeString(I18N.locale, { hour: '2-digit', minute: '2-digit' });
  const when = t => { const d = new Date(t * 1000);
    return d - Date.now() > 864e5 ? d.toLocaleDateString(I18N.locale, { weekday: 'short' }).replace('.', '') + ' ' + hm(d) : hm(d); };
  const pct = w => w.resetsAt * 1000 < Date.now() ? 0 : Math.round(w.utilization * 100);  // the window reset since it was read
  const row = (name, w) => {
    if (!w) return '';
    const p = pct(w), gone = w.resetsAt * 1000 < Date.now();
    return `<div class="lim${p >= 90 ? ' full' : p >= 70 ? ' warn' : ''}"><div class="row"><strong>${name} ${p}%</strong><span>${gone ? 'zerou' : 'zera'} ${when(w.resetsAt)}</span></div>
      <div class="bar"><i style="width:${Math.min(100, p)}%"></i></div></div>`;
  };
  const tips = [], mini = [];
  $('#limits').innerHTML = PLANS.filter(([k]) => LIM[k]).map(([k, label]) => {
    const P = LIM[k], age = Math.round((Date.now() / 1000 - P.seen) / 60);
    const ws = [['5 horas', P.five_hour], ['Semana', P.seven_day]].filter(x => x[1]);
    if (!ws.length) return '';
    tips.push(`${label}: ` + ws.map(([n, w]) => `${I18N.t(n)} ${pct(w)}%`).join(', '));
    mini.push(...ws.map(([, w]) => pct(w)));
    return `<section class="lim-plan" data-plan="${k}"><p class="lim-name">${label}</p>` + ws.map(([n, w]) => row(n, w)).join('') +
      `<span class="lim-seen">${age < 1 ? 'Atualizado agora' : `Atualizado há ${age} min`}</span></section>`;
  }).join('');
  $('#limits').dataset.l = JSON.stringify(LIM);
  // the rail shows the fullest 5-hour window of either plan; the popover has the rest
  const five = PLANS.map(([k]) => LIM[k]?.five_hour).filter(Boolean).map(pct), top = Math.max(0, ...mini);
  $('#lim-btn .lim-mini').innerHTML = mini.length ? `<b>${Math.max(...(five.length ? five : mini))}%</b><i style="--p:${Math.max(...(five.length ? five : mini))}%"></i>` : '';
  $('#lim-btn').className = 'rail-btn' + (top >= 90 ? ' full' : top >= 70 ? ' warn' : '');
  $('#lim-btn').title = I18N.t('Uso dos planos') + (tips.length ? ' — ' + tips.join(' · ') : '');
}
setInterval(async () => { try { limits(await (await fetch('/api/limits')).json()); } catch {} }, 60000);
const kTok = t => t >= 1e6 ? `${(t / 1e6).toLocaleString(I18N.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mi tokens escritos`
  : t >= 1000 ? `${(t / 1000).toLocaleString(I18N.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mil tokens escritos` : `${t} tokens escritos`;
const spentText = st => [money(st.costBase + st.procCost), (st.tokBase + st.procTok) && kTok(st.tokBase + st.procTok)].filter(Boolean).join(', ');
function spent(st) {  // the channel's total, all its episodes
  const el = document.querySelector(`#chlist [data-ch="${st.ch.id}"] .spent`), all = ofCh(st.ch.id);
  const c = all.reduce((a, s) => a + s.costBase + s.procCost, 0), t = all.reduce((a, s) => a + s.tokBase + s.procTok, 0);
  if (el) el.textContent = c ? [money(c), t && kTok(t)].filter(Boolean).join(', ') : '';
}
// per channel, in the top bar's episode popover: the open episodes and those whose Claude works, with their live agents and background processes
function sideAgents(st) {
  renderTabs();
  const ul = document.querySelector(`#work-lists .side-agents[data-ch="${st.ch.id}"]`);
  if (!ul) return;
  if (st.ch.id === cur) $('#ep-pick').dataset.others = ofCh(cur).filter(s => !isCur(s) && busy(s)).length;
  ul.innerHTML = ofCh(st.ch.id).map(s => {
    const live = [...s.nodes.values()].filter(n => (n.kind === 'agent' || n.kind === 'shell') && (n.state === 'running' || n.state === 'wait'));
    if (!busy(s) && !live.length && !OPEN.has(s.key)) return '';
    return `<li class="conv ${busy(s)}${isCur(s) ? ' cur' : ''}"><button data-k="${s.key}" title="Abrir ${esc(epName(s))}"><span class="dot"></span>
      <span class="name">${esc(epName(s))}</span><span class="tok">${{ wait: 'esperando você', running: 'trabalhando' }[busy(s)] || ''}</span></button>` +
      (OPEN.has(s.key) ? `<button class="x" data-close="${s.key}" title="Tirar da lista. A conversa continua salva.">×</button>` : '') + '</li>' +
      live.map(n => `<li class="${n.state} ${n.kind}"><button data-k="${s.key}" data-id="${esc(n.id)}" title="${esc(n.title)}${n.sub ? ' · ' + esc(n.sub) : ''}${n.kind === 'shell' ? '. Clique para abrir no terminal.' : ''}">
      <span class="dot"></span><span class="name">${esc(n.title)}</span><span class="tok">${n.tokens ? kTok(n.tokens) : ''}</span></button>` +
      `<button class="x" data-k="${s.key}" data-stop="${esc(n.id)}" title="${n.kind === 'shell' ? 'Parar este processo' : 'Parar este agente'}">■</button></li>`).join('');
  }).join('');
}

// ---------- open-episode tabs: every episode you open, from any channel. Closing a tab only hides it: its Claude keeps going ----------
const TP = store.get('ss.tabpg', {});  // tab key -> {p: 'ov' | step id, ed: on Revisar}
const activeKey = () => isCh(cur) && tab !== 'episodes' ? keyOf(cur) : null;
let lastCh = null;  // the channel whose tabs show while Canais or Entregas is open
const tabKeys = () => { const c = isCh(cur) ? cur : lastCh; return [...OPEN].filter(k => S[k] && S[k].ch.id === c); };
const TIC = {'eps': '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
  'num': '<path d="M4 20h16"/><path d="M7 16v-4M12 16V7M17 16v-6"/>',  // Analytics: the numbers
  'rep': '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',  // Análises: Claude's ideas
  'vid': '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M10 9.5v5l4.5-2.5z"/>',
  'cmp': '<path d="M4 20h16"/><path d="M6 16V9M9 16V5M15 16v-4M18 16V8"/>',
  'ep': '<path d="M4 9h16v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/><path d="M4 9l1.2-4.3 14.4 2.3L20 9"/><path d="M9 5.5l1.5 3.5M14 6.3l1.5 3"/>', 'an': '<path d="M4 20V4"/><path d="M4 20h16"/><path d="M8 15l4-4 3 3 5-6"/>', 'new': '<path d="M12 5v14M5 12h14"/>', 'style': '<path d="M14.5 4.5l5 5L10 19H5v-5z"/><path d="M12.5 6.5l5 5"/>'};
const PINS = [['eps', '', 'Episódios'], ['num', '_numbers', 'Analytics'], ['rep', '_analytics', 'Análises']], PINNED = /:(_numbers|_analytics)$/;
const tabKind = st => st.ep === '_numbers' ? 'num' : st.ep === '_analytics' ? 'rep' : st.ep?.startsWith('_cmp_') ? 'cmp' : anEp(st.ep) ? 'vid' : st.ep === '_style' ? 'style' : st.ep ? 'ep' : 'new';
// the tab says what it is: an episode, the channel's Analytics (or Análises), or a video inside Analytics
function tabLabel(st) {
  if (st.ep === '_numbers' || st.ep === '_analytics') return esc(I18N.t(epName(st)));
  if (st.ep?.startsWith('_cmp_')) return `Analytics<span class="tab-sep" aria-hidden="true">›</span>${esc(I18N.t('Comparar'))} · ${st.ep.split('.').length}`;
  if (anEp(st.ep)) return `Analytics<span class="tab-sep" aria-hidden="true">›</span><span class="no-i18n">${esc(window.anVTitle?.(st) || I18N.t('Vídeo'))}</span>`;
  return esc(epName(st));
}
// the chat says whose conversation it is
function chatWho() {
  const st = cs(), w = $('#chat-who');
  if (!st || !w) return;
  const [t, n] = st.ep === '_analytics' ? ['chat da análise do canal', ''] : st.ep === '_numbers' ? ['chat dos números do canal', ''] : st.ep?.startsWith('_cmp_') ? ['chat da comparação', ''] : anEp(st.ep) ? ['chat do vídeo', window.anVTitle?.(st) || '']
    : st.ep === '_style' ? ['chat do estilo do canal', ''] : st.ep === '_marca' ? ['chat da marca', ''] : st.ep ? [st.ch.kind === 'brand' ? 'chat do vídeo' : 'chat do episódio', epName(st)] : ['chat do episódio novo', ''];
  setHtml(w, `${esc(I18N.t(t))}${n ? ` <span class="no-i18n">${esc(n)}</span>` : ''}`);
  w.title = `${I18N.t(t)}${n ? ' ' + n : ''}`;
}
function remember() {
  const k = activeKey();
  if (!k) return;
  TP[k] = { p: page, ed: tab === 'editor' }; store.set('ss.tabpg', TP);
}
// the same calls as a card click: remember the episode, switch to its conversation, then the page this tab was on
function openTab(k) {
  const st = stOf(k), v = TP[k] || { p: 'ov', ed: false };
  store.set('ss.ep.' + st.ch.id, st.ep ?? '');
  if (!anEp(st.ep)) store.set('ss.lastep.' + st.ch.id, st.ep ?? '');  // the Episódios tab comes back to it
  page = STEPS.some(s => s.id === v.p) ? v.p : 'ov';  // 'adv' (the old Avançado view) or anything unknown: Visão geral
  show(st.ch.id, v.ed ? 'editor' : 'studio');
}
function closeTab(k) {
  const ks = tabKeys(), i = ks.indexOf(k), was = k === activeKey();
  OPEN.delete(k); delete TP[k]; keepOpen(); store.set('ss.tabpg', TP);
  if (was) { const nx = ks[i + 1] || ks[i - 1]; if (nx) openTab(nx); else setTab('episodes'); }
  sideAll(); renderTabs();
}
// waiting for you (a request, or a step that needs your OK) > render % > working > nothing
function tabState(st) {
  const s = st.ep && STAT[st.ch.id]?.[st.ep], b = busy(st);
  if (b === 'wait') return ['wait', assistantText('o Claude espera você', st)];
  if (s?.render) return ['render', renderText(s.render), pctOf(s.render)];
  if (b === 'running') return ['running', assistantText('o Claude está trabalhando', st)];
  if (s && !s.delivered && Object.values(stepStates(s, st.ep, st.ch.id)).includes('wait')) return ['wait', 'espera o seu OK'];
  return [''];
}
const XIC = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
function renderTabs() {
  const box = $('#tabs'), on = activeKey(), ks = tabKeys();
  for (const c of DATA.channels) {  // the rail says how many episode tabs each other channel keeps (Analytics, Análises, Estilo do not count)
    const n = [...OPEN].filter(k => S[k]?.ch.id === c.id && !S[k].ep?.startsWith('_')).length, el = document.querySelector(`#chlist [data-ch="${c.id}"] .tabn`);
    if (el) { el.textContent = n && c.id !== cur ? n : ''; el.title = n ? `${n} ${I18N.t(n > 1 ? 'abas abertas' : 'aba aberta')}` : ''; }
  }
  chatWho();
  if (tabDrag?.on) return;  // the order is being dragged: redraw on drop
  const had = box.contains(document.activeElement) && document.activeElement.closest('.tab')?.dataset.k, hc = isCh(cur) ? cur : lastCh;
  box.hidden = !hc;
  // the channel's own pages are the first three tabs, pinned: always there, no close, not draggable
  const pins = hc && isCh(cur) ? PINS.map(([kind, ep, l]) => {
    const k = ep && `${hc}:${ep}`, me = ep ? k === on : tab === 'episodes' && cur === hc, [c, word] = k && S[k] ? tabState(S[k]) : [''];
    return `<div class="tab pin ${c} k-${kind}${me ? ' on' : ''}" data-pin="${ep}"><button role="tab" class="tab-go" aria-selected="${me}" tabindex="${me || (!on && !ep) ? 0 : -1}" title="${esc(I18N.t(l))}${word ? ' · ' + esc(word) : ''}">
      <span class="tab-av" aria-hidden="true"><svg viewBox="0 0 24 24">${TIC[kind]}</svg></span><span class="tab-name">${esc(I18N.t(l))}</span><span class="tab-st" aria-hidden="true"></span></button></div>`;
  }).join('') : '';
  setHtml(box, pins + ks.filter(k => !PINNED.test(k)).map(k => {
    const st = S[k], [c, word, pct] = tabState(st), name = esc(epName(st)), me = k === on, kind = tabKind(st);
    return `<div class="tab${me ? ' on' : ''} ${c} k-${kind}" data-k="${esc(k)}">
      <button role="tab" class="tab-go" aria-selected="${me}" tabindex="${me ? 0 : -1}" title="${esc(st.ch.name)} · ${name}${word ? ' · ' + esc(word) : ''}">
        <span class="tab-av" aria-hidden="true"><svg viewBox="0 0 24 24">${TIC[kind]}</svg></span>
        <span class="tab-name"><span class="sr">${esc(st.ch.name)}: </span>${tabLabel(st)}${word ? `<span class="sr">, ${esc(word)}</span>` : ''}</span>
        <span class="tab-st" aria-hidden="true">${c === 'render' && pct !== null ? pct + '%' : ''}</span></button>
      <button class="tab-x" tabindex="${me ? 0 : -1}" aria-label="Fechar a aba ${name}" title="${esc(assistantText('Fechar a aba (Ctrl+W). O Claude continua; o episódio segue no menu ao lado do nome.', st))}">${XIC}</button></div>`;
  }).join(''));
  if (had && !box.contains(document.activeElement)) (box.querySelector(`.tab[data-k="${CSS.escape(had)}"] .tab-go`) || box.querySelector('.tab.on .tab-go'))?.focus();
  const a = box.querySelector('.tab.on');  // keep the active tab in view
  if (a && box.dataset.on !== on) {
    const l = a.offsetLeft, r = l + a.offsetWidth;
    if (l < box.scrollLeft) box.scrollLeft = l - 24; else if (r > box.scrollLeft + box.clientWidth) box.scrollLeft = r - box.clientWidth + 24;
  }
  box.dataset.on = on || '';
  tabEdges();
}
const tabEdges = () => { const b = $('#tabs'); b.classList.toggle('fl', b.scrollLeft > 2); b.classList.toggle('fr', b.scrollLeft + b.clientWidth < b.scrollWidth - 2); };
$('#tabs').addEventListener('click', e => {
  const t = e.target.closest('.tab');
  if (!t || tabMoved) return tabMoved = false;
  if (t.dataset.pin !== undefined) return pinOpen(t.dataset.pin);
  e.target.closest('.tab-x') ? closeTab(t.dataset.k) : openTab(t.dataset.k);
});
function pinOpen(ep) {
  const hc = isCh(cur) ? cur : lastCh;
  if (!ep) return isCh(cur) ? setTab('episodes') : show(hc);
  const k = `${hc}:${ep}`;
  stOf(k); TP[k] ||= { p: 'ov', ed: false }; openTab(k);
}
// drag a tab sideways to reorder (the saved OPEN order); Alt+Shift+arrows do the same from the keyboard
function tabOrder() {
  const ks = [...$('#tabs').querySelectorAll('.tab[data-k]')].map(x => x.dataset.k), mine = new Set(ks);
  let i = 0; const a = [...OPEN].map(k => mine.has(k) ? ks[i++] : k);  // other channels' tabs keep their places
  OPEN.clear(); a.forEach(k => OPEN.add(k)); keepOpen(); lastBg = null;
  delete $('#tabs').dataset.h; renderTabs();
}
$('#tabs').addEventListener('pointerdown', e => {
  const t = e.button === 0 && e.target.closest('.tab[data-k]');
  if (t && !e.target.closest('.tab-x')) tabDrag = { t, x0: e.clientX, id: e.pointerId, on: false };
});
addEventListener('pointermove', e => {
  const d = tabDrag;
  if (!d || e.pointerId !== d.id) return;
  if (!d.on) { if (Math.abs(e.clientX - d.x0) < 6) return; d.on = true; d.t.classList.add('drag'); document.body.classList.add('tab-dragging'); }
  const o = [...$('#tabs').querySelectorAll('.tab[data-k]')].find(x => { const r = x.getBoundingClientRect(); return x !== d.t && e.clientX >= r.left && e.clientX <= r.right; });
  if (!o) return;
  const r = o.getBoundingClientRect(), mid = r.left + r.width / 2, after = d.t.compareDocumentPosition(o) & Node.DOCUMENT_POSITION_FOLLOWING;
  if (after && e.clientX > mid) o.after(d.t); else if (!after && e.clientX < mid) o.before(d.t);
});
const tabDrop = e => {
  const d = tabDrag;
  if (!d || e.pointerId !== d.id) return;
  tabDrag = null;
  if (!d.on) return;
  tabMoved = e.type === 'pointerup';  // the click that ends a drag does not open the tab
  setTimeout(() => tabMoved = false);
  d.t.classList.remove('drag'); document.body.classList.remove('tab-dragging');
  tabOrder();
};
addEventListener('pointerup', tabDrop); addEventListener('pointercancel', tabDrop);
$('#tabs').addEventListener('mousedown', e => { if (e.button === 1) e.preventDefault(); });  // no autoscroll
$('#tabs').addEventListener('auxclick', e => { const t = e.button === 1 && e.target.closest('.tab[data-k]'); if (t) { e.preventDefault(); closeTab(t.dataset.k); } });
$('#tabs').addEventListener('wheel', e => { if (!e.deltaX && e.deltaY) { e.preventDefault(); $('#tabs').scrollLeft += e.deltaY; } }, { passive: false });
$('#tabs').addEventListener('scroll', tabEdges);
addEventListener('resize', tabEdges);
// arrows move between tabs, Enter opens, Delete closes
$('#tabs').addEventListener('keydown', e => {
  const t = e.target.closest('.tab-go');
  if (!t) return;
  const all = [...$('#tabs').querySelectorAll('.tab-go')], i = all.indexOf(t);
  const j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: all.length - 1 }[e.key];
  const tb = t.closest('.tab'), mv = e.altKey && e.shiftKey && { ArrowLeft: tb.previousElementSibling, ArrowRight: tb.nextElementSibling }[e.key];
  if (mv !== undefined && mv !== false) { e.preventDefault(); if (mv?.dataset.k && tb.dataset.k) { e.key === 'ArrowLeft' ? mv.before(tb) : mv.after(tb); tabOrder(); $('#tabs').querySelector(`.tab[data-k="${CSS.escape(tb.dataset.k)}"] .tab-go`)?.focus(); } }
  else if (j !== undefined) { e.preventDefault(); all[(j + all.length) % all.length].focus(); }
  else if (e.key === 'Delete' && tb.dataset.k) { e.preventDefault(); closeTab(tb.dataset.k); }
});
// Ctrl+Tab / Ctrl+Shift+Tab: next / previous tab; Ctrl+W closes the open one
addEventListener('keydown', e => {
  if (!e.ctrlKey || e.altKey || e.metaKey) return;
  const ks = tabKeys(), i = ks.indexOf(activeKey()), n = ks.length;
  if (e.key === 'Tab' && n) { e.preventDefault(); openTab(ks[i < 0 ? (e.shiftKey ? n - 1 : 0) : (i + (e.shiftKey ? n - 1 : 1)) % n]); }
  else if (e.key.toLowerCase() === 'w' && i >= 0 && !PINNED.test(ks[i])) { e.preventDefault(); closeTab(ks[i]); }
});

// ---------- navigation ----------
// a channel opens on its home (the episode grid); t picks another view, e.g. the one remembered at boot
// the pages that are not a channel: [title, subtitle, the function that paints them]
const VIEWS = { overview: ['Canais', 'Os números do YouTube de todos os canais conectados', 'ovAllPaint'], entregas: ['Produção', 'Todos os episódios de todos os canais, da ideia ao YouTube'],
  ideas: ['Ideias', 'Vídeos do nicho que fizeram muito mais views que a média, e a fila de temas de cada canal', 'ideasPaint'],
  setup: ['Configuração', 'O que este PC precisa para fazer vídeos, com um botão para cada coisa que falta', 'setupPaint'] };
function show(id, t = 'episodes') {
  window.Simple?.hide();
  cur = id;
  store.set('ss.cur', id);
  document.querySelectorAll('#side .side-item').forEach(b => b.setAttribute('aria-current', String(b.dataset.ch === id || b.dataset.view === id)));
  const ch = isCh(id);
  if (ch) lastCh = id;
  for (const el of ['#chat', '#chat-toggle']) $(el).hidden = !ch;
  $('#about').hidden = ch;
  document.querySelectorAll('#work-lists .side-agents').forEach(u => u.hidden = u.dataset.ch !== id);
  if (!ch) {
    for (const st of Object.values(S)) st.msgs.hidden = true;
    sideAll();
    $('#title').textContent = VIEWS[id][0]; $('#title').title = ''; $('#about').textContent = VIEWS[id][1];
    for (const v of ['#studio', '#episodes', '#editor', '#crumbs', '#new-ep']) $(v).hidden = true;
    $('.head-title').hidden = false;
    Editor.hide();
    for (const v in VIEWS) $('#' + v).hidden = v !== id;
    renderTabs();
    if (id !== 'entregas') return window[VIEWS[id][2]]?.();
    $('#welcome').hidden = DATA.channels.length > 0;  // first run: no channel yet
    $('#entregas .view-head').hidden = !DATA.channels.length;
    $('#ent-path').textContent = [DATA.root || 'shorts_studio', DATA.deliveries || 'deliveries', '<channel>', '<episode>'].join('\\');
    if (!$('#allentregas').innerHTML) $('#allentregas').innerHTML = '<p class="none loading">Carregando entregas…</p>';
    return refresh();
  }
  const c = DATA.channels.find(c => c.id === id);
  $('#title').textContent = c.name; $('#title').title = c.about; $('#about').textContent = c.about; $('#crumb-ch').textContent = c.name;
  for (const v in VIEWS) $('#' + v).hidden = true;
  input.placeholder = c.kind === 'brand' ? 'Ex.: deixe a chamada mais curta e use a foto do café no começo' : `Ex.: vamos fazer um ${c.name} novo sobre…`;
  showConv();
  if (c.kind === 'brand') return Simple.show(c);  // a business brand: simple mode (simple.js)
  setTab(t);
}
// show the current episode's conversation; the others keep working out of sight
function showConv() {
  const st = cs();
  sideAll();
  for (const s of Object.values(S)) s.msgs.hidden = s !== st;
  openEp(st); loadAssets(st);
  setModel(st);
  $('#effort').value = st.effort || DATA.efforts?.[st.key] || 'high';
  $('#cost').textContent = spentText(st);
  input.value = st.draft;
  if (Object.keys(st.perms).length) chatOff(false, true);  // it waits for you: show the request
  if (!document.body.classList.contains('chat-off')) st.unread = false;
  setTally(st); paint(); seen(); requestAnimationFrame(() => { st.stick = true; toEnd(st, true); });
}
// one place for the view: the channel home has the channel title and + Novo episódio, an episode has the breadcrumb
function setTab(t) {
  tab = t; store.set('ss.tab', t);
  if (t === 'episodes' && isCh(cur) && anEp(epOf(cur))) { store.set('ss.ep.' + cur, store.get('ss.lastep.' + cur, '')); showConv(); }  // home talks about episodes, not the numbers
  const an = t === 'studio' && isCh(cur) && anEp(epOf(cur)), home = t === 'episodes' || an;  // Analytics is a channel page too
  $('#crumbs').hidden = home; $('.head-title').hidden = !home; $('#new-ep').hidden = !home; $('#new-ep').classList.toggle('primary', t === 'episodes'); $('.studio-nav').hidden = an;  // one orange per screen: + Novo episódio is secondary on Analytics and Análises
  $('#studio').hidden = t !== 'studio'; $('#episodes').hidden = t !== 'episodes'; $('#editor').hidden = t !== 'editor';
  if (t !== 'editor') Editor.hide();
  if (t === 'episodes' && $('#eplist').dataset.ch !== cur) { $('#eplist').dataset.ch = ''; $('#eplist').innerHTML = '<p class="none loading">Carregando episódios…</p>'; }
  if (t === 'studio') { paint(); renderPage(true); }
  else if (t === 'editor') { $('#ed-back-l').textContent = STEPS.find(s => s.id === page)?.label || 'Visão geral'; Editor.show(cur, epOf(cur)); }
  else refresh();
  const k = activeKey();
  if (k) addOpen(k);
  remember(); renderTabs(); seen();
}
$('#crumb-ch').onclick = () => setTab('episodes');
$('#ed-back').onclick = () => setTab('studio');  // back to the page Revisar was opened from
$('#go-entregas').onclick = () => show('entregas');
$('#go-home').onclick = () => show('entregas');  // the app name at the top of the sidebar: back to the home page
$('#go-overview').onclick = () => show('overview');
$('#go-ideas').onclick = () => show('ideas');
$('#go-setup').onclick = () => show('setup');
$('#open-entregas').onclick = () => post('/api/open', {});
$('#ent-filter').onclick = e => { const b = e.target.closest('[data-ent]'); if (b) { store.set('ss.ent.ch', b.dataset.ent); prodPaint(); paint(); } };
$('#prod-q').oninput = () => prodPaint();
$('#prod-seg').onclick = e => { const b = e.target.closest('[data-seg]'); if (b) { store.set('ss.prod.seg', b.dataset.seg); prodPaint(); paint(); } };
$('#allentregas').addEventListener('click', async e => {  // Postar from the list: the same dialog as the episode's YouTube box
  if (e.target.closest('[data-showhid]')) { store.set('ss.prod.showhid', !store.get('ss.prod.showhid', false)); return prodPaint(); }
  const b = e.target.closest('[data-post], [data-ytsetup], [data-posted], [data-hide]');
  if (!b) return;
  const a = b.closest('[data-slug]'), c = DATA.channels.find(x => x.id === a.dataset.ch);
  if ('ytsetup' in b.dataset) return setupDlg(c);
  if ('hide' in b.dataset) {  // "Ocultar": out of Produção only (this PC); nothing on disk changes
    const h = new Set(store.get('ss.prod.hidden', [])), k = `${c.id}:${a.dataset.slug}`;
    if (b.dataset.hide === '1') h.add(k); else h.delete(k);
    store.set('ss.prod.hidden', [...h]); return prodPaint();
  }
  if ('posted' in b.dataset) {  // "Já postado" (or its undo): the same as dragging the card into or out of Postados
    const posted = c.episodes.filter(x => x.posted && x.slug !== a.dataset.slug).map(x => x.slug).concat(b.dataset.posted === '1' ? [a.dataset.slug] : []);
    b.disabled = true;
    return post('/api/layout', { ch: c.id, order: c.episodes.map(x => x.slug), posted }).then(refresh);
  }
  b.disabled = true;
  const as = await epAssets(c.id, a.dataset.slug);
  b.disabled = false;
  postDlg({ ch: c, ep: a.dataset.slug, assets: as || {} });
});
// auto: opened because Claude needs you; not saved, so your own open/closed choice comes back next time
const chatOff = (off, auto) => {
  document.body.classList.toggle('chat-off', off);
  $('#chat-toggle').setAttribute('aria-expanded', String(!off));
  if (!auto) store.set('ss.chatOff', off);
  const st = cs();
  if (st && !off) { st.unread = false; setTally(st); }
  seen();
};
chatOff(store.get('ss.chatOff', false));
$('#chat-toggle').onclick = () => { chatOff(!document.body.classList.contains('chat-off')); if (!document.body.classList.contains('chat-off')) input.focus(); };
// every popover opens beside the button that opened it; capture, so popovers drawn later (the "…" menus) are placed too
let popBy = null;  // the button that opened a popover: two buttons can open the same one (Conversas in the chat and the breadcrumb)
document.addEventListener('click', e => { popBy = e.target.closest?.('[popovertarget]'); }, true);
document.addEventListener('beforetoggle', e => {
  const b = e.newState === 'open' && e.target.id && (popBy?.getAttribute('popovertarget') === e.target.id ? popBy : document.querySelector(`[popovertarget="${e.target.id}"]`));
  if (!b) return;
  const r = b.getBoundingClientRect(), s = e.target.style;
  s.left = s.right = s.top = s.bottom = 'auto';
  if (b.closest('#side') && innerWidth > 700) { s.left = r.right + 12 + 'px'; s.bottom = Math.max(8, innerHeight - r.bottom) + 'px'; }
  else { s.top = r.bottom + 8 + 'px'; if (r.left > innerWidth / 2) s.right = innerWidth - r.right + 'px'; else s.left = r.left + 'px'; }
}, true);
// "…": the secondary and destructive actions of a row or card, in a popover kept inside it, so its clicks reach the row's own handlers
const DOTS = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="19" cy="12" r="1.3" fill="currentColor"/></svg>';
const moreMenu = (id, items) => { const m = 'mm-' + id.replace(/[^\w-]/g, '_'); return `<button class="ghost icon small more" popovertarget="${m}" aria-label="Mais ações" title="Mais ações">${DOTS}</button><div id="${m}" class="pop menu" popover>${items}</div>`; };
const mItem = (attrs, text, cls = '') => {  // a class="..." inside attrs joins menu-item: a second class attribute is ignored by the browser
  attrs = attrs.replace(/\bclass="([^"]*)"/, (_, c) => { cls = (cls + ' ' + c).trim(); return ''; });
  return `<button class="menu-item${cls ? ' ' + cls : ''}" ${attrs}>${text}</button>`;
};
document.addEventListener('click', e => {  // a menu closes after its item ran; [data-keep] items (two-click delete) stay open
  const m = e.target.closest('.menu[popover]');
  if (m && e.target.closest('.menu-item') && !e.target.closest('[data-keep]')) try { m.hidePopover(); } catch {}
});
const CHEV = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 10l5 5 5-5"/></svg>';

// ---------- episodes and deliveries ----------
// a card shows a still frame (the delivery, else the newest test or still), never a playing video; a click opens the episode
const lang = (ch, n) => /pt-?br|_pt(?=[_.])/i.test(n) ? 'pt-BR' : /_de(?=[_.])/i.test(n) ? 'Alemão' : /_fr(?=[_.])/i.test(n) ? 'Francês'
  : ch.lang || '';  // no language marker in the file name: the channel's own language, when it says one ("lang")
const PO = {};  // "channel:slug" -> {url: thumb or '' when the episode has no video yet, at}
const AS = {};  // "channel:slug" -> {p: assets promise, at}; one read a minute per episode
function epAssets(ch, slug) {
  const k = ch + ':' + slug;
  if (!AS[k] || Date.now() - AS[k].at > 60000)
    AS[k] = { at: Date.now(), p: fetch(`/api/assets?ch=${ch}&slug=${encodeURIComponent(slug)}`).then(r => r.ok ? r.json() : null).catch(() => null) };
  return AS[k].p;
}
const posterIn = k => !PO[k] ? '' : PO[k].url
  ? `<img src="${PO[k].url}" alt="" draggable="false"><span class="ep-play" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M8 5.5v13l10.5-6.5z"/></svg></span>` : '<span class="ph">Sem vídeo ainda</span>';
const posterIO = new IntersectionObserver(xs => xs.forEach(x => { if (x.isIntersecting) { posterIO.unobserve(x.target); fillPoster(x.target.dataset.pk); } }), { rootMargin: '300px' });
async function fillPoster(k) {
  const i = k.indexOf(':'), a = await epAssets(k.slice(0, i), k.slice(i + 1)), F = a && epFiles(a), f = F && (F.main[0] || F.stills[0]);
  PO[k] = { url: f ? thumb(f) : '', at: Date.now() };
  document.querySelectorAll(`.poster[data-pk="${CSS.escape(k)}"]`).forEach(p => setHtml(p, posterIn(k)));
}
const watchPosters = () => document.querySelectorAll('.poster[data-pk]').forEach(p => { if (!PO[p.dataset.pk] || Date.now() - PO[p.dataset.pk].at > 60000) posterIO.observe(p); });
// the delivered video an episode card opens in Revisar: the main language's mp4, else the first one
const edFile = (ch, ep) => { const m = ep.files.filter(f => f.name.endsWith('.mp4')); return m.find(f => !lang(ch, f.name)) || m[0]; };
const ED_IC = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16zM14 6l4 4"/></svg>';
function epCard(ch, ep, home) {
  const k = `${ch.id}:${ep.slug}`, mp4 = ep.files.filter(f => f.name.endsWith('.mp4')), langs = [...new Set(mp4.map(f => lang(ch, f.name)).filter(Boolean))];
  const ef = edFile(ch, ep), edAttr = ef ? `data-ed="${esc(ef.path)}" title="${esc(I18N.t('Abrir no editor'))}"` : '';
  const menu = moreMenu('c-' + k, (ef ? mItem(edAttr, 'Abrir no editor') : '') + (mp4.length ? mItem('class="open" data-which="entrega"', 'Abrir entrega') : '')
    + mp4.map(f => `<a class="menu-item dl" href="${esc(f.url)}" download="${esc(f.name)}">Baixar ${esc(f.name)}</a>`).join('')
    + mItem('class="open" data-which="folder"', 'Abrir pasta') + mItem(`data-posted="${ep.posted ? 0 : 1}"`, ep.posted ? 'Voltar para Em produção' : 'Já postei')
    + '<hr>' + mItem('', 'Excluir episódio', 'ep-del danger'));
  if (home && !ep.posted) {
    const SS = stepStates(STAT[ch.id]?.[ep.slug], ep.slug, ch.id);
    return `<article class="ep erow" draggable="true" data-ch="${ch.id}" data-slug="${esc(ep.slug)}"><div class="poster" data-pk="${esc(k)}">${posterIn(k)}</div>
      <div class="erow-t"><h3>${esc(ep.slug.replace(/_/g, ' '))}</h3><p class="st" data-st="${esc(k)}"></p>
      ${langs.length ? `<p class="langs"><span class="sr">Idiomas: </span>${langs.map(l => `<span>${l}</span>`).join('')}</p>` : ''}</div>
      <ol class="psteps" aria-hidden="true">${STEPS.map(t => `<li class="${SS[t.id]}" title="${esc(t.label)}"></li>`).join('')}</ol>
      <div class="acts"><button class="cont small">Abrir</button>${menu}</div></article>`;
  }
  return `<article class="ep"${home ? ' draggable="true"' : ''} data-ch="${ch.id}" data-slug="${esc(ep.slug)}">
    <div class="poster" data-pk="${esc(k)}">${posterIn(k)}</div>
    <div class="body">
      <h3>${esc(ep.slug.replace(/_/g, ' '))}</h3>
      <p class="st" data-st="${esc(k)}"></p>
      ${langs.length ? `<p class="langs"><span class="sr">Idiomas: </span>${langs.map(l => `<span>${l}</span>`).join('')}</p>` : ''}
      <div class="acts">${ef ? `<button class="ghost icon" ${edAttr} aria-label="${esc(I18N.t('Abrir no editor'))}">${ED_IC}</button>` : ''}${menu}</div>
    </div></article>`;
}
// ---------- episode state (from the files on disk) ----------
function epOf(ch) {
  const eps = DATA.channels.find(c => c.id === ch)?.episodes || [];
  const want = store.get('ss.ep.' + ch, null);
  if (DATA.channels.find(c => c.id === ch)?.kind === 'brand') return want || null;  // simple mode picks the video itself
  if (want === '') return null;  // "Novo episódio" until one is picked
  if (want === '_style' && DATA.channels.find(c => c.id === ch)?.study) return want;  // a new channel's style conversation
  if (anEp(want)) return want;  // the channel's numbers and Claude's analysis of them, or one video's
  return (eps.find(e => e.slug === want) || eps.find(e => !STAT[ch]?.[e.slug]?.delivered) || eps[0])?.slug;
}
const epStat = () => STAT[cur]?.[epOf(cur)];
// "Renderizando teste · 62% · ~8 min"; the part and frame count go in the tooltip
const MODE = { test: 'teste', preview: 'prévia', final: 'final' };
const pctOf = r => r.of && r.n ? Math.min(99, Math.round(r.n / r.of * 100)) : null;
const renderText = r => [I18N.t('Renderizando ' + (MODE[r.mode] || r.mode)), pctOf(r) !== null ? pctOf(r) + '%' : I18N.t(r.part.toLowerCase()),
  r.eta && (r.eta < 60 ? 'menos de 1 min' : `~${Math.round(r.eta / 60)} min`)].filter(Boolean).join(' · ');
const renderTip = r => `${r.part}${r.of && r.n ? `: quadro ${r.n} de ${r.of}` : ''}`;
// time left from the frame rate seen between polls; none until two readings at least 30 s apart agree within 25%
const RATE = {};  // "channel:slug" -> {sig, t0, n0, last, steps, prev}
function track() {
  const now = Date.now() / 1000;
  for (const [ch, eps] of Object.entries(STAT)) for (const [slug, s] of Object.entries(eps || {})) {
    const r = s.render, k = ch + ':' + slug;
    if (!r?.of || !r.n) { delete RATE[k]; continue; }
    let R = RATE[k];
    const sig = r.mode + r.part + r.of;
    if (!R || R.sig !== sig || r.n < R.last) R = RATE[k] = { sig, t0: now, n0: r.n, last: r.n, steps: 0, prev: null };
    if (r.n > R.last) { R.steps++; R.last = r.n; }
    const span = now - R.t0, rate = (r.n - R.n0) / span, eta = rate > 0 ? (r.of - r.n) / rate : null;
    r.eta = eta && R.steps >= 2 && span >= 30 && R.prev && Math.abs(eta - R.prev) < Math.max(60, eta * 0.25) ? eta : null;
    if (eta) R.prev = eta;
  }
}
// the card line names the 6 steps, not the 12 stages
function stText(s, slug, ch) {
  if (s.render) return renderText(s.render);
  if (s.delivered) return 'Entregue';
  const SS = stepStates(s, slug, ch), c = STEPS.find(x => SS[x.id] === 'cur' || SS[x.id] === 'wait');
  return c ? `Próxima etapa: ${c.label}` : 'Final pronto';
}
function paint() {
  renderTabs();
  document.querySelectorAll('[data-st]').forEach(el => {
    const i = el.dataset.st.indexOf(':'), ch = el.dataset.st.slice(0, i), slug = el.dataset.st.slice(i + 1), s = STAT[ch]?.[slug];
    if (!s) return;
    const r = s.render, wait = !r && !s.delivered && Object.values(stepStates(s, slug, ch)).includes('wait');
    el.innerHTML = esc(stText(s, slug, ch)) + (r?.of && r.n ? `<progress max="${r.of}" value="${r.n}"></progress>` : '');
    el.title = r ? renderTip(r) : wait ? 'Espera o seu OK' : '';
    el.classList.toggle('live', !!r); el.classList.toggle('ok', !r && !!s.delivered); el.classList.toggle('wait', wait);
  });
  if (!cs()) return;
  suggPaint();
  const ep = epOf(cur), s = epStat();
  $('#ep-pick').innerHTML = `<span class="sr">Episódio</span><strong>${ep ? esc(ep.replace(/_/g, ' ')) : store.get('ss.ep.' + cur) === '' ? 'Episódio novo' : 'Nenhum episódio'}</strong>` +
    (ep && s?.render ? `<em title="${esc(renderText(s.render))}">${pctOf(s.render) !== null ? pctOf(s.render) + '%' : 'renderizando'}</em>` : '') + CHEV;
  const SS = stepStates(s, ep);
  for (const [id, li] of Object.entries(stepEl)) {
    li.classList.toggle('done', SS[id] === 'done');
    li.classList.toggle('next', SS[id] === 'cur' || SS[id] === 'wait');
    li.classList.toggle('wait', SS[id] === 'wait');
  }
  renderPage();
}
async function poll() {
  if (document.hidden) return;
  try { STAT = await (await fetch('/api/status')).json(); track(); prodPaint(); paint(); } catch {}
  if (cs()) loadAssets(cs());
  const s = DATA.channels.find(c => c.id === cur)?.study;
  if (s && s.state !== 'ready' && tab === 'episodes') refresh();  // the style card follows Claude's study
}
setInterval(poll, 5000);
$('#all-eps').onclick = () => { $('#work-pop').hidePopover(); setTab('episodes'); };

// ---------- the episode's files: script, voice, SFX, music, mix, videos, each with every try ----------
const ASSETS = [['script', 'Roteiro'], ['voice', 'Voz'], ['sfx', 'SFX'], ['stills', 'Stills'], ['music', 'Música'], ['mix', 'Mix'], ['video', 'Vídeos']];
const dayName = d => { const a = new Date(), y = new Date(a - 864e5);
  return d.toDateString() === a.toDateString() ? I18N.t('hoje') : d.toDateString() === y.toDateString() ? I18N.t('ontem')
    : d.toLocaleDateString(I18N.locale, { day: 'numeric', month: 'short' }).replace(/\.|\s+de\s+/g, s => s === '.' ? '' : ' '); };
const hm = t => { const d = new Date(t * 1000); return `${dayName(d)}, ${d.toLocaleTimeString(I18N.locale, { hour: '2-digit', minute: '2-digit' })}`; };
const mb = b => b > 1e6 ? `${(b / 1e6).toLocaleString(I18N.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`;
async function loadAssets(st) {
  const ep = st.ep;
  // another episode: drop the old one's files at once instead of showing them while the new ones load
  if (ep !== st.assetEp) { st.assetEp = ep; st.assets = null; st.assetSig = null; if (isCur(st)) renderPage(); }
  let a = {};
  try { if (ep && ep[0] !== '_') { const r = await fetch(`/api/assets?ch=${st.ch.id}&slug=${encodeURIComponent(ep)}`); if (r.ok) a = await r.json(); } } catch { return; }  // _numbers, _an_<id>...: no episode folder
  if (ep !== st.ep) return;
  // the page redraws only when a file appears or goes, so a playing preview is not cut by a render that rewrites its file
  st.assets = a; st.assetSig = ep + JSON.stringify([a.info, ASSETS.map(([k]) => a[k]?.tries.map(f => f.name + f.at))]);
  if (isCur(st)) renderPage();
  if (isCur(st) && tab === 'editor' && !epStat()?.render) Editor.update(st.ch.id, ep, a);  // a render a note asked for, by Claude or Codex, shows up in Revisar
}
const thumb = f => `/thumb?p=${encodeURIComponent(f.path)}&t=${f.at}`;
const reveal = f => `<button class="ghost small" data-reveal="${esc(f.path)}">Abrir na pasta</button>`;
const dlBtn = f => `<a class="dl-btn" href="${esc(f.url)}" download="${esc(f.name)}">Baixar ${esc(f.name)}</a>`;  // phone only (CSS): the file comes to the phone to post it
// the poster is a cached frame; preload="metadata" fetches only the header, so the box knows the video's shape
const vid = f => `<div class="vid"><video controls preload="metadata" poster="/thumb?p=${encodeURIComponent(f.path)}" src="${f.url}"></video><span class="vt"></span></div>${reveal(f)}<button class="ghost small" data-editor="${esc(f.path)}">Revisar</button>${dlBtn(f)}`;

// ---------- Estúdio pages: Visão geral and 6 steps over the 12 stages ----------
const STEPS = [
  { id: 'idea', label: 'Ideia', stages: ['topic'], desc: 'O tema do vídeo, o título e a descrição.', you: 'Você escolhe o tema no chat, ou pede ideias ao Claude.' },
  { id: 'script', label: 'Roteiro', stages: ['script'], gate: 'script', desc: 'O texto que vai ser narrado e os beats.', you: 'Você lê o roteiro e clica em Aprovar, ou pede mudanças no chat.' },
  { id: 'voice', label: 'Voz', stages: ['voice'], desc: 'A narração, a música e os efeitos sonoros.', you: 'Você só espera: leva alguns minutos.' },
  { id: 'test', label: 'Teste', stages: ['stills', 'test', 'analysis', 'test2'], gate: 'test2', desc: 'Quadros soltos, o vídeo de teste e as melhorias.', you: 'Você assiste o teste e manda notas no chat, ou aprova.' },
  { id: 'final', label: 'Final', stages: ['final', 'deliver'], desc: 'O vídeo final, a entrega e a limpeza dos arquivos de teste.', you: 'Você só espera: o final pode levar de minutos a horas, conforme o canal.' },  // cleanup is housekeeping: a delivered episode is done
  { id: 'post', label: 'Postagem', stages: [], desc: 'O vídeo no YouTube, postado ou agendado.', you: 'Você clica em Postar, ou o app posta no horário agendado.' },  // done when episode.json has youtube.id
];
const STATE_WORD = { done: 'Feita', cur: 'Agora', wait: 'Esperando você', todo: 'Ainda não' };
const stepEl = {};
let page = 'ov';
// the channel's automation: review = you approve every gate; mixed = only the Roteiro waits for you; auto = Claude approves them all
const chMode = ch => DATA.channels.find(c => c.id === ch)?.mode?.mode || 'review';
const youApprove = (ch, gate) => { const m = chMode(ch); return m === 'review' || (m === 'mixed' && gate === 'script'); };
const gateBy = (es, g) => { const x = es?.gates?.[g]; return x ? (x.by === 'claude' || x.by === 'codex' ? x.by : 'user') : null; };  // old gates have no "by": you
const stageOf = id => DATA.stages.find(x => x.id === id);
const scr = { key: null, file: null, editing: false, msg: '', text: {} };  // the Roteiro page

// done = all its stages done (Postagem: on YouTube); the first not done is the current one, "wait" when its gate waits for you
function stepStates(es, ep, ch = cur) {
  const out = {}; let found = false;
  const has = t => t.id === 'post' ? !!es?.yt?.id : t.stages.some(x => es.done.includes(x));
  // a later step with output means this one is behind us (some channels skip the test files or the stills)
  const later = i => !!es && STEPS.slice(i + 1).some(has);
  for (const [i, s] of STEPS.entries()) {
    const done = !!es && (s.id === 'post' ? has(s) : s.stages.every(x => es.done.includes(x)) || later(i));
    out[s.id] = done ? 'done' : 'todo';
    if (!done && !found && (es || !ep)) { found = true; out[s.id] = s.gate && es?.next === s.gate && youApprove(ch, s.gate) ? 'wait' : 'cur'; }
  }
  return out;
}
function stepStrip() {
  $('#steps').innerHTML = STEPS.map((s, i) => `<li${s.gate ? ' class="gate"' : ''}><button data-go="${s.id}" title="${esc(s.label)}: ${esc(s.desc)}">
    <span class="dot" aria-hidden="true"><b>${i + 1}</b><svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span><span class="lbl">${s.label}</span></button></li>`).join('');
  $('#steps').querySelectorAll('li').forEach((li, i) => { stepEl[STEPS[i].id] = li; });
}
function setPage(id) { page = id; renderPage(true); $('#page').scrollTop = 0; remember(); }
function navCurrent() {
  $('#nav-ov').setAttribute('aria-current', String(page === 'ov' ? 'page' : false));
  $('#steps').querySelectorAll('button').forEach(b => b.setAttribute('aria-current', String(page === b.dataset.go ? 'page' : false)));
}
const claudeWord = st => Object.keys(st.perms).length ? ['wait', 'esperando você'] : st.status === 'running' || st.status === 'starting' ? ['running', 'trabalhando'] : ['', 'pronto'];
// the Agora box's Claude line: what Claude wants from you, the live "Trabalhando… 2 min", or its latest reply in two lines
const plain = s => s.replace(/```[\s\S]*?```/g, ' ').replace(/\*\*|`|^#+\s*|^>\s*|^\s*[-*•]\s+/gm, '').replace(/\s+/g, ' ').trim().slice(0, 400);
function ovClaude(st) {
  if (!isCur(st)) return;
  renderBar();
  const el = $('#ov-reply');
  if (!el) return;
  const [c] = claudeWord(st), p = Object.values(st.perms)[0], r = st.lastReply;
  const head = c === 'wait' ? `<span class="tally wait">${esc(assistantText('O Claude espera você', st))}</span>`
    : c === 'running' ? `<span class="tally running">${esc(st.doing === 'Parando' ? 'Parando' : 'Trabalhando')}… <span class="rp-time"></span></span>`
    : `<span class="tally${st.status === 'idle' ? ' idle' : ''}">${esc(assistantName(st))}${r ? ` · ${rel(r.t)}` : ''}</span>`;
  const body = c === 'wait' ? (p.tool === 'AskUserQuestion' ? p.input?.questions?.[0]?.question || 'Tem uma pergunta para você.' : permSay(st, p))
    : c === 'running' ? '' : r ? plain(r.text) : 'Ainda sem resposta nesta conversa.';
  setHtml(el, `<div class="rp-head">${head}<button class="ghost small rp-open" data-chat>${c === 'wait' ? 'Responder' : 'Ver conversa'}</button></div>`
    + (body ? `<p class="rp-text${r || c === 'wait' ? '' : ' faint'}">${esc(body)}</p>` : ''));
  const tm = el.querySelector('.rp-time');
  if (tm) tm.textContent = mins(Date.now() - (st.since || Date.now()));
}
// fill the chat box without sending; the user reads it and presses Enviar
function prefill(text) {
  const st = cs();
  if (!st) return;
  input.value = text; st.draft = text; store.set('ss.draft.' + st.key, text);
  if (document.body.classList.contains('chat-off')) chatOff(false);
  input.focus(); input.setSelectionRange(text.length, text.length);
}
// one-click starts for the chat, by where the episode is: they fill the box, you still send
const SUGG = {
  new: [['3 ideias', 'Me dê 3 ideias para um episódio novo deste canal, com título e uma frase cada.']],
  idea: [['3 ideias', 'Me dê 3 ideias para um episódio novo deste canal, com título e uma frase cada.'], ['Gancho mais forte', 'Proponha 3 ganchos mais fortes para a primeira frase, com o motivo de cada um.']],
  script: [['Resumo do roteiro', 'Resuma o roteiro em 5 linhas: gancho, virada e final.'], ['Gancho mais forte', 'Proponha 3 ganchos mais fortes para a primeira frase, com o motivo de cada um.'], ['Roteiro mais curto', 'Encurte o roteiro uns 15% sem perder a virada final.']],
  voice: [['Onde estamos?', 'Onde o episódio está agora e o que falta? Responda em 3 linhas.']],
  test: [['Revisar o teste', 'Revise o último teste você mesmo e corrija o que estiver errado antes de eu ver.'], ['Texto legível no celular', 'Deixe todo texto na tela mais fácil de ler no celular.'], ['Imagem na palavra certa', 'Confira se cada imagem entra na palavra falada certa e corrija as que chegam atrasadas.'], ['Onde estamos?', 'Onde o episódio está agora e o que falta? Responda em 3 linhas.']],
  final: [['Onde estamos?', 'Onde o episódio está agora e o que falta? Responda em 3 linhas.'], ['Quanto falta?', 'Quanto falta para o final ficar pronto?']],
  post: [['Título e descrição', 'Escreva 3 opções de título e uma descrição com hashtags para postar este vídeo.']],
  an: [['Resumo', 'Resuma estes números em 3 linhas: o que funcionou e o que não.'], ['Próximo vídeo', 'Com base nestes números, o que mudar no próximo vídeo?']],
  brand: [['Chamada mais forte', 'Proponha 3 chamadas mais fortes para o começo do vídeo e use a melhor.'], ['Texto do post', 'Escreva o texto do post do Instagram com 5 hashtags em post.txt.'],
          ['Mais curto', 'Deixe o vídeo uns 20% mais curto sem perder a oferta.']],
};
function suggPaint() {
  const st = cs(), box = $('#sugg'), es = st?.ep && STAT[st.ch.id]?.[st.ep];
  if (!st) return;
  const SS = es && stepStates(es, st.ep, st.ch.id);
  box.dataset.k = st.ch.kind === 'brand' ? (st.ep ? 'brand' : '') : anEp(st.ep) ? 'an' : !st.ep ? 'new' : st.ep[0] === '_' ? '' : !SS ? 'idea' : STEPS.find(x => SS[x.id] === 'cur' || SS[x.id] === 'wait')?.id || '';
  setHtml(box, (SUGG[box.dataset.k] || []).map(([l], i) => `<button type="button" class="sugg-b" data-sugg="${i}">${esc(I18N.t(l))}</button>`).join(''));
}
$('#sugg').onclick = e => { const b = e.target.closest('[data-sugg]'); if (b) prefill(I18N.t(SUGG[$('#sugg').dataset.k][+b.dataset.sugg][1])); };
async function approveStage(stage, btn) {
  if (btn) btn.disabled = true;
  await api('/api/approve', { slug: cs().ep, stage });
  await poll();
}

// the episode's files sorted per step, newest first; dubs (pt-BR, de, fr) are not shown
const byNew = (a, b) => b.at - a.at;
const DUB = /pt-?br|_(pt|de|fr)(?=[_.\\/]|$)/i, VARIANT = /sem_narracao|nosfx|sem_sfx/i, TESTV = /test|preview|check/i;
function epFiles(a) {
  const t = k => [...(a?.[k]?.tries || [])].sort(byNew);
  const vids = t('video').filter(f => !DUB.test(f.path.split(/[\\/]/).slice(-2).join('/')));
  const F = { script: t('script'), voice: t('voice'), music: t('music'), sfx: t('sfx'), mix: t('mix'), stills: t('stills'),
    tests: vids.filter(f => TESTV.test(f.name)), finals: vids.filter(f => !TESTV.test(f.name)), main: vids.filter(f => !VARIANT.test(f.name)) };
  F.step = { idea: [], script: F.script, voice: [...F.voice, ...F.music, ...F.sfx, ...F.mix].sort(byNew),
    test: [...F.tests, ...F.stills], final: [...F.finals].sort((x, y) => VARIANT.test(x.name) - VARIANT.test(y.name)) };  // videos before stills, main before variants
  return F;
}
const epFolder = st => DATA.channels.find(c => c.id === st.ch.id)?.episodes.find(e => e.slug === st.ep)?.folder || '';
const norm = p => p.replace(/\//g, '\\').toLowerCase();
const editable = (st, f) => /\.(md|txt)$/i.test(f.name) && norm(f.path).startsWith(norm(epFolder(st)) + '\\');
// the name the backend will pick: next free <stem>_v<N+1>
function nextName(f, all) {
  const [, stem, n, ext] = f.name.match(/^(.*?)(?:_v(\d+))?(\.\w+)$/);
  const dir = f.path.slice(0, -f.name.length), names = new Set(all.filter(x => x.path.slice(0, -x.name.length) === dir).map(x => x.name.toLowerCase()));
  let k = +(n || 1) + 1;
  while (names.has(`${stem}_v${k}${ext}`.toLowerCase())) k++;
  return { name: `${stem}_v${k}${ext}`, v: k };
}

const btn = (cls, attrs, text) => `<button class="${cls}" ${attrs}>${text}</button>`;
const empty = (t, act = '') => `<div class="pg-empty"><p>${t}</p>${act}</div>`;

// ---------- the one forward action: the bottom bar of a step page and the overview's Agora box both draw it ----------
// approve: this step's gate waits for you. go: this step is done and the next one already has files.
// say: this step is done and the next has not started; one short message asks Claude to start it (off while Claude is busy).
// A step that is still being made has no forward action: skipping ahead would leave it half done.
function stepAction(st, F, SS, id) {
  const i = STEPS.findIndex(s => s.id === id), s = STEPS[i], n = STEPS[i + 1], p = STEPS[i - 1];
  if (!st.ep || !s) return null;
  const started = x => x.id === 'post' || F.step[x.id].length || SS[x.id] === 'done' || SS[x.id] === 'wait';  // Postagem has its own YouTube box, nothing to ask Claude
  const say = x => {
    const b = claudeWord(st)[0];
    return { kind: 'say', label: `Começar ${x.label}`, text: I18N.t(`Pode seguir para a etapa ${x.label} do episódio ${st.ep}.`),
      why: b === 'running' ? 'O Claude está trabalhando…' : b === 'wait' ? 'O Claude espera sua resposta no chat.' : '' };
  };
  // the finished video: your OK starts the cleanup and the retro (Claude asks before each) and opens its folder; mixed and auto need no OK
  const es = epStat();
  if (id === 'final' && youApprove(st.ch.id, 'final_ok') && F.step.final.length && !es?.render && !es?.gates?.final_ok && !['clean', 'retro'].some(x => es?.done.includes(x))) {
    const b = claudeWord(st)[0];
    return { kind: 'approve', gate: 'final_ok', label: 'Aprovar final', why: b === 'running' ? 'O Claude está trabalhando…' : b === 'wait' ? 'O Claude espera sua resposta no chat.' : '' };
  }
  if (SS[id] === 'wait') return { kind: 'approve', gate: s.gate, label: n ? `Aprovar e seguir para ${n.label}` : 'Aprovar' };
  if (SS[id] === 'done') return !n ? null : started(n) ? { kind: 'go', go: n.id, label: `Ir para ${n.label}` } : say(n);
  if (SS[id] === 'cur' && p && SS[p.id] === 'done' && !started(s)) return say(s);  // the same "Começar" as the step before
  return null;
}
function ovAction(st, F, SS) {
  const c = STEPS.find(s => SS[s.id] === 'cur' || SS[s.id] === 'wait'), fin = (!c || c.id === 'post') && stepAction(st, F, SS, 'final');
  if (fin?.kind === 'approve') return fin;  // Aprovar final, while the video waits to be posted
  if (!c) return { kind: 'go', go: 'post', label: 'Ver a postagem' };
  return stepAction(st, F, SS, c.id) || (c.id === 'idea' ? { kind: 'ask', ask: 'idea', label: 'Pedir ideias ao Claude' } : { kind: 'go', go: c.id, label: `Ir para ${c.label}` });
}
// what your OK starts, said before the click
const AFTER_OK = { script: 'Depois do OK, o Claude grava a voz. Leva alguns minutos.', test2: 'Depois do OK, o Claude renderiza o vídeo final.', final_ok: 'Depois do OK, o Claude faz a limpeza e a retro, e pergunta antes de cada uma.' };
const ARROW = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
function actHtml(a) {
  if (!a) return '';
  const attr = { approve: `data-approve="${a.gate}"`, go: `data-go="${a.go}"`, say: `data-say="${esc(a.text)}"`, ask: `data-ask="${a.ask}"` }[a.kind];
  const cap = a.kind === 'say' ? `<span class="act-cap">${a.why ? esc(assistantText(a.why)) : esc(assistantText('Envia ao Claude: “{}”').replace('{}', () => a.text))}</span>`
    : a.kind === 'approve' && (a.why || AFTER_OK[a.gate]) ? `<span class="act-cap">${esc(assistantText(a.why || AFTER_OK[a.gate]))}</span>` : '';
  return `<button class="primary act" ${attr}${a.why ? ` disabled title="${esc(assistantText(a.why))}"` : ''}>${esc(assistantText(a.label))}${a.kind === 'go' || a.kind === 'say' ? ARROW : ''}</button>${cap}`;
}
const setHtml = (el, h) => { if (el && el.dataset.h !== h) { el.innerHTML = h; el.dataset.h = h; } };  // keeps focus when nothing changed
// redrawn on every status change, apart from the page, so a playing video is never cut
function renderBar() {
  const st = cs(), bar = $('#pbar'), on = !!st && tab === 'studio' && page !== 'ov' && !(st.ep && !st.assets);
  bar.hidden = !on;
  if (!st || tab !== 'studio') return;
  const es = epStat(), F = epFiles(st.assets), SS = stepStates(es, st.ep);
  setHtml($('#ov-act'), actHtml(st.ep && ovAction(st, F, SS)));
  if (!on) return;
  const i = STEPS.findIndex(s => s.id === page), id = page, a = stepAction(st, F, SS, id), b = claudeWord(st)[0];
  const c = STEPS.find(s => SS[s.id] === 'cur' || SS[s.id] === 'wait');
  const note = !st.ep ? 'Comece pela Ideia: converse com o Claude no chat.'
    : es?.render ? renderText(es.render)
    : SS[id] === 'done' ? (id === 'post' ? 'Vídeo no YouTube.' : es?.delivered ? 'Episódio entregue.' : 'Esta etapa está feita.')
    : id === 'post' && SS[id] === 'cur' ? 'Poste o vídeo no quadro YouTube acima.'
    : SS[id] === 'cur' && STEPS[i].gate && es?.next === STEPS[i].gate ? 'O Claude confere e aprova esta etapa sozinho.'
    : SS[id] === 'todo' && c ? `Esta etapa vem depois de ${c.label}.`
    : b === 'running' ? 'O Claude está trabalhando nesta etapa…' : b === 'wait' ? 'O Claude espera sua resposta no chat.'
    : 'Esta etapa ainda não terminou. Fale com o Claude no chat.';
  const back = i > 0 ? btn('ghost back', `data-go="${STEPS[i - 1].id}"`, `<span aria-hidden="true">←</span> ${STEPS[i - 1].label}`)
    : btn('ghost back', 'data-go="ov"', '<span aria-hidden="true">←</span> Visão geral');
  setHtml(bar, `<div class="pbar-in">${back}<div class="pbar-act">${a ? actHtml(a) : `<span class="act-note">${esc(assistantText(note, st))}</span>`}</div></div>`);
}
const copyBox = (h, t) => `<div class="infobox"><h3>${h}</h3><div class="info-txt">${esc(t)}<button class="ghost small copy">${I18N.t('Copiar')}</button></div></div>`;
const vcard = (f, title) => `<div class="vcard"><div class="vcard-h"><strong>${esc(title)}</strong><span>${hm(f.at)}</span></div>${vid(f)}</div>`;

// ---------- plain words for each step: "Roteiro v2 · há 1 dia"; the file name and exact time go in the tooltip ----------
const RTF = new Intl.RelativeTimeFormat(I18N.locale, { numeric: 'always', style: 'short' });
function rel(t) {
  const s = t - Date.now() / 1000, a = Math.abs(s);
  if (a < 60) return 'agora';
  // the biggest unit that rounds to at least 1, so 23.6 h reads "há 1 dia", not "há 24 h"
  const [n, u] = [[31536000, 'year'], [2592000, 'month'], [86400, 'day'], [3600, 'hour'], [60, 'minute']].find(([k]) => a / k >= 0.95);
  return RTF.format(Math.round(s / n), u);
}
const tip = f => `${f.name} · ${new Date(f.at * 1000).toLocaleString(I18N.locale, { dateStyle: 'long', timeStyle: 'short' })}`;
const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;
const mmss = s => { const t = Math.round(s); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`; };
const isDub = f => DUB.test(f.path.split(/[\\/]/).slice(-2).join('/'));
function stepSum(id, es, F, info) {
  const r = es?.render, none = { text: 'Nada ainda', faint: true };
  if (r && id === (r.mode === 'final' ? 'final' : 'test')) return { text: renderText(r), title: renderTip(r), live: true, bar: r.of && r.n ? r : null };
  if (id === 'idea') return info?.title ? { text: info.title, title: info.title } : { text: 'Sem tema ainda', faint: true };
  if (id === 'script') {
    const f = F.script[0], v = f?.name.match(/_v(\d+)\.\w+$/)?.[1];
    return f ? { text: `Roteiro${v ? ' v' + v : ''}${F.script.length > 1 ? ` (${F.script.length} versões)` : ''} · ${rel(f.at)}`, title: tip(f) } : none;
  }
  if (id === 'voice') { const f = F.voice.find(x => !isDub(x)); return f ? { text: 'Narração pronta', dur: f, title: tip(f) } : { text: 'Ainda sem narração', faint: true }; }
  if (id === 'test') {
    const f = F.tests[0], g = F.stills[0];
    return f ? { text: `${many(F.tests.length, 'teste', 'testes')} · último ${rel(f.at)}`, title: tip(f) }
      : g ? { text: `${many(F.stills.length, 'quadro solto', 'quadros soltos')} · último ${rel(g.at)}`, title: tip(g) } : none;
  }
  if (id === 'post') {
    const y = es?.yt, at = y?.publish_at && new Date(y.publish_at);
    return !y?.id ? { text: 'Ainda não postado', faint: true }
      : { text: at > new Date() ? `Agendado para ${at.toLocaleString(I18N.locale, { dateStyle: 'short', timeStyle: 'short' })}` : 'No YouTube', title: `youtu.be/${y.id}` };
  }
  const f = F.step.final[0];
  return es?.delivered ? { text: f ? `Entregue · ${rel(f.at)}` : 'Entregue', title: f && tip(f) } : f ? { text: 'Final pronto', title: tip(f) } : none;
}
// the narration's length, read once from the file's header (the /file route serves ranges, so this costs a few KB)
const DUR = {};
function sumHtml(m) {
  if (!m.dur) return esc(m.text);
  const f = m.dur, k = f.url + f.at;
  if (!(k in DUR)) {
    DUR[k] = 0;
    const a = new Audio();
    a.preload = 'metadata';
    a.onloadedmetadata = () => {
      if (!isFinite(a.duration)) return;
      DUR[k] = a.duration;
      document.querySelectorAll('[data-dur]').forEach(el => { if (el.dataset.dur === k) el.textContent = ' · ' + mmss(a.duration); });
    };
    a.src = f.url;
  }
  return `${esc(m.text)}<span data-dur="${esc(k)}">${DUR[k] ? ' · ' + mmss(DUR[k]) : ''}</span>`;
}

// ---------- the overview player: a poster with one round play button, then a small bar (play/pause, scrubber, time, fullscreen) ----------
const PLAY = '<svg class="i-play" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z"/></svg>';
const PAUSE = '<svg class="i-pause" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 6v12M15.5 6v12"/></svg>';
const player = (v, name) => `<div class="pl">
  <video preload="metadata" playsinline poster="${thumb(v)}" src="${v.url}"></video>
  <button class="pl-big" aria-label="Tocar ${esc(name)}">${PLAY}</button>
  <div class="pl-bar">
    <button class="pl-pp" aria-label="Tocar">${PLAY}${PAUSE}</button>
    <input class="pl-seek" type="range" min="0" max="1000" value="0" aria-label="Posição no vídeo">
    <span class="pl-t">0:00</span>
    <button class="pl-fs" aria-label="Tela cheia"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V5h4M20 9V5h-4M4 15v4h4M20 15v4h-4"/></svg></button>
  </div></div>${dlBtn(v)}`;
document.addEventListener('click', e => {
  const pl = e.target.closest('.pl'), v = pl?.querySelector('video');
  if (!pl) return;
  if (e.target.closest('.pl-fs')) return document.fullscreenElement ? document.exitFullscreen() : pl.requestFullscreen();
  if (e.target.closest('.pl-big, .pl-pp, video')) v.paused ? v.play().catch(() => {}) : v.pause();
});
document.addEventListener('input', e => {
  const v = e.target.matches('.pl-seek') && e.target.closest('.pl').querySelector('video');
  if (v?.duration) v.currentTime = e.target.value / 1000 * v.duration;
});
for (const ev of ['play', 'pause', 'ended', 'timeupdate', 'loadedmetadata']) document.addEventListener(ev, e => {
  const v = e.target, pl = v.closest?.('.pl');
  if (!pl) return;
  if (ev === 'play') pl.classList.add('on');
  pl.classList.toggle('playing', !v.paused);
  pl.querySelector('.pl-pp').setAttribute('aria-label', v.paused ? 'Tocar' : 'Pausar');
  if (v.duration) { pl.querySelector('.pl-seek').value = Math.round(v.currentTime / v.duration * 1000); pl.querySelector('.pl-t').textContent = `${mmss(v.currentTime)} / ${mmss(v.duration)}`; }
}, true);

function renderPage(force) {
  const st = cs(), pg = $('#page');
  if (!st || tab !== 'studio') return;
  if (scr.key !== st.key) Object.assign(scr, { key: st.key, file: null, editing: false, msg: '' });
  const es = epStat();
  const sig = JSON.stringify([page, st.key, assistantName(st), es && [es.done, es.next, es.render, es.yt, es.gates], chMode(st.ch.id), st.assetSig, scr.file, scr.editing, scr.msg]);
  if (!force && sig === pg.dataset.sig) return;
  // a status poll must not cut a playing video or an edit in progress
  if (!force && ((scr.editing && page === 'script') || [...pg.querySelectorAll('video, audio')].some(m => !m.paused) || document.activeElement?.matches('#page [data-why-text]'))) return;
  pg.dataset.sig = sig;
  navCurrent();
  if (st.ep && !st.assets) { pg.innerHTML = '<p class="none loading">Carregando episódio…</p>'; return renderBar(); }
  const F = epFiles(st.assets), SS = stepStates(es, st.ep), info = st.assets?.info;
  pg.innerHTML = page === 'ov' || anEp(st.ep) ? ovHtml(st, es, F, SS, info) : stepHtml(st, es, F, SS, info);
  ovClaude(st); renderBar(); window.ytPaint?.(); window.anEpPaint?.(st);
  if (page === 'script') loadScript(st, F);
  if (page === 'test' && F.stills.length) { stillMsg = ''; Stills.load(st.ch.id, st.ep); }
}

function ovHtml(st, es, F, SS, info) {
  if (anEp(st.ep)) return window.anHtml?.(st) || '';
  if (!st.ep) return `<div class="ov-empty"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l2.4 5.6L20 11l-5.6 2.4L12 19l-2.4-5.6L4 11l5.6-2.4z"/></svg>
    <h2>Episódio novo</h2><p>${assistantMarkup('Converse com o Claude no chat: ele propõe ideias, você escolhe uma e as etapas aparecem aqui.', st)}</p>
    ${btn('primary', 'data-ask="idea"', assistantMarkup('Pedir ideias ao Claude', st))}</div>`;
  const v = F.main[0], cur = STEPS.find(s => SS[s.id] === 'cur' || SS[s.id] === 'wait'), i = STEPS.indexOf(cur);
  let now, more = '', proof = '';
  if (es?.render) now = renderText(es.render);
  if (!cur) now = now || (es?.delivered ? 'Pronto. O episódio foi entregue.' : 'Todas as etapas estão feitas.');
  else if (SS[cur.id] === 'wait') {
    const what = cur.id === 'script' ? 'o roteiro' : 'o teste';
    now = now || `${cur.label}: ${what} está pronto e espera o seu OK.`;
    // proof before the verdict: read or watch it first, then approve or ask for a change
    proof = cur.id === 'test' && F.tests[0] ? btn('link', `data-editor="${esc(F.tests[0].path)}"`, 'Assistir o teste')
      : btn('link', `data-go="${cur.id}"`, cur.id === 'script' ? 'Ler o roteiro' : 'Ver o teste');
    more = btn('', `data-ask="${cur.id === 'script' ? 'change' : 'change_test'}"`, 'Pedir mudança');
  } else {
    const g = cur.stages.includes(es?.next) && stageOf(es.next);  // the stage running now, in the words of the 12 stages
    now = now || (cur.gate && es?.next === cur.gate ? `${cur.label}: o Claude confere e aprova sozinho.` : g ? `${g.label}. ${g.desc}` : `${cur.label}. ${cur.desc}`);
    if (cur.id === 'test' && F.tests[0]) more = btn('ghost', `data-editor="${esc(F.tests[0].path)}"`, 'Revisar o teste');
  }
  const r = es?.render, bar = r?.of && r.n ? `<progress max="${r.of}" value="${r.n}" aria-label="Progresso do render" title="${esc(renderTip(r))}"></progress>` : '';
  const where = cur ? `Etapa ${i + 1} de ${STEPS.length}` : es?.delivered ? 'Entregue' : 'Feito';
  const rows = STEPS.map(s => {
    const m = stepSum(s.id, es, F, info);
    return `<li class="${SS[s.id]}"><button data-go="${s.id}"${m.title ? ` title="${esc(m.title)}"` : ''}><span class="sdot" aria-hidden="true"></span><span class="sname">${s.label}<span class="sr">, ${STATE_WORD[SS[s.id]]}</span></span>
      <span class="sfile${m.faint ? ' faint' : ''}${m.live ? ' live' : ''}">${sumHtml(m)}</span>${m.bar ? `<progress class="sbar" max="${m.bar.of}" value="${m.bar.n}" aria-label="Progresso do render"></progress>` : ''}</button></li>`;
  }).join('');
  const vi = F.tests.indexOf(v), vname = v && (vi < 0 ? 'Final' : `Teste ${F.tests.length - vi}`);
  return `<div class="col ov">
    <section class="hero">
      <div class="ov-vid">${v ? `${player(v, vname)}
        <p class="vcap" title="${esc(tip(v))}"><span>${vname}</span><span>${rel(v.at)}</span></p>` : '<div class="ph"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z"/></svg><span>O vídeo aparece aqui depois do Teste.</span></div>'}</div>
      <div class="ov-main">
        <div class="ov-title"><div class="ov-more">${moreMenu('o-' + st.key, mItem('data-open="folder"', 'Abrir pasta') + '<hr>' + mItem('data-del-ep', 'Excluir episódio', 'danger'))}</div><p class="eyebrow" title="${esc(where)}">${esc(st.ch.name)}</p><h2>${esc(info?.title || st.ep.replace(/_/g, ' '))}</h2></div>
        <div class="now${cur && SS[cur.id] === 'wait' ? ' wait' : ''}${r ? ' live' : ''}"><span class="now-label">Agora${cur && SS[cur.id] === 'wait' ? ' <span class="pg-state wait">Espera você</span>' : ''}</span><p class="now-text">${assistantMarkup(now, st)}</p>${proof}${bar}
          <div class="acts"><div id="ov-act" class="act-wrap"></div>${more}</div>
          <div id="ov-reply" class="ov-reply"></div></div>
        <section><h3>Etapas</h3><ol class="sum" aria-label="Etapas">${rows}</ol></section>
        ${info?.desc ? `<section class="ov-desc"><h3>Texto do YouTube</h3><p>${esc(info.desc)}</p></section>` : ''}
        ${es?.delivered || es?.yt ? '<section id="ov-yt" class="ov-yt"></section>' : ''}
        <section id="ov-an" class="ov-yt ov-an" hidden></section>
      </div>
    </section>
  </div>`;
}

function stepHtml(st, es, F, SS, info) {
  const s = STEPS.find(x => x.id === page), state = SS[s.id];
  const n = STEPS.indexOf(s) + 1, c = STEPS.find(x => SS[x.id] === 'cur' || SS[x.id] === 'wait');
  const sum = s.id === 'idea' ? null : stepSum(s.id, es, F, info);  // the Ideia page shows the title itself
  const by = state === 'done' && gateBy(es, s.gate), mine = s.gate && es?.next === s.gate && !youApprove(st.ch.id, s.gate);
  const word = by ? (by === 'claude' ? 'Aprovado pelo Claude' : by === 'codex' ? 'Aprovado pelo ChatGPT' : 'Aprovado por você') : mine ? assistantMarkup('O Claude aprova', st) : STATE_WORD[state];
  const head = (acts = '') => `<header class="pg-head"><div><p class="eyebrow">Etapa ${n} de ${STEPS.length}${sum && !sum.faint ? ` · <span${sum.title ? ` title="${esc(sum.title)}"` : ''}>${sumHtml(sum)}</span>` : ''}</p><h2>${s.label} <span class="pg-state ${mine ? 'cur' : state}">${word}</span></h2><p>${assistantMarkup(s.desc, st)}</p>${state !== 'done' && chMode(st.ch.id) === 'review' ? `<p class="pg-you">${assistantMarkup(s.you, st)}</p>` : ''}</div><div class="pg-acts">${acts}</div></header>${flowHtml(st, s, es)}`;
  // an empty later step points back to where the episode is now
  const toCur = state === 'todo' && c ? btn('', `data-go="${c.id}"`, `Ver a etapa atual: ${c.label}`) : '';
  if (s.id === 'idea') return `<div class="pg">${head(btn(st.ep ? '' : 'primary', 'data-ask="idea"', assistantMarkup('Pedir ideias ao Claude', st)))}
    ${info ? copyBox('Título', info.title) + copyBox('Descrição', info.desc || 'Sem descrição ainda.') : empty(assistantMarkup('Ainda sem título nem descrição. Peça ideias ao Claude: ele propõe algumas e você escolhe no chat.', st))}</div>`;
  if (!st.ep) return `<div class="pg">${head()}${empty(assistantMarkup('Esta etapa abre quando o Claude criar a pasta do episódio.', st), btn('', 'data-go="idea"', 'Começar pela Ideia'))}</div>`;
  if (s.id === 'script') {
    const f = F.script.find(x => x.name === scr.file) || F.script[0];
    if (!f) return `<div class="pg">${head()}${empty(assistantMarkup('Ainda sem roteiro. O Claude escreve depois que você escolhe a ideia.', st), btn('', 'data-ask="script"', assistantMarkup('Pedir o roteiro ao Claude', st)))}</div>`;
    scr.file = f.name;
    const can = editable(st, f), nx = nextName(f, F.script);
    const later = [['Voz', F.step.voice], ['Teste', F.step.test], ['Final', F.finals]].filter(([, x]) => x.length).map(([n]) => n);
    const pick = `<label class="field-inline"><span class="sr">Versão</span><select id="scr-ver"${scr.editing ? ' disabled' : ''}>${F.script.map(x => `<option value="${esc(x.name)}" title="${esc(x.name)}"${x === f ? ' selected' : ''}>${I18N.t('Versão')} ${x.name.match(/_v(\d+)\.\w+$/)?.[1] || 1} · ${hm(x.at)}</option>`).join('')}</select></label>`;
    const acts = scr.editing ? '' : (can ? btn('', 'id="scr-edit"', 'Editar') : '') + btn('', 'data-ask="change"', 'Pedir mudança');
    const body = scr.editing
      ? `<textarea id="scr-area" aria-label="Texto do roteiro" spellcheck="false"></textarea>
        <p class="scr-warn">Salvar cria <strong>${esc(nx.name)}</strong> ao lado de ${esc(f.name)}, ${assistantMarkup('sem apagar nada, e avisa o Claude no chat.', st)}
        ${later.length ? assistantMarkup(`Isso vai refazer: ${later.join(', ')}. O Claude pergunta antes de gastar créditos (voz paga, render final).`, st) : 'Nenhuma etapa depois do roteiro foi feita ainda.'}</p>
        <div class="pg-acts">${btn('ghost', 'id="scr-cancel"', 'Cancelar')}${btn('primary', 'id="scr-save"', `Salvar como v${nx.v}`)}</div>`
      : `<div id="scr-text" class="scr-text scr-doc">Carregando…</div>${can ? '' : '<p class="pg-note">Este formato não é editado aqui. Use Pedir mudança.</p>'}`;
    return `<div class="pg">${head(acts)}<div class="scr-bar">${pick}${scr.msg ? `<span class="scr-msg" role="status">${esc(scr.msg)}</span>` : ''}</div>${body}</div>`;
  }
  if (s.id === 'voice') {
    // a name people read on top, the file below in mono
    const list = (h, fs, extra = '', lab = () => h) => fs.length ? `<section><h3>${h}</h3><ol class="alist">${fs.map(f => `<li><span class="aname">${I18N.t(lab(f))}<small class="afile">${esc(f.name)}</small></span><span class="stime">${hm(f.at)} · ${mb(f.size)}</span>
      <audio controls preload="none" src="${f.url}"></audio>${reveal(f)}</li>`).join('')}</ol>${extra}</section>` : '';
    const credit = st.assets?.music?.credit ? `<button class="ghost small" data-text="${st.assets.music.credit}">Ver crédito da música</button><pre hidden class="credit"></pre>` : '';
    const html = list('Narração', F.voice, '', f => isDub(f) ? 'Narração dublada' : 'Narração completa') + list('Música', F.music, credit) + list('Efeitos', F.sfx) + list('Mix', F.mix);
    return `<div class="pg">${head()}${html || empty('Ainda sem voz. Ela é gravada depois que o roteiro é aprovado.', toCur)}</div>`;
  }
  if (s.id === 'test') {
    const vids = F.tests.length ? `<section><h3>Vídeos de teste</h3><div class="vgrid">${F.tests.map((f, i) => vcard(f, `Teste ${F.tests.length - i}`)).join('')}</div></section>` : '';
    const stills = F.stills.length ? `<section id="stills">${stillsHtml(st, F.stills)}</section>` : '';
    return `<div class="pg">${head(F.tests[0] ? btn('', `data-editor="${esc(F.tests[0].path)}" title="${esc(assistantText('Assista o teste mais novo e deixe notas para o Claude', st))}" data-assistant-title="Assista o teste mais novo e deixe notas para o Claude"`, 'Revisar') : '')}${vids + stills || empty(assistantMarkup('Ainda sem teste. Depois da voz, o Claude solta quadros para conferir o enquadramento e renderiza um teste em 30%.', st), toCur)}</div>`;
  }
  if (s.id === 'post') return `<div class="pg">${head()}${es?.delivered || es?.yt ? '<section id="ov-yt" class="ov-yt"></section>' : empty('O vídeo é postado depois da entrega do final.', toCur)}
    ${info ? copyBox('Título', info.title) + copyBox('Descrição', info.desc || 'Sem descrição ainda.') : ''}</div>`;
  const acts = (es?.delivered ? btn('', 'data-open="entrega"', 'Abrir pasta') : '') + btn('ghost', 'data-open="folder"', 'Pasta do projeto');
  const vids = F.finals.length ? `<section><h3>Vídeos finais</h3><div class="vgrid">${F.step.final.map(f => vcard(f, VARIANT.test(f.name) ? 'Sem narração' : 'Final')).join('')}</div></section>` : '';
  return `<div class="pg">${head(acts)}${vids || empty('Ainda sem vídeo final. Ele é renderizado depois que o teste é aprovado.', toCur)}</div>`;
}
// a step page's stages: done, now (with who approves a gate) and to come, then the next step
function flowHtml(st, s, es) {
  const rows = s.stages.map(id => {
    const g = stageOf(id), k = es?.done.includes(id) ? 'done' : es?.next === id ? 'cur' : 'todo', by = k === 'done' && gateBy(es, id);
    const who = g?.gate && (by ? (by === 'claude' ? 'Aprovado pelo Claude' : by === 'codex' ? 'Aprovado pelo ChatGPT' : 'Aprovado por você') : k === 'cur' ? (youApprove(st.ch.id, id) ? 'Esperando você' : assistantMarkup('O Claude aprova', st)) : '');
    return g ? `<li class="${k}"><span class="sdot" aria-hidden="true"></span><span class="fl-t"><strong>${esc(g.label)}</strong>${who ? ` <em>${who}</em>` : ''}${assistantMarkup(g.desc, st)}</span></li>` : '';
  }).join('');
  const n = STEPS[STEPS.indexOf(s) + 1];
  return rows || n ? `<section class="flow">${rows ? `<ol>${rows}</ol>` : ''}${n ? `<p class="flow-next"><span>Depois:</span> <strong>${n.label}</strong> ${assistantMarkup(n.desc, st)}</p>` : ''}</section>` : '';
}

// Teste page: the loose frames with ✓/✗ (window.Stills in editor.js) and one button that sends the ratings to Claude
function stillsHtml(st, files) {
  const R = Stills.get(st.ch.id, st.ep), n = Stills.summary(files, st.ch.id, st.ep);
  return `<h3>Quadros soltos <span class="h-note">clique para abrir no Revisar e desenhar</span></h3>
    <p class="st-sum">${[n.ok && `${n.ok} ${n.ok > 1 ? 'bons' : 'bom'}`, n.bad && `${n.bad} para refazer`, n.none && `${n.none} sem nota`].filter(Boolean).join(' · ')}</p>
    <div class="sgrid">${files.map(f => `<div class="still${Stills.cls(f, R[f.name])}" data-name="${esc(f.name)}">
      <button class="still-t" data-editor="${esc(f.path)}" aria-label="Abrir ${esc(f.name)} no Revisar" title="${esc(f.name)}: abrir no Revisar"><img src="${thumb(f)}" alt="" loading="lazy">${Stills.badge(f, R[f.name])}</button>
      ${Stills.controls(f, R[f.name])}</div>`).join('')}</div>
    <div class="st-send">${btn('primary', `id="st-send"${n.unsent ? '' : ' disabled'} title="Uma mensagem na conversa deste episódio: o que refazer e o que está aprovado"`, assistantMarkup(`Mandar avaliação ao Claude (${n.unsent})`, st))}<span class="st-msg" role="status">${esc(stillMsg)}</span></div>`;
}
let stillMsg = '';
function paintStills() {
  const st = cs(), sec = $('#stills');
  if (!sec || !st?.ep || !st.assets) return;
  Stills.keepFocus(sec, () => { sec.innerHTML = stillsHtml(st, epFiles(st.assets).stills); });
}
document.addEventListener('stills', paintStills);
Stills.bind($('#page'), () => { const st = cs(); return st?.ep && { ch: st.ch.id, slug: st.ep }; });

async function loadScript(st, F) {
  const f = F.script.find(x => x.name === scr.file);
  if (!f) return;
  const k = f.url + f.at;
  if (scr.text[k] === undefined) {
    try { const r = await fetch(f.url); scr.text[k] = r.ok ? await r.text() : null; } catch { scr.text[k] = null; }
  }
  if (scr.file !== f.name || !isCur(st)) return;
  const t = scr.text[k] ?? 'Não consegui ler este arquivo.';
  const pre = $('#scr-text'), area = $('#scr-area');
  if (pre) { if (/\.(md|txt)$/i.test(f.name)) pre.innerHTML = mdDoc(t); else { pre.textContent = t; pre.classList.remove('scr-doc'); } }
  if (area && !area.value) { area.value = t; area.focus(); area.setSelectionRange(0, 0); area.scrollTop = 0; }
}

$('#nav-ov').onclick = () => setPage('ov');
$('#steps').onclick = e => { const b = e.target.closest('[data-go]'); if (b) setPage(b.dataset.go); };
$('#page').addEventListener('change', e => { if (e.target.id === 'scr-ver') { scr.file = e.target.value; scr.msg = ''; renderPage(true); } });
// the page and its bottom bar share one click handler
async function pageClick(e) {
  const st = cs(), t = e.target, ep = st?.ep, ch = st?.ch;
  const go = t.closest('[data-go]'), ap = t.closest('[data-approve]'), sayB = t.closest('[data-say]'), ask = t.closest('[data-ask]'), op = t.closest('[data-open]'), txt = t.closest('[data-text]');
  if (go) return setPage(go.dataset.go);
  if (t.closest('[data-del-ep]')) return delEp(ch.id, ep);
  if (ap) return approveStage(ap.dataset.approve, ap);  // no Explorer window on Aprovar final (user 2026-12-02)
  if (t.closest('[data-chat]')) {  // Ver conversa / Responder: open the chat at its end, on the open request if there is one
    chatOff(false);
    requestAnimationFrame(() => {
      const card = st.msgs.querySelector('.perm:not(.answered)');
      if (card) { card.scrollIntoView({ block: 'nearest' }); card.querySelector('.opt, .row button')?.focus(); } else { toEnd(st, true); input.focus(); }
    });
    return;
  }
  if (sayB) {  // the same path as the chat box's Enviar
    if (claudeWord(st)[0]) return renderBar();
    sayB.disabled = true;
    if (document.body.classList.contains('chat-off')) chatOff(false);
    return api('/api/say', { text: sayB.dataset.say });
  }
  if (op) return post('/api/open', { ch: ch.id, slug: ep, which: op.dataset.open });
  if (t.closest('#st-send')) {
    t.closest('#st-send').disabled = true;
    const r = await Stills.send(ch.id, ep).catch(() => null), n = r?.ok && (await r.json()).sent;
    stillMsg = r?.ok ? `${many(n, 'avaliação enviada', 'avaliações enviadas')} para a conversa deste episódio.` : 'O envio falhou. As avaliações continuam aqui.';
    if (r?.ok && document.body.classList.contains('chat-off')) chatOff(false);
    return Stills.load(ch.id, ep);
  }
  if (txt) { const pre = txt.nextElementSibling; if (!pre.textContent) pre.textContent = await (await fetch(txt.dataset.text)).text(); pre.hidden = !pre.hidden; return; }
  if (ask) {
    const k = ask.dataset.ask;
    return prefill(I18N.t(k === 'idea' ? (ep ? `Me dê 3 ideias de título e gancho para o episódio ${ep} de ${ch.name}, uma frase cada.` : `Me dê 3 ideias para um ${ch.name} novo, com título e uma frase cada.`)
      : k === 'script' ? `Escreva o roteiro do episódio ${ep}.` : k === 'change_test' ? `Quero mudar no teste do episódio ${ep}: `
      : `Quero mudar o roteiro do episódio ${ep} (${scr.file || epFiles(st.assets).script[0]?.name || 'roteiro'}): `));
  }
  if (t.closest('#scr-edit')) { scr.editing = true; scr.msg = ''; renderPage(true); return loadScript(st, epFiles(st.assets)); }
  if (t.closest('#scr-cancel')) { scr.editing = false; return renderPage(true); }
  const save = t.closest('#scr-save');
  if (save) {
    const f = epFiles(st.assets).script.find(x => x.name === scr.file), text = $('#scr-area').value;
    if (!f || !text.trim()) return;
    save.disabled = true;
    let j = {}, r;
    try { r = await api('/api/script_save', { base: f.path, text }); j = await r.json(); } catch {}
    if (!r?.ok) { save.disabled = false; $('.scr-warn').insertAdjacentHTML('beforeend', `<br><strong class="err">Não salvou: ${esc(j.error || 'sem resposta do app')}.</strong>`); return; }
    const name = j.file.split(/[\\/]/).pop();
    Object.assign(scr, { editing: false, file: name, msg: `Salvo como ${name}. ${assistantText('O Claude foi avisado no chat.', st)}` });
    if (document.body.classList.contains('chat-off')) chatOff(false);
    await loadAssets(st); renderPage(true);
  }
}
$('#page').addEventListener('click', pageClick);
$('#pbar').addEventListener('click', pageClick);

async function refresh() {
  DATA = await (await fetch('/api/state')).json();
  for (const c of DATA.channels) STAT[c.id] = Object.fromEntries(c.episodes.map(e => [e.slug, e.status]));
  track();
  const ch = DATA.channels.find(c => c.id === cur);
  const fresh = ch && (store.get('ss.ep.' + ch.id) === '' || DATA.fresh?.includes(ch.id)) ? `<article class="ep erow fresh"><div class="poster"></div>
    <div class="erow-t"><h3>Episódio novo</h3><p class="st"></p></div><span></span>
    <div class="acts"><button class="to-studio small">Abrir</button><button class="ghost small fresh-del">Excluir</button></div></article>` : '';
  const wait = !!ch?.study && ch.study.state !== 'ready';  // a new channel before its skill: the style card, no episodes yet
  if (ch) {
    $('#new-ep').disabled = wait;
    $('#new-ep').title = 'Começa uma conversa nova para um episódio novo neste canal';
  }
  if (ch && tab === 'episodes' && !dragged) {
    const posted = ch.episodes.filter(e => e.posted);
    $('#eplist').dataset.ch = ch.id; $('#eplist').innerHTML = fresh + ch.episodes.filter(e => !e.posted).map(e => epCard(ch, e, true)).join('')
      || (wait ? '' : '<div class="empty-state none"><h3>Nenhum episódio ainda</h3><p></p><button class="primary" data-new-ep>Criar episódio</button></div>');
    $('#postados').hidden = !posted.length;
    $('#eplist-posted').innerHTML = posted.map(e => epCard(ch, e, true)).join('');
    $('#postados summary span').textContent = posted.length;
    $('#posted-all').hidden = posted.length <= 12 || $('#eplist-posted').classList.contains('all');
    $('#posted-all').textContent = I18N.t(`Mostrar todos (${posted.length})`);
    $('#eplist-n').textContent = ch.episodes.length - posted.length || '';
    $('#episodes .sec-h').hidden = wait;
    window.paintTools?.(); window.paintViews?.(); window.ytStats?.(ch.id);
  }
  if (ch) paintHomeCopy(ch); else renderStudy(ch);
  prodPaint();
  watchPosters();
  paint();
}
function paintHomeCopy(ch) {
  const fresh = $('#eplist .fresh .st'), empty = $('#eplist .empty-state p');
  const next = conversationIdentity(ch, null), style = conversationIdentity(ch, '_style');
  if (fresh) fresh.textContent = assistantText('Em conversa com o Claude. Ganha nome e etapas quando ele criar a pasta do episódio.', next);
  if (empty) empty.textContent = assistantText('Crie o primeiro. O Claude começa pela ideia e espera o seu OK em cada etapa.', next);
  if (ch.study && ch.study.state !== 'ready') $('#new-ep').title = assistantText('Disponível depois que você aprovar o estilo e o Claude escrever a skill do canal', style);
  renderStudy(ch);
}
// ---------- Produção: every episode of every channel, by where it is: in production, ready to post, on YouTube ----------
const SEGS = [['make', 'Em produção'], ['ready', 'Prontos para postar'], ['yt', 'No YouTube']];
const PEMPTY = { make: 'Nada em produção. Abra um canal e clique em + Novo episódio.', ready: 'Nenhum vídeo pronto esperando a postagem.', yt: 'Nenhum vídeo no YouTube ainda.' };
const segOf = (c, e) => { const s = STAT[c.id]?.[e.slug]; return s?.yt?.id || e.posted ? 'yt' : s?.delivered || e.files.some(f => f.name.endsWith('.mp4')) ? 'ready' : 'make'; };
const whenTxt = d => d.toLocaleString(I18N.locale, { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
function prodRow(x, seg) {
  const { c, e, s } = x, k = `${c.id}:${e.slug}`, y = s?.yt, u = UP[k], ef = edFile(c, e);
  let mid, act, menu = '';
  if (seg === 'make') {
    const SS = stepStates(s, e.slug, c.id);
    mid = `<ol class="psteps" aria-hidden="true">${STEPS.map(t => `<li class="${SS[t.id]}" title="${esc(t.label)}"></li>`).join('')}</ol><p class="st" data-st="${esc(k)}"></p>`;
    act = `<button class="cont">${I18N.t('Abrir')}</button>`; menu = mItem('class="open" data-which="folder"', 'Abrir pasta');
  } else if (seg === 'ready') {
    mid = u?.running ? `<p class="st live">${esc(I18N.t(`Enviando ao YouTube… ${u.pct}%`))}</p>`
      : `<p class="st ok">${I18N.t('Entregue')}</p>${u?.error ? `<p class="nf-err">${esc(I18N.t(`Não postou: ${u.error}.`))}</p>` : ''}`;
    act = u?.running ? '' : ytName(c.id) ? `<button data-post>${I18N.t('Postar')}</button>` : `<button data-ytsetup>${I18N.t(YT.client ? 'Conectar YouTube' : 'Configurar YouTube')}</button>`;
    menu = (u?.running ? '' : mItem(`data-posted="1" title="${esc(I18N.t('Já está no YouTube: passa para a aba No YouTube'))}"`, 'Já postei')) + mItem('class="cont"', 'Abrir episódio') + mItem('class="open" data-which="entrega"', 'Abrir pasta');
  } else {
    const at = y?.publish_at && new Date(y.publish_at), soon = at && at > new Date(), v = y?.id && YTS[c.id]?.v[y.id];
    mid = `<p class="st ${soon ? 'wait' : 'ok'}">${esc(I18N.t(soon ? `Agendado · sai ${whenTxt(at)}` : y?.id ? 'Público' : 'Postado fora do app'))}${v ? ` · ${esc(I18N.t(`${fmtN(v.views)} views`))}` : ''}${v?.revenue != null ? ` · ${esc(usd(v.revenue))}` : ''}</p>`;
    act = y?.id ? `<a class="btn" href="https://youtu.be/${esc(y.id)}" target="_blank" rel="noopener">${I18N.t('Ver no YouTube')}</a>` : `<button class="cont">${I18N.t('Abrir')}</button>`;
    menu = (y?.id ? mItem('class="cont"', 'Abrir episódio') : '') + (e.posted && !y?.id ? mItem(`data-posted="0" title="${esc(I18N.t('Volta para Prontos para postar'))}"`, 'Voltar para Prontos para postar') : '') + mItem('class="open" data-which="entrega"', 'Abrir pasta');
  }
  menu += mItem(`data-hide="${x.hid ? 0 : 1}"`, x.hid ? 'Mostrar de novo' : 'Ocultar da lista') + '<hr>' + mItem('', 'Excluir episódio', 'ep-del danger');
  return `<article class="ep prow${x.hid ? ' hid' : ''}" data-ch="${esc(c.id)}" data-slug="${esc(e.slug)}"><div class="poster" data-pk="${esc(k)}">${posterIn(k)}</div>
    <div class="prow-t"><h3>${esc(e.slug.replace(/_/g, ' '))}</h3><p>${esc(c.name)}</p></div><div class="prow-m">${mid}</div><div class="prow-a">${ef && seg !== 'make' ? `<button class="ghost" data-ed="${esc(ef.path)}">${I18N.t('Abrir no editor')}</button>` : ''}${act}${moreMenu('p-' + k, menu)}</div></article>`;
}
function prodPaint() {
  const HID = new Set(store.get('ss.prod.hidden', [])), showHid = store.get('ss.prod.showhid', false);
  const every = DATA.channels.flatMap(c => c.episodes.map(e => ({ c, e, s: STAT[c.id]?.[e.slug], seg: segOf(c, e), hid: HID.has(`${c.id}:${e.slug}`) })));
  const all = every.filter(x => !x.hid);
  const n = k => all.filter(x => x.seg === k).length;
  $('#entregas-count').textContent = I18N.t(`${n('make')} em produção · ${n('ready')} para postar`);
  if (cur !== 'entregas') return;
  const seg = SEGS.some(([k]) => k === store.get('ss.prod.seg')) ? store.get('ss.prod.seg') : 'make', inSeg = all.filter(x => x.seg === seg);
  const on = DATA.channels.some(c => c.id === store.get('ss.ent.ch', '')) ? store.get('ss.ent.ch', '') : '';
  setHtml($('#prod-seg'), SEGS.map(([k, l]) => `<button role="tab" data-seg="${k}" aria-selected="${k === seg}">${I18N.t(l)} <span>${n(k)}</span></button>`).join(''));
  setHtml($('#ent-filter'), [['', I18N.t('Todos'), inSeg.length], ...DATA.channels.map(c => [c.id, c.name, inSeg.filter(x => x.c === c).length])]
    .filter(([id, , k]) => !id || k || id === on)  // channels with nothing in this tab drop out
    .map(([id, name, k]) => `<button class="ent-chip" data-ent="${esc(id)}" aria-pressed="${id === on}">${esc(name)} <span>${k}</span></button>`).join(''));
  // waiting for you first, then rendering; on YouTube: scheduled (soonest first), then the newest
  const t = x => x.s?.yt?.publish_at ? Date.parse(x.s.yt.publish_at) : Date.parse(String(x.s?.yt?.at || '').replace(' ', 'T')) || 0;
  const rank = x => seg === 'make' ? (Object.values(stepStates(x.s, x.e.slug, x.c.id)).includes('wait') ? 0 : x.s?.render ? 1 : 2)
    : seg === 'yt' ? (t(x) > Date.now() ? t(x) - 4e12 : -t(x)) : 0;
  const hidden = every.filter(x => x.hid && x.seg === seg && (!on || x.c.id === on));
  const pq = $('#prod-q'), q = seg === 'yt' ? pq.value.trim().toLowerCase() : '';
  pq.hidden = seg !== 'yt';
  const hit = x => !q || [x.e.slug.replace(/_/g, ' '), x.s?.yt?.title || ''].some(t => t.toLowerCase().includes(q));
  const rows = [...inSeg.filter(x => (!on || x.c.id === on) && hit(x)), ...(showHid ? hidden : [])].map(x => [rank(x) + (x.hid ? 1e13 : 0), x]).sort((a, b) => a[0] - b[0]).map(([, x]) => prodRow(x, seg));
  const more = hidden.length ? `<button class="ghost small prod-hid" data-showhid>${I18N.t(showHid ? 'Esconder ocultos' : `Mostrar ocultos (${hidden.length})`)}</button>` : '';
  $('#entregas .view-head').hidden = !DATA.channels.length || seg !== 'ready';
  setHtml($('#allentregas'), (rows.length ? `<div class="plist">${rows.join('')}</div>` : `<p class="none">${I18N.t(PEMPTY[seg])}</p>`) + more);
  if (seg === 'yt') new Set(inSeg.map(x => x.c.id)).forEach(id => ytStats(id));
  watchPosters();
}
// a channel made with "+ Novo canal": Claude's style study, open on the home until the skill exists, then under "Estilo"
const STUDY = {
  studying: ['cur', 'Estudando referências', 'O Claude está estudando as referências. O relatório aparece aqui quando ele escrever _style/STYLE.md.'],
  waiting: ['wait', 'Esperando sua aprovação', 'Leia o estilo abaixo. Aprove ou peça mudanças no chat; depois do seu OK o Claude escreve a skill do canal.'],
  ready: ['done', 'Pronto', 'Estilo aprovado e skill do canal escrita. Use + Novo episódio.'],
};
function renderStudy(ch) {
  const s = ch?.study, box = $('#study');
  box.hidden = !s;
  if (!s) return setHtml(box, '');
  const [c, word, help] = STUDY[s.state] || STUDY.studying;
  setHtml(box, `<details class="study"${s.state === 'ready' ? '' : ' open'}>
    <summary><span class="eyebrow">Estilo</span><strong>${esc(ch.name)}</strong><span class="pg-state ${c}">${word}</span><span class="study-tg"><span>Ver estilo</span><span>Ocultar</span></span></summary>
    <p class="study-help">${esc(assistantText(help, conversationIdentity(ch, '_style')))}</p>
    ${s.frames.length ? `<div class="study-frames">${s.frames.map(f => `<a href="${esc(f.url)}" target="_blank" title="${esc(f.name)}"><img src="${esc(thumb(f))}" alt="${esc(f.name)}" loading="lazy"></a>`).join('')}</div>` : ''}
    ${s.md.trim() ? `<div class="study-doc">${mdDoc(s.md)}</div>` : ''}
    <div class="study-acts"><button class="ghost" data-study="del">Excluir estilo</button><button class="ghost" data-study="chat">Ver conversa</button>${s.state === 'waiting' ? '<button class="primary" data-study="ok">Aprovar estilo</button>' : ''}</div>
  </details>`);
}
// Ver conversa / Aprovar estilo: the channel's "<id>:_style" conversation in the chat; approval is prefilled, you press Enviar
$('#study').addEventListener('click', e => {
  const b = e.target.closest('[data-study]'), ch = DATA.channels.find(c => c.id === cur);
  if (!b || !ch) return;
  if (b.dataset.study === 'del') return delChannel(ch);
  store.set('ss.ep.' + cur, '_style'); showConv();
  if (b.dataset.study === 'ok') return prefill(I18N.t(`Aprovo o STYLE.md. Pode escrever a skill ${ch.skill}.`));
  chatOff(false); input.focus();
});
// "Excluir estilo": the channel leaves the app; its folder and skill go to the Recycle Bin (app.delete_channel)
async function delChannel(ch) {  // also "Excluir marca" (simple.js)
  if (!confirm(I18N.t(ch.kind === 'brand' ? `Excluir a marca ${ch.name}? A pasta da marca, o kit e os vídeos vão para a Lixeira.`
    : `Excluir o canal ${ch.name}? A pasta do canal, os episódios e a skill vão para a Lixeira.`))) return;
  const r = await post('/api/channel_delete', { ch: ch.id }).catch(() => null), j = r ? await r.json().catch(() => ({})) : {};
  if (!r?.ok) return alert(I18N.t(j.error || 'Sem resposta do app.'));
  for (const k of [...OPEN]) if (k.startsWith(ch.id + ':')) closeTab(k);
  document.querySelectorAll(`#chlist li[data-id="${CSS.escape(ch.id)}"], #work-lists .side-agents[data-ch="${CSS.escape(ch.id)}"]`).forEach(x => x.remove());
  await refresh();
  show(DATA.channels[0]?.id || 'entregas');
}
// "Excluir" on the "Episódio novo" card: drops the new episode's conversation (as "Nova conversa" does)
async function delFresh(ch) {
  if (!confirm(assistantText('Excluir o episódio novo? A conversa dele com o Claude é descartada.', conversationIdentity(DATA.channels.find(c => c.id === ch), null)))) return;
  await post('/api/reset', { ch, ep: 'new' }).catch(() => null);
  store.set('ss.ep.' + ch, null);
  if (OPEN.has(ch + ':new')) closeTab(ch + ':new');
  refresh();
}
// "Excluir" an episode: its folders go to the Recycle Bin (app.delete_episode), its tab closes; a video on YouTube stays there
async function delEp(ch, slug) {
  const name = slug.replace(/_/g, ' '), onYt = STAT[ch]?.[slug]?.yt?.id;
  if (!confirm(I18N.t(`Excluir o episódio ${name}? As pastas dele vão para a Lixeira do Windows, dá para restaurar de lá.`) + (onYt ? '\n\n' + I18N.t('O vídeo no YouTube continua lá.') : ''))) return;
  const r = await post('/api/episode_delete', { ch, slug }).then(x => x.json()).catch(() => ({ error: 'O app não respondeu.' }));
  if (r.error) return alert(I18N.t(r.error));
  for (const k of ['ss.ep.' + ch, 'ss.lastep.' + ch]) if (store.get(k) === slug) store.set(k, '');
  if (OPEN.has(`${ch}:${slug}`)) closeTab(`${ch}:${slug}`);
  refresh();
}
// "+ Novo canal": name plus references and/or a prompt; the app makes the folder and starts the style conversation
$('#new-ch').onclick = () => { $('#newch-form').reset(); $('#newch .nf-err').textContent = ''; $('#newch').showModal(); };
$('#newch-close').onclick = $('#newch-cancel').onclick = () => $('#newch').close();
$('#newch-import').onclick = () => { $('#newch-file').value = ''; $('#newch-file').click(); };
$('#newch-file').onchange = () => $('#newch-file').files[0] && installPack($('#newch-file').files[0]);
$('#newch-example').onclick = () => installPack(null, 'example=1');
$('#wel-new').onclick = () => $('#new-ch').click();
$('#new-brand').onclick = $('#wel-brand').onclick = () => Simple.newBrand();
$('#wel-example').onclick = () => { $('#new-ch').click(); installPack(null, 'example=1'); };  // in the dialog, so an error shows there
// a pack file the user picked, or (example=1) the example channel that ships with the app
async function installPack(file, q = '') {
  const err = $('#newch .nf-err'), btns = ['#newch-import', '#newch-example'].map(s => $(s));
  const send = async ow => { try { const r = await fetch('/api/engine_import?' + [q, ow && 'overwrite=1'].filter(Boolean).join('&'), { method: 'POST', body: file }); return [r, await r.json()]; } catch { return [null, {}]; } };
  err.textContent = I18N.t('Importando…'); btns.forEach(b => b.disabled = true);
  let [r, j] = await send(false);
  if (j.error?.exists && confirm(I18N.t(`A engine "${j.error.exists}" já está instalada. Substituir pelos arquivos do pacote? Os episódios ficam.`))) [r, j] = await send(true);
  btns.forEach(b => b.disabled = false);
  if (!r?.ok) { err.textContent = j.error?.exists ? '' : j.error || I18N.t('Sem resposta do app.'); return; }
  $('#newch').close();
  await refresh();
  const ch = DATA.channels.find(c => c.id === j.id);
  if (ch && !$(`.side-item[data-ch="${ch.id}"]`)) railItem(ch);
  if (j.missing.length) return show('setup');  // what is missing, each with its button or its key box
  if (ch) show(ch.id);
};
// "Meu estilo": the look picked by clicking, drawn live in a 9:16 frame with the example engine's numbers. Open on submit,
// it goes as text at the end of the prompt (channels.new_channel writes it into _style/brief.md); closed, it sends nothing.
// name, background, accent, caption text, caption outline, font, caption px, outline px, capitals, label corners, motion (the order of STY_F)
const STY_PRE = [
  ['Noite', '#111a45', '#ffd23f', '#ffffff', '#000000', 'Segoe UI Black', 96, 16, 1, 'pílula', 'saltado'], ['Brasa', '#1a1310', '#f28b3c', '#fff4e6', '#000000', 'Segoe UI Black', 96, 14, 1, 'arredondado', 'rápido'],
  ['Papel', '#efe4cf', '#c8402f', '#1d1a16', '#fffaf0', 'Georgia', 88, 10, 0, 'reto', 'calmo'], ['Menta', '#0f2a26', '#5ef2b8', '#ffffff', '#04110f', 'Bahnschrift', 96, 12, 1, 'arredondado', 'rápido'],
  ['Doce', '#ffc2d6', '#ff3d7f', '#ffffff', '#3a0f24', 'Comic Sans MS', 92, 16, 0, 'pílula', 'saltado'], ['Céu', '#6cc0f5', '#e02a4a', '#ffffff', '#12284a', 'Segoe UI Black', 96, 16, 1, 'pílula', 'saltado'],
  ['Neon', '#0a0014', '#00f0ff', '#ffffff', '#6a00ff', 'Impact', 104, 10, 1, 'reto', 'rápido'], ['Jornal', '#f4f1ea', '#b3001b', '#111111', '#f4f1ea', 'Times New Roman', 92, 8, 0, 'reto', 'calmo'],
  ['Terminal', '#06120a', '#39ff6a', '#c8ffd6', '#000000', 'Consolas', 84, 8, 0, 'reto', 'rápido'], ['Quadrinhos', '#ffe14d', '#e6212b', '#ffffff', '#000000', 'Comic Sans MS', 100, 20, 1, 'arredondado', 'saltado'],
  ['Floresta', '#16301c', '#f2c14e', '#f7f3e3', '#0b1a0e', 'Trebuchet MS', 92, 14, 1, 'arredondado', 'calmo'], ['Oceano', '#06304a', '#4fd1ff', '#ffffff', '#021521', 'Bahnschrift', 96, 14, 1, 'pílula', 'calmo'],
  ['Pôr do sol', '#3b1437', '#ff8a3d', '#fff0d9', '#1a0718', 'Arial Black', 96, 14, 1, 'pílula', 'calmo'], ['Lava', '#1c0505', '#ff3b1f', '#ffe9a8', '#000000', 'Impact', 108, 12, 1, 'reto', 'saltado'],
  ['Gelo', '#dff3ff', '#1f6fff', '#0b2545', '#ffffff', 'Franklin Gothic Medium', 92, 12, 1, 'arredondado', 'calmo'], ['Luxo', '#0d0d0d', '#d4af37', '#f5ecd0', '#000000', 'Palatino Linotype', 88, 8, 0, 'reto', 'calmo'],
  ['Lousa', '#1f3b34', '#ffe36e', '#f8f8f0', '#12241f', 'Ink Free', 100, 6, 0, 'arredondado', 'calmo'], ['Caderno', '#fbfbf5', '#2b6cff', '#1a1a1a', '#fbfbf5', 'Segoe Print', 84, 8, 0, 'arredondado', 'calmo'],
  ['Retrô', '#f2d8a7', '#d9482b', '#2b3a55', '#f2d8a7', 'Courier New', 88, 6, 1, 'reto', 'rápido'], ['Uva', '#24103f', '#c77dff', '#ffffff', '#12061f', 'Segoe UI Black', 96, 16, 1, 'pílula', 'saltado'],
  ['Limão', '#d8ff3e', '#ff2e88', '#111111', '#ffffff', 'Arial Black', 96, 12, 1, 'pílula', 'saltado'], ['Cinema', '#000000', '#e50914', '#ffffff', '#000000', 'Bahnschrift', 92, 8, 1, 'reto', 'calmo'],
  ['Deserto', '#e9c98f', '#9c3d12', '#3b2412', '#f7e7c4', 'Georgia', 92, 10, 1, 'arredondado', 'calmo'], ['Aço', '#2a2f38', '#7fd1ff', '#f0f4f8', '#0e1116', 'Verdana', 84, 12, 1, 'reto', 'rápido'],
  ['Melancia', '#1f5a3a', '#ff5a79', '#ffffff', '#0d2a1b', 'Trebuchet MS', 96, 14, 1, 'pílula', 'saltado'], ['Meia-noite', '#05060f', '#8fa8ff', '#ffffff', '#000000', 'Franklin Gothic Medium', 92, 12, 1, 'arredondado', 'calmo'],
  ['Café', '#2b1d14', '#e0a96d', '#fbeedd', '#120b07', 'Palatino Linotype', 92, 10, 0, 'arredondado', 'calmo'], ['Arcade', '#14003a', '#ffe600', '#ffffff', '#ff2bd6', 'Impact', 104, 12, 1, 'reto', 'saltado'],
  ['Jardim', '#fdf6e3', '#3fa34d', '#24331f', '#ffffff', 'Segoe Print', 84, 8, 0, 'pílula', 'calmo'], ['Tinta', '#ffffff', '#ff4d00', '#111111', '#ffffff', 'Arial Black', 96, 10, 1, 'reto', 'rápido']];
const STY_F = ['sty_bg', 'sty_ac', 'sty_tx', 'sty_st', 'sty_font', 'sty_size', 'sty_stw', 'sty_up', 'sty_r', 'sty_mv'], STY_SAY = ['Pesa 1 kg', 'Em 3 segundos', '100 vezes maior'];
const STY_R = { 'pílula': '999px', arredondado: '28px', reto: '0' };
const styEl = () => $('#newch-form').elements;
const styGet = k => k === 'sty_up' ? +styEl()[k].checked : styEl()[k].value;
const stySet = (pre, keys = STY_F) => keys.forEach(k => { const v = pre[STY_F.indexOf(k) + 1]; k === 'sty_up' ? styEl()[k].checked = !!v : styEl()[k].value = v; });
const styLum = h => { const [r, g, b] = [1, 3, 5].map(i => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
const styCon = (a, b) => { const [x, y] = [styLum(a), styLum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };  // WCAG contrast, 1 to 21
function styPaint() {
  const e = styEl(), p = $('.sty-prev'), set = (k, v) => p.style.setProperty('--p-' + k, v);
  STY_F.slice(0, 4).forEach(k => set(k.slice(4), e[k].value));
  set('on', styCon(e.sty_ac.value, '#14110c') > styCon(e.sty_ac.value, '#ffffff') ? '#14110c' : '#ffffff');
  set('font', `"${e.sty_font.value}", "Arial Black", sans-serif`); set('size', e.sty_size.value + 'px'); set('stw', e.sty_stw.value + 'px');
  set('up', e.sty_up.checked ? 'uppercase' : 'none'); set('r', STY_R[e.sty_r.value]);
  p.dataset.mv = e.sty_mv.value;
  $('.sty-lab').textContent = e.name.value.trim() || I18N.t('Seu canal');
  for (const b of $('#sty-gal').children) b.setAttribute('aria-pressed', STY_F.every((k, i) => String(STY_PRE[b.dataset.pre][i + 1]) === String(styGet(k))));
  // the caption is read against its outline, or against the background when there is none
  $('.sty-warn').textContent = styCon(e.sty_tx.value, +e.sty_stw.value ? e.sty_st.value : e.sty_bg.value) < 3 ? 'A legenda fica difícil de ler: escolha cores mais distantes para o texto.' : '';
}
let styT = 0, styI = 0;
function styTick() {  // the caption changes like in a video, at the pace of the chosen motion; a new span restarts its entrance
  clearTimeout(styT);
  if (!$('#newch').open || !$('#sty').open) return;
  $('.sty-cap').innerHTML = `<span>${esc(I18N.t(STY_SAY[styI++ % STY_SAY.length])).replace(/\d+/g, '<b>$&</b>')}</span>`;
  styT = setTimeout(styTick, { calmo: 2400, 'rápido': 900 }[styEl().sty_mv.value] || 1500);
}
function styText() {
  const e = styEl(), mv = { calmo: 'entra devagar, sem pulo', 'rápido': 'troca seca, entrada bem curta', saltado: 'entra com mola e passa um pouco do tamanho' };
  return ['Estilo próprio, escolhido no app.', 'Use estes valores exatos (quadro 1080x1920):', `- Fundo: ${e.sty_bg.value}`,
    `- Destaque (números da legenda, etiqueta grande, objeto principal): ${e.sty_ac.value}`, `- Texto da legenda: ${e.sty_tx.value}`,
    `- Contorno da legenda: ${e.sty_st.value}, ${e.sty_stw.value} px`, `- Legenda: centralizada no quadro (centro em x 540, largura máxima 680 px, de x 200 a 880), um pouco abaixo do meio, com o topo por volta de y 1290 e tudo acima de y 1540`,
    `- Fonte: ${e.sty_font.value} (se ela não existir neste PC, a mais parecida que existir) no peso mais forte que ela tem, sem negrito falso (font-synthesis: none); legenda de ${e.sty_size.value} px${e.sty_up.checked ? ', em maiúsculas' : ''}`,
    `- Cantos das etiquetas: ${e.sty_r.value}`, `- Movimento: ${e.sty_mv.value} (${mv[e.sty_mv.value]})`].join('\n');
}
const STY_FONT = [...new Set(STY_PRE.map(p => p[5]))];
$('#sty-fonts').innerHTML = STY_FONT.map((n, i) => `<label><input type="radio" name="sty_font" value="${n}"${i ? '' : ' checked'}><span style="font-family:'${n}';font-weight:700">${n.replace(/ (UI|MS|Medium|Linotype)\b/g, '')}</span></label>`).join('');
$('#sty-gal').innerHTML = STY_PRE.map(([n, bg, ac, tx, st, font, , stw, up, r], i) => `<button type="button" data-pre="${i}"><i style="background:${bg};color:${tx};font-family:'${font}';`
  + `-webkit-text-stroke:${stw / 4}px ${st};text-transform:${up ? 'uppercase' : 'none'}" class="no-i18n"><u style="background:${ac};border-radius:${STY_R[r]}"></u><span>Aa <b style="color:${ac}">1</b></span></i><span>${n}</span></button>`).join('');
$('#sty-gal').onclick = e => { const b = e.target.closest('[data-pre]'); if (b) { stySet(STY_PRE[b.dataset.pre]); styPaint(); styTick(); } };
$('#sty-rand').onclick = () => {
  const any = a => a[Math.random() * a.length | 0];
  stySet(any(STY_PRE), STY_F.slice(0, 4));  // the colors of one style, the font, corners and motion of others
  for (const n of ['sty_font', 'sty_r', 'sty_mv']) any([...styEl()[n]]).checked = true;
  styPaint(); styTick();
};
$('#newch-form').addEventListener('input', e => { styPaint(); if (e.target.name === 'sty_mv') styTick(); });
$('#newch-form').addEventListener('reset', () => setTimeout(() => { $('#sty').open = false; styPaint(); }));  // the event comes before the fields go back
$('#sty').addEventListener('toggle', () => { styPaint(); styTick(); if ($('#sty').open) $('#sty').scrollIntoView({ block: 'start', behavior: 'smooth' }); });  // the frame and "Criar canal" fit below it
$('#newch').addEventListener('close', () => clearTimeout(styT));
styPaint();
$('#newch-form').onsubmit = async e => {
  e.preventDefault();
  const f = e.target, v = k => f.elements[k].value.trim(), err = $('#newch .nf-err');
  if (!v('name')) { err.textContent = 'Dê um nome ao canal.'; return f.elements.name.focus(); }
  const prompt = [v('prompt'), $('#sty').open && styText()].filter(Boolean).join('\n\n');  // the person's words first: line 1 is the channel's "about"
  if (!v('refs') && !prompt) { err.textContent = 'Coloque referências, uma descrição ou as duas.'; return f.elements.refs.focus(); }
  $('#newch-ok').disabled = true; err.textContent = '';
  let j = {}, r;
  try { r = await post('/api/channel_new', { name: v('name'), refs: v('refs'), prompt }); j = await r.json(); } catch {}
  $('#newch-ok').disabled = false;
  if (!r?.ok) { err.textContent = j.error || 'Sem resposta do app.'; return; }
  $('#newch').close();
  await refresh();
  const ch = DATA.channels.find(c => c.id === j.id);
  if (!ch) return;
  railItem(ch);
  LATE.splice(0).forEach(m => SSE.onmessage(m));
  store.set('ss.ep.' + ch.id, '_style');
  show(ch.id); chatOff(false);
};

// the same calls as before the channel home: remember the episode, switch to its conversation, show it
function openEpisode(slug, ch = cur) { openTab(`${ch}:${slug || 'new'}`); input.focus(); }
document.addEventListener('click', e => {
  if (e.target.closest('[data-new-ep]')) return $('#new-ep').click();
  const inGrid = e.target.closest('#episodes, #entregas') && !e.target.closest('button, a, input, summary, [popover]');  // the whole card opens it
  if (e.target.closest('.fresh-del')) return delFresh(cur);
  if (e.target.closest('.to-studio') || (inGrid && e.target.closest('.ep.fresh'))) return openEpisode('');
  const card = e.target.closest('.ep[data-slug]');
  if (!card) return;
  const { ch, slug } = card.dataset;
  if (e.target.closest('.ep-del')) return delEp(ch, slug);
  const ed = e.target.closest('[data-ed]');  // "Abrir no editor": the episode's tab, straight on Revisar with that video
  if (ed) { Editor.open(ed.dataset.ed); TP[`${ch}:${slug}`] = { p: 'ov', ed: true }; store.set('ss.tabpg', TP); return openEpisode(slug, ch); }
  if (e.target.closest('.open')) post('/api/open', { ch, slug, which: e.target.closest('.open').dataset.which });
  if (e.target.closest('.cont') || inGrid) openEpisode(slug, ch);
});
// middle click: open in a tab in the background, like a browser (episode cards, videos in Analytics, "Abrir episódio", Analytics/Análises)
const MID = '.ep[data-slug]:not(.fresh), [data-an-v], [data-an-open], [data-an-ep], [data-an-cmp]:not(:disabled), [data-oa="open"]';
function midKey(x) {
  const d = x.dataset, ch = d.ch || x.closest('.ovall-c')?.dataset.ch || cs()?.ch.id || cur;
  if (d.slug) return `${d.ch}:${d.slug}`;
  if (d.anV || d.anOpen) return `${ch}:_an_${d.anV || d.anOpen}`;
  if (d.anEp) return d.anEp;
  if (d.oa) { const st = cs(), vid = st && EPAN[`${st.ch.id}:${st.ep}`]?.vid; return vid && `${st.ch.id}:_an_${vid}`; }
  if ('anCmp' in d) return anCmpKey(ch);
}
document.addEventListener('mousedown', e => { if (e.button === 1 && e.target.closest(MID)) e.preventDefault(); });  // no autoscroll
document.addEventListener('auxclick', e => {
  const x = e.button === 1 && e.target.closest(MID), k = x && midKey(x);
  if (!k) return;
  e.preventDefault();
  stOf(k); addOpen(k); renderTabs();
});

// "Já postei" / "Voltar para Em produção" in a channel home card's menu: the same as dragging it into or out of Postados
$('#episodes').addEventListener('click', e => {
  const b = e.target.closest('[data-posted]'), a = b?.closest('[data-slug]'), c = a && DATA.channels.find(x => x.id === a.dataset.ch);
  if (!c) return;
  const posted = c.episodes.filter(x => x.posted && x.slug !== a.dataset.slug).map(x => x.slug).concat(b.dataset.posted === '1' ? [a.dataset.slug] : []);
  post('/api/layout', { ch: c.id, order: c.episodes.map(x => x.slug), posted }).then(refresh);
});
$('#posted-all').onclick = () => { $('#eplist-posted').classList.add('all'); $('#posted-all').hidden = true; };
// drag episode cards: reorder them, or drop them into "Postados" (summary or open folder) to get them out of the way
document.addEventListener('dragstart', e => {
  dragged = e.target.closest?.('.ep[draggable]');
  if (!dragged) return;
  dragged.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', dragged.dataset.slug);
});
for (const zone of ['#eplist', '#eplist-posted', '#postados summary']) $(zone).addEventListener('dragover', e => {
  if (!dragged) return;
  e.preventDefault();
  const grid = zone === '#postados summary' ? $('#eplist-posted') : $(zone);
  const t = e.target.closest('.ep[data-slug]');
  if (t && t !== dragged && grid.contains(t)) {
    const r = t.getBoundingClientRect();
    t[(grid.id === 'eplist' ? e.clientY > r.top + r.height / 2 : e.clientX > r.left + r.width / 2) ? 'after' : 'before'](dragged);
  } else if (!t && dragged.parentNode !== grid) grid.append(dragged);
  $('#eplist .none')?.remove();
});
document.addEventListener('dragend', () => {
  if (!dragged) return;
  dragged.classList.remove('dragging'); dragged = null;
  const slugs = sel => [...document.querySelectorAll(sel + ' .ep[data-slug]')].map(c => c.dataset.slug);
  const posted = slugs('#eplist-posted');
  $('#postados summary span').textContent = posted.length;
  post('/api/layout', { ch: $('#eplist').dataset.ch, order: [...slugs('#eplist'), ...posted], posted }).then(refresh);
});

// drag channels in the rail to reorder them; the order is saved in prefs.json
let dragCh = null;
$('#chlist').addEventListener('dragstart', e => {
  dragCh = e.target.closest?.('#chlist > li');
  if (!dragCh) return;
  dragCh.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', dragCh.dataset.id);
});
$('#chlist').addEventListener('dragover', e => {
  if (!dragCh) return;
  e.preventDefault();
  const t = e.target.closest('#chlist > li');
  if (!t || t === dragCh) return;
  const r = t.getBoundingClientRect();
  t[e.clientY > r.top + r.height / 2 ? 'after' : 'before'](dragCh);
});
$('#chlist').addEventListener('dragend', () => {
  if (!dragCh) return;
  dragCh.classList.remove('dragging'); dragCh = null;
  post('/api/prefs', { order: [...$('#chlist').children].map(li => li.dataset.id) });
});
$('#lang-pick').value = I18N.lang;
$('#lang-pick').onchange = e => post('/api/prefs', { lang: e.target.value }).then(() => location.reload());

// the rail tile shows a frame of the channel's newest video (delivered or test) over its monogram, which stays as the fallback
async function railAvatar(ch) {
  const all = await Promise.all(ch.episodes.slice(0, 4).map(e => epAssets(ch.id, e.slug)));  // the top of the list: the newest episodes
  const f = all.filter(Boolean).map(a => epFiles(a).main[0]).filter(Boolean).sort(byNew)[0];
  const tile = document.querySelector(`#chlist [data-ch="${ch.id}"] .tile`);
  if (!f || !tile) return;
  const img = new Image();
  img.alt = ''; img.onload = () => { tile.classList.add('pic'); renderTabs(); }; img.onerror = () => img.remove();
  img.src = thumb(f);
  tile.append(img);
}

// one rail tile per channel; "+ Novo canal" adds one later
let SSE;
const LATE = [];
function railItem(ch) {
  const li = document.createElement('li');
  li.draggable = true; li.dataset.id = ch.id;
  li.innerHTML = `<button class="side-item" data-ch="${ch.id}" aria-label="${esc(ch.name)}">
    <span class="tile" aria-hidden="true">${esc(ch.mono)}</span>
    <span class="side-text"><strong>${esc(ch.name)}</strong><span>${esc(ch.about)}</span><span class="spent"></span></span>
    <span class="badge"></span><span class="tabn"></span></button>`;
  const ul = document.createElement('ul');
  ul.className = 'side-agents'; ul.dataset.ch = ch.id; ul.hidden = true;
  $('#work-lists').appendChild(ul);
  li.firstChild.onclick = () => show(ch.id);
  ul.onclick = e => {
    const x = e.target.closest('button[data-close]');
    if (x) return closeTab(x.dataset.close);
    const b = e.target.closest('button[data-k]'), st = b && S[b.dataset.k];
    if (!st) return;
    if (b.dataset.stop) { b.disabled = true; return api('/api/stop_agent', { id: b.dataset.stop }, st); }  // the agent's or process's line updates when it ends
    $('#work-pop').hidePopover();
    openTab(st.key);
    const n = b.dataset.id && st.nodes.get(b.dataset.id);
    if (n?.kind === 'shell') api('/api/task_open', { id: n.id }, st);  // a background process: its output in a terminal
  };
  $('#chlist').appendChild(li);
}

// ---------- the version in the sidebar's footer, and the update from the GitHub releases (updater.py) ----------
// At the app's start a new release installs by itself when nothing is working; found later, or while something runs,
// it waits for a click on "Atualizar". A copy that cannot install itself (macOS, Linux, git) links to the release.
const UPD = { first: true, timer: 0 };
function updCover(v) {
  $('#upd-cover .upd-title').textContent = I18N.t(`Atualizando o Video Studio para a versão ${v}…`);
  $('#upd-cover').hidden = false;
}
async function updInstall(u, force = false) {
  updCover(u.latest);
  const r = await post('/api/update', force ? { force: true } : {}).catch(() => null);
  if (r?.ok) return;
  $('#upd-cover').hidden = true;
  const e = r ? (await r.json().catch(() => ({}))).error : '';
  if (e) alert(I18N.t(e));
  updCheck();
}
async function updCheck(refresh = false) {
  clearTimeout(UPD.timer);
  UPD.timer = setTimeout(() => updCheck(true), 30 * 60_000);
  const u = await fetch('/api/update' + (refresh ? '?refresh=1' : ''), { cache: 'no-store' }).then(r => r.json()).catch(() => null);
  const box = $('#app-ver');
  if (!u) return;
  const first = UPD.first; UPD.first = false;
  if (first && u.auto) return updInstall(u);
  if (u.phase === 'downloading' || u.phase === 'installing') { updCover(u.latest || ''); return; }
  let note = '';
  if (u.latest && u.can_install)
    note = `<button type="button" class="link upd-go" title="${esc(I18N.t('Baixa e instala a versão nova; o app fecha e abre de novo'))}">${esc(I18N.t(`Atualizar para ${u.latest}`))}</button>`
      + (u.busy ? `<small>${esc(I18N.t('espera o trabalho em andamento'))}</small>` : '')
      + (u.phase === 'failed' || u.tried ? `<small class="upd-err" title="logs\\update.log">${esc(I18N.t('a última tentativa falhou'))}</small>` : '');
  else if (u.latest) note = `<a href="${esc(u.url)}" target="_blank" rel="noopener">${esc(I18N.t(`Versão ${u.latest} disponível`))}</a>`;
  box.innerHTML = `<a class="upd-ver" href="${esc(u.url)}" target="_blank" rel="noopener" title="${esc(I18N.t('Notas das versões no GitHub'))}">v${esc(u.version)}</a>`
    + `<button type="button" class="icon upd-check" aria-label="${esc(I18N.t('Procurar atualização'))}" title="${esc(I18N.t('Procurar atualização'))}">↻</button>${note}`;
  box.classList.toggle('has-upd', !!u.latest);
  box.querySelector('.upd-check').onclick = () => updCheck(true);
  const go = box.querySelector('.upd-go');
  if (go) go.onclick = () => (!u.busy || confirm(I18N.t('Tem trabalho em andamento. Atualizar agora interrompe esse trabalho. Continuar?'))) && updInstall(u, u.busy);
}

// ---------- boot ----------
(async () => {
  DATA = await (await fetch('/api/state')).json();
  stepStrip();
  const ord = DATA.prefs?.order || [], rank = id => (ord.indexOf(id) + 1) || 1e9;
  DATA.channels.sort((a, b) => rank(a.id) - rank(b.id));
  DATA.channels.forEach(railItem);
  await refresh();
  DATA.channels.forEach(railAvatar);
  // reopen the tabs of the last session; drop episodes whose folder is gone
  for (const k of [...OPEN]) {
    const [ch, slug] = k.split(':'), c = DATA.channels.find(c => c.id === ch);
    if (c && (slug === 'new' || anEp(slug) || c.episodes?.some(e => e.slug === slug))) stOf(k); else OPEN.delete(k);
  }
  keepOpen();
  for (const k in TP) if (!OPEN.has(k)) delete TP[k];
  store.set('ss.tabpg', TP);
  limits(DATA.limits);
  const want = location.hash.match(/ch=([\w]+)/)?.[1] || store.get('ss.cur', DATA.channels[0]?.id || 'entregas');
  const wantTab = location.hash.match(/tab=(\w+)/)?.[1] || store.get('ss.tab', 'episodes');
  const ch0 = isCh(want) || want in VIEWS ? want : DATA.channels[0]?.id || 'entregas', k0 = isCh(ch0) && keyOf(ch0);
  if (k0 && (wantTab === 'studio' || wantTab === 'editor') && !k0.endsWith(':_style')) { TP[k0] ||= { p: 'ov', ed: wantTab === 'editor' }; openTab(k0); }
  else show(ch0, 'episodes');
  window.setupCheck?.(true);  // something this PC needs is missing: the Configuração page opens by itself
  updCheck(true);
  SSE = new EventSource('/events');
  SSE.onmessage = m => {
    const e = JSON.parse(m.data);
    if (e.ev === 'export') return window.Simple?.onExport(e);
    if (!e.k) return;
    if (!isCh(e.k.split(':')[0])) return LATE.push(m);  // a channel made after this page loaded: replayed once /api/state lists it
    if (e.ev === 'episode' && S[e.old]) {  // adopted: move the new episode's state to its slug
      S[e.k]?.msgs.remove();
      S[e.k] = S[e.old]; delete S[e.old];
    }
    H[e.ev]?.(stOf(e.k), e);
    window.Simple?.onEvent(e);
  };
})();
