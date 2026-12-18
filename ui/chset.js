// "Ajustes" of one channel or brand: storage, AI, connectors (MCP servers) and extra skills from the store.
'use strict';
window.ChannelSettings = (() => {
  let ch = null;
  const d = () => $('#chset');
  async function json(r) { const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || 'O app não respondeu.'); return j; }
  const get = u => fetch(u).then(json);
  const send = (u, b) => post(u, { ch, ...b }).then(json);

  async function open(id) {
    ch = id;
    const c = DATA.channels.find(x => x.id === id);
    let dlg = d();
    if (!dlg) {
      dlg = document.createElement('dialog'); dlg.id = 'chset'; document.body.append(dlg);
      dlg.addEventListener('change', e => change(e.target));
      dlg.addEventListener('click', e => click(e.target));
      dlg.addEventListener('input', e => { if (e.target.matches('[name="storage-root"]')) previewStorage(e.target.form); });
      dlg.addEventListener('submit', e => { if (e.target.matches('.cs-storage')) { e.preventDefault(); moveStorage(e.target); } });
    }
    dlg.innerHTML = `<div class="dlg-head"><strong>Ajustes de ${esc(c?.name || '')}</strong><button class="ghost icon small" data-close aria-label="Fechar">✕</button></div>
      <div class="cs-body"><p class="none loading">Carregando…</p></div>`;
    if (!dlg.open) dlg.showModal();
    try {
      const [p, k, s, storage] = await Promise.all([get('/api/providers'), get('/api/connectors?ch=' + encodeURIComponent(id)), get('/api/store?ch=' + encodeURIComponent(id)), get('/api/storage')]);
      paint(p, k.connectors, s, storage);
    } catch (e) { dlg.querySelector('.cs-body').innerHTML = `<p class="cs-err">${esc(e.message)}</p>`; }
  }

  function cleanPath(value) { return value.trim().replace(/^"(.*)"$/, '$1'); }
  function parentPath(path) {
    const parent = path.replace(/[\\/]+$/, '').replace(/[\\/][^\\/]+$/, '');
    return /^[A-Za-z]:$/.test(parent) ? parent + '\\' : parent || '/';
  }
  function destination(root, id) {
    root = cleanPath(root);
    if (!root) return '';
    const sep = /^[A-Za-z]:|\\/.test(root) ? '\\' : '/';
    if (sep === '\\') root = root.replace(/\//g, '\\');
    return root.replace(/[\\/]+$/, '') + sep + id;
  }
  function previewStorage(form) {
    const dest = destination(form.elements['storage-root'].value, ch);
    form.querySelector('output').textContent = dest;
    form.querySelector('button').disabled = !dest || dest === form.dataset.path;
    return dest;
  }
  async function moveStorage(form) {
    const dest = previewStorage(form), root = cleanPath(form.elements['storage-root'].value);
    if (!dest || dest === form.dataset.path || !confirm(I18N.t('Mover o projeto e todos os seus arquivos para esta pasta?') + '\n\n' + dest)) return;
    const status = form.querySelector('[role="status"]');
    const controls = [...d().querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled)')];
    controls.forEach(el => el.disabled = true);
    const preventClose = e => e.preventDefault();
    d().addEventListener('cancel', preventClose);
    status.classList.remove('cs-err');
    status.textContent = I18N.t('Movendo arquivos do projeto…');
    try {
      await send('/api/channel_storage', { root });
      location.reload();
    } catch (e) {
      status.textContent = e.message;
      status.classList.add('cs-err');
      controls.forEach(el => el.disabled = false);
      d().removeEventListener('cancel', preventClose);
    }
  }
  function storageSection(storage) {
    const path = storage.channels[ch];
    if (!path) return '';
    return `<section><h3>Armazenamento de vídeos</h3>
      <p class="cs-note">Pasta atual do projeto</p><code class="cs-path">${esc(path)}</code>
      <p class="cs-note">Escolha uma pasta base. O projeto inteiro, incluindo os vídeos já gerados, será movido para uma subpasta com o nome abaixo.</p>
      <form class="cs-storage" data-path="${esc(path)}">
        <label class="cs-note" for="cs-storage-root">Nova pasta base</label>
        <input type="text" id="cs-storage-root" name="storage-root" value="${esc(parentPath(path))}" autocomplete="off" spellcheck="false" required>
        <span class="cs-note">Pasta de destino</span><output class="cs-path">${esc(path)}</output>
        <div class="cs-row"><button type="submit" class="small" disabled>Mover projeto</button></div><p class="cs-note" role="status"></p>
      </form></section>`;
  }
  function paint(p, conns, store, storage) {
    const mine = p.channels[ch] || { provider: 'claude' }, P = p.providers[mine.provider];
    const models = P.models.filter(m => mine.provider !== 'claude');
    d().querySelector('.cs-body').innerHTML = `${storageSection(storage)}
      <section><h3>Inteligência artificial</h3>
        <p class="cs-note">Serviço padrão para as novas conversas do canal. Claude e ChatGPT (Codex) usam suas assinaturas. Os demais usam a chave de cada serviço, colocada em Configuração.</p>
        <div class="cs-row"><select data-cs="provider" aria-label="Serviço de IA">${Object.entries(p.providers).map(([id, x]) =>
          `<option value="${id}" ${id === mine.provider ? 'selected' : ''}>${esc(x.label)}${x.experimental ? ' (experimental)' : ''}</option>`).join('')}</select>
          ${models.length ? `<select data-cs="model" aria-label="Modelo">${models.map(m => `<option ${m === mine.model ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select>` : ''}</div>
        ${P.key && !P.key_set ? `<p class="cs-warn">Falta a chave ${esc(P.key)}. Sem ela, a conversa não começa.</p>` : ''}
        ${P.experimental ? '<p class="cs-note">Experimental: ferramentas e permissões podem falhar em alguns passos.</p>' : ''}</section>
      <section><h3>Conectores</h3>
        <p class="cs-note">Dão ao Claude acesso a outros programas. Cada um ligado deixa a conversa um pouco mais lenta e cara: ligue só o que usa.</p>
        ${Object.entries(conns).map(([id, x]) => `<label class="cs-item"><input type="checkbox" data-conn="${id}" ${x.on ? 'checked' : ''}>
          <span><strong>${esc(x.label)}</strong><small>Precisa de ${esc(x.needs)}${x.key ? `, chave ${esc(x.key)}${x.key_set ? '' : ' (não colocada)'}` : ''}</small></span></label>`).join('')}</section>
      <section><h3>Skills extras</h3>
        <p class="cs-note">Receitas que ensinam o Claude a fazer tipos de vídeo. Vêm de projetos abertos, numa versão fixa que conferimos.</p>
        ${store.catalog.map(x => { const on = store.installed[x.id]; return `<div class="cs-item">
          <span><strong>${esc(x.name)}</strong><small>${esc(x.why)}</small><small class="cs-lic">${esc(x.license)}, ${esc(x.repo)}${x.needs?.length ? `. Precisa de ${esc(x.needs.join(', '))}` : ''}</small></span>
          <button class="small${on ? ' ghost' : ''}" data-skill="${x.id}" data-on="${on ? 1 : 0}">${on ? 'Remover' : 'Instalar'}</button></div>`; }).join('')}</section>`;
  }

  const reload = () => open(ch);
  const fail = msg => d().querySelector('.cs-body').insertAdjacentHTML('afterbegin', `<p class="cs-err" role="alert">${esc(msg)}</p>`);
  async function change(el) {
    try {
      if (el.dataset.cs === 'provider') await send('/api/provider', { provider: el.value });
      else if (el.dataset.cs === 'model') await send('/api/provider', { provider: d().querySelector('[data-cs=provider]').value, model: el.value });
      else if (el.dataset.conn) await send('/api/connectors', { id: el.dataset.conn, on: el.checked });
      else return;
      if (el.dataset.cs) await reload();
    } catch (e) { await reload(); fail(e.message); }
  }
  async function click(el) {
    if (el.closest('[data-close]')) return d().close();
    const b = el.closest('[data-skill]');
    if (!b) return;
    b.disabled = true; b.textContent = b.dataset.on === '1' ? 'Removendo…' : 'Instalando…';
    try { await send(b.dataset.on === '1' ? '/api/store_remove' : '/api/store_install', { id: b.dataset.skill }); }
    catch (e) { await reload(); return fail(e.message); }
    await reload();
  }
  return { open };
})();
