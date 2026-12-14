// One page draws a project at any time t: live in the app (iframe, postMessage) and frame by frame in the export
// (render.py drives init/show through Playwright). Contract: init(project, opts) -> Promise, show(t) -> Promise.
"use strict";
(() => {
  const stage = document.getElementById("stage");
  const XF = 0.35;  // crossfade between visual clips, s
  let P = null, O = {}, layers = [], blocks = [], sounds = [], caps = null, safe = null;
  let now = 0, playing = false, clock = null, lastPost = 0, raf = 0;

  // ---------- colours ----------
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const lum = (hex) => { const [r, g, b] = rgb(hex).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const mix = (hex, to, k) => "#" + rgb(hex).map((v, i) => Math.round(v + (rgb(to)[i] - v) * k).toString(16).padStart(2, "0")).join("");
  const alpha = (hex, a) => `rgba(${rgb(hex).join(",")},${a})`;

  function palette(brand) {
    const cs = brand.colors || [];
    const accent = cs[0] || "#F28C28";
    const byLum = [...cs].sort((a, b) => lum(a) - lum(b));
    const dark = byLum.find((c) => lum(c) < 0.08) || "#16181D", light = [...byLum].reverse().find((c) => lum(c) > 0.7) || "#FFFFFF";
    return { "--accent": accent, "--dark": dark, "--light": light, "--dark-a": alpha(dark, 0.78),
      "--on-accent": lum(accent) > 0.45 ? dark : "#FFFFFF",
      "--accent-l": lum(accent) < 0.25 ? mix(accent, "#FFFFFF", 0.45) : accent,  // readable on dark
      "--accent-d": lum(accent) > 0.4 ? mix(accent, "#000000", 0.25) : accent }; // readable on light
  }

  const media = (src) => (O.base || "") + String(src).split("/").map(encodeURIComponent).join("/");

  // ---------- build ----------
  function fitStage() {
    if (O.export) return;
    const [W, H] = P.size, s = Math.min(innerWidth / W, innerHeight / H);
    stage.style.transform = `translate(${(innerWidth - W * s) / 2}px, ${(innerHeight - H * s) / 2}px) scale(${s})`;
  }

  // an edit rebuilds the stage, but a photo, video or song already loaded is used again: no blank frame, no reload
  let pool = new Map();  // "type|url" -> [elements of the last build]
  const reuse = (type, url) => pool.get(type + "|" + url)?.pop();
  function visual(c) {
    let el;
    if (c.type === "image") { const u = media(c.src); el = reuse("image", u); if (!el) { el = new Image(); el.src = u; el.alt = ""; el.decoding = "sync"; } }
    else if (c.type === "video") {
      const u = (O.proxy && O.proxy[c.id]) || media(c.src);
      el = reuse("video", u);
      if (!el) { el = document.createElement("video"); el.src = u; el.muted = true; el.playsInline = true; el.preload = "auto"; }
    } else {
      // a scene is Claude's own HTML: sandboxed, so its script can never reach the app's API or page
      el = document.createElement("iframe"); el.setAttribute("sandbox", "allow-scripts");
      el.src = media(c.src); el.setAttribute("scrolling", "no");
    }
    el.className = "layer" + (c.fit === "contain" ? " contain" : "");
    return el;
  }

  function guides() {
    const [W, H] = P.size, s = P.safe;
    const boxes = [[0, 0, W, s.t], [0, H - s.b, W, s.b], [0, s.t, s.l, H - s.t - s.b],
      [W - s.r, s.t, s.r, Math.max(0, s.ry - s.t)], [W - s.rb, Math.max(s.t, s.ry), s.rb, H - s.b - Math.max(s.t, s.ry)]];
    for (const [x, y, w, hh] of boxes) {
      if (w <= 0 || hh <= 0) continue;
      const g = document.createElement("div"); g.className = "guide";
      Object.assign(g.style, { left: x + "px", top: y + "px", width: w + "px", height: hh + "px" });
      stage.append(g);
    }
  }

  async function ready(el, c) {
    if (c.type === "image") { try { await el.decode(); } catch (e) { /* a broken image draws nothing */ } return; }
    if (c.type === "video") {
      if (el.readyState >= 2) return;
      await new Promise((ok) => { el.addEventListener("loadeddata", ok, { once: true }); el.addEventListener("error", ok, { once: true }); setTimeout(ok, 15000); });
      return;
    }
    // scene: an HTML page with init/show, driven through ui/player/scene.js
    await new Promise((ok) => { el.addEventListener("load", ok, { once: true }); setTimeout(ok, 15000); });
    await scene(el, "init", c.data || {});
  }

  let sceneSeq = 0;
  const sceneWaits = new Map();
  function scene(el, cmd, arg) {
    const id = ++sceneSeq;
    return new Promise((ok) => {
      const done = () => { sceneWaits.delete(id); ok(); };
      sceneWaits.set(id, { win: el.contentWindow, done });
      setTimeout(done, 15000);  // a broken scene draws nothing, but never stops the player or the export
      el.contentWindow.postMessage({ scene: id, cmd, arg }, "*");
    });
  }

  // the same two rules as project.playable(): a hidden track hides its clips, a muted track silences them
  function playable(p) {
    p = JSON.parse(JSON.stringify(p));
    for (const t of p.tracks) for (const c of t.clips) {
      if (t.hidden) c.hidden = true;
      if (t.muted && (c.type === "audio" || c.type === "video")) c.volume = 0;
    }
    return p;
  }

  async function init(project, opts = {}) {
    pool = new Map();
    for (const { c, el } of new Map([...layers, ...sounds].map((l) => [l.el, l])).values()) {  // a video with sound is in both lists: pool it once
      if (c.type === "scene") continue;  // a moved iframe reloads anyway
      const k = (c.type === "audio" ? "audio" : c.type) + "|" + el.getAttribute("src");
      if (!pool.has(k)) pool.set(k, []);
      pool.get(k).push(el);
    }
    P = playable(project); O = opts; layers = []; blocks = []; sounds = []; caps = null;
    stage.innerHTML = "";
    document.body.className = O.export ? "" : "live";
    const [W, H] = P.size, u = Math.min(W, H) / 1080;
    P.u = u; P.media = media;
    Object.assign(stage.style, { width: W + "px", height: H + "px" });
    stage.style.setProperty("--u", u);
    stage.style.setProperty("--font", `"${P.brand.font || "Montserrat"}"`);
    for (const [k, v] of Object.entries(palette(P.brand))) stage.style.setProperty(k, v);

    for (const t of P.tracks) for (const c of t.clips) {
      if (c.hidden) continue;
      if (["image", "video", "scene"].includes(c.type)) {
        const el = visual(c); stage.append(el); layers.push({ c, el });
        if (c.type === "video" && (c.volume ?? 0) > 0 && !O.export) sounds.push({ c, el });  // a video clip is mute unless it says so (render.py too)
      } else if (c.type === "audio" && c.src && !O.export) {
        const u = media(c.src), el = reuse("audio", u) || new Audio(u); el.preload = "auto"; sounds.push({ c, el });
      }
    }
    const overlays = P.tracks.flatMap((t) => t.clips).filter((c) => !c.hidden && (c.type === "block" || c.type === "text"));
    if (overlays.length || P.captions) { const s = document.createElement("div"); s.className = "scrim"; stage.append(s); }

    const S = P.safe;
    safe = document.createElement("div"); safe.className = "safe";
    Object.assign(safe.style, { left: S.l + "px", top: S.t + "px", width: W - S.l - Math.max(S.r, S.rb) + "px", height: H - S.t - S.b + "px" });
    stage.append(safe);
    for (const c of overlays) {
      const kind = c.type === "text" ? "text" : c.block;
      const api = Blocks[kind].build(c, P);
      if (c.y == null) api.el.classList.add(c.pos || DEFAULT_POS[kind]);
      if (c.color) api.el.style.setProperty("--accent", c.color);
      if (c.align && c.type === "text") api.el.style.textAlign = c.align;
      api.el.dataset.id = c.id;
      api.el.addEventListener("click", (e) => { e.stopPropagation(); post({ ev: "pick", id: c.id }); });
      if (!O.export) drag(api.el, c);
      safe.append(api.el); blocks.push({ c, api });
    }
    if (P.captions && P.captions.style !== "none" && P.captions.words.length) caps = captions(P.captions);
    guides();
    fitStage();

    await document.fonts.ready;
    for (const b of blocks) b.api.fitText();
    if (caps) caps.fitText();
    await Promise.all(layers.map((l) => ready(l.el, l.c)));
    window.duration = P.duration;
    await show(0);
    window.ready = true;
  }

  // ---------- captions: word groups, the spoken word lit ----------
  function captions(cap) {
    const groups = [];
    let g = [];
    for (const w of cap.words) {
      const prev = g[g.length - 1];
      if (g.length && (g.length >= 3 || w.t0 - prev.t1 > 0.35 || /[.!?,;:]$/.test(prev.w))) { groups.push(g); g = []; }
      g.push(w);
    }
    if (g.length) groups.push(g);
    const box = document.createElement("div"); box.className = "caps shadow";
    box.style.top = (P.size[1] - P.safe.t - P.safe.b) * 0.62 + "px";
    safe.append(box);
    let shown = -1, spans = [];
    return {
      fitText() { box.style.fontSize = 76 * P.u + "px"; },
      frame(t) {
        const i = groups.findIndex((gr) => t >= gr[0].t0 && t < gr[gr.length - 1].t1 + 0.12);
        if (i !== shown) {
          box.innerHTML = ""; spans = [];
          if (i >= 0) for (const w of groups[i]) { const s = document.createElement("span"); s.className = "w"; s.textContent = w.w; box.append(s); spans.push(s); }
          shown = i;
        }
        if (i < 0) return;
        const gr = groups[i], k = Ease.back(Ease.span(t, gr[0].t0, 0.18));
        box.style.transform = cap.style === "pop" ? `scale(${0.85 + 0.15 * k})` : "";
        gr.forEach((w, j) => spans[j].classList.toggle("on", t >= w.t0 && t < w.t1 + 0.05));
      },
    };
  }

  // ---------- one frame ----------
  function move(c, k) {
    const e = Ease.inOut(k);
    switch (c.move) {
      case "zoom-in": return `scale(${1 + 0.12 * e})`;
      case "zoom-out": return `scale(${1.12 - 0.12 * e})`;
      case "pan-left": return `scale(1.12) translateX(${3.5 - 7 * e}%)`;
      case "pan-right": return `scale(1.12) translateX(${-3.5 + 7 * e}%)`;
      case "pan-up": return `scale(1.12) translateY(${3 - 6 * e}%)`;
      default: return "";
    }
  }

  function seek(el, to) {
    if (Math.abs(el.currentTime - to) < 0.5 / (P.fps || 30)) return null;
    // seeked fires before the frame is on screen; wait for the frame itself when the browser can tell us
    return new Promise((ok) => {
      const shown = () => { if (el.requestVideoFrameCallback) { el.requestVideoFrameCallback(() => ok()); setTimeout(ok, 500); } else ok(); };
      el.addEventListener("seeked", shown, { once: true }); setTimeout(ok, 3000); el.currentTime = to;
    });
  }

  async function show(t) {
    if (!P) return;
    now = t;
    const waits = [];
    for (const { c, el } of layers) {
      const lt = t - c.at, on = lt >= 0 && lt < c.dur + XF;
      el.style.opacity = on ? (c.at > 0 ? Ease.inOut(lt / XF) : 1) : 0;
      el.style.visibility = on ? "visible" : "hidden";
      if (!on) { if (c.type === "video" && !el.paused) el.pause(); continue; }
      el.style.transform = move(c, Math.min(1, lt / c.dur));
      if (c.type === "video" && (O.export || !playing)) {
        const from = O.proxy && O.proxy[c.id] ? 0 : (c.in || 0);  // a proxy starts at the clip's in point
        const w = seek(el, from + Math.min(lt, c.dur)); if (w) waits.push(w);
      } else if (c.type === "video" && el.paused) {  // playing: a clip that just came on starts at its own time
        el.currentTime = (O.proxy && O.proxy[c.id] ? 0 : (c.in || 0)) + Math.min(lt, c.dur);
        el.play().catch(() => {});
      } else if (c.type === "scene" && el.contentWindow) {
        waits.push(scene(el, "show", Math.min(lt, c.dur)));
      }
    }
    for (const { c, api } of blocks) {
      const lt = t - c.at, on = lt >= 0 && lt < c.dur;
      api.el.style.display = on ? "" : "none";
      if (on) { place(api.el, c.y); api.frame(lt, c.dur); }
    }
    if (caps) caps.frame(t);
    if (O.export) {
      await Promise.all(waits);
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    }
  }

  // ---------- free position: y from 0 (touching the top of the safe area) to 1 (touching its bottom) ----------
  function place(el, y) {
    if (y == null) return;
    el.style.top = y * Math.max(0, safe.clientHeight - el.offsetHeight) + "px";
  }

  // drag a text or block up and down on the picture; the app saves y when the pointer lets go
  function drag(el, c) {
    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault(); e.stopPropagation();
      post({ ev: "pick", id: c.id });
      const k = P.size[1] / stage.getBoundingClientRect().height;  // screen px to stage px
      const room = Math.max(1, safe.clientHeight - el.offsetHeight), p0 = e.clientY;
      const y0 = (el.getBoundingClientRect().top - safe.getBoundingClientRect().top) * k;  // where it shows, transform included
      let y = c.y, moved = false;
      el.setPointerCapture(e.pointerId);
      const mv = (ev) => {
        y = Math.max(0, Math.min(1, (y0 + (ev.clientY - p0) * k) / room));
        if (!moved && Math.abs(ev.clientY - p0) < 3) return;
        moved = true;
        el.classList.remove("top", "middle", "bottom");
        place(el, y);
      };
      const up = () => {
        el.removeEventListener("pointermove", mv); el.removeEventListener("pointerup", up); el.removeEventListener("pointercancel", up);
        if (moved) { c.y = y; post({ ev: "move", id: c.id, y: Math.round(y * 1000) / 1000 }); }
      };
      el.addEventListener("pointermove", mv); el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
    });
  }

  // ---------- live playback ----------
  function fade(c, lt) {
    const [a, b] = c.fade || [0, 0];
    const k = Math.min(a ? lt / a : 1, b ? (c.dur - lt) / b : 1);
    return Math.max(0, Math.min(1, k)) * Math.min(1, c.volume ?? (c.type === "video" ? 0 : 1));
  }

  function syncSounds(t) {
    for (const { c, el } of sounds) {
      const lt = t - c.at, on = playing && lt >= 0 && lt < c.dur;
      if (!on) { if (!el.paused) el.pause(); continue; }
      const want = (c.in || 0) + lt;
      if (c.type === "video") el.muted = false;
      el.volume = fade(c, lt);
      if (Math.abs(el.currentTime - want) > 0.25) el.currentTime = want;
      if (el.paused) el.play().catch(() => {});
    }
  }

  function tick() {
    if (!playing) return;
    const t = clock.t0 + (performance.now() - clock.n0) / 1000;
    if (t >= P.duration) { pause(); show(P.duration); post({ ev: "time", t: P.duration, playing: false }); return; }
    show(t); syncSounds(t);
    if (performance.now() - lastPost > 60) { lastPost = performance.now(); post({ ev: "time", t, playing: true }); }
    raf = requestAnimationFrame(tick);
  }

  function play() {
    if (!P || playing) return;
    if (now >= P.duration - 0.05) now = 0;
    playing = true; clock = { t0: now, n0: performance.now() };
    for (const { c, el } of layers) if (c.type === "video") el.play().catch(() => {});
    cancelAnimationFrame(raf); raf = requestAnimationFrame(tick);  // one loop only: a seek while playing pauses and plays in one task
  }

  function pause() {
    playing = false; cancelAnimationFrame(raf);
    for (const { el } of [...sounds, ...layers]) if (el.pause) el.pause();
    show(now);
  }

  function select(id) {
    for (const b of blocks) b.api.el.classList.toggle("sel", b.c.id === id);
  }

  function post(m) { if (window.parent !== window) window.parent.postMessage(m, location.origin); }

  // only the app page that holds this iframe may drive it; its commands run one after another, so two quick edits never
  // build the stage at once and a seek sent during a load lands after it
  let queue = Promise.resolve();
  addEventListener("message", (e) => {
    const w = e.data && sceneWaits.get(e.data.sceneDone);
    if (w) { if (e.source === w.win) w.done(); return; }  // a scene's answer: never queued, a load may be waiting on it
    if (e.source !== window.parent || e.origin !== location.origin) return;
    const m = e.data || {};
    queue = queue.then(() => command(m)).catch((err) => console.error(err));
  });
  async function command(m) {
    if (m.cmd === "load") {
      const was = now, wasPlaying = playing;
      pause();
      await init(m.project, { base: m.base });
      await show(Math.min(was, P.duration));
      if (m.select) select(m.select);
      post({ ev: "loaded", duration: P.duration });
      if (wasPlaying && m.keepPlaying) play();
    } else if (m.cmd === "seek") { const p = playing; if (p) pause(); await show(Math.max(0, Math.min(m.t, P ? P.duration : 0))); if (p) play(); }
    else if (m.cmd === "play") play();
    else if (m.cmd === "pause") pause();
    else if (m.cmd === "select") select(m.id);
    else if (m.cmd === "guides") document.body.classList.toggle("guides", !!m.on);
  }
  stage.addEventListener("click", () => post({ ev: "pick", id: null }));
  addEventListener("resize", () => P && fitStage());

  Object.assign(window, { init, show, play, pause, ready: false });
  post({ ev: "hello" });
})();
