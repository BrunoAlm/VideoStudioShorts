// The brand form's "Buscar" (the browser half of brandscan.py): reads the site and/or Instagram through /api/brand_scan,
// fills the form, marks every field "achado" or "preencha" and says in one message what it found. The owner checks the
// rest before saving. The form is simple.js's kit form: fields name, about, handle, whatsapp, c0-c2, font, logo, link, link_ig.
'use strict';
window.BrandScan = (() => {
  const tr = t => window.I18N?.t?.(t) ?? t;
  const NAME = { name: 'nome', about: 'o que faz', handle: 'Instagram', whatsapp: 'WhatsApp', colors: 'cores', font: 'letra', logo: 'logo' };

  function fieldOf(f, name) {  // the .sm-field that holds a found key, or null for keys the form has no field for (site, font_found)
    const el = name === 'colors' ? f.querySelector('.sm-colors') : name === 'font' ? f.querySelector('.sm-fonts')
      : name === 'logo' ? f.querySelector('.sm-file') : NAME[name] ? f.elements[name] : null;
    return el?.closest('.sm-field') || null;
  }

  function mark(f, name, cls, word) {  // the label shows " · achado" / " · preencha" (CSS ::after reads data-mark)
    const x = fieldOf(f, name); x.classList.add(cls);
    const h = x.querySelector(':scope > span, :scope > legend'); if (h) h.dataset.mark = tr(word);
  }

  async function fill(f, g) {  // the found values into the form; returns the logo as a File, or null
    for (const n of ['name', 'about', 'handle', 'whatsapp']) if (g[n]) f.elements[n].value = g[n];
    (g.colors || []).forEach((c, i) => { if (c) f.elements['c' + i].value = c; });
    if (g.font) f.querySelector(`[name=font][value="${CSS.escape(g.font)}"]`).checked = true;
    f.dataset.site = g.site || '';
    if (!g.logo) return null;
    f.querySelector('.sm-file-n').textContent = 'Logo achado no ' + (g.logo.from === 'instagram' ? 'Instagram' : 'site');
    const type = g.logo.data.slice(5, g.logo.data.indexOf(';'));
    return new File([await (await fetch(g.logo.data)).blob()], 'logo.' + g.logo.ext, { type });
  }

  function message(g, got, miss, j) {
    const names = ns => ns.map(n => tr(NAME[n])).join(', ');
    return (j.failed?.length ? `Não consegui abrir ${j.failed.join(', ')}. ` : '') + (got.length ? `Achei: ${names(got)}.` : 'Não achei nada nessa página.')
      + (miss.length ? ` Falta: ${names(miss)}. Preencha abaixo.` : '')
      + (j.from.join() === 'instagram' && miss.length > 2 ? ' O Instagram esconde quase tudo de quem não está logado: com o site da empresa o app acha mais.' : '')
      + (g.font_found && g.font_found !== g.font ? ` A página usa a letra ${g.font_found}; escolhi a mais parecida.` : '')
      + ' Confira antes de salvar.';
  }

  // call: simple.js's POST helper (throws the server's message). changed(file, dataUrl): after each page read, its logo or null.
  function attach(f, { call, changed }) {
    const inputs = [f.elements.link, f.elements.link_ig], msg = f.querySelector('.sm-scan-msg'), btn = f.querySelector('.sm-scan-b');
    const scan = async () => {
      const urls = inputs.map(x => x.value.trim()).filter(Boolean);
      if (!urls.length) return inputs[0].focus();
      btn.disabled = true; msg.textContent = urls.length > 1 ? 'Lendo as páginas…' : 'Lendo a página…'; msg.className = 'sm-scan-msg';
      f.querySelectorAll('.sm-got, .sm-miss').forEach(x => x.classList.remove('sm-got', 'sm-miss'));
      try {
        const j = await call('/api/brand_scan', { urls }), g = j.found;
        const logo = await fill(f, g);
        const got = Object.keys(g).filter(n => fieldOf(f, n)), miss = j.missing.filter(n => fieldOf(f, n));
        got.forEach(n => mark(f, n, 'sm-got', 'achado')); miss.forEach(n => mark(f, n, 'sm-miss', 'preencha'));
        msg.textContent = message(g, got, miss, j);
        changed(logo, g.logo?.data || null);
      } catch (x) { msg.textContent = x.message; msg.classList.add('bad'); }
      btn.disabled = false;
    };
    btn.onclick = scan;
    for (const x of inputs) x.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); scan(); } };
  }

  return { attach };
})();
