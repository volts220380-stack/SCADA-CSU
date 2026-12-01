"""Выгрузка рамки и основной надписи листа A3 из векторного PDF «Формат оформления нормальной схемы».

Из PDF берутся только линии и логотип (стандартные подписи граф, поля и текст логотипа пишет sheet.py
текстовыми объектами, чтобы их можно было править). Результат — data/sheet_a3.json, координаты в мм,
начало в левом нижнем углу листа, ось y вверх.

    python backend/generators/dwg/extract_sheet.py "<путь к PDF>"
"""
import json
import os
import re
import subprocess
import sys
import tempfile

MM = 25.4 / 72
H = 297.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sheet_a3.json")
# области шаблона (x0, x1, y0, y1 в мм, y сверху вниз): левая полоса, основная надпись, правый верхний угол, рамка
REGIONS = [(0, 20.3, 0, 297), (229.7, 420, 236.7, 297), (394, 420, 0, 25)]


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
        sw = re.search(r'stroke-width="([\d.]+)"', a)
        t = re.search(r"matrix\(([^)]*)\)", a)
        mt = [float(x) for x in t.group(1).split(",")] if t else [1, 0, 0, 1, 0, 0]
        toks = re.findall(r"[MLCZ]|-?[\d.]+(?:e-?\d+)?", d)
        out.append((fill, stroke, float(sw.group(1)) if sw else None, mt, toks))
    return out


def polylines(mt, toks):
    """Список ломаных (кривые заменяются хордами) в мм, y вверх."""
    a, b, c, d, e, f = mt
    T = lambda x, y: ((a * x + c * y + e) * MM, H - (b * x + d * y + f) * MM)
    polys, cur, i, cmd = [], None, 0, None
    while i < len(toks):
        t = toks[i]
        if t in "MLCZ":
            cmd = t
            i += 1
            if t == "Z" and cur and len(cur) > 1:
                cur.append(cur[0])
            continue
        if cmd == "M":
            cur = [T(float(toks[i]), float(toks[i + 1]))]
            polys.append(cur)
            i += 2
            cmd = "L"
        elif cmd == "L":
            cur.append(T(float(toks[i]), float(toks[i + 1])))
            i += 2
        elif cmd == "C":
            cur.append(T(float(toks[i + 4]), float(toks[i + 5])))
            i += 6
        else:
            i += 1
    return [p for p in polys if len(p) >= 2]


def main():
    pdf = sys.argv[1]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        svg = os.path.join(tmp, "p.svg")
        subprocess.run(["pdftocairo", "-svg", pdf, svg], check=True)
        paths = parse(svg)
    lines, fills = [], []  # fills оставлен для совместимости формата JSON (пустой)
    for fill, stroke, sw, mt, toks in paths:
        pls = polylines(mt, toks)
        if not pls:
            continue
        xs = [p[0] for pl in pls for p in pl]
        ys = [p[1] for pl in pls for p in pl]
        cx, cyd = (min(xs) + max(xs)) / 2, H - (min(ys) + max(ys)) / 2
        inside = any(x0 <= cx <= x1 and y0 <= cyd <= y1 for x0, x1, y0, y1 in REGIONS)
        long_frame = fill == "none" and stroke == (0, 0, 0) and sw and sw >= 1.0 and (max(xs) - min(xs) > 150 or max(ys) - min(ys) > 150)
        if not (inside or long_frame):
            continue
        if fill == "none" and stroke == (0, 0, 0):
            w = 0.5 if sw and sw >= 1.0 else 0.25
            for pl in pls:
                lines.append({"w": w, "p": [[round(x, 3), round(y, 3)] for x, y in pl]})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # убрать вырожденные и повторяющиеся ломаные (в PDF рамки нарисованы замкнутыми контурами с повторами)
    seen, uniq = set(), []
    for ln in lines:
        pts = [tuple(p) for p in ln["p"]]
        key = (ln["w"], tuple(sorted(set(pts))))
        if len(set(pts)) < 2 or key in seen:
            continue
        seen.add(key)
        uniq.append(ln)
    lines = uniq
    json.dump({"source": "Формат оформления нормальной схемы.pdf", "lines": lines, "logo": fills}, open(OUT, "w", encoding="utf-8"), separators=(",", ":"))
    print(len(lines), "линий,", len(fills), "заливок логотипа ->", OUT)


if __name__ == "__main__":
    main()
