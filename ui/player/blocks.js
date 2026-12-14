// Built-in animated blocks. Each block builds its DOM once (build) and sets every style from its local time lt
// (frame). Nothing reads the clock, so a frame at t is the same in the preview and the export.
"use strict";
const Ease = {
  clamp: (x) => Math.min(1, Math.max(0, x)),
  out: (x) => 1 - Math.pow(1 - Ease.clamp(x), 3),
  inOut: (x) => { x = Ease.clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; },
  back: (x) => { x = Ease.clamp(x); const c = 1.70158, d = c + 1; return 1 + d * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); },
  // 0 before a, 1 after a + d
  span: (t, a, d) => Ease.clamp((t - a) / d),
};

const SVG = {
  arrow: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
};

function h(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
}

// Text as word spans; *word* marks a highlight in the brand colour. Text is escaped: it comes from a project file.
function words(text, into) {
  const parts = String(text || "").split(/(\*[^*]+\*)/);
  const out = [];
  for (const p of parts) {
    if (!p) continue;
    const hl = /^\*[^*]+\*$/.test(p);
    for (const w of (hl ? p.slice(1, -1) : p).split(/(\s+)/)) {
      if (!w) continue;
      if (/^\s+$/.test(w)) { into.appendChild(document.createTextNode(" ")); continue; }
      const s = h("span", "w" + (hl ? " hl" : ""));
      s.textContent = w;
      into.appendChild(s); out.push(s);
    }
  }
  return out;
}

// Largest font size (px) from `start` down that keeps el within maxLines and its box width.
function fit(el, start, maxLines, lineHeight) {
  let size = start;
  for (let i = 0; i < 24; i++) {
    el.style.fontSize = size + "px";
    const lines = el.scrollHeight / (size * lineHeight);
    if (lines <= maxLines + 0.2 && el.scrollWidth <= el.clientWidth + 1) break;
    size *= 0.93;
  }
  return size;
}

// enter and leave: the block's own opacity and lift, shared by every block
function presence(lt, dur, enter = 0.35, leave = 0.3) {
  const a = Ease.out(lt / enter), b = Ease.clamp((dur - lt) / leave);
  return Math.min(a, b);
}

const Blocks = {
  hook: {
    build(c, P) {
      const el = h("div", "blk b-hook");
      const tx = h("div", "tx shadow"); el.append(tx);
      const ws = words(c.text, tx);
      const bar = h("div", "bar"); el.append(bar);
      return { el, fitText: () => fit(tx, 104 * P.u * (c.size || 1), 3, 1.04),
        frame(lt, dur) {
          ws.forEach((w, i) => {
            const k = Ease.back(Ease.span(lt, i * 0.07, 0.38));
            w.style.opacity = Ease.span(lt, i * 0.07, 0.15);
            w.style.transform = `translateY(${(1 - k) * 46 * P.u}px) scale(${0.72 + 0.28 * k})`;
          });
          bar.style.width = (Ease.out(Ease.span(lt, 0.25 + ws.length * 0.07, 0.5)) * 38) + "%";
          el.style.opacity = Ease.clamp((dur - lt) / 0.25);
        } };
    },
  },
  title: {
    build(c, P) {
      const el = h("div", "blk b-title");
      const card = h("div", "card shadow"); el.append(card);
      const tx = h("div", "tx"); card.append(tx); words(c.text, tx);
      if (c.sub) { const s = h("div", "sub"); s.textContent = c.sub; card.append(s); }
      return { el, fitText: () => { card.style.fontSize = fit(tx, 70 * P.u * (c.size || 1), 3, 1.1) + "px"; tx.style.fontSize = "1em"; },
        frame(lt, dur) {
          const p = presence(lt, dur, 0.45);
          el.style.opacity = p;
          card.style.transform = `translateY(${(1 - Ease.out(lt / 0.5)) * 60 * P.u}px)`;
        } };
    },
  },
  lower: {
    build(c, P) {
      const el = h("div", "blk b-lower");
      const row = h("div", "row"), bar = h("div", "bar"), box = h("div", "box"); row.append(bar, box); el.append(row);
      const tx = h("div", "tx"); box.append(tx); words(c.text, tx);
      let sub = null;
      if (c.sub) { sub = h("div", "sub"); sub.textContent = c.sub; box.append(sub); }
      return { el, fitText: () => { const s = fit(tx, 58 * P.u * (c.size || 1), 2, 1.1); if (sub) sub.style.fontSize = s * 0.62 + "px"; },
        frame(lt, dur) {
          el.style.opacity = presence(lt, dur, 0.2);
          bar.style.transform = `scaleY(${Ease.out(lt / 0.35)})`;
          const k = Ease.out(Ease.span(lt, 0.12, 0.5));
          box.style.clipPath = `inset(0 ${(1 - k) * 100}% 0 0 round ${22 * P.u}px)`;
          box.style.transform = `translateX(${(1 - k) * -40 * P.u}px)`;
        } };
    },
  },
  price: {
    build(c, P) {
      const el = h("div", "blk b-price");
      const card = h("div", "card"); el.append(card);
      const badge = h("div", "badge"); badge.textContent = c.sub || "Oferta"; card.append(badge);
      let tx = null;
      if (c.text) { tx = h("div", "tx"); words(c.text, tx); card.append(tx); }
      const was = h("div", "was"); was.textContent = c.was || ""; const strike = h("div", "strike"); was.append(strike);
      const now = h("div", "now"); now.textContent = c.now || "";
      if (c.was) card.append(was);
      card.append(now);
      return { el, fitText: () => {
          const s = (c.size || 1) * P.u;
          if (tx) fit(tx, 50 * s, 2, 1.15);
          was.style.fontSize = 54 * s + "px"; badge.style.fontSize = 34 * s + "px";
          fit(now, 150 * s, 1, 1);
        },
        frame(lt, dur) {
          el.style.opacity = presence(lt, dur, 0.25);
          card.style.transform = `scale(${0.82 + 0.18 * Ease.back(lt / 0.45)})`;
          strike.style.width = Ease.out(Ease.span(lt, 0.45, 0.3)) * 108 + "%";
          const k = Ease.back(Ease.span(lt, 0.7, 0.45));
          now.style.opacity = Ease.span(lt, 0.7, 0.12);
          now.style.transform = `scale(${0.5 + 0.5 * k})`;
          const b = Ease.back(Ease.span(lt, 1.0, 0.4));
          badge.style.transform = `rotate(${8 + Math.sin(lt * 3) * 2}deg) scale(${b})`;
        } };
    },
  },
  cta: {
    build(c, P) {
      const el = h("div", "blk b-cta");
      const pill = h("div", "pill"); const tx = h("span", "tx"); words(c.text, tx); pill.append(tx);
      pill.insertAdjacentHTML("beforeend", SVG.arrow); el.append(pill);
      const handle = c.sub || P.brand.handle;
      let hd = null;
      if (handle) { hd = h("div", "handle shadow"); hd.textContent = handle; el.append(hd); }
      return { el, fitText: () => { const s = fit(pill, 66 * P.u * (c.size || 1), 2, 1.1); if (hd) hd.style.fontSize = s * 0.62 + "px"; },
        frame(lt, dur) {
          el.style.opacity = presence(lt, dur, 0.2);
          const k = Ease.back(lt / 0.5), pulse = lt > 0.6 ? 1 + 0.035 * Math.sin((lt - 0.6) * Math.PI * 1.6) : 1;
          pill.style.transform = `translateY(${(1 - k) * 80 * P.u}px) scale(${pulse})`;
          const arrow = pill.querySelector("svg");
          arrow.style.transform = `translateX(${Math.max(0, Math.sin(lt * Math.PI * 1.6)) * 8 * P.u}px)`;
          if (hd) hd.style.opacity = Ease.span(lt, 0.35, 0.3);
        } };
    },
  },
  logo: {
    build(c, P) {
      const el = h("div", "blk b-logo");
      const ring = h("div", "ring"); el.append(ring);
      let main;
      if (P.brand.logo) { main = h("img"); main.src = P.media(P.brand.logo); main.alt = ""; }
      else { main = h("div", "tx shadow"); words(c.text || P.brand.name, main); }
      el.append(main);
      const subText = c.sub || P.brand.handle;
      let sub = null;
      if (subText) { sub = h("div", "sub shadow"); sub.textContent = subText; el.append(sub); }
      const R = 520 * P.u;
      return { el, fitText: () => {
          const s = c.size || 1;
          if (P.brand.logo) { main.style.maxWidth = 460 * P.u * s + "px"; main.style.maxHeight = 360 * P.u * s + "px"; }
          else fit(main, 110 * P.u * s, 2, 1.05);
          if (sub) sub.style.fontSize = 44 * P.u * s + "px";
          Object.assign(ring.style, { width: R + "px", height: R + "px", marginLeft: -R / 2 + "px", marginTop: -R / 2 + "px" });
        },
        frame(lt, dur) {
          el.style.opacity = Ease.clamp((dur - lt) / 0.3);
          main.style.opacity = Ease.span(lt, 0, 0.2);
          main.style.transform = `scale(${0.6 + 0.4 * Ease.back(lt / 0.55)})`;
          const r = Ease.out(Ease.span(lt, 0.1, 0.9));
          ring.style.transform = `scale(${0.4 + 1.2 * r})`; ring.style.opacity = (1 - r) * 0.9;
          if (sub) { sub.style.opacity = Ease.span(lt, 0.45, 0.3); sub.style.transform = `translateY(${(1 - Ease.out(Ease.span(lt, 0.45, 0.4))) * 24 * P.u}px)`; }
        } };
    },
  },
  list: {
    build(c, P) {
      const el = h("div", "blk b-list");
      let tx = null;
      if (c.text) { tx = h("div", "tx shadow"); words(c.text, tx); el.append(tx); }
      const items = (c.items || []).map((it) => {
        const row = h("div", "item"); const ck = h("span", "check", SVG.check); const s = h("span"); s.textContent = it;
        row.append(ck, s); el.append(row); return row;
      });
      return { el, fitText: () => {
          const s = (c.size || 1) * P.u;
          if (tx) fit(tx, 76 * s, 2, 1.1);
          items.forEach((r) => { r.style.fontSize = 46 * s + "px"; });
        },
        frame(lt, dur) {
          el.style.opacity = presence(lt, dur, 0.2);
          if (tx) tx.style.transform = `translateY(${(1 - Ease.out(lt / 0.4)) * 30 * P.u}px)`;
          items.forEach((r, i) => {
            const k = Ease.out(Ease.span(lt, 0.3 + i * 0.28, 0.4));
            r.style.opacity = k; r.style.transform = `translateX(${(1 - k) * -60 * P.u}px)`;
          });
        } };
    },
  },
  quote: {
    build(c, P) {
      const el = h("div", "blk b-quote");
      const mark = h("div", "mark"); mark.textContent = "“"; el.append(mark);
      const tx = h("div", "tx shadow"); words(c.text, tx); el.append(tx);
      let sub = null;
      if (c.sub) { sub = h("div", "sub shadow"); sub.textContent = "— " + c.sub; el.append(sub); }
      return { el, fitText: () => { const s = fit(tx, 66 * P.u * (c.size || 1), 5, 1.22); mark.style.fontSize = s * 3.2 + "px"; if (sub) sub.style.fontSize = s * 0.66 + "px"; },
        frame(lt, dur) {
          el.style.opacity = presence(lt, dur, 0.4);
          mark.style.transform = `scale(${Ease.back(lt / 0.5)})`;
          tx.style.transform = `translateY(${(1 - Ease.out(Ease.span(lt, 0.15, 0.5))) * 30 * P.u}px)`;
          if (sub) sub.style.opacity = Ease.span(lt, 0.7, 0.4);
        } };
    },
  },
  caption: {
    build(c, P) {
      const el = h("div", "blk b-caption");
      const tx = h("div", "tx shadow"); words(c.text, tx); el.append(tx);
      return { el, fitText: () => fit(tx, 58 * P.u * (c.size || 1), 3, 1.15),
        frame(lt, dur) { el.style.opacity = presence(lt, dur, 0.15, 0.15); } };
    },
  },
};
// plain text clips draw like a caption block
Blocks.text = Blocks.caption;

// where each block sits when the project does not say
const DEFAULT_POS = { hook: "top", title: "middle", lower: "bottom", price: "middle", cta: "bottom", logo: "middle", list: "middle", quote: "middle", caption: "bottom", text: "middle" };
