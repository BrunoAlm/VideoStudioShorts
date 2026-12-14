// Bridge for a brand video's HTML scene. The player runs scenes in a sandboxed iframe (own opaque origin, no access to
// the app), so it cannot call init/show directly: it posts {scene: id, cmd, arg} and waits for {sceneDone: id}.
// A scene loads this file by a script tag with src "/player/scene.js" and defines window.ready, init(data), show(t).
// No closing script tag in this file: a scene may inline it, and one would end its <script> early.
"use strict";
addEventListener("message", async (e) => {
  const m = e.data || {};
  if (e.source !== window.parent || !m.scene) return;
  for (let i = 0; i < 200 && !window.ready; i++) await new Promise((r) => setTimeout(r, 50));
  let error = null;
  try {
    if (m.cmd === "init" && window.init) await window.init(m.arg || {});
    else if (m.cmd === "show" && window.show) await window.show(+m.arg || 0);
  } catch (err) { error = String(err); }
  window.parent.postMessage({ sceneDone: m.scene, error }, "*");  // the parent's origin is not knowable from a sandbox; the reply carries no data
});
