// Проверка подписей позиционных обозначений: ищет подписи, пересекающие линии и окружности схемы или друг друга.
// Запуск: открыть http://localhost:8765/frontend/index.html, вставить файл в консоль браузера (вернёт {} если пересечений нет).
// Перебирает все серии из library/series.json, ставит на поле все их ячейки и меняет состояние страницы (проект в localStorage перезаписывается).
(async () => {
  const w = ms => new Promise(r => setTimeout(r, ms));
  function segRect(x1, y1, x2, y2, r) {
    const inside = (x, y) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
    if (inside(x1, y1) || inside(x2, y2)) return true;
    const edges = [[r.left, r.top, r.right, r.top], [r.right, r.top, r.right, r.bottom], [r.right, r.bottom, r.left, r.bottom], [r.left, r.bottom, r.left, r.top]];
    const cross = (ax, ay, bx, by, cx, cy, dx, dy) => {
      const d = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx);
      if (!d) return false;
      const t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / d;
      const u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / d;
      return t >= 0 && t <= 1 && u >= 0 && u <= 1;
    };
    return edges.some(e => cross(x1, y1, x2, y2, e[0], e[1], e[2], e[3]));
  }
  function pt(el, x, y) { const m = el.getScreenCTM(); return [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]; }
  const result = {};
  const series = await (await fetch('../library/series.json')).json();
  const done = new Set();
  for (const s of series.series) {
    for (const v of s.variants) {
      if (!v.folder || done.has(v.folder)) continue;
      done.add(v.folder);
      const cj = await (await fetch('../library/cells/' + v.folder + '/cells.json')).json();
      state = freshState();
      state.series = { series: s.id, seriesTitle: s.title, voltage: s.voltage, variant: v.id, variantTitle: v.title, folder: v.folder };
      state.cells = cj.cells.map(c => ({ code: c.code }));
      state.split = null; selIdx = -1; svgCache = {}; cellsCache = {};
      renderField(); await w(900);
      const tiles = [...document.querySelectorAll('.tile')];
      tiles.forEach((tile, i) => {
        const bad = [];
        const svg = tile.querySelector('svg');
        if (!svg) return;
        const shapes = [...svg.querySelectorAll('line,polyline,polygon,circle')].filter(e => !e.closest('.bus'));
        [...tile.querySelectorAll('.tag')].forEach(tag => {
          const r = tag.getBoundingClientRect();
          const rr = { left: r.left - 1, right: r.right + 1, top: r.top, bottom: r.bottom };
          let hit = 0;
          shapes.forEach(el => {
            if (el.tagName === 'line') {
              const a = pt(el, +el.getAttribute('x1'), +el.getAttribute('y1')), b = pt(el, +el.getAttribute('x2'), +el.getAttribute('y2'));
              if (segRect(a[0], a[1], b[0], b[1], rr)) hit++;
            } else if (el.tagName === 'circle') {
              const m = el.getScreenCTM(), cx = +el.getAttribute('cx'), cy = +el.getAttribute('cy'), rad = +el.getAttribute('r');
              const c = pt(el, cx, cy), R = rad * m.a;
              const dx = Math.max(rr.left - c[0], 0, c[0] - rr.right), dy = Math.max(rr.top - c[1], 0, c[1] - rr.bottom);
              const dist = Math.hypot(dx, dy);
              const farx = Math.max(Math.abs(c[0] - rr.left), Math.abs(c[0] - rr.right)), fary = Math.max(Math.abs(c[1] - rr.top), Math.abs(c[1] - rr.bottom));
              if (dist <= R && Math.hypot(farx, fary) >= R) hit++;
            } else {
              const pts = el.getAttribute('points').trim().split(/\s+/).map(p => p.split(',').map(Number));
              if (el.tagName === 'polygon') pts.push(pts[0]);
              for (let k = 0; k < pts.length - 1; k++) {
                const a = pt(el, pts[k][0], pts[k][1]), b = pt(el, pts[k + 1][0], pts[k + 1][1]);
                if (segRect(a[0], a[1], b[0], b[1], rr)) { hit++; break; }
              }
            }
          });
          if (hit) bad.push(tag.textContent);
        });
        // label vs label
        const tg = [...tile.querySelectorAll('.tag')];
        for (let a = 0; a < tg.length; a++) for (let b = a + 1; b < tg.length; b++) {
          const p = tg[a].getBoundingClientRect(), q = tg[b].getBoundingClientRect();
          if (p.left < q.right && p.right > q.left && p.top < q.bottom && p.bottom > q.top) bad.push(tg[a].textContent + '~' + tg[b].textContent);
        }
        if (bad.length) result[v.folder + '/' + state.cells[i].code] = bad;
      });
    }
  }
  return result;
})()
