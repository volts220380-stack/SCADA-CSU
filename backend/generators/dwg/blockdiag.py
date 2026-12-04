"""Лист «Блок-схемы логики ОБР»: замки блокировки приводов одной ячейки.

Повторяет листы чертежа заказчика КРУЭ V6: на каждый замок — условия, элементы «&» и «1», программный
ключ вывода ОБР, выход «Разрешение управления» и реле замка на клеммах X1:1, X1:2 (БЗ). Первая группа
условий замка разрешает включение, вторая — отключение. Что за замки и условия, задано данными
(data/logic_obr.json, блок diagrams) и соответствует таблице листа логики той же ячейки.
Координаты в мм от левого нижнего угла листа А3, y вверх.
"""
from ezdxf.enums import MTextEntityAlignment as MA

import logic
from sheet import draw_sheet_next

TITLE = "Блок-схемы логики ОБР"
COLUMN = 195.0                 # сдвиг правой колонки
FLAG = ((31.4, 64.0), (221.4, 69.0))  # левый край флага условия и ширина текста по колонкам
TOP, LOWER = 268.6, 149.6      # высота заголовков замков в верхнем и нижнем ряду
STEP = 16.0                    # шаг условий внутри элемента «&»


def _line(msp, ox, *pts, close=False):
    msp.add_lwpolyline([(ox + x, y) for x, y in pts], close=close, dxfattribs={"layer": "COMM"})


def _rect(msp, ox, x1, y1, x2, y2):
    _line(msp, ox, (x1, y1), (x2, y1), (x2, y2), (x1, y2), close=True)


def _text(msp, ox, s, x, y, h, align=MA.MIDDLE_CENTER, width=0.0, style="TNR", color=256):
    a = {"layer": "TEXT", "style": style, "char_height": h, "color": color}
    if width:
        a["width"] = width
    msp.add_mtext(s.replace("\n", "\\P"), dxfattribs=a).set_location((ox + x, y), attachment_point=align)


def _flag(msp, ox, left, tip, y, half, text, width, align=MA.MIDDLE_LEFT):
    """Пятиугольный флаг сигнала с остриём вправо."""
    _line(msp, ox, (tip - 5.0, y + half), (tip, y), (tip - 5.0, y - half), (left, y - half), (left, y + half), close=True)
    h = 2.5 if len(text) <= 3 * width / 1.15 else 2.0  # длинные перечни аппаратов печатаются мельче
    x = left + 1.5 if align == MA.MIDDLE_LEFT else (left + tip - 3.0) / 2
    _text(msp, ox, text, x, y, h, align, width)


def draw_lock(msp, ox, col, head, number, lock):
    """Один замок; head — высота его заголовка. Возвращает нижнюю границу рисунка."""
    dx = COLUMN * col
    msp.add_circle((ox + 38.4 + dx, head), 7.0, dxfattribs={"layer": "COMM"})
    _text(msp, ox, str(number), 38.4 + dx, head, 7.0)
    _text(msp, ox, lock["title"], 50.4 + dx, head, 3.5, MA.MIDDLE_LEFT)

    groups = lock["groups"]
    first = groups[0]
    y = head - (37.0 if len(groups) == 1 and len(first) == 1 else 22.0)
    outs, last = [], y
    for g, group in enumerate(groups):
        if g:
            single = len(group) == 1
            y = min(last - (24.0 if single else 18.5), head - (89.0 if single else 72.5))
        ys = [y - STEP * k for k in range(len(group))]
        last = ys[-1]
        gate = g == 0 or len(group) > 1  # отключение по одному условию идёт мимо элемента «&»
        for text, yy in zip(group, ys):
            left, width = FLAG[col]
            _flag(msp, ox, left, 103.4 + dx, yy, 6.5, text, width)
            _line(msp, ox, (103.4 + dx, yy), ((108.4 if gate else 138.4) + dx, yy))
        if gate:
            top, bottom = ys[0] + 8.0, last - 8.0
            mid = (top + bottom) / 2
            _rect(msp, ox, 108.4 + dx, bottom, 123.4 + dx, top)
            _text(msp, ox, "&", 115.9 + dx, top - 2.5, 2.5)
            _line(msp, ox, (123.4 + dx, mid), (138.4 + dx, mid))
        else:
            mid = ys[0]
        outs.append(mid)

    key = last - (15.0 if len(groups[-1]) == 1 else 19.5)
    _flag(msp, ox, 60.7 + dx, 103.4 + dx, key, 5.0, "Программный ключ\nВывод ОБР", 40.0, MA.MIDDLE_CENTER)
    _line(msp, ox, (103.4 + dx, key), (138.4 + dx, key))
    top, bottom = outs[0] + 5.0, key - (5.0 if len(groups) == 1 or head < TOP else 7.0)
    _rect(msp, ox, 138.4 + dx, bottom, 158.4 + dx, top)
    _text(msp, ox, "1", 148.4 + dx, top - 2.5, 2.5)

    out = outs[0] if len(groups) == 1 or head < TOP else outs[-1] - 7.5
    _line(msp, ox, (158.4 + dx, out), (173.4 + dx, out), (173.4 + dx, out - 5.0))
    # выход «Разрешение управления»
    _line(msp, ox, (165.9 + dx, out), (165.9 + dx, out + 25.0), (175.9 + dx, out + 25.0))
    _line(msp, ox, (180.9 + dx, out + 30.0), (175.9 + dx, out + 25.0), (180.9 + dx, out + 20.0),
          (210.4 + dx, out + 20.0), (210.4 + dx, out + 30.0), close=True)
    _text(msp, ox, "Разрешение\nуправления", 195.4 + dx, out + 25.0, 3.0)
    # реле замка и его контакт на клеммах X1
    _rect(msp, ox, 167.4 + dx, out - 12.0, 179.4 + dx, out - 5.0)
    _line(msp, ox, (173.4 + dx, out - 12.0), (173.4 + dx, out - 18.0))
    _line(msp, ox, (170.9 + dx, out - 18.0), (175.9 + dx, out - 18.0))
    _line(msp, ox, (185.4 + dx, out - 7.1), (185.4 + dx, out - 3.1), (190.4 + dx, out - 3.1))
    _line(msp, ox, (190.4 + dx, out - 14.0), (185.4 + dx, out - 14.0), (185.4 + dx, out - 10.0), (182.6 + dx, out - 7.1))
    for label, x1, y1, x2, y2 in (("X1:1", 190.4, -7.5, 200.4, 0.5), ("X1:2", 190.4, -15.5, 200.4, -7.5), ("БЗ", 200.4, -15.5, 210.4, 0.5)):
        _rect(msp, ox, x1 + dx, out + y1, x2 + dx, out + y2)
        _text(msp, ox, label, (x1 + x2) / 2 + dx, out + (y1 + y2) / 2, 2.5)
    return min(bottom, out - 18.0)


def draw(doc, msp, ox, page, number):
    """Лист блок-схем ячейки (page из logic.plan) со сдвигом ox; number — номер листа."""
    if "COMM" not in doc.layers:
        doc.layers.add("COMM", color=7)
    if "ISO" not in doc.styles:
        doc.styles.add("ISO", font="isocpeur.ttf")
    draw_sheet_next(doc, msp, ox, ["Блок схемы логики ОБР", page["title"][0]], number)
    _text(msp, ox, TITLE, 217.5, 289.0, 7.0, MA.TOP_CENTER, style="ISO")
    bottoms = []
    for k, lock in enumerate(page["locks"][:4]):  # два замка в ряд; больше четырёх у одной ячейки не бывает
        col = k % 2
        head = TOP if k < 2 else min(LOWER, bottoms[col] - 14.0)
        bottoms.append(draw_lock(msp, ox, col, head, k + 1, lock))
    if not page["locks"]:
        _text(msp, ox, "Замков программной блокировки в ячейке нет:\nнет коммутационных аппаратов с блокировкой.", 217.5, 200.0, 5.0)
    if page["draft"]:  # черновик или предположение — пометка та же, что на листе логики
        warning = logic.load_templates()["assumption_warning" if page["assumption"] else "draft_warning"]
        _text(msp, ox, warning, 215.0, 112.0, 6.0, MA.TOP_LEFT, 195.0, "ARIALNB", 1)
        _text(msp, ox, "\n".join(page["footnotes"]), 215.0, 92.0, 2.5, MA.TOP_LEFT, 195.0)
