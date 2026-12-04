"""Лист «Цепи питания и связи»: питание шинок ОБ по ячейкам и связь ЭНКМ-3 с модулями МСЗП.16.8.4.

Повторяет лист 5 чертежа заказчика КРУЭ V6 (формат А4, форма 2а). Меняется только число ячеек: на каждую
ячейку проекта — клеммы шинок и модуль МСЗП с тем же номером (ячейка N → модуль AN). Верхний ряд каждой
схемы — секция 1, нижний — секция 2; без границы секций ряд один. Если в ряду больше четырёх ячеек, лист
расширяется вправо (А3, А4×3, А4×4 …), высота и шаг ячеек не меняются.

Изображение ЭНКМ-3 и линии рамки — data/power_comm.json (выгружены из чертежа), остальное строится здесь.
Координаты в мм от левого нижнего угла листа, y вверх.
"""
import json
import math
import os

from ezdxf.enums import MTextEntityAlignment as MA
from ezdxf.enums import TextEntityAlignment as TA

HERE = os.path.dirname(os.path.abspath(__file__))
H = 297.0
TITLE = "Цепи питания и связи"

RED, BLUE = 1, 5

# схема питания шинок ОБ
P_X, P_PITCH, P_W = 72.98, 32.0, 28.02      # левый край первой ячейки, шаг и ширина рамки
P_Y, P_HEIGHT, P_ROW = 251.25, 30.0, 37.5   # низ рамки верхнего ряда, высота, сдвиг нижнего ряда
# схема связи
C_X, C_PITCH, C_W = 30.47, 40.0, 37.02
C_Y, C_HEIGHT, C_ROW = 90.68, 61.68, 68.18


def sheet_width(per_row):
    """Ширина листа по числу ячеек в самом длинном ряду и обозначение формата."""
    need = max(210.0, C_PITCH * per_row + 50.0)
    if need <= 210.0:
        return 210.0, "А4"
    if need <= 420.0:
        return 420.0, "А3"
    k = 3
    while True:
        width = {3: 630.0, 4: 841.0}.get(k, 210.0 * k)
        if need <= width:
            return width, "А4×%d" % k
        k += 1


def _data():
    return json.load(open(os.path.join(HERE, "data", "power_comm.json"), encoding="utf-8"))


def _prepare(doc, data):
    for name, color in (("COMM", 7), ("TEXT", 7)):
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    for name, lw in (("SHEET", 25), ("SHEET_THICK", 50)):
        if name not in doc.layers:
            doc.layers.add(name, color=7)
        doc.layers.get(name).dxf.lineweight = lw
    for name, font in (("GOST", "GOST_A_Italic.ttf"), ("ISO", "isocpeur.ttf"), ("ARIAL", "arial.ttf")):
        if name not in doc.styles:
            doc.styles.add(name, font=font)
    if "CADDY_DASH" not in doc.linetypes:
        doc.linetypes.add("CADDY_DASH", pattern=[3.5, 2.0, -1.5], description="__  __  __")
    if "MSZP_TERMINAL" not in doc.blocks:  # клемма: окружность с косой чертой
        b = doc.blocks.new("MSZP_TERMINAL")
        b.add_circle((0, 0), 0.75, dxfattribs={"layer": "0", "color": 0})
        b.add_line((-0.919, -0.919), (0.919, 0.919), dxfattribs={"layer": "0", "color": 0})
    if "MSZP_LUG" not in doc.blocks:  # маркированный наконечник провода на выводе ячейки
        b = doc.blocks.new("MSZP_LUG")
        rect = [(0, 2.75), (6, 2.75), (6, 3.95), (0, 3.95)]
        b.add_hatch(color=0, dxfattribs={"layer": "0"}).paths.add_polyline_path(rect, is_closed=True)
        b.add_lwpolyline(rect, close=True, dxfattribs={"layer": "0", "color": 0})
        b.add_circle((3, 3.35), 0.6, dxfattribs={"layer": "0", "color": 0})
        b.add_line((3, 2.75), (3, 0), dxfattribs={"layer": "0", "color": 0})
    if "ENKM3" not in doc.blocks:
        b = doc.blocks.new("ENKM3")
        a = {"layer": "0", "color": 0}
        for x1, y1, x2, y2 in data["enkm"]["lines"]:
            b.add_line((x1, y1), (x2, y2), dxfattribs=a)
        for p in data["enkm"]["polylines"]:
            b.add_lwpolyline(p["pts"], close=p["closed"], dxfattribs=a)
        for x, y, r in data["enkm"]["circles"]:
            b.add_circle((x, y), r, dxfattribs=a)
        for t in data["enkm"]["texts"]:
            m = b.add_mtext(t["s"], dxfattribs={"layer": "0", "color": 0, "style": "ARIAL", "char_height": t["h"]})
            m.set_location((t["x"], t["y"]), attachment_point=MA(t["att"]))


class _Pen:
    """Рисование в координатах листа, сдвинутого на ox по x."""

    def __init__(self, msp, ox):
        self.msp, self.ox = msp, ox

    def wire(self, *pts, color=256, layer="COMM"):
        pts = [(self.ox + x, y) for x, y in pts]
        if len(pts) == 2:
            self.msp.add_line(pts[0], pts[1], dxfattribs={"layer": layer, "color": color})
        else:
            self.msp.add_lwpolyline(pts, dxfattribs={"layer": layer, "color": color})

    def rect(self, x1, y1, x2, y2, color=256, dashed=False):
        a = {"layer": "COMM", "color": color}
        if dashed:
            a["linetype"] = "CADDY_DASH"
        self.msp.add_lwpolyline([(self.ox + x1, y1), (self.ox + x2, y1), (self.ox + x2, y2), (self.ox + x1, y2)], close=True, dxfattribs=a)

    def text(self, s, x, y, h, align=TA.CENTER, style="ISO", color=256, width=1.0, fit=None):
        if fit:  # сжать, чтобы надпись не вышла за отведённую ширину (двузначные номера ячеек)
            width = min(width, fit / (len(s) * h * 0.64))
        t = self.msp.add_text(s, height=h, dxfattribs={"layer": "TEXT", "style": style, "color": color, "width": width})
        t.set_placement((self.ox + x, y), align=align)

    def block(self, name, x, y, color=256, scale=1.0):
        self.msp.add_blockref(name, (self.ox + x, y), dxfattribs={"layer": "COMM", "color": color, "xscale": scale, "yscale": scale})

    def arc(self, x, y, r):
        self.msp.add_arc((self.ox + x, y), r, 0, 180, dxfattribs={"layer": "COMM"})


def draw_frame(pen, data, width, fmt, page, title=TITLE):
    """Рамка формы 2а: правая часть листа А4 сдвигается к новому правому краю."""
    dw = width - 210.0
    shift = lambda x: x + dw if x >= 195.0 else x
    pen.msp.add_lwpolyline([(pen.ox, 0), (pen.ox + width, 0), (pen.ox + width, H), (pen.ox, H)], close=True, dxfattribs={"layer": "SHEET"})
    for x1, y1, x2, y2, w in data["frame_a4"]:
        if (x1 == x2 and x1 in (0.0, 210.0)) or (y1 == y2 and y1 in (0.0, H)):
            continue  # внешняя граница уже нарисована
        pen.wire((shift(x1), y1), (shift(x2), y2), layer="SHEET_THICK" if w >= 0.5 else "SHEET")
    mid = lambda s, x, y, h=2.5, w=0.8, rot=0: pen.msp.add_text(
        s, height=h, rotation=rot, dxfattribs={"layer": "SHEET", "style": "GOST", "width": w}
    ).set_placement((pen.ox + x, y), align=TA.MIDDLE_CENTER)
    for label, x in (("Изм.", 23.5), ("Лист", 32.0), ("№ докум.", 48.5), ("Подп.", 67.5), ("Дата", 80.0)):
        mid(label, x, 7.5)
    mid("Лист", 200.0 + dw, 16.5)
    mid(str(page), 200.0 + dw, 9.0, 3.5, 1.0)
    mid(title, (85.0 + 195.0 + dw) / 2, 12.5, 5.0, 1.0)
    mid("Копировал", 103.0 + dw / 2, 2.5)
    mid("Формат", 167.0 + dw, 2.5)
    mid(fmt, 195.0 + dw, 2.5, 2.5, 1.0)
    for label, x, y in (("Инв. № подл.", 10.5, 17.5), ("Подп. и дата", 10.5, 47.5), ("Взам. инв. №", 10.5, 77.5), ("Согласовано", 7.5, 115.0)):
        mid(label, x, y, rot=90)


def draw_power(pen, rows, source):
    """Схема питания шинок ОБ. rows — номера ячеек по рядам (секциям), source — номер листа-источника питания."""
    for r, numbers in enumerate(rows):
        dy = -P_ROW * r
        for k, n in enumerate(numbers):
            bx = P_X + P_PITCH * k
            pen.rect(bx, P_Y + dy, bx + P_W, P_Y + P_HEIGHT + dy, color=RED, dashed=True)
            pen.text("Яч. %d" % n, bx + 14.01, 282.4 + dy, 1.5)
            for y, plus, minus in ((273.78 + dy, "881-%d(+EB%d)" % (n, n), "882-%d(-EB%d)" % (n, n)),
                                   (258.78 + dy, "%d601-1(+EC%d)" % (n, n), "%d602-1(-EC%d)" % (n, n))):
                pen.block("MSZP_LUG", bx + 4.77, y)
                pen.block("MSZP_LUG", bx + 17.27, y)
                pen.text(plus, bx + 7.77, y + 4.5, 1.5, fit=12.0)
                pen.text(minus, bx + 20.27, y + 4.5, 1.5, fit=12.0)
                upper, lower = y - 0.75, y - 5.75
                pen.wire((bx + 20.27, y), (bx + 20.27, lower + 0.75))
                pen.block("MSZP_TERMINAL", bx + 7.75, upper)
                pen.block("MSZP_TERMINAL", bx + 20.27, lower)
                if k:  # перемычка от предыдущей ячейки; плюсовая обходит дугой вывод минусовой
                    px = bx - P_PITCH
                    pen.wire((px + 8.5, upper), (px + 19.47, upper))
                    pen.arc(px + 20.27, upper, 0.8)
                    pen.wire((px + 21.07, upper), (bx + 7.0, upper))
                    pen.wire((px + 21.02, lower), (bx + 19.52, lower))
        # подвод питания к первой ячейке ряда
        n, bx = numbers[0], P_X
        for y, plus, minus in ((273.03 + dy, "881-%d(+EB%d)" % (n, n), "882-%d(-EB%d)" % (n, n)),
                               (258.03 + dy, "%d601-1(+EC%d)" % (n, n), "%d602-1(-EC%d)" % (n, n))):
            for yy, end, label, color in ((y, bx + 7.0, plus, RED), (y - 5.0, bx + 19.52, minus, BLUE)):
                pen.wire((31.75, yy), (end, yy), color=color)
                pen.wire((41.75, yy + 1.0), (46.75, yy), (41.75, yy - 1.0), color=color)
                pen.text(label, 48.9, yy + 0.84, 2.0, align=TA.LEFT, color=color, fit=23.5)
            pen.text("См. Лист %s" % source, 21.6, y - 3.46, 2.0, align=TA.LEFT)


def _switch(pen, x, y):
    """Коммутатор 25×15 с портами LAN1 (сверху), LAN2 и LAN3 (снизу); x, y — левый нижний угол."""
    pen.rect(x, y, x + 25.0, y + 15.0)
    for name, px, py, ty in (("LAN1", 10.75, 12.0, 10.0), ("LAN2", 4.0, 0.0, 5.0), ("LAN3", 17.5, 0.0, 5.0)):
        pen.rect(x + px, y + py, x + px + 3.5, y + py + 3.0)
        pen.text(name, x + px + 1.75, y + ty, 2.0, align=TA.MIDDLE_CENTER, style="ARIAL")


def draw_comm(pen, rows):
    """Схема связи: кольцо ЭНКМ-3 → ячейки секции 1 → ячейки секции 2 → ЭНКМ-3."""
    # шкаф ГШСЗП
    pen.rect(C_X, 157.86, 117.47, 197.86, color=RED, dashed=True)
    pen.text("ГШСЗП", 39.47, 198.36, 2.0)
    pen.block("ENKM3", 33.97, 177.86, scale=0.4)
    _switch(pen, 86.73, 170.36)
    pen.wire((99.23, 185.36), (99.23, 194.66), (54.57, 194.66), (54.57, 188.66))
    pen.wire((92.48, 170.36), (92.48, 156.36), (48.48, 156.36), (48.48, 146.36))
    # обратная ветвь кольца идёт правее всех ячеек и не левее LAN3 шкафа, иначе при 1 ячейке она легла бы на ветвь LAN2
    x_return = max(115.98, max(C_X + C_PITCH * (len(numbers) - 1) for numbers in rows) + 45.51)
    for r, numbers in enumerate(rows):
        by = C_Y - C_ROW * r
        for k, n in enumerate(numbers):
            bx = C_X + C_PITCH * k
            pen.rect(bx, by, bx + C_W, by + C_HEIGHT, color=RED, dashed=True)
            pen.text("Яч. %d" % n, bx + 9.0, by + 62.18, 2.0)
            _switch(pen, bx + 5.51, by + 40.68)
            # модуль МСЗП: номер модуля равен номеру ячейки
            pen.rect(bx + 5.51, by + 2.5, bx + 30.51, by + 22.5)
            pen.wire((bx + 5.51, by + 19.5), (bx + 30.51, by + 19.5))
            pen.rect(bx + 5.51, by + 13.5, bx + 9.01, by + 16.5)
            pen.text("A%d" % n, bx + 18.01, by + 24.5, 2.0, align=TA.MIDDLE_CENTER, style="ARIAL")
            pen.text("МСЗП.16.8.4", bx + 18.01, by + 21.0, 1.5, align=TA.MIDDLE_CENTER, style="ARIAL", width=0.9)
            pen.text("ETH1", bx + 13.01, by + 15.0, 2.0, align=TA.MIDDLE_CENTER, style="ARIAL")
            # LAN2 → ETH1 своего модуля
            low = by + (35.68 if k == 0 else 30.68)
            pen.wire((bx + 11.26, by + 40.68), (bx + 11.26, low), (bx + 1.26, low), (bx + 1.26, by + 15.0), (bx + 5.51, by + 15.0))
            # LAN3 → дальше по кольцу
            start = [(bx + 24.76, by + 40.68), (bx + 24.76, by + 35.68)]
            if k + 1 < len(numbers):
                pen.wire(*start, (bx + 36.26, by + 35.68), (bx + 36.26, by + 60.68), (bx + 58.01, by + 60.68), (bx + 58.01, by + 55.68))
            elif r + 1 < len(rows):
                link = by - 2.5
                pen.wire(*start, (bx + 40.51, by + 35.68), (bx + 40.51, link), (48.48, link), (48.48, by - C_ROW + 55.68))
            else:
                pen.wire(*start, (x_return, by + 35.68), (x_return, 156.36), (105.98, 156.36), (105.98, 170.36))


def draw(doc, msp, ox, numbers, split, page, source):
    """Рисует лист со сдвигом ox. numbers — номера ячеек по порядку на поле, source — номер листа, откуда
    подаётся питание шинок (принципиальная схема ГШСЗП). Возвращает ширину листа."""
    data = _data()
    _prepare(doc, data)
    if split is None or split >= len(numbers):
        rows = [numbers]
    else:
        rows = [numbers[:split], numbers[split:]]
    width, fmt = sheet_width(max(len(r) for r in rows))
    pen = _Pen(msp, ox)
    draw_frame(pen, data, width, fmt, page)
    centre = (20.0 + width - 5.0) / 2
    for s, y in (("Схема питания шинок ОБ", 286.0), ("Схема связи контроллера ЭНКМ-3 с модулями МСЗП.16.8.4", 204.47)):
        pen.text(s, centre, y, 2.5)
    draw_power(pen, rows, source)
    draw_comm(pen, rows)
    return width
