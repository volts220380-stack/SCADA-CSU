"""Выгрузка структурной (однолинейной) схемы из проекта конфигуратора в DXF и DWG.

Вход — JSON проекта (модель из frontend/app.js: voltage, series.folder, cells[{code}], split, stamp).
Блоки ячеек берутся из library/cells/<папка>/<папка>.dxf, подписи мест обозначений — из cells.json.
DWG получается конвертацией DXF через accoreconsole.exe (AutoCAD 2022-2026): без AutoCAD доступен только DXF.

Запуск из корня репозитория:
    python backend/generators/dwg/structure.py проект.json схема.dwg [--scale 0.5]
(расширение .dxf — только DXF).
"""
import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

import ezdxf
from ezdxf.addons import Importer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blockdiag  # noqa: E402
import external  # noqa: E402
import logic
import power  # noqa: E402
import principal  # noqa: E402
from sheet import draw_sheet, draw_sheet_next  # noqa: E402
import terminals  # noqa: E402
from ezdxf.enums import TextEntityAlignment as TA

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
LIB = os.path.join(REPO, "library", "cells")

SHEET_W = 420.0       # ширина листа А3 (схема и листы логики); листы пакета стоят в ряд вплотную друг к другу
TEXT_H = 2.0          # высота позиционных обозначений, мм (как на образце заказчика)
NODE_H = 2.0          # высота номера узла
TITLE_H = 3.5         # высота заголовка секции
CAPTION_H = 2.0       # подпись «яч. N · AN» (только при captions=True)
MARGIN = 6.0          # запас вокруг блока (как в SVG), единицы блока
GAP = 2.0             # зазор между ячейками, мм
SECTION_GAP = 14.0    # зазор между секциями, мм
FIELD = (34.0, 404.0)  # по горизонтали схема умещается между левой рамкой и правой (с запасом под подписи), мм
BUS_Y = 236.0          # положение шины на листе A3, мм от нижнего края
MAX_SCALE = 0.42       # схема занимает всю ширину поля, но блоки не раздуваются при малом числе ячеек


# ---------------------------------------------------------------- нумерация

def cell_no(i, split):
    """Номер ячейки = номер модуля МСЗП = номер узла на шине (как cellNo() в app.js)."""
    if split is None:
        return i + 1
    return 2 * i + 1 if i < split else 2 * (i - split) + 2


def designations(metas, split=None):
    """Сквозные позиционные обозначения по видам (Q1, QS1, FU1-FU3…), как designations() в app.js."""
    counters = {}
    out = []
    for i, m in enumerate(metas):
        # в секции 2 ветвь заземлителя шин стоит перед ТН (на чертеже заказчика секция зеркальна)
        sign = -1 if split is not None and i >= split else 1
        tags = sorted((m or {}).get("tags", []), key=lambda t: (sign * t.get("order", 0), t["y"], t["x"]))
        row = []
        for t in tags:
            start = counters.get(t["kind"], 0) + 1
            counters[t["kind"]] = start + t["n"] - 1
            text = t["kind"] + str(start) if t["n"] == 1 else "%s%d-%s%d" % (t["kind"], start, t["kind"], start + t["n"] - 1)
            row.append({"text": text, "x": t["x"], "y": -t["y"], "anchor": t["anchor"], "order": t.get("order", 0)})  # y вверх, как в DXF
        out.append(row)
    return out


# ---------------------------------------------------------------- геометрия блоков

class Block:
    def __init__(self, code, meta, block):
        self.code, self.meta = code, meta
        self.segs, self.circles = [], []
        xs, ys = [], []
        for e in block:
            if e.dxf.layer == "BUS":
                continue
            t = e.dxftype()
            if t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                self.segs.append((a[0], a[1], b[0], b[1]))
                xs += [a[0], b[0]]
                ys += [a[1], b[1]]
            elif t == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in e.get_points()]
                if e.closed:
                    pts.append(pts[0])
                for p, q in zip(pts, pts[1:]):
                    self.segs.append((p[0], p[1], q[0], q[1]))
                xs += [p[0] for p in pts]
                ys += [p[1] for p in pts]
            elif t == "CIRCLE":
                c, r = e.dxf.center, e.dxf.radius
                self.circles.append((c[0], c[1], r))
                xs += [c[0] - r, c[0] + r]
                ys += [c[1] - r, c[1] + r]
            elif t == "ARC":
                c, r = e.dxf.center, e.dxf.radius
                a0, a1 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
                if a1 < a0:
                    a1 += 2 * math.pi
                pts = [(c[0] + r * math.cos(a0 + (a1 - a0) * k / 8), c[1] + r * math.sin(a0 + (a1 - a0) * k / 8)) for k in range(9)]
                for p, q in zip(pts, pts[1:]):
                    self.segs.append((p[0], p[1], q[0], q[1]))
                xs += [p[0] for p in pts]
                ys += [p[1] for p in pts]
        self.minx, self.maxx = min(xs) - MARGIN, max(xs) + MARGIN
        self.miny, self.maxy = min(ys) - MARGIN, max(ys) + MARGIN
        port = meta.get("port")
        self.port = (port["x"], -port["y"]) if port else None  # y вверх


def load_series(folder):
    base = os.path.join(LIB, folder)
    meta = json.load(open(os.path.join(base, "cells.json"), encoding="utf-8"))
    doc = ezdxf.readfile(os.path.join(base, folder + ".dxf"))
    blocks = {}
    for m in meta["cells"]:
        blocks[m["code"]] = Block(m["code"], m, doc.blocks.get(m["dxf_block"]))
    return doc, blocks


# ---------------------------------------------------------------- расстановка подписей

def seg_hits_rect(sg, r):
    x1, y1, x2, y2 = sg
    inside = lambda x, y: r[0] <= x <= r[2] and r[1] <= y <= r[3]
    if inside(x1, y1) or inside(x2, y2):
        return True
    edges = [(r[0], r[1], r[2], r[1]), (r[2], r[1], r[2], r[3]), (r[2], r[3], r[0], r[3]), (r[0], r[3], r[0], r[1])]
    for ex1, ey1, ex2, ey2 in edges:
        d = (x2 - x1) * (ey2 - ey1) - (y2 - y1) * (ex2 - ex1)
        if not d:
            continue
        t = ((ex1 - x1) * (ey2 - ey1) - (ey1 - y1) * (ex2 - ex1)) / d
        u = ((ex1 - x1) * (y2 - y1) - (ey1 - y1) * (x2 - x1)) / d
        if 0 <= t <= 1 and 0 <= u <= 1:
            return True
    return False


def circle_hits_rect(c, r):
    cx, cy, rad = c
    dx = max(r[0] - cx, 0, cx - r[2])
    dy = max(r[1] - cy, 0, cy - r[3])
    fx = max(abs(cx - r[0]), abs(cx - r[2]))
    fy = max(abs(cy - r[1]), abs(cy - r[3]))
    return math.hypot(dx, dy) <= rad and math.hypot(fx, fy) >= rad


def count_hits(rect, segs, circles, placed):
    n = sum(1 for s in segs if seg_hits_rect(s, rect))
    n += sum(1 for c in circles if circle_hits_rect(c, rect))
    n += 2 * sum(1 for q in placed if rect[0] < q[2] and rect[2] > q[0] and rect[1] < q[3] and rect[3] > q[1])
    return n


def text_rect(text, x, y, anchor, h):
    w = len(text) * 0.66 * h + 0.6
    left = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
    return (left, y - h / 2, left + w, y + h / 2)


def place_labels(world, idx, labels, placed):
    """world[i] = (ox, oy, scale, Block); подписи ячейки idx сдвигаются, пока не перестанут пересекать линии."""
    def world_geom(k):
        ox, oy, sc, blk = world[k]
        segs = [(ox + a * sc, oy + b * sc, ox + c * sc, oy + d * sc) for a, b, c, d in blk.segs]
        circs = [(ox + cx * sc, oy + cy * sc, r * sc) for cx, cy, r in blk.circles]
        return segs, circs

    segs, circs = [], []
    for k in (idx - 1, idx, idx + 1):
        if 0 <= k < len(world):
            s, c = world_geom(k)
            segs += s
            circs += c
    ox, oy, sc, _ = world[idx]
    result = []
    step = TEXT_H * 0.9
    for lb in labels:
        bx, by = ox + lb["x"] * sc, oy + lb["y"] * sc
        a = lb["anchor"]
        flip = "start" if a == "end" else "end" if a == "start" else "middle"
        cands = [(0, 0, a), (0, 0, flip)]
        for k in range(1, 7):
            for dy in (-k * step, k * step):
                cands += [(0, dy, a), (0, dy, flip)]
        for dx in (-TEXT_H, TEXT_H):
            cands += [(dx, 0, a), (dx, -TEXT_H, a), (dx, TEXT_H, a)]
        best = None
        for n, (dx, dy, an) in enumerate(cands):
            rect = text_rect(lb["text"], bx + dx, by + dy, an, TEXT_H)
            h = count_hits(rect, segs, circs, placed) + 0.01 * n
            if best is None or h < best[0]:
                best = (h, bx + dx, by + dy, an, rect)
            if h < 0.5:
                break
        placed.append(best[4])
        result.append((lb["text"], best[1], best[2], best[3]))
    return result


# ---------------------------------------------------------------- DXF

ALIGN = {"start": TA.MIDDLE_LEFT, "end": TA.MIDDLE_RIGHT, "middle": TA.MIDDLE_CENTER}
KIND_COLOR = {"Q": 5, "QS": 5, "QSG": 5, "QFN": 5, "DXN": 3}


def build_dxf(project, scale=None, sheet=True, captions=False):
    folder = project["series"]["folder"]
    lib_doc, blocks = load_series(folder)
    cells = project["cells"]
    split = project.get("split")
    if split is not None and not (0 < split <= len(cells)):
        split = None
    voltage = str(project.get("voltage", "10"))

    stamp = dict(project.get("stamp") or {})
    stamp.setdefault("object", "РУ-%s кВ" % str(project.get("voltage", "10")))
    stamp.setdefault("title", "Однолинейная схема РУ-%s кВ" % str(project.get("voltage", "10")))
    stamp.setdefault("stage", "П")
    stamp.setdefault("sheet", "1")
    stamp.setdefault("sheets", "1")
    doc = ezdxf.new("R2010", setup=True)
    doc.units = 4  # мм
    for name, aci in (("BUS", 7), ("CELL", 7), ("TEXT", 7), ("LINK", 7), ("STD", 7), ("OPT", 1), ("ALT", 5)):
        if name not in doc.layers:
            doc.layers.add(name, color=aci)
    doc.layers.get("BUS").dxf.lineweight = 50
    if "GOST" not in doc.styles:
        doc.styles.add("GOST", font="GOST_A_Italic.ttf")

    codes = []
    for c in cells:
        if c["code"] not in blocks:
            raise ValueError("В серии %s нет ячейки %s" % (folder, c["code"]))
        if c["code"] not in codes:
            codes.append(c["code"])
    imp = Importer(lib_doc, doc)
    imp.import_blocks(codes)
    imp.finalize()
    for code in codes:  # шину секции рисуем сами
        blk = doc.blocks.get(code)
        for e in list(blk):
            if e.dxf.layer == "BUS":
                blk.delete_entity(e)

    msp = doc.modelspace()
    cb = [blocks[c["code"]] for c in cells]
    left_u = max(-b.minx for b in cb)
    right_u = max(b.maxx for b in cb)
    n_slots = len(cells) + (1 if split is not None and split == len(cells) else 0)
    sec_gap = SECTION_GAP if split is not None else 0.0
    if scale is None:  # масштаб подбирается так, чтобы схема умещалась по ширине листа
        scale = (FIELD[1] - FIELD[0] - n_slots * GAP - sec_gap) / (n_slots * (left_u + right_u))
        scale = max(0.08, min(MAX_SCALE, scale))
    # высота текста растёт вместе со схемой: 2 мм на мелком масштабе, до 3,5 мм (стандартная высота ЕСКД) на крупном
    global TEXT_H, NODE_H, TITLE_H, CAPTION_H
    TEXT_H = NODE_H = CAPTION_H = round(max(2.0, min(3.5, 10.0 * scale)), 1)
    TITLE_H = round(TEXT_H * 1.8, 1)
    left, right = left_u * scale, right_u * scale
    pitch = left + right + GAP
    used = n_slots * pitch + sec_gap
    x_start = FIELD[0] + (FIELD[1] - FIELD[0] - used) / 2 if sheet else 0.0
    y_bus = BUS_Y if sheet else 0.0

    world, axes, sec_ranges = [], [], []
    x = x_start
    for i, c in enumerate(cells):
        if split is not None and i == split:
            x += SECTION_GAP
        axes.append(x + left)
        world.append((x + left, y_bus, scale, cb[i]))
        x += pitch
    if split is None:
        sec_ranges = [(1, 0, len(cells))]
    else:
        sec_ranges = [(1, 0, split)] + ([(2, split, len(cells))] if split < len(cells) else [(2, split, split)])

    labels = designations([b.meta for b in cb], split)
    placed_all = []  # занятые прямоугольники подписей всей схемы, чтобы подписи соседних ячеек не налезали друг на друга
    for i, c in enumerate(cells):
        ox, oy, sc, blk = world[i]
        msp.add_blockref(c["code"], (ox, oy), dxfattribs={"xscale": sc, "yscale": sc, "zscale": sc, "layer": "CELL"})
        for text, tx, ty, anchor in place_labels(world, i, labels[i], placed_all):
            kind = "".join(ch for ch in text.split("-")[0] if ch.isalpha())
            t = msp.add_text(text, height=TEXT_H, dxfattribs={"layer": "TEXT", "style": "GOST", "color": KIND_COLOR.get(kind, 7)})
            t.set_placement((tx, ty), align=ALIGN[anchor])
        # узел на шине: точка и номер
        msp.add_circle((ox, oy), 0.9, dxfattribs={"layer": "BUS"})
        h = msp.add_hatch(color=7, dxfattribs={"layer": "BUS"})
        h.paths.add_polyline_path([(ox + 0.9 * math.cos(a * math.pi / 8), oy + 0.9 * math.sin(a * math.pi / 8)) for a in range(16)], is_closed=True)
        n = msp.add_text(str(cell_no(i, split)), height=NODE_H, dxfattribs={"layer": "TEXT", "style": "GOST"})
        n.set_placement((ox, oy + 2.4), align=TA.BOTTOM_CENTER)

    bottoms = [world[i][1] + world[i][3].miny * scale for i in range(len(cells))]
    cap_y = min(bottoms) - 8
    for i in (range(len(cells)) if captions else []):
        no = cell_no(i, split)
        t = msp.add_text("%s" % cells[i]["code"], height=CAPTION_H, dxfattribs={"layer": "TEXT", "style": "GOST"})
        t.set_placement((axes[i], cap_y), align=TA.MIDDLE_CENTER)
        t = msp.add_text("яч. %d · A%d" % (no, no), height=CAPTION_H, dxfattribs={"layer": "TEXT", "style": "GOST"})
        t.set_placement((axes[i], cap_y - CAPTION_H * 1.6), align=TA.MIDDLE_CENTER)

    for num, a, b in sec_ranges:
        if a == b:  # пустая секция 2
            x0 = axes[-1] + right + GAP + sec_gap if cells else 0.0
            x1 = x0 + pitch
        else:
            x0, x1 = axes[a] - left, axes[b - 1] + right
        msp.add_line((x0, y_bus), (x1, y_bus), dxfattribs={"layer": "BUS", "lineweight": 50})
        t = msp.add_text("%d СЕКЦИЯ %s кВ" % (num, voltage), height=TITLE_H, dxfattribs={"layer": "TEXT", "style": "GOST"})
        t.set_placement(((x0 + x1) / 2, y_bus + 8), align=TA.BOTTOM_CENTER)

    if split is not None and 0 < split < len(cells):
        a, b = split - 1, split
        pa, pb = cb[a].port, cb[b].port
        if pa and pb:
            ya, yb_ = world[a][1] + pa[1] * scale, world[b][1] + pb[1] * scale
            yw = min(world[a][1] + cb[a].miny * scale, world[b][1] + cb[b].miny * scale) + 4
            yw = min(yw, ya - 2, yb_ - 2)
            msp.add_lwpolyline([(axes[a], ya), (axes[a], yw), (axes[b], yw), (axes[b], yb_)], dxfattribs={"layer": "LINK"})
    if sheet:
        draw_sheet(doc, msp, stamp)
    return doc


# ---------------------------------------------------------------- пакет документации

def draw_cell_scheme(msp, ox, code, blk, labels, number):
    """Фрагмент схемы одной ячейки слева на листе логики."""
    global TEXT_H
    top, height, width = 258.0, 122.0, 118.0
    sc = min(0.9, height / -blk.miny, width / (blk.maxx - blk.minx))
    nx = ox + 86.0 - (blk.maxx + blk.minx) / 2 * sc
    msp.add_blockref(code, (nx, top), dxfattribs={"xscale": sc, "yscale": sc, "zscale": sc, "layer": "CELL"})
    on_bus = [x for s in blk.segs for x, y in ((s[0], s[1]), (s[2], s[3])) if abs(y) < 0.5]
    right = max([25.0] + [x * sc + 10 for x in on_bus])
    own_bus = any(abs(s[1]) < 0.5 and abs(s[3]) < 0.5 and abs(s[2] - s[0]) > 10 for s in blk.segs)
    if not own_bus:
        msp.add_line((nx - 25, top), (nx + right, top), dxfattribs={"layer": "BUS", "lineweight": 50})
    msp.add_circle((nx, top), 1.6, dxfattribs={"layer": "BUS"})
    h = msp.add_hatch(color=7, dxfattribs={"layer": "BUS"})
    h.paths.add_polyline_path([(nx + 1.6 * math.cos(a * math.pi / 8), top + 1.6 * math.sin(a * math.pi / 8)) for a in range(16)], is_closed=True)
    t = msp.add_text(str(number), height=6.0, dxfattribs={"layer": "TEXT", "style": "GOST"})
    t.set_placement((nx, top + 3.5), align=TA.BOTTOM_CENTER)
    previous, TEXT_H = TEXT_H, 4.0
    try:
        for text, tx, ty, anchor in place_labels([(nx, top, sc, blk)], 0, labels, []):
            kind = text.split("-")[0].rstrip("0123456789")
            t = msp.add_text(text, height=TEXT_H, dxfattribs={"layer": "TEXT", "style": "GOST", "color": KIND_COLOR.get(kind, 7)})
            t.set_placement((tx, ty), align=ALIGN[anchor])
    finally:
        TEXT_H = previous


def sheets_of(page):
    """Сколько листов даёт ячейка: лист логики и, если есть замки, лист блок-схем."""
    return 2 if page["locks"] else 1


def draw_cell_sheets(doc, msp, ox, number, page, code, blocks, labels, voltage):
    """Листы одной ячейки: логика ОБР и следом блок-схемы. Возвращает новые смещение и номер листа."""
    draw_sheet_next(doc, msp, ox, page["title"], number)
    draw_cell_scheme(msp, ox, code, blocks[code], labels, page["number"])
    logic.draw_table(msp, ox, page, voltage)
    ox, number = ox + SHEET_W, number + 1
    if page["locks"]:
        blockdiag.draw(doc, msp, ox, page, number)
        ox, number = ox + SHEET_W, number + 1
    return ox, number


def build_package(project, scale=None):
    """Пакет документации одним чертежом: лист 1 — схема, лист 2 — цепи питания и связи, далее по каждой
    ячейке лист логики ОБР, лист блок-схем, лист принципиальной схемы, лист клеммных рядов и два листа
    клеммных рядов внешних подключений (А3 вертикально).

    Листы стоят в пространстве модели в ряд вплотную. Листы ячеек входят в пакет, если
    отмечена функция «Программная блокировка» (functions.blocking). Возвращает (doc, сведения).
    """
    folder = project["series"]["folder"]
    _, blocks = load_series(folder)
    cells = project["cells"]
    split = project.get("split")
    if split is not None and not (0 < split <= len(cells)):
        split = None
    voltage = str(project.get("voltage", "10"))
    metas = [blocks[c["code"]].meta if c["code"] in blocks else None for c in cells]
    pages, warnings = [], []
    if (project.get("functions") or {}).get("blocking"):
        numbers = [cell_no(i, split) for i in range(len(cells))]
        # предположения составлены по схемам КРУЭ с адаптерами; в других сериях те же коды означают другие ячейки
        pages, warnings = logic.plan(cells, designations(metas, split), metas, split, numbers, voltage,
                                     assume=folder == "krue_adapter")
        warnings += principal.prepare(pages, numbers)
    else:
        warnings.append("функция «Программная блокировка» не отмечена: листы логики и принципиальные схемы ячеек в пакет не вошли")
    total = 1 + (1 if cells else 0) + sum(sheets_of(p) + (2 + external.SHEETS) * bool(p["principal"]) for p in pages)
    if cells and not power.SOURCE_SHEET:
        warnings.append("лист «Цепи питания и связи»: номер листа в ссылке «См. Лист» не заполнен (лист цепей питания ГШСЗП в пакет ещё не входит)")
    main_project = dict(project)
    stamp = dict(project.get("stamp") or {})
    stamp.setdefault("sheets", str(total))
    main_project["stamp"] = stamp
    doc = build_dxf(main_project, scale)
    msp = doc.modelspace()
    labels = designations(metas, split)
    ox = SHEET_W  # левый край следующего листа
    if cells:
        numbers = [cell_no(i, split) for i in range(len(cells))]
        ox += power.draw(doc, msp, ox, numbers, split, 2)
    number = 3  # номер следующего листа
    for page in pages:
        i = page["index"]
        ox, number = draw_cell_sheets(doc, msp, ox, number, page, cells[i]["code"], blocks, labels[i], voltage)
        if page["principal"]:
            for kind in (principal, terminals):
                kind.draw(doc, msp, ox, page, number)
                ox, number = ox + SHEET_W, number + 1
            ox, number = external.draw(doc, msp, ox, page, number)
    return doc, {"sheets": total, "warnings": warnings}


def build_logic_book(project, drafts=None, scale=None, assumptions=None):
    """Чертёж только из листов логики ячеек (без листа схемы), листы нумеруются с 1.

    project — все его листы логики; drafts — необязательный второй проект, из которого берутся
    только черновые (по РЭ) листы, assumptions — проект для листов-предположений (виды ячеек без правил).
    Все ячейки проектов должны быть из одной серии.
    """
    folder = project["series"]["folder"]
    _, blocks = load_series(folder)
    todo, warnings = [], []
    for n, prj in enumerate([project, drafts, assumptions]):
        if not prj:
            continue
        if prj["series"]["folder"] != folder:
            raise ValueError("Черновики должны быть из той же серии ячеек")
        cells = prj["cells"]
        split = prj.get("split")
        if split is not None and not (0 < split <= len(cells)):
            split = None
        metas = [blocks[c["code"]].meta for c in cells]
        labels = designations(metas, split)
        numbers = [cell_no(i, split) for i in range(len(cells))]
        pages, warn = logic.plan(cells, labels, metas, split, numbers, str(prj.get("voltage", "10")), assume=(n == 2))
        for page in pages:
            if (n == 1 and (not page["draft"] or page["assumption"])) or (n == 2 and not page["assumption"]):
                continue
            todo.append((page, cells[page["index"]]["code"], labels[page["index"]], str(prj.get("voltage", "10"))))
        if not n:
            warnings += warn
    if not todo:
        raise ValueError("В проекте нет ячеек, для которых есть лист логики")
    codes = []
    for _, code, _, _ in todo:
        if code not in codes:
            codes.append(code)
    # заготовка документа со слоями, стилями и нужными блоками; лист схемы из неё убирается
    doc = build_dxf({"series": project["series"], "cells": [{"code": c} for c in codes], "split": None}, scale, sheet=False)
    msp = doc.modelspace()
    msp.delete_all_entities()
    ox, number = 0.0, 1
    for page, code, labels, voltage in todo:
        ox, number = draw_cell_sheets(doc, msp, ox, number, page, code, blocks, labels, voltage)
    return doc, {"sheets": number - 1, "warnings": warnings}


def save_doc(doc, out_path):
    """Сохраняет чертёж в .dxf или .dwg (по расширению)."""
    ext = os.path.splitext(out_path)[1].lower()
    if ext == ".dxf":
        doc.saveas(out_path)
    elif ext == ".dwg":
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dxf = os.path.join(tmp, "scheme.dxf")
            doc.saveas(tmp_dxf)
            dxf_to_dwg(tmp_dxf, out_path)
    else:
        raise ValueError("Расширение выходного файла должно быть .dxf или .dwg")


# ---------------------------------------------------------------- DWG

def find_accore():
    hits = sorted(glob.glob(r"C:\Program Files\Autodesk\AutoCAD 20*\accoreconsole.exe"), reverse=True)
    return hits[0] if hits else None


def dxf_to_dwg(dxf_path, dwg_path, version="2018", timeout=180):
    """Конвертация DXF в DWG через AutoCAD Core Console; бросает RuntimeError, если не вышло."""
    exe = find_accore()
    if not exe:
        raise RuntimeError("Не найден accoreconsole.exe (AutoCAD). Откройте DXF в AutoCAD или nanoCAD и сохраните как DWG.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # ASCII-пути: консоль AutoCAD плохо дружит с кириллицей
        src = os.path.join(tmp, "in.dxf")
        dst = os.path.join(tmp, "out.dwg")
        scr = os.path.join(tmp, "run.scr")
        shutil.copyfile(dxf_path, src)
        with open(scr, "w", encoding="ascii") as f:
            f.write("_.SAVEAS\n%s\n%s\n_.QUIT\nY\n" % (version, dst))
        proc = subprocess.Popen([exe, "/i", src, "/s", scr, "/l", "en-US"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            # Консоль после SAVEAS может не выйти сама: ждём файл, затем даём секунду на запись и завершаем процесс.
            start = time.time()
            while time.time() - start < timeout:
                if os.path.isfile(dst) and proc.poll() is None:
                    size = os.path.getsize(dst)
                    time.sleep(1.5)
                    if os.path.getsize(dst) == size and size > 0:
                        break
                if proc.poll() is not None:
                    break
                time.sleep(0.5)
        finally:
            if proc.poll() is None:
                proc.kill()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
        if not os.path.isfile(dst) or os.path.getsize(dst) == 0:
            raise RuntimeError("AutoCAD не создал DWG (accoreconsole завершился без файла).")
        shutil.copyfile(dst, dwg_path)


def export(project, out_path, scale=None):
    """Строит пакет документации и сохраняет в .dxf или .dwg (по расширению). Возвращает сведения о пакете."""
    doc, info = build_package(project, scale)
    ext = os.path.splitext(out_path)[1].lower()
    if ext == ".dxf":
        doc.saveas(out_path)
        return info
    if ext == ".dwg":
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dxf = os.path.join(tmp, "scheme.dxf")
            doc.saveas(tmp_dxf)
            dxf_to_dwg(tmp_dxf, out_path)
        return info
    raise ValueError("Расширение выходного файла должно быть .dxf или .dwg")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project")
    ap.add_argument("out")
    ap.add_argument("--scale", type=float, default=None, help="масштаб блоков; по умолчанию подбирается по ширине листа A3")
    ap.add_argument("--logic-only", action="store_true", help="чертёж только из листов логики ячеек")
    ap.add_argument("--drafts", help="второй проект, из которого добавить черновые листы по РЭ (с --logic-only)")
    ap.add_argument("--assumptions", help="проект для листов-предположений по видам ячеек без правил (с --logic-only)")
    a = ap.parse_args()
    project = json.load(open(a.project, encoding="utf-8"))
    if a.logic_only:
        drafts = json.load(open(a.drafts, encoding="utf-8")) if a.drafts else None
        guess = json.load(open(a.assumptions, encoding="utf-8")) if a.assumptions else None
        doc, info = build_logic_book(project, drafts, a.scale, guess)
        save_doc(doc, a.out)
    else:
        info = export(project, a.out, a.scale)
    print("%s: листов %d" % (a.out, info["sheets"]))
    for w in info["warnings"]:
        print(" -", w)


if __name__ == "__main__":
    main()
