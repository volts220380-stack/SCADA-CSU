"""Выгрузка векторной схемы главных цепей КРУ ИРиС из PDF в data/kru_cells.json.

В отличие от КРУЭ, КСО-Т и КРУС, схемы КРУ в презентации векторные, поэтому
геометрия берётся из PDF без перерисовки. Нужен `pdftocairo` (poppler).
Результат (JSON) лежит в репозитории, так что запускать скрипт нужно только при
смене исходного PDF:

    python tools/cellgen/extract_kru.py "<путь к presentation_iris_kru.pdf>" [страница]

На страницах 13, 22, 37 и 47 схемы геометрически одинаковы (проверено по числу
путей и положению шин); по умолчанию берётся страница 13.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

BUS_Y = 242.1
# Оси ячеек (x в пунктах PDF) и границы по x, по которым пути делятся между ячейками.
CELLS = [
    ("KRU_1", 410, 374, 449),
    ("KRU_2", 483, 449, 524),
    ("KRU_3", 560, 524, 592),
    ("KRU_4", 617, 592, 652),
    ("KRU_5", 690, 652, 722),
    ("KRU_6", 738, 722, 755),
]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "kru_cells.json")


def layer_of(col):
    r, g, b = col
    if r < 30 and g < 30 and b < 30:
        return "STD"
    return "OPT" if r > b else "ALT"


def parse_svg(fn):
    s = open(fn, encoding="utf-8").read()
    out = []
    for m in re.finditer(r"<path ([^>]*?)/>", s):
        a = m.group(1)
        if "stroke=" not in a or 'fill="none"' not in a:
            continue
        d = re.search(r' d="([^"]*)"', a).group(1)
        col = re.search(r'stroke="rgb\(([^)]*)\)"', a).group(1)
        col = tuple(round(float(x.strip("% "))) for x in col.split(","))
        t = re.search(r"matrix\(([^)]*)\)", a)
        mt = [float(x) for x in t.group(1).split(",")] if t else [1, 0, 0, 1, 0, 0]
        out.append((col, mt, re.findall(r"[MLCZ]|-?[\d.]+", d)))
    return out


def to_segments(mt, toks):
    a, b, c, d, e, f = mt
    T = lambda x, y: (a * x + c * y + e, b * x + d * y + f)
    segs, cur, start, cmd, i = [], None, None, None, 0
    while i < len(toks):
        t = toks[i]
        if t in "MLCZ":
            cmd = t
            i += 1
            if t == "Z" and cur and start and cur != start:
                segs.append(("L", cur, start))
                cur = start
            continue
        if cmd == "M":
            cur = start = T(float(toks[i]), float(toks[i + 1]))
            i += 2
            cmd = "L"
        elif cmd == "L":
            n = T(float(toks[i]), float(toks[i + 1]))
            segs.append(("L", cur, n))
            cur = n
            i += 2
        elif cmd == "C":
            p = [T(float(toks[i + k]), float(toks[i + k + 1])) for k in (0, 2, 4)]
            segs.append(("C", cur, *p))
            cur = p[2]
            i += 6
        else:
            i += 1
    return segs


def flatten(seg, n=8):
    _, p0, p1, p2, p3 = seg
    pts = []
    for k in range(n + 1):
        t = k / n
        pts.append(tuple((1 - t) ** 3 * p0[j] + 3 * (1 - t) ** 2 * t * p1[j] + 3 * (1 - t) * t ** 2 * p2[j] + t ** 3 * p3[j] for j in (0, 1)))
    return pts


def main():
    pdf = sys.argv[1]
    page = sys.argv[2] if len(sys.argv) > 2 else "13"
    with tempfile.TemporaryDirectory() as tmp:
        svg = os.path.join(tmp, "p.svg")
        subprocess.run(["pdftocairo", "-f", page, "-l", page, "-svg", pdf, svg], check=True)
        paths = parse_svg(svg)
    cells = {name: [] for name, *_ in CELLS}
    for col, mt, toks in paths:
        segs = to_segments(mt, toks)
        if not segs:
            continue
        xs = [p[0] for s in segs for p in s[1:]]
        cx = (min(xs) + max(xs)) / 2
        for name, ax, x0, x1 in CELLS:
            if x0 <= cx < x1:
                break
        else:
            continue
        lay = layer_of(col)
        rel = lambda p: (round(p[0] - ax, 2), round(p[1] - BUS_Y, 2))
        if len(segs) == 4 and all(s[0] == "C" for s in segs) and math.dist(segs[0][1], segs[-1][4]) < 0.05:
            pts = [s[1] for s in segs]
            mx = sum(p[0] for p in pts) / 4
            my = sum(p[1] for p in pts) / 4
            r = sum(math.dist(p, (mx, my)) for p in pts) / 4
            cells[name].append(["circle", *rel((mx, my)), round(r, 2), lay])
            continue
        poly = []
        for s in segs:
            piece = [s[1], s[2]] if s[0] == "L" else flatten(s)
            if poly and math.dist(poly[-1], piece[0]) < 0.05:
                poly.extend(piece[1:])
            else:
                if len(poly) >= 2:
                    cells[name].append(["poly", [rel(p) for p in poly], lay])
                poly = list(piece)
        if len(poly) >= 2:
            cells[name].append(["poly", [rel(p) for p in poly], lay])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"source": "presentation_iris_kru.pdf, стр. %s" % page, "cells": cells}, f, ensure_ascii=False, separators=(",", ":"))
    print({k: len(v) for k, v in cells.items()}, "->", OUT)


if __name__ == "__main__":
    main()
