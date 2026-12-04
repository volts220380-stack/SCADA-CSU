"""Ячейки КРУЭ ИРиС 6/10/20/35 кВ с адаптерным подключением кабелей.

Источник: презентация «ИРиС-КРУЭ», раздел «Схемы главных цепей» (рис. со стр. 49).
Геометрия перерисована вручную по растровой схеме; координаты в пикселях
исходного рисунка относительно оси ячейки и шины (см. core.py).

Запуск из корня репозитория:
    python tools/cellgen/krue_adapter.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import (  # noqa: E402
    Cell, build_series, blade, breaker, bus, cable_end, coil, fuse, ground, ground_switch,
    roller_contact, three_winding, two_winding, varistor, voltage_indicator,
)

SERIES = "krue_adapter"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "library", "cells", SERIES)

DESCRIPTIONS = {
    "V": "Вводная или выключательная ячейка с вакуумным выключателем и трансформаторами тока",
    "C": "Кабельная ячейка с выключателем нагрузки",
    "Cvt": "Кабельная ячейка с трансформаторами напряжения (VT)",
    "F": "Ячейка с предохранителями",
    "TCH": "Ячейка трансформатора собственных нужд",
    "Fvt": "Комбинация предохранителей и трансформатора напряжения",
    "G": "Заземляющая ячейка",
    "GCvt": "Комбинированная заземляющая и измерительная ячейка с VT",
    "D": "Секционная или проходная ячейка без коммутационного аппарата",
    "I": "Вводная ячейка с выключателем и измерительными трансформаторами",
    "FvtZS": "Ячейка трансформатора напряжения с заземлителем сборных шин (Fvt + ЗСШ)",
    "SV": "Секционный выключатель (СВ): выключатель Q, разъединитель QS, индикатор напряжения, начало перемычки на СР",
    "SR": "Секционный разъединитель (СР, СВН): разъединитель QFN, индикатор напряжения, конец перемычки от СВ",
}


def kabel_axis_top(c):
    """Верх кабельной ячейки: шина, спуск к шинному контакту."""
    bus(c)
    c.line(0, 0, 0, 102)
    roller_contact(c, 0, 102)


def tail_indicator(c, x_branch=-80):
    """Кабельная заделка с индикатором напряжения слева."""
    cable_end(c, 0, 260)
    c.line(x_branch, 259, 0, 259)
    voltage_indicator(c, x_branch, 259)


def cell_V():
    c = Cell("V", DESCRIPTIONS["V"])
    bus(c)
    c.line(0, 0, 0, 75)
    breaker(c, 0, 75)
    blade(c, -20, 182, -1, 212)
    ground_switch(c, -75, 203, -28)
    c.line(0, 212, 0, 553)
    tail_indicator(c)
    c.tag("TA", -50, 460, "end", 3)
    for x, tops, side in ((-38, (380, 415, 460), "left"), (0, (380, 415, 460, 515), "right"), (38, (380, 415, 460), "right")):
        for t in tops:
            coil(c, x, t, side)
    return c


def cell_C():
    c = Cell("C", DESCRIPTIONS["C"])
    kabel_axis_top(c)
    blade(c, -43, 138, 0, 180, "QFN")
    ground_switch(c, -101, 181, -65)
    c.line(0, 180, 0, 553)
    tail_indicator(c)
    return c


def cell_Cvt():
    c = Cell("Cvt", DESCRIPTIONS["Cvt"])
    kabel_axis_top(c)
    blade(c, -41, 138, 0, 180, "QFN")
    ground_switch(c, -101, 181, -65)
    c.line(0, 180, 0, 388)
    cable_end(c, 0, 260)
    c.line(-80, 259, 80, 259)
    voltage_indicator(c, -80, 259)
    varistor(c, 80, 259)
    fuse(c, 0, 388, 37)
    c.line(0, 425, 0, 443)
    three_winding(c, 0, 464)
    return c


def fuse_disconnector(c, y_top=140):
    """Предохранитель-разъединитель: два ножа, перемычка и предохранитель на оси."""
    c.line(-42, 102, 2, 140)
    c.line(-44, 222, 0, 260)
    c.line(-30, 114, -21, 232)
    c.line(0, 140, 0, 260)
    c.tag("QFN", 14, 121, "start")
    fuse(c, 0, 150, 50)
    ground_switch(c, -102, 138, -62)
    ground_switch(c, -102, 235, -62)


def cell_F():
    c = Cell("F", DESCRIPTIONS["F"])
    bus(c)
    c.line(0, 0, 0, 64)
    roller_contact(c, 0, 64)
    fuse_disconnector(c)
    c.line(0, 260, 0, 500)
    tail_indicator(c)
    return c


def cell_TCH():
    c = Cell("TCH", DESCRIPTIONS["TCH"])
    bus(c)
    c.line(0, 0, 0, 64)
    roller_contact(c, 0, 64)
    fuse_disconnector(c)
    c.line(0, 260, 0, 468)
    tail_indicator(c)
    two_winding(c, 0, 483)
    return c


def cell_Fvt():
    c = Cell("Fvt", DESCRIPTIONS["Fvt"])
    bus(c)
    c.line(0, 0, 0, 64)
    roller_contact(c, 0, 64)
    fuse_disconnector(c)
    cable_end(c, 0, 260)
    c.line(-80, 259, 80, 259)
    voltage_indicator(c, -80, 259)
    varistor(c, 80, 259)
    c.line(0, 280, 0, 443)
    three_winding(c, 0, 464)
    return c


def cell_FvtZS():
    """Fvt и заземлитель сборных шин с индикатором напряжения шин, как ячейки 5 и 4 в проекте заказчика."""
    c = cell_Fvt()
    c.code, c.title = "FvtZS", DESCRIPTIONS["FvtZS"]
    prev, c.layer = c.layer, "BUS"
    c.line(154, 0, 215, 0)
    c.layer = prev
    c.line(190, 0, 190, 110)
    c.line(170, 110, 210, 110)
    earth_branch(c, 192)
    c.line(190, 30, 275, 30)
    voltage_indicator(c, 275, 30)
    for t in c.tags[-2:]:  # DXN шин нумеруется после DXN кабеля ТН
        t["order"] = 1
    return c


def earth_branch(c, x):
    """Ветвь заземлителя сборных шин: нож, точка заземления и знак земли."""
    blade(c, x - 2 - 41, 140, x - 2, 180, "QSG")
    c.line(x - 2, 180, x - 2, 220)
    c.dot(x - 2, 220, 3)
    ground(c, x - 2, 220, 15, 10)


def cell_G():
    c = Cell("G", DESCRIPTIONS["G"])
    bus(c)
    c.line(0, 0, 0, 102)
    c.line(-20, 102, 20, 102)
    c.line(-80, 24, 0, 24)
    voltage_indicator(c, -80, 24)
    earth_branch(c, 0)
    return c


def cell_GCvt():
    c = Cell("GCvt", DESCRIPTIONS["GCvt"])
    kabel_axis_top(c)
    blade(c, -40, 140, 0, 180, "QFN")
    ground_switch(c, -109, 182, -65)
    c.line(0, 180, 0, 390)
    cable_end(c, 0, 261)
    c.line(-80, 261, 77, 261)
    voltage_indicator(c, -80, 261)
    varistor(c, 77, 261)
    fuse(c, 0, 390, 37)
    c.line(0, 427, 0, 445)
    three_winding(c, 0, 466)
    c.line(102, 0, 102, 102)
    c.line(82, 102, 122, 102)
    earth_branch(c, 104)
    return c


def cell_D():
    c = Cell("D", DESCRIPTIONS["D"])
    bus(c)
    c.line(0, 0, 0, 557)
    tail_indicator(c, -79)
    return c


def cell_I():
    c = Cell("I", DESCRIPTIONS["I"])
    c.no_port = True  # ось заканчивается собственной перемычкой на шину
    c.line(-83, 0, 30, 0)
    c.line(30, -10, 30, 10)
    c.line(109, -10, 109, 10)
    c.line(109, 0, 225, 0)
    c.line(0, 0, 0, 75)
    breaker(c, 0, 75, motor_dashed=True)
    blade(c, -21, 177, 0, 202)
    ground_switch(c, -75, 199, -35)
    c.line(0, 202, 0, 504)
    c.line(0, 504, 143, 504)
    c.line(143, 0, 143, 504)
    c.line(0, 330, 18, 330)
    c.tag("CG", 14, 292, "start")
    c.tag("DXN", 56, 368, "middle")
    c.line(18, 316, 18, 344)
    c.line(25, 316, 25, 344)
    c.line(25, 330, 38, 330)
    c.circle(56, 330, 18)
    c.line(56 - 12.7, 330 - 12.7, 56 + 12.7, 330 + 12.7)
    c.line(56 - 12.7, 330 + 12.7, 56 + 12.7, 330 - 12.7)
    c.line(74, 330, 88, 330)
    c.line(88, 316, 88, 344)
    c.line(88, 330, 96, 330)
    for k, h in enumerate((14, 9, 4)):
        c.line(98 + k * 7, 330 - h, 98 + k * 7, 330 + h)
    c.tag("TA", -48, 433, "end", 3)
    for x in (-31, 2, 53):
        coil(c, x, 417, "left", n=2, r=8)
    return c


GROUPS = {
    "V": "Вводные ячейки",
    "C": "Отходящие линии",
    "Cvt": "Ячейки ТН",
    "F": "Отходящие линии",
    "TCH": "Ячейки ТСН",
    "Fvt": "Ячейки ТН",
    "G": "Заземление шин",
    "GCvt": "Ячейки ТН",
    "D": "Секционные ячейки",
    "I": "Вводные ячейки",
    "FvtZS": "Ячейки ТН",
    "SV": "Секционные ячейки",
    "SR": "Секционные ячейки",
}


# Символы в чертеже заказчика мельче, чем в каталожных схемах КРУЭ: СВ и СР укрупняются, чтобы
# лампа индикатора и подписи были соразмерны остальным ячейкам серии.
SECTION_FACTOR = 1.3


def from_json(code, tags):
    """Ячейки СВ и СР взяты из векторного чертежа заказчика (см. extract_sections.py)."""
    data = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sections_cells.json"), encoding="utf-8"))["cells"][code]
    c = Cell(code, DESCRIPTIONS[code])
    f = SECTION_FACTOR
    for it in data:
        if it[0] == "circle":
            c.circle(it[1] * f, it[2] * f, it[3] * f)
        elif it[0] == "dot":
            c.dot(it[1] * f, it[2] * f, it[3])
        else:
            c.poly([(p[0] * f, p[1] * f) for p in it[1]])
    for t in tags:
        c.tag(t[0], t[1] * f, t[2] * f, t[3])
    return c


def cell_SV():
    return from_json("SV", [("Q", -18, 37, "end"), ("QS", 14, 92, "start"), ("CG", -62, 150, "end"), ("DXN", -62, 172, "end")])


def cell_SR():
    return from_json("SR", [("QFN", -14, 60, "end"), ("CG", 62, 150, "start"), ("DXN", 62, 172, "start")])


BUILDERS = [cell_V, cell_C, cell_Cvt, cell_F, cell_TCH, cell_Fvt, cell_G, cell_GCvt, cell_D, cell_I, cell_SV, cell_SR, cell_FvtZS]


def main():
    build_series(OUT, SERIES, "КРУЭ 6-35 кВ", "с адаптерным подключением кабелей", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
