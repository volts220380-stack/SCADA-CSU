"""Выгрузка ячеек СВ и СР из векторного PDF проекта «Схема 1 и 2 секции» в data/sections_cells.json.

Источник — чертёж заказчика (одна страница A4, схема повёрнута на 90°, линии и кружки векторные,
подписи уже превращены в контуры и отбрасываются). Из чертежа берутся две ячейки:
  SV — секционный выключатель (Q3, QS3, индикатор CG5/DXN5, начало перемычки);
  SR — секционный разъединитель, он же СВН (QFN2, индикатор CG6/DXN6, конец перемычки).
Перемычка между ячейками в блок не входит (её рисует интерфейс), ось каждой ячейки доходит до угла
перемычки. Значки ТС и ТИ (оранжевые ромбы и синие круги) пока не выгружаются.

Координаты в JSON — «пиксели» системы КРУЭ (1 пункт PDF = 3 пикселя), начало — точка оси на шине,
ось y вниз. Нужен `pdftocairo` (poppler). Запуск:

    python tools/cellgen/extract_sections.py "<путь к Схема 1 и 2 секции.pdf>"
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

BUS_X = 322.0
K = 3.0
CELLS = {
    # код: (y оси на листе в пунктах, диапазон y ячейки)
    "SV": (404.3, 369, 426),
    "SR": (460.4, 443, 515),
}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sections_cells.json")


def parse(svg):
    s = open(svg, encoding="utf-8").read()
    body = s[s.index("</defs>"):]
    out = []
    for m in re.finditer(r"<path ([^>]*?)/>", body):
        a = m.group(1)
        d = re.search(r' d="([^"]*)"', a).group(1)
        fill = re.search(r'fill="([^"]*)"', a).group(1)
        st = re.search(r'stroke="rgb\(([^)]*)\)"', a)
        stroke = tuple(round(float(x.strip("% "))) for x in st.group(1).split(",")) if st else None
        t = re.search(r"matrix\(([^)]*)\)", a)
        mt = [float(x) for x in t.group(1).split(",")] if t else [1, 0, 0, 1, 0, 0]
        out.append((fill, stroke, mt, re.findall(r"[MLCZ]|-?[\d.]+(?:e-?\d+)?", d)))
    return out


def segments(mt, toks):
    a, b, c, d, e, f = mt
    T = lambda x, y: (a * x + c * y + e, b * x + d * y + f)
    out, cur, start, cmd, i = [], None, None, None, 0
    while i < len(toks):
        t = toks[i]
        if t in "MLCZ":
            cmd = t
            i += 1
            if t == "Z" and cur and start and cur != start:
                out.append(("L", cur, start))
                cur = start
            continue
        if cmd == "M":
            cur = start = T(float(toks[i]), float(toks[i + 1]))
            i += 2
            cmd = "L"
        elif cmd == "L":
            n = T(float(toks[i]), float(toks[i + 1]))
            out.append(("L", cur, n))
            cur = n
            i += 2
        elif cmd == "C":
            p = [T(float(toks[i + k]), float(toks[i + k + 1])) for k in (0, 2, 4)]
            out.append(("C", cur, *p))
            cur = p[2]
            i += 6
        else:
            i += 1
    return out


def flatten(seg, n=6):
    _, p0, p1, p2, p3 = seg
    return [tuple((1 - t) ** 3 * p0[j] + 3 * (1 - t) ** 2 * t * p1[j] + 3 * (1 - t) * t ** 2 * p2[j] + t ** 3 * p3[j] for j in (0, 1)) for t in (k / n for k in range(n + 1))]


def main():
    pdf = sys.argv[1]
    with tempfile.TemporaryDirectory() as tmp:
        svg = os.path.join(tmp, "p.svg")
        subprocess.run(["pdftocairo", "-svg", pdf, svg], check=True)
        paths = parse(svg)
    result = {}
    for code, (ay, y0, y1) in CELLS.items():
        # лист повёрнут: вдоль оси ячейки идёт x (от шины к низу), поперёк — y
        conv = lambda p: (round((p[1] - ay) * K, 2), round((BUS_X - p[0]) * K, 2))
        items, dots, small = [], [], []
        for fill, stroke, mt, toks in paths:
            sg = segments(mt, toks)
            if not sg:
                continue
            pts = [p for q in sg for p in q[1:]]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            if not (y0 <= cy <= y1 and 225 <= cx <= 335):
                continue
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if cx > 319.5:  # метки узла на шине рисует интерфейс
                continue
            if fill != "none":  # заливка: точки соединения (набор тонких секторов)
                if w < 4 and h < 4:
                    dots.append((cx, cy))
                continue
            if stroke is None or stroke != (0, 0, 0):  # ТС/ТИ пока не берём
                continue
            if w < 4 and h < 4 and len(sg) >= 8:  # маленький кружок: контур вокруг точки соединения или контакт
                small.append((cx, cy, w))
                continue
            if all(s[0] == "C" for s in sg) and len(sg) >= 4 and math.dist(sg[0][1], sg[-1][4]) < 0.05 and abs(w - h) < 0.3:
                items.append(["circle", *conv((cx, cy)), round(w / 2 * K, 2)])
                continue
            poly = []
            for s_ in sg:
                piece = [s_[1], s_[2]] if s_[0] == "L" else flatten(s_)
                if poly and math.dist(poly[-1], piece[0]) < 0.05:
                    poly.extend(piece[1:])
                else:
                    if len(poly) >= 2:
                        items.append(["poly", [conv(p) for p in poly]])
                    poly = list(piece)
            if len(poly) >= 2:
                items.append(["poly", [conv(p) for p in poly]])
        merged = []
        for d in dots:
            for m in merged:
                if abs(m[0] - d[0]) < 3.5 and abs(m[1] - d[1]) < 3.5:
                    m[0], m[1] = (m[0] + d[0]) / 2, (m[1] + d[1]) / 2
                    break
            else:
                merged.append([d[0], d[1]])
        for d in merged:
            items.append(["dot", *conv(d), 4.8])
        for cx, cy, w in small:  # контакты (кружки), не совпадающие с точками соединения
            if not any(abs(m[0] - cx) < 3.5 and abs(m[1] - cy) < 3.5 for m in merged):
                items.append(["circle", *conv((cx, cy)), round(w / 2 * K, 2)])
        result[code] = items
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"source": "Схема 1 и 2 секции.pdf", "cells": result}, f, ensure_ascii=False, separators=(",", ":"))
    print({k: len(v) for k, v in result.items()}, "->", OUT)


if __name__ == "__main__":
    main()
