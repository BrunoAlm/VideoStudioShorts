// Pen and arrow strokes over a picture: how both editors draw a note. A stroke is {kind: 'pen' | 'arrow', pts: [[x, y], ...]}
// with x and y from 0 to 1 of the picture, so one drawing fits the screen, the saved frame and any size between.
window.Sketch = {
  paint(g, w, h, lw, list) {
    g.clearRect(0, 0, w, h);
    g.strokeStyle = g.fillStyle = '#ff3b30'; g.lineWidth = lw; g.lineCap = g.lineJoin = 'round';
    for (const s of list) {
      const p = s.pts.map(([x, y]) => [x * w, y * h]);
      if (p.length < 2) continue;
      g.beginPath(); g.moveTo(...p[0]); p.slice(1).forEach(q => g.lineTo(...q)); g.stroke();
      if (s.kind === 'arrow') {
        const [x0, y0] = p[0], [x1, y1] = p[p.length - 1], a = Math.atan2(y1 - y0, x1 - x0), L = lw * 4;
        g.beginPath(); g.moveTo(x1, y1);
        g.lineTo(x1 - L * Math.cos(a - 0.5), y1 - L * Math.sin(a - 0.5)); g.lineTo(x1 - L * Math.cos(a + 0.5), y1 - L * Math.sin(a + 0.5)); g.fill();
      }
    }
  },
  // a PNG data URL of the strokes alone, w x h, for the server to lay over the frame
  url(w, h, list) {
    const c = Object.assign(document.createElement('canvas'), { width: w, height: h });
    this.paint(c.getContext('2d'), w, h, Math.max(4, w / 160), list);
    return c.toDataURL('image/png');
  },
};
