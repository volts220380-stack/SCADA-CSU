"""Ядро генератора блоков ячеек: примитивы и выгрузка в SVG и DXF.

Координаты при описании ячеек задаются в пикселях исходной схемы (ось y вниз)
относительно точки пересечения оси ячейки и шины. Масштаб PX_PER_UNIT переводит
пиксели в условные единицы чертежа (1 единица = 1 мм на листе).
"""
import json
import math
import os

PX_PER_UNIT = 3.0

LAYER_STYLE = {
    None: ("#111", 7, None),
    "STD": ("#111", 7, "STD"),
    "OPT": ("#d62027", 1, "OPT"),
    "ALT": ("#0a84d0", 5, "ALT"),
    "BUS": ("#111", 7, "BUS"),
}


class Cell:
    def __init__(self, code, title, bus_half_width=155):
        self.code = code
        self.title = title
        self.items = []
        self.bus_half_width = bus_half_width
        self.dashed = False
        self.no_port = False
        self.tags = []
        self.layer = None
        self.layers = []

    def tag(self, kind, x, y, anchor="start", n=1, order=0):
        """Место позиционного обозначения (Q, QS, QSG, QFN, CG, DXN, FV, FU, TV, TA, T).

        x, y в тех же пикселях, что и геометрия; в cells.json уходят в единицах чертежа
        (как координаты SVG). n=3 — группа из трёх фаз (FU1-FU3). Номера выдаёт интерфейс.
        """
        t = {"kind": kind, "x": round(x / PX_PER_UNIT, 2), "y": round(y / PX_PER_UNIT, 2), "anchor": anchor, "n": n}
        if order:  # номера внутри ячейки выдаются сначала тегам с меньшим order, затем сверху вниз
            t["order"] = order
        self.tags.append(t)

    def _add(self, item):
        self.items.append(item)
        self.layers.append(self.layer)

    def line(self, x1, y1, x2, y2):
        if self.dashed:
            n = max(1, int(math.hypot(x2 - x1, y2 - y1) // 12))
            for i in range(n):
                a, b = (2 * i) / (2 * n - 1), (2 * i + 1) / (2 * n - 1)
                self._add(("line", x1 + (x2 - x1) * a, y1 + (y2 - y1) * a, x1 + (x2 - x1) * b, y1 + (y2 - y1) * b))
            return
        self._add(("line", x1, y1, x2, y2))

    def poly(self, pts, closed=False):
        if self.dashed:
            pts = list(pts) + ([pts[0]] if closed else [])
            for a, b in zip(pts, pts[1:]):
                self.line(a[0], a[1], b[0], b[1])
            return
        self._add(("poly", list(pts), closed))

    def rect(self, x1, y1, x2, y2):
        self.poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], True)

    def circle(self, cx, cy, r):
        if self.dashed:
            for a in range(0, 360, 30):
                self._add(("arc", cx, cy, r, a, a + 15))
            return
        self._add(("circle", cx, cy, r))

    def arc(self, cx, cy, r, a0, a1):
        self._add(("arc", cx, cy, r, a0, a1))

    def dot(self, cx, cy, r=3):
        self._add(("dot", cx, cy, r))

    def axis_port(self):
        """Свободный нижний конец главной вертикали ячейки (x около 0) в единицах чертежа или None.

        Сюда подключается перемычка между секциями. Нужна вертикаль длиной не менее 100 пикселей;
        конец берётся по самому нижнему вертикальному отрезку на оси. Если ось заканчивается
        трансформатором (окружность на оси), свободного вывода нет.
        """
        if self.no_port:
            return None
        end, long_seg = None, False
        for it in self.items:
            if it[0] == "line":
                segs = [((it[1], it[2]), (it[3], it[4]))]
            elif it[0] == "poly":
                pts = it[1]
                segs = list(zip(pts, pts[1:]))
            else:
                continue
            for (x1, y1), (x2, y2) in segs:
                if abs(x1) < 3 and abs(x2) < 3 and abs(y2 - y1) >= 5:
                    long_seg = long_seg or abs(y2 - y1) >= 100
                    y = max(y1, y2)
                    if end is None or y > end:
                        end = y
        if end is None or not long_seg:
            return None
        for it in self.items:
            if it[0] == "circle" and abs(it[1]) < 30 and it[2] - it[3] <= end + 8 and it[2] + it[3] >= end - 8:
                return None
        return {"x": 0, "y": round(end / PX_PER_UNIT, 2)}

    def bounds(self):
        xs, ys = [], []
        for it in self.items:
            k = it[0]
            if k == "line":
                xs += [it[1], it[3]]
                ys += [it[2], it[4]]
            elif k == "poly":
                xs += [p[0] for p in it[1]]
                ys += [p[1] for p in it[1]]
            elif k in ("circle", "arc", "dot"):
                r = it[3]
                xs += [it[1] - r, it[1] + r]
                ys += [it[2] - r, it[2] + r]
        return min(xs), min(ys), max(xs), max(ys)

    def to_svg(self, stroke="#111", sw=0.5):
        x0, y0, x1, y1 = self.bounds()
        m = 6
        u = lambda v: round(v / PX_PER_UNIT, 2)
        vb = (u(x0) - m, u(y0) - m, u(x1 - x0) + 2 * m, u(y1 - y0) + 2 * m)
        out = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="%g %g %g %g" '
            'fill="none" stroke="%s" stroke-width="%g" stroke-linecap="round" '
            'stroke-linejoin="round">' % (*vb, stroke, sw),
            "<title>%s</title>" % self.title,
        ]
        for it, lay in zip(self.items, self.layers):
            k = it[0]
            col = LAYER_STYLE[lay][0]
            wrap = lay == "BUS" or col != "#111"
            if lay == "BUS":
                out.append('<g class="bus">')
            elif col != "#111":
                out.append('<g stroke="%s" fill="none">' % col)
            if k == "line":
                out.append('<line x1="%g" y1="%g" x2="%g" y2="%g"/>' % tuple(u(v) for v in it[1:]))
            elif k == "poly":
                pts = " ".join("%g,%g" % (u(x), u(y)) for x, y in it[1])
                out.append('<%s points="%s"/>' % ("polygon" if it[2] else "polyline", pts))
            elif k == "circle":
                out.append('<circle cx="%g" cy="%g" r="%g"/>' % (u(it[1]), u(it[2]), u(it[3])))
            elif k == "dot":
                out.append('<circle cx="%g" cy="%g" r="%g" fill="%s" stroke="none"/>' % (u(it[1]), u(it[2]), u(it[3]), stroke))
            elif k == "arc":
                cx, cy, r, a0, a1 = it[1:]
                p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
                p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
                large = 1 if (a1 - a0) % 360 > 180 else 0
                out.append('<path d="M%g %gA%g %g 0 %d 1 %g %g"/>' % (u(p0[0]), u(p0[1]), u(r), u(r), large, u(p1[0]), u(p1[1])))
            if wrap:
                out.append("</g>")
        out.append("</svg>")
        return "\n".join(out)

    def to_dxf_block(self, doc):
        """Создаёт блок в документе ezdxf. Ось y переворачивается (в DXF y вверх)."""
        blk = doc.blocks.new(name=self.code)
        u = lambda v: v / PX_PER_UNIT
        for it, lay in zip(self.items, self.layers):
            k = it[0]
            at = {"layer": LAYER_STYLE[lay][2]} if LAYER_STYLE[lay][2] else {}
            if k == "line":
                blk.add_line((u(it[1]), -u(it[2])), (u(it[3]), -u(it[4])), dxfattribs=at)
            elif k == "poly":
                blk.add_lwpolyline([(u(x), -u(y)) for x, y in it[1]], close=it[2], dxfattribs=at)
            elif k == "circle":
                blk.add_circle((u(it[1]), -u(it[2])), u(it[3]), dxfattribs=at)
            elif k == "dot":
                h = blk.add_hatch(color=7, dxfattribs=at)
                h.paths.add_polyline_path(
                    [(u(it[1]) + u(it[3]) * math.cos(t * math.pi / 8), -u(it[2]) + u(it[3]) * math.sin(t * math.pi / 8)) for t in range(16)],
                    is_closed=True,
                )
            elif k == "arc":
                cx, cy, r, a0, a1 = it[1:]
                blk.add_arc((u(cx), -u(cy)), u(r), (-a1) % 360, (-a0) % 360, dxfattribs=at)
        return blk


def ground(c, x, y, w=14, step=8):
    """Знак заземления: вертикальная связь сверху вниз, три убывающие черты."""
    c.line(x, y, x, y + step * 0.5)
    for i, hw in enumerate((w, w * 0.65, w * 0.3)):
        yy = y + step * 0.5 + i * step * 0.55
        c.line(x - hw, yy, x + hw, yy)


def ground_side(c, x, y, h=14):
    """Знак заземления, повёрнутый на 90 градусов (три вертикальные черты)."""
    for i, hh in enumerate((h, h * 0.65, h * 0.3)):
        xx = x + i * 7
        c.line(xx, y - hh, xx, y + hh)
    c.line(x + 14, y, x + 20, y)


def ground_switch(c, x_far, y, x_contact):
    """Заземлитель трёхпозиционного аппарата: знак земли слева, точка, линия и черта у контакта.

    Отдельного обозначения нет: по проектам заказчика он называется «ЗН QS1» / «ЗН QFN1».
    QSG получают только заземлители сборных шин (blade(..., "QSG")).
    """
    ground_side(c, x_far, y, 12)
    c.dot(x_far + 26, y, 3)
    c.line(x_far + 20, y, x_contact, y)
    c.line(x_contact, y - 9, x_contact, y + 9)


def roller_contact(c, x, y):
    """Шинный контакт: поперечная черта с кружком под ней."""
    c.line(x - 17, y, x + 17, y)
    c.circle(x, y + 9, 9)


def blade(c, x_top, y_top, x_bot, y_bot, kind="QS"):
    """Нож разъединителя; kind — обозначение (QS, QFN, QSG) или None."""
    if kind:
        c.tag(kind, max(x_top, x_bot) + 8, (y_top + y_bot) / 2, "start")
    c.line(x_top, y_top, x_bot, y_bot)


def cable_end(c, x, y):
    """Кабельная заделка: треугольник вершиной вниз."""
    c.poly([(x - 10, y), (x + 10, y), (x, y + 20)], True)


def voltage_indicator(c, x, y):
    """Индикатор напряжения: конденсатор, лампа (круг с крестом), заземление."""
    c.tag("CG", x - 22, y + 22, "end")
    c.tag("DXN", x - 22, y + 60, "end")
    c.line(x, y, x, y + 18)
    c.line(x - 18, y + 18, x + 18, y + 18)
    c.line(x - 18, y + 25, x + 18, y + 25)
    c.line(x, y + 25, x, y + 42)
    cy = y + 60
    c.circle(x, cy, 18)
    d = 18 * 0.7071
    c.line(x - d, cy - d, x + d, cy + d)
    c.line(x - d, cy + d, x + d, cy - d)
    c.line(x, cy + 18, x, cy + 33)
    ground(c, x, y + 78, 15, 10)


def varistor(c, x, y):
    """ОПН: прямоугольник с диагональной стрелкой, заземление снизу."""
    c.tag("FV", x + 14, y + 47, "start", 3)
    c.line(x, y, x, y + 27)
    c.rect(x - 8, y + 27, x + 8, y + 67)
    c.line(x - 7, y + 58, x + 7, y + 36)
    c.line(x + 7, y + 36, x + 7, y + 44)
    c.line(x, y + 67, x, y + 82)
    ground(c, x, y + 82, 15, 10)


def fuse(c, x, y, h=37):
    c.tag("FU", x + 14, y + h / 2, "start", 3)
    c.rect(x - 8, y, x + 8, y + h)


def three_winding(c, x, y):
    """Трёхобмоточный ТН: три пересекающиеся окружности."""
    c.tag("TV", x - 38, y + 12, "end")
    c.circle(x - 13, y + 17, 16)
    c.circle(x + 13, y + 17, 16)
    c.circle(x, y - 5, 16)


def two_winding(c, x, y):
    """ТСН: две пересекающиеся окружности."""
    c.tag("T", x - 20, y + 11, "end")
    c.circle(x, y, 15)
    c.circle(x, y + 22, 15)


def coil(c, x, y, side="left", n=3, r=5.5):
    """Обмотка трансформатора тока: n полуокружностей одна под другой."""
    for i in range(n):
        cy = y + r + i * 2 * r
        if side == "left":
            c.arc(x, cy, r, 90, 270)
        else:
            c.arc(x, cy, r, -90, 90)


def motor(c, x, y):
    c.circle(x, y, 26)
    c.line(x - 10, y + 8, x - 10, y - 8)
    c.line(x - 10, y - 8, x, y + 4)
    c.line(x, y + 4, x + 10, y - 8)
    c.line(x + 10, y - 8, x + 10, y + 8)


def breaker(c, x, y, motor_dashed=False):
    """Выключатель в рамке с приводом (M). Верх рамки в точке (x, y)."""
    c.tag("Q", x - 40, y + 12, "end")
    c.rect(x - 32, y, x + 31, y + 78)
    c.line(x, y, x, y + 14)
    c.line(x - 4, y + 10, x + 4, y + 18)
    c.line(x - 4, y + 18, x + 4, y + 10)
    c.line(x, y + 18, x - 16, y + 50)
    c.line(x, y + 78, x, y + 98)
    c.line(x - 6, y + 98, x + 6, y + 98)
    my = y + 40
    if motor_dashed:
        for xx in range(x + 6, x + 56, 10):
            c.line(xx, my, xx + 5, my)
    else:
        c.line(x - 8, my, x + 64, my)
    motor(c, x + 90, my)


def bus(c, hw=None):
    """Шина ячейки; лежит на отдельном слое BUS (в SVG класс bus), чтобы интерфейс мог рисовать общую шину секции."""
    hw = hw or c.bus_half_width
    prev, c.layer = c.layer, "BUS"
    c.line(-hw, 0, hw - 1, 0)
    c.layer = prev


GROUP_ORDER = [
    "Вводные ячейки", "Отходящие линии", "Вводные и отходящие", "Ячейки ТН",
    "Секционные ячейки", "Заземление шин", "Ячейки ТСН", "Прочие",
]


def build_series(out_dir, series, title, variant, builders, groups=None):
    """Собирает SVG, общий DXF с блоками, cells.json и preview.html для набора ячеек."""
    import ezdxf

    os.makedirs(out_dir, exist_ok=True)
    doc = ezdxf.new("R2010")
    for name, (_, aci, lname) in LAYER_STYLE.items():
        if lname:
            doc.layers.add(lname, color=aci)
    cells = [b() for b in builders]
    meta = []
    for c in cells:
        with open(os.path.join(out_dir, c.code + ".svg"), "w", encoding="utf-8") as f:
            f.write(c.to_svg())
        c.to_dxf_block(doc)
        group = (groups or {}).get(c.code, "Прочие")
        assert group in GROUP_ORDER, group
        port = None if group == "Заземление шин" else c.axis_port()
        meta.append({"code": c.code, "title": c.title, "group": group, "svg": c.code + ".svg", "port": port, "tags": c.tags, "dxf_block": c.code})
    doc.saveas(os.path.join(out_dir, series + ".dxf"))
    with open(os.path.join(out_dir, "cells.json"), "w", encoding="utf-8") as f:
        json.dump({"series": title, "variant": variant, "cells": meta}, f, ensure_ascii=False, indent=2)
    sheet = ["<!doctype html><meta charset=utf-8><title>%s</title>"
             "<body style='font:14px sans-serif;display:flex;flex-wrap:wrap;gap:16px;padding:16px'>" % title]
    for c in cells:
        sheet.append("<figure style='margin:0;width:320px'>%s<figcaption><b>%s</b> — %s</figcaption></figure>" % (c.to_svg(), c.code, c.title))
    with open(os.path.join(out_dir, "preview.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(sheet))
    print("OK: %d ячеек -> %s" % (len(cells), os.path.abspath(out_dir)))
