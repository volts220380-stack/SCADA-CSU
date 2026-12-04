"use strict";

var BASE = "../library/";
var MAX_SCALE = 1.7, MIN_SCALE = 0.55, MIN_FIT = 10, GAP = 6;
var GROUP_ORDER = ["Вводные ячейки", "Отходящие линии", "Вводные и отходящие", "Ячейки ТН", "Секционные ячейки", "Заземление шин", "Ячейки ТСН", "Прочие"];
var FUNCS = [
  { id: "blocking", title: "Программная блокировка" },
  { id: "ozz", title: "ОЗЗ" },
  { id: "control", title: "Управление аппаратами" },
  { id: "thermo", title: "Термоконтроль" },
  { id: "ichr", title: "ИЧР" },
  { id: "pollution", title: "Контроль загрязнения опорных изоляторов" }
];

var $ = function (id) { return document.getElementById(id); };
var state = freshState();
var seriesData = null, cellsCache = {}, svgCache = {};
var selIdx = -1;
var openGroups = {};

function freshState() {
  return { format: 1, name: "Новый проект", voltage: "10", series: null, cells: [], split: null, functions: {}, showDesignations: true, stamp: {} };
}
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
function persist() { try { localStorage.setItem("project", JSON.stringify(state)); } catch (e) {} }
function restore() {
  try {
    var s = JSON.parse(localStorage.getItem("project"));
    if (s && Array.isArray(s.cells)) { state = Object.assign(freshState(), s); }
  } catch (e) {}
}
function say(text, bad) { var m = $("msg"); m.textContent = text || ""; m.style.color = bad ? "var(--danger)" : ""; }
function getJSON(url) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + " " + r.status); return r.json(); }); }

/* ---------- данные библиотеки ---------- */

function loadSeries() {
  if (seriesData) return Promise.resolve(seriesData);
  return getJSON(BASE + "series.json").then(function (d) { seriesData = d; return d; });
}
function loadCells(folder) {
  if (cellsCache[folder]) return Promise.resolve(cellsCache[folder]);
  return getJSON(BASE + "cells/" + folder + "/cells.json").then(function (d) { cellsCache[folder] = d; return d; });
}
function loadSvg(folder, file) {
  var key = folder + "/" + file;
  if (svgCache[key]) return Promise.resolve(svgCache[key]);
  return fetch(BASE + "cells/" + key).then(function (r) { return r.text(); }).then(function (t) {
    var vb = /viewBox="([^"]+)"/.exec(t)[1].split(/\s+/).map(Number);
    var info = { text: t, vbx: vb[0], vby: vb[1], vbw: vb[2], vbh: vb[3] };
    svgCache[key] = info;
    return info;
  });
}
function svgHtml(info, scale) {
  return info.text.replace("<svg ", '<svg width="' + Math.round(info.vbw * scale) + '" height="' + Math.round(info.vbh * scale) + '" ');
}
function cellMeta(code) {
  if (!state.series) return Promise.resolve(null);
  return loadCells(state.series.folder).then(function (d) {
    return d.cells.filter(function (c) { return c.code === code; })[0] || null;
  });
}

/* ---------- палитра ---------- */

function renderPalette() {
  var pal = $("pal");
  if (!state.series) { pal.innerHTML = '<h3>Ячейки</h3><p class="hint">Выберите серию ячеек.</p>'; return; }
  loadCells(state.series.folder).then(function (d) {
    var groups = {};
    d.cells.forEach(function (c) { var g = c.group || "Прочие"; (groups[g] = groups[g] || []).push(c); });
    var html = "";
    GROUP_ORDER.concat(Object.keys(groups).filter(function (g) { return GROUP_ORDER.indexOf(g) < 0; })).forEach(function (g) {
      if (!groups[g]) return;
      html += '<details class="grp" data-g="' + esc(g) + '"' + (openGroups[g] ? " open" : "") + "><summary>" + esc(g) + ' <span class="cnt">' + groups[g].length + "</span></summary>" +
        groups[g].map(function (c) {
          return '<div class="pitem" data-code="' + esc(c.code) + '" title="' + esc(c.title) + '"><img alt="" draggable="false" src="' + BASE + "cells/" + state.series.folder + "/" + c.svg + '"><div class="c">' + esc(c.code) + "</div></div>";
        }).join("") + "</details>";
    });
    pal.innerHTML = html;
    Array.prototype.forEach.call(pal.querySelectorAll("details.grp"), function (d) {
      d.ontoggle = function () { openGroups[d.dataset.g] = d.open; };
    });
  }).catch(function () { pal.innerHTML = '<p class="err">Не удалось загрузить ячейки.</p>'; });
}

/* ---------- модель ---------- */

function normSplit() {
  var n = state.cells.length;
  if (state.split !== null && (state.split <= 0 || state.split > n)) state.split = null;
}
function insertCell(idx, code) {
  if (!state.series) { say("Сначала выберите серию ячеек.", true); return; }
  if (state.split !== null && idx < state.split) state.split++;
  state.cells.splice(idx, 0, { code: code });
  selIdx = idx; normSplit(); changed();
}
function removeCell(idx) {
  state.cells.splice(idx, 1);
  if (state.split !== null && idx < state.split) state.split--;
  selIdx = -1; normSplit(); changed();
}
function moveCell(from, to) {
  var c = state.cells[from];
  removeCell(from);
  if (to > from) to--;
  insertCell(to, c.code);
  state.cells[to] = c;
  changed();
}
function changed() { persist(); renderField(); }

/* ---------- поле ---------- */

/* Номер ячейки (он же номер модуля МСЗП и узла на шине). Без границы секций - по порядку 1, 2, 3...
   При двух секциях нумерация как в проектах заказчика: секция 1 - нечётные (1, 3, 5, 7...),
   секция 2 - чётные (2, 4, 6, 8...); цепочка по схеме идёт 1 -> 3 -> 5 -> 7 -> 2 -> 4 -> 6 -> 8. */
function cellNo(i) {
  if (state.split === null) return i + 1;
  return i < state.split ? 2 * i + 1 : 2 * (i - state.split) + 2;
}

/* Все плитки одного размера: оси ячеек выровнены, ширина слота = max слева от оси + max справа. */
function slotUnits(known) {
  var l = Math.max.apply(null, known.map(function (i) { return -i.vbx; }));
  var r = Math.max.apply(null, known.map(function (i) { return i.vbx + i.vbw; }));
  return l + r;
}

function fieldScale(infos) {
  var known = infos.filter(Boolean);
  if (!known.length) return MAX_SCALE;
  var field = $("field"), cs = getComputedStyle(field);
  var avail = field.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  var n = Math.max(infos.length, MIN_FIT);
  var units = n * slotUnits(known);
  var cutPx = state.split !== null ? 44 + (state.split === infos.length ? 140 : 0) : 6;
  var sc = (avail - n * (GAP + 2) - cutPx) / units;
  return Math.max(MIN_SCALE, Math.min(MAX_SCALE, sc));
}

var renderToken = 0;

/* ---------- назначение ячеек ---------- */

/* Роли и названия ячеек для листов логики, как roles_and_names() в backend/generators/dwg/logic.py. */
function rolesAndNames(metas) {
  var sec = function (i) { return state.split === null || i < state.split ? 1 : 2; };
  var roles = state.cells.map(function (c, i) {
    var kinds = {};
    ((metas[i] && metas[i].tags) || []).forEach(function (t) { kinds[t.kind] = true; });
    if (c.code === "SV") return "sv";
    if (c.code === "SR") return "sr";
    if (kinds.TV && kinds.QSG) return "vt";
    if (kinds.Q) return "feeder";
    if (kinds.QFN && kinds.DXN && !kinds.FU && !kinds.TV) return "load";
    if (kinds.QSG && !kinds.QFN && !kinds.QS && !kinds.TV) return "bus_earth";
    return null;
  });
  [1, 2].forEach(function (s) {
    var idx = roles.map(function (r, i) { return r === "feeder" && sec(i) === s ? i : -1; }).filter(function (i) { return i >= 0; });
    if (idx.length) roles[s === 1 ? idx[0] : idx[idx.length - 1]] = "input";
  });
  state.cells.forEach(function (c, i) { if (c.role) roles[i] = c.role === "none" ? null : c.role; });
  var inputs = 0, feeders = 0;
  var auto = roles.map(function (r, i) {
    if (r === "input") return "Ввод-" + (++inputs);
    if (r === "feeder" || r === "load") return "Ф-" + (++feeders);
    if (r === "bus_earth") return "ЗСШ-" + sec(i);
    if (r === "sv") return "СВ";
    if (r === "sr") return "СВН";
    if (r === "vt") return "ТН-" + sec(i) + "+ЗНСШ-" + sec(i);
    return "";
  });
  return { roles: roles, auto: auto, names: auto.map(function (a, i) { return state.cells[i].name || a; }) };
}
var lastRoles = null;
function updateRoleUi(info) {
  if (info) lastRoles = info;
  var show = selIdx >= 0 && selIdx < state.cells.length;
  $("rolebox").hidden = !show;
  if (!show) return;
  var c = state.cells[selIdx];
  if (document.activeElement !== $("cellname")) $("cellname").value = c.name || "";
  $("role").value = c.role || "";
  $("cellname").placeholder = (lastRoles && lastRoles.auto[selIdx]) || "название ячейки";
}

/* ---------- перемычка между секциями ---------- */

/* Перемычка соединяет свободные нижние концы осей последней ячейки секции 1 и первой ячейки секции 2
   (как секционный выключатель и секционный разъединитель на образце схемы). Вывод ячейки (port)
   описан в cells.json; у ячеек без свободного конца оси (с трансформатором внизу, заземление шин) его нет. */
function linkPair() {
  var n = state.cells.length;
  if (state.split === null || state.split <= 0 || state.split >= n) return null;
  return [state.split - 1, state.split];
}
function updateLinkUi() {
  $("linkmsg").textContent = "";
}
function drawLink() {
  var pair = linkPair(), msg = $("linkmsg");
  if (!pair) return;
  var row = $("field").querySelector(".row");
  var a = $("field").querySelector('.tile[data-i="' + pair[0] + '"]'), b = $("field").querySelector('.tile[data-i="' + pair[1] + '"]');
  if (!row || !a || !b) return;
  var bad = [a, b].filter(function (t) { return t.dataset.py === ""; });
  if (bad.length) {
    msg.textContent = "Перемычку не нарисовать: у ячейки " + bad.map(function (t) { return state.cells[+t.dataset.i].code; }).join(" и ") + " нет свободного вывода снизу.";
    return;
  }
  var rr = row.getBoundingClientRect(), ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
  var x1 = ra.left - rr.left + (+a.dataset.ax), y1 = ra.top - rr.top + (+a.dataset.py);
  var x2 = rb.left - rr.left + (+b.dataset.ax), y2 = rb.top - rr.top + (+b.dataset.py);
  var yb = Math.max(ra.top, rb.top) - rr.top + (+a.dataset.h) + 2;
  var svg = '<svg class="linkwire" width="' + row.scrollWidth + '" height="' + Math.ceil(yb + 6) + '"><polyline points="' + x1 + "," + y1 + " " + x1 + "," + yb + " " + x2 + "," + yb + " " + x2 + "," + y2 + '"/></svg>';
  row.insertAdjacentHTML("beforeend", svg);
}

/* ---------- позиционные обозначения ---------- */

/* Сквозная нумерация по видам (Q1, Q2, QS1, …) слева направо, внутри ячейки сверху вниз;
   группа из трёх фаз (n = 3) занимает три номера и пишется диапазоном: FU1-FU3. */
function designations(metas) {
  var counters = {};
  return metas.map(function (m, i) {
    /* в секции 2 ветвь заземлителя шин нумеруется перед ТН (на чертеже заказчика секция зеркальна) */
    var sign = state.split !== null && i >= state.split ? -1 : 1;
    var tags = ((m && m.tags) || []).slice().sort(function (a, b) { return sign * ((a.order || 0) - (b.order || 0)) || a.y - b.y || a.x - b.x; });
    return tags.map(function (t) {
      var from = (counters[t.kind] || 0) + 1;
      counters[t.kind] = from + t.n - 1;
      var text = t.n > 1 ? t.kind + from + "-" + t.kind + (from + t.n - 1) : t.kind + from;
      return { kind: t.kind, x: t.x, y: t.y, anchor: t.anchor, text: text };
    });
  });
}
function tagHtml(list, maxLeft, maxOff, sc) {
  return list.map(function (t) {
    var x = Math.round(maxLeft + t.x * sc), y = Math.round(maxOff + t.y * sc);
    return '<span class="tag k-' + t.kind + '" data-x="' + x + '" data-y="' + y + '" data-a="' + t.anchor + '" style="left:' + x + "px;top:" + y + 'px">' + t.text + "</span>";
  }).join("");
}

/* Подписи расставляются по месту: пробуем заданное положение, затем зеркальное и сдвиги вверх и вниз,
   пока подпись не перестанет пересекать линии схемы, окружности, шины и другие подписи. */
function anchorTransform(a) { return a === "end" ? "translate(-100%,-50%)" : a === "middle" ? "translate(-50%,-50%)" : "translate(0,-50%)"; }

function shapesOfTile(tile) {
  var out = [];
  var svg = tile.querySelector("svg");
  if (!svg) return out;
  Array.prototype.forEach.call(svg.querySelectorAll("line,polyline,polygon,circle"), function (el) {
    if (el.closest(".bus")) return;
    var m = el.getScreenCTM();
    var P = function (x, y) { return [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]; };
    if (el.tagName === "line") {
      var a = P(+el.getAttribute("x1"), +el.getAttribute("y1")), b = P(+el.getAttribute("x2"), +el.getAttribute("y2"));
      out.push({ seg: [a[0], a[1], b[0], b[1]] });
    } else if (el.tagName === "circle") {
      var c = P(+el.getAttribute("cx"), +el.getAttribute("cy"));
      out.push({ circ: [c[0], c[1], +el.getAttribute("r") * m.a] });
    } else {
      var pts = el.getAttribute("points").trim().split(/\s+/).map(function (q) { var v = q.split(",").map(Number); return P(v[0], v[1]); });
      if (el.tagName === "polygon") pts.push(pts[0]);
      for (var k = 0; k < pts.length - 1; k++) out.push({ seg: [pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]] });
    }
  });
  return out;
}
function segHitsRect(sg, r) {
  var x1 = sg[0], y1 = sg[1], x2 = sg[2], y2 = sg[3];
  function inside(x, y) { return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; }
  if (inside(x1, y1) || inside(x2, y2)) return true;
  var E = [[r.left, r.top, r.right, r.top], [r.right, r.top, r.right, r.bottom], [r.right, r.bottom, r.left, r.bottom], [r.left, r.bottom, r.left, r.top]];
  return E.some(function (e) {
    var d = (x2 - x1) * (e[3] - e[1]) - (y2 - y1) * (e[2] - e[0]);
    if (!d) return false;
    var t = ((e[0] - x1) * (e[3] - e[1]) - (e[1] - y1) * (e[2] - e[0])) / d;
    var u = ((e[0] - x1) * (y2 - y1) - (e[1] - y1) * (x2 - x1)) / d;
    return t >= 0 && t <= 1 && u >= 0 && u <= 1;
  });
}
function circHitsRect(c, r) {
  var dx = Math.max(r.left - c[0], 0, c[0] - r.right), dy = Math.max(r.top - c[1], 0, c[1] - r.bottom);
  var fx = Math.max(Math.abs(c[0] - r.left), Math.abs(c[0] - r.right)), fy = Math.max(Math.abs(c[1] - r.top), Math.abs(c[1] - r.bottom));
  return Math.hypot(dx, dy) <= c[2] && Math.hypot(fx, fy) >= c[2];
}
function countHits(r, obst, placed) {
  var n = 0;
  obst.forEach(function (o) { if (o.seg ? segHitsRect(o.seg, r) : circHitsRect(o.circ, r)) n++; });
  placed.forEach(function (q) { if (r.left < q.right && r.right > q.left && r.top < q.bottom && r.bottom > q.top) n += 2; });
  return n;
}
function placeTags() {
  var field = $("field");
  var tiles = Array.prototype.slice.call(field.querySelectorAll(".tile"));
  var shapes = tiles.map(shapesOfTile);
  var buses = Array.prototype.map.call(field.querySelectorAll(".busline"), function (b) { var r = b.getBoundingClientRect(); return { seg: [r.left, r.top, r.right, r.top] }; });
  tiles.forEach(function (tile, i) {
    var obst = shapes[i].concat(i > 0 ? shapes[i - 1] : [], i < tiles.length - 1 ? shapes[i + 1] : [], buses);
    var placed = [];
    Array.prototype.forEach.call(tile.querySelectorAll(".tag"), function (sp) {
      var bx = +sp.dataset.x, by = +sp.dataset.y, a = sp.dataset.a, flip = a === "end" ? "start" : a === "start" ? "end" : "middle";
      var cands = [[0, 0, a], [0, 0, flip]];
      [-8, 8, -16, 16, -24, 24, -32, 32, -40, 40, -52, 52].forEach(function (dy) { cands.push([0, dy, a], [0, dy, flip]); });
      [-10, 10].forEach(function (dx) { cands.push([dx, 0, a], [dx, -10, a], [dx, 10, a]); });
      var best = null;
      for (var k = 0; k < cands.length; k++) {
        var c = cands[k];
        sp.style.left = (bx + c[0]) + "px"; sp.style.top = (by + c[1]) + "px"; sp.style.transform = anchorTransform(c[2]);
        var r = sp.getBoundingClientRect();
        var box = { left: r.left - 1, right: r.right + 1, top: r.top, bottom: r.bottom };
        var h = countHits(box, obst, placed) + (k ? 0.01 * k : 0);
        if (!best || h < best.h) best = { h: h, c: c, box: box };
        if (h < 0.5) break;
      }
      sp.style.left = (bx + best.c[0]) + "px"; sp.style.top = (by + best.c[1]) + "px"; sp.style.transform = anchorTransform(best.c[2]);
      var r2 = sp.getBoundingClientRect();
      placed.push({ left: r2.left - 1, right: r2.right + 1, top: r2.top, bottom: r2.bottom });
    });
  });
}
function renderField() {
  var field = $("field"), cells = state.cells;
  $("sum").textContent = cells.length
    ? "Ячеек: " + cells.length + " · модулей МСЗП: " + cells.length + (state.split !== null ? " · секция 1: " + state.split + ", секция 2: " + (cells.length - state.split) : "")
    : "";
  $("split").disabled = selIdx < 0;
  $("unsplit").disabled = state.split === null;
  $("del").disabled = selIdx < 0;
  $("clear").disabled = !cells.length;
  updateLinkUi();
  if (!cells.length) {
    renderToken++;
    $("rolebox").hidden = true;
    field.innerHTML = '<p class="hint">' + (state.series ? "Нажмите на ячейку слева или перетащите её сюда." : "Выберите серию ячеек, затем собирайте схему.") + "</p>";
    return;
  }
  var token = ++renderToken;
  updateRoleUi();
  var metas = [];
  Promise.all(cells.map(function (c, i) {
    return cellMeta(c.code).then(function (m) { metas[i] = m; return m ? loadSvg(state.series.folder, m.svg) : null; });
  })).then(function (infos) {
    if (token !== renderToken) return;
    var labels = designations(metas);
    var roleInfo = rolesAndNames(metas);
    updateRoleUi(roleInfo);
    var sc = fieldScale(infos);
    var known = infos.filter(Boolean);
    var offs = infos.map(function (i) { return i ? Math.round(-i.vby * sc) : 0; });
    var lefts = infos.map(function (i) { return i ? Math.round(-i.vbx * sc) : 0; });
    var maxOff = Math.max.apply(null, offs), maxLeft = Math.max.apply(null, lefts);
    var tileW = Math.ceil(slotUnits(known) * sc) + 2;
    var tileH = Math.max.apply(null, infos.map(function (i, k) { return i ? maxOff - offs[k] + Math.round(i.vbh * sc) : 0; }));
    /* Номер узла на шине = номер ячейки = номер модуля МСЗП (A{N}), см. cellNo(). */
    var tiles = cells.map(function (c, i) {
      var info = infos[i];
      var node = cellNo(i);
      return '<div class="tile' + (i === selIdx ? " sel" : "") + '" data-i="' + i + '" data-ax="' + maxLeft + '" data-py="' + (metas[i] && metas[i].port ? Math.round(maxOff + metas[i].port.y * sc) : "") + '" data-h="' + tileH + '" style="width:' + tileW + "px;height:" + (tileH + 54) + "px;padding-top:" + (info ? maxOff - offs[i] : 0) + 'px">' +
        (info ? '<div style="margin-left:' + (maxLeft - lefts[i]) + 'px;width:' + Math.round(info.vbw * sc) + 'px">' + svgHtml(info, sc) + "</div>" : '<div style="padding:30px 10px">' + esc(c.code) + "</div>") +
        (state.showDesignations ? tagHtml(labels[i], maxLeft, maxOff, sc) : "") +
        '<i class="dot" style="left:' + (maxLeft - 3) + "px;top:" + (maxOff - 3) + 'px"></i><span class="node" style="left:' + (maxLeft - 20) + "px;top:" + (maxOff - 20) + 'px">' + node + "</span>" +
        '<div class="lbl"><b>' + esc(c.code) + "</b><br>яч. " + cellNo(i) + " · A" + cellNo(i) + (roleInfo.names[i] ? "<br>" + esc(roleInfo.names[i]) : "") + "</div></div>";
    });
    function section(n, list) {
      return '<div class="sec"><div class="sechead">' + n + " СЕКЦИЯ " + state.voltage + ' кВ</div><div class="tiles"' + (list.length ? "" : ' style="min-width:' + tileW + 'px"') + '><div class="busline" style="top:' + maxOff + 'px"></div>' + (list.length ? list.join("") : '<div class="emptysec">перетащите ячейки сюда</div>') + "</div></div>";
    }
    var html = state.split !== null
      ? section(1, tiles.slice(0, state.split)) + '<div class="gap"></div>' + section(2, tiles.slice(state.split))
      : section(1, tiles);
    field.innerHTML = '<div class="row">' + html + "</div>";
    placeTags();
    drawLink();
  }).catch(function () { field.innerHTML = '<p class="err">Не удалось загрузить блоки ячеек.</p>'; });
}

/* ---------- перетаскивание мышью (pointer events) ---------- */

var drag = null, press = null;

function dropTarget(x, y) {
  var fr = $("field").getBoundingClientRect();
  if (x < fr.left || x > fr.right || y < fr.top || y > fr.bottom) return null;
  var tiles = Array.prototype.slice.call($("field").querySelectorAll(".tile"));
  for (var i = 0; i < tiles.length; i++) {
    var r = tiles[i].getBoundingClientRect();
    if (x < r.left + r.width / 2) return { idx: i, tile: tiles[i], side: "l" };
  }
  return { idx: tiles.length, tile: tiles[tiles.length - 1] || null, side: "r" };
}
function clearMarks() {
  Array.prototype.forEach.call(document.querySelectorAll(".ins-l,.ins-r"), function (t) { t.classList.remove("ins-l", "ins-r"); });
  $("field").classList.remove("over");
}
function showMark(t) {
  clearMarks();
  if (!t) return;
  $("field").classList.add("over");
  if (t.tile) t.tile.classList.add(t.side === "l" ? "ins-l" : "ins-r");
}
function startDrag(kind, payload, srcEl) {
  var ghost = srcEl.cloneNode(true);
  ghost.classList.add("ghost");
  ghost.style.width = srcEl.offsetWidth + "px";
  document.body.appendChild(ghost);
  drag = { kind: kind, payload: payload, ghost: ghost, src: srcEl, dx: srcEl.offsetWidth / 2, dy: 20 };
  if (kind === "move") srcEl.classList.add("dragging");
  document.body.classList.add("dragging-now");
}
function moveGhost(e) {
  drag.ghost.style.left = (e.clientX - drag.dx) + "px";
  drag.ghost.style.top = (e.clientY - drag.dy) + "px";
}
function endDrag(e, drop) {
  var t = drop ? dropTarget(e.clientX, e.clientY) : null;
  var d = drag; drag = null;
  d.ghost.remove();
  d.src.classList.remove("dragging");
  document.body.classList.remove("dragging-now");
  clearMarks();
  if (!t) return;
  if (d.kind === "new") insertCell(t.idx, d.payload);
  else moveCell(d.payload, t.idx);
}

document.addEventListener("pointerdown", function (e) {
  if (e.button !== 0 || e.target.closest("button,input,summary,dialog")) return;
  var el = e.target.closest(".pitem,.tile");
  if (!el) return;
  e.preventDefault();
  press = { el: el, x: e.clientX, y: e.clientY, kind: el.classList.contains("pitem") ? "new" : "move" };
});
document.addEventListener("pointermove", function (e) {
  if (!press) return;
  if (!drag) {
    if (Math.abs(e.clientX - press.x) + Math.abs(e.clientY - press.y) < 6) return;
    startDrag(press.kind, press.kind === "new" ? press.el.dataset.code : +press.el.dataset.i, press.el);
  }
  moveGhost(e);
  showMark(dropTarget(e.clientX, e.clientY));
});
document.addEventListener("pointerup", function (e) {
  if (!press) return;
  var p = press; press = null;
  if (drag) { endDrag(e, true); return; }
  if (p.kind === "new") insertCell(state.cells.length, p.el.dataset.code);
  else { selIdx = +p.el.dataset.i; say(""); renderField(); }
});
document.addEventListener("pointercancel", function (e) { press = null; if (drag) endDrag(e, false); });
document.addEventListener("keydown", function (e) { if (e.key === "Escape" && drag) { press = null; endDrag(e, false); } });

/* ---------- функции ---------- */

function renderFuncs() {
  $("funcs").innerHTML = FUNCS.map(function (f) {
    return '<label class="chk"><input type="checkbox" data-f="' + f.id + '"' + (state.functions[f.id] ? " checked" : "") + "><span>" + esc(f.title) + "</span></label>";
  }).join("");
  Array.prototype.forEach.call($("funcs").querySelectorAll("input"), function (i) {
    i.onchange = function () { state.functions[i.dataset.f] = i.checked; persist(); };
  });
}

/* ---------- сохранение и загрузка ---------- */

function saveFile() {
  var data = JSON.stringify(state, null, 2);
  var a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  a.download = (state.name || "project").replace(/[\\/:*?"<>|]+/g, "_") + ".json";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  say("Проект сохранён в файл " + a.download + ".");
}
function loadFile(file) {
  var rd = new FileReader();
  rd.onload = function () {
    try {
      var s = JSON.parse(rd.result);
      if (!s || !Array.isArray(s.cells)) throw new Error("bad");
      state = Object.assign(freshState(), s);
      selIdx = -1; normSplit(); syncAll(); persist();
      say("Проект «" + state.name + "» открыт.");
    } catch (e) { say("Не удалось открыть файл: это не проект конфигуратора.", true); }
  };
  rd.readAsText(file);
}

/* ---------- выгрузка схемы (backend/server.py) ---------- */

function exportScheme(fmt) {
  if (!state.series || !state.cells.length) { say("Сначала выберите серию и соберите схему.", true); return; }
  var btns = [$("exportdwg"), $("exportdxf")];
  btns.forEach(function (b) { b.disabled = true; });
  say(fmt === "dwg" ? "Формирую пакет документации, это может занять до минуты…" : "Выгружаю DXF…");
  var info = null;
  fetch("/api/export?format=" + fmt, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(state) })
    .then(function (r) {
      if (!r.ok) return r.json().then(function (e) { throw new Error(e.error || ("Ошибка " + r.status)); });
      try { info = JSON.parse(decodeURIComponent(r.headers.get("X-Package-Info") || "null")); } catch (e) {}
      return r.blob();
    })
    .then(function (blob) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = (state.name || "scheme").replace(/[\/:*?"<>|]+/g, "_") + "." + fmt;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      say("Пакет сформирован: " + a.download + (info ? ", листов: " + info.sheets : "") + "." + (info && info.warnings.length ? "\nОбратите внимание: " + info.warnings.join("; ") + "." : ""));
    })
    .catch(function (e) {
      say("Не удалось выгрузить: " + e.message + (location.protocol === "file:" ? " (откройте страницу через backend/server.py)" : ""), true);
    })
    .then(function () { btns.forEach(function (b) { b.disabled = false; }); });
}

/* ---------- бланки переключений (backend/generators/docx/switching.py) ---------- */

function swPost(url) {
  return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(state) })
    .then(function (r) {
      if (!r.ok) return r.json().then(function (e) { throw new Error(e.error || ("Ошибка " + r.status)); });
      return r;
    });
}
function swBoxes() { return Array.prototype.slice.call($("sw-list").querySelectorAll("input")); }
function swUpdate() {
  var n = swBoxes().filter(function (b) { return b.checked; }).length;
  $("sw-hint").textContent = "Выбрано бланков: " + n + " из " + swBoxes().length;
  $("sw-all").checked = n > 0 && n === swBoxes().length;
  $("sw-ok").disabled = !n;
}
function openSwitching() {
  if (!state.series || !state.cells.length) { say("Сначала выберите серию и соберите схему.", true); return; }
  swPost("/api/switching/list")
    .then(function (r) { return r.json(); })
    .then(function (d) {
      $("sw-list").innerHTML = d.operations.map(function (o) {
        return '<label class="chk"><input type="checkbox" checked value="' + esc(o.id) + '"><span>' + esc(o.title) + ' <span class="muted">· шагов: ' + o.steps + "</span></span></label>";
      }).join("") || '<p class="hint">Для этой схемы ни один бланк не составлен.</p>';
      $("sw-warn").textContent = d.warnings.length ? "Обратите внимание:\n" + d.warnings.join("\n") : "";
      swBoxes().forEach(function (b) { b.onchange = swUpdate; });
      swUpdate(); $("swdlg").showModal();
    })
    .catch(function (e) { say("Не удалось составить бланки: " + e.message, true); });
}
function exportSwitching() {
  var ids = swBoxes().filter(function (b) { return b.checked; }).map(function (b) { return b.value; });
  $("sw-ok").disabled = true;
  swPost("/api/switching?ids=" + encodeURIComponent(ids.join(",")))
    .then(function (r) { return r.blob(); })
    .then(function (blob) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = (state.name || "scheme").replace(/[\/:*?"<>|]+/g, "_") + " - бланки переключений.docx";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      $("swdlg").close(); say("Бланки переключений выгружены: " + ids.length + ". Перед применением их нужно проверить.");
    })
    .catch(function (e) { $("sw-warn").textContent = "Не удалось выгрузить: " + e.message; })
    .then(function () { $("sw-ok").disabled = false; });
}

/* ---------- штамп (основная надпись) ---------- */

var STAMP_FIELDS = ["code", "object", "title", "stage", "sheet", "sheets", "razrab", "prov", "nkontr", "utv"];
function openStamp() {
  STAMP_FIELDS.forEach(function (k) { $("st-" + k).value = (state.stamp && state.stamp[k]) || ""; });
  $("st-object").placeholder = "РУ-" + state.voltage + " кВ";
  $("st-title").placeholder = "Однолинейная схема РУ-" + state.voltage + " кВ";
  $("stampdlg").showModal();
}
function applyStamp() {
  state.stamp = {};
  STAMP_FIELDS.forEach(function (k) { var v = $("st-" + k).value.trim(); if (v) state.stamp[k] = v; });
  persist(); $("stampdlg").close();
}

/* ---------- верхняя панель ---------- */

function syncTop() {
  $("name").value = state.name;
  $("showdes").checked = state.showDesignations !== false;
  Array.prototype.forEach.call($("kv").querySelectorAll("button"), function (b) { b.classList.toggle("on", b.dataset.v === state.voltage); });
  $("current").textContent = state.series ? state.series.seriesTitle + " " + state.series.voltage + " · " + state.series.variantTitle : "Серия не выбрана";
}
function syncAll() { syncTop(); renderPalette(); renderFuncs(); renderField(); }

/* ---------- окно выбора серии ---------- */

var sel = { series: null, variant: null };
function findSeries(id) { return seriesData.series.filter(function (s) { return s.id === id; })[0]; }
function firstReady(s) { var v = s.variants.filter(function (x) { return x.folder; })[0]; return v ? v.id : null; }

function drawSeries() {
  $("series").innerHTML = seriesData.series.map(function (s) {
    var n = s.variants.filter(function (v) { return v.folder; }).length;
    return '<button class="s' + (sel.series === s.id ? " on" : "") + '" data-id="' + s.id + '" role="option"><div class="t">' + esc(s.title) + " " + esc(s.voltage) +
      '</div><div class="m">' + esc(s.current) + " · исполнений с блоками: " + n + " из " + s.variants.length + "</div></button>";
  }).join("");
  Array.prototype.forEach.call($("series").querySelectorAll("button.s"), function (b) {
    b.onclick = function () { sel.series = b.dataset.id; sel.variant = firstReady(findSeries(b.dataset.id)); drawSeries(); drawDetail(); };
  });
}
function drawDetail() {
  var s = findSeries(sel.series), el = $("detail");
  if (!s) { el.innerHTML = "<p>Выберите серию слева.</p>"; updateDlg(); return; }
  var html = '<h3 class="big">' + esc(s.title) + " " + esc(s.voltage) + "</h3><p>" + esc(s.description) + '</p><div class="label">Исполнение</div><div class="variants">';
  s.variants.forEach(function (v) {
    var off = !v.folder;
    html += '<label class="' + (off ? "off " : "") + (sel.variant === v.id ? "on" : "") + '"><input type="radio" name="v" value="' + v.id + '"' + (off ? " disabled" : "") + (sel.variant === v.id ? " checked" : "") + ">" +
      "<span>" + esc(v.title) + (off ? '<span class="note">Блоки ещё не нарисованы</span>' : "") + "</span></label>";
  });
  html += '</div><div class="label">Ячейки исполнения</div><div class="cells" id="dcells"></div>';
  el.innerHTML = html;
  Array.prototype.forEach.call(el.querySelectorAll("input[name=v]"), function (i) { i.onchange = function () { sel.variant = i.value; drawDetail(); }; });
  var v = s.variants.filter(function (x) { return x.id === sel.variant; })[0], box = $("dcells");
  if (v && v.folder) {
    loadCells(v.folder).then(function (d) {
      box.innerHTML = d.cells.map(function (c) {
        return '<div class="cell" title="' + esc(c.title) + '"><img alt="" src="' + BASE + "cells/" + v.folder + "/" + c.svg + '"><div class="c">' + esc(c.code) + "</div></div>";
      }).join("");
    }).catch(function () { box.innerHTML = '<div class="err">Не удалось загрузить ячейки.</div>'; });
  } else box.innerHTML = '<span class="hint">Для этого исполнения блоков пока нет.</span>';
  updateDlg();
}
function updateDlg() {
  var s = sel.series && findSeries(sel.series);
  var v = s && s.variants.filter(function (x) { return x.id === sel.variant; })[0];
  $("ok").disabled = !(v && v.folder);
  $("hint").textContent = v ? s.title + " " + s.voltage + " · " + v.title : "Серия и исполнение не выбраны";
}

function openDialog() {
  loadSeries().then(function () {
    var cur = state.series;
    sel = cur && findSeries(cur.series) ? { series: cur.series, variant: cur.variant } : { series: seriesData.series[0].id, variant: firstReady(seriesData.series[0]) };
    drawSeries(); drawDetail(); $("dlg").showModal();
  }).catch(function () {
    $("series").innerHTML = "";
    $("detail").innerHTML = '<div class="err">Не удалось загрузить библиотеку. Откройте страницу через локальный сервер: python -m http.server в корне репозитория.</div>';
    $("dlg").showModal();
  });
}
function applySeries() {
  var s = findSeries(sel.series), v = s.variants.filter(function (x) { return x.id === sel.variant; })[0];
  var next = { series: s.id, seriesTitle: s.title, voltage: s.voltage, variant: v.id, variantTitle: v.title, folder: v.folder };
  var cur = state.series;
  if (state.cells.length && (!cur || cur.folder !== next.folder)) {
    if (!confirm("Ячейки на поле относятся к другой серии. Очистить поле?")) return;
    state.cells = []; state.split = null; selIdx = -1;
  }
  state.series = next; persist(); $("dlg").close(); syncAll();
}

/* ---------- запуск ---------- */

$("open").onclick = openDialog;
$("cancel").onclick = function () { $("dlg").close(); };
$("ok").onclick = applySeries;
$("showdes").onchange = function () { state.showDesignations = this.checked; persist(); renderField(); };
$("name").oninput = function () { state.name = this.value; persist(); };
Array.prototype.forEach.call($("kv").querySelectorAll("button"), function (b) {
  b.onclick = function () { state.voltage = b.dataset.v; persist(); syncTop(); renderField(); };
});
$("split").onclick = function () {
  if (selIdx < 0) return;
  state.split = selIdx + 1;
  say("Граница секций стоит после ячейки " + (selIdx + 1) + "." + (state.split === state.cells.length ? " Секция 2 пока пуста: добавляйте ячейки справа." : ""));
  changed();
};
$("unsplit").onclick = function () { state.split = null; changed(); };
$("del").onclick = function () { if (selIdx >= 0) removeCell(selIdx); };
$("clear").onclick = function () { if (confirm("Убрать все ячейки с поля?")) { state.cells = []; state.split = null; selIdx = -1; changed(); } };
$("save").onclick = saveFile;
$("role").onchange = function () { if (selIdx < 0) return; if (this.value) state.cells[selIdx].role = this.value; else delete state.cells[selIdx].role; changed(); };
$("cellname").onchange = function () { if (selIdx < 0) return; var v = this.value.trim(); if (v) state.cells[selIdx].name = v; else delete state.cells[selIdx].name; changed(); };
$("stampbtn").onclick = openStamp;
$("st-cancel").onclick = function () { $("stampdlg").close(); };
$("st-ok").onclick = applyStamp;
$("exportdwg").onclick = function () { exportScheme("dwg"); };
$("exportdxf").onclick = function () { exportScheme("dxf"); };
$("switchbtn").onclick = openSwitching;
$("sw-cancel").onclick = function () { $("swdlg").close(); };
$("sw-ok").onclick = exportSwitching;
$("sw-all").onchange = function () { var on = this.checked; swBoxes().forEach(function (b) { b.checked = on; }); swUpdate(); };
$("load").onclick = function () { $("file").click(); };
$("file").onchange = function () { if (this.files[0]) loadFile(this.files[0]); this.value = ""; };
document.addEventListener("keydown", function (e) {
  if ((e.key === "Delete" || e.key === "Backspace") && selIdx >= 0 && !/^(INPUT|TEXTAREA)$/.test((e.target || {}).tagName || "")) { e.preventDefault(); removeCell(selIdx); }
});
var resizeTimer = null;
window.addEventListener("resize", function () { clearTimeout(resizeTimer); resizeTimer = setTimeout(renderField, 120); });

restore();
syncAll();
