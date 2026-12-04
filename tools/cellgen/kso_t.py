"""Ячейки КСО-Т ИРиС 6/10/20 кВ (адаптерное и безадаптерное подключение кабелей).

Источник: презентация «ИРиС КСО-Т», стр. 10, раздел «Схемы главных цепей».
Схемы в PDF растровые, геометрия перерисована вручную. Координаты заданы в системе
КРУЭ (см. krue_adapter.py), чтобы условные обозначения из core.py подходили без правок.

Нижний ряд исходной схемы показывает ячейки парами (по обе стороны границы секций);
в блоки попадает одна половина, парность указана в названии.

Запуск из корня репозитория:
    python tools/cellgen/kso_t.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (  # noqa: E402
    Cell, blade, breaker, build_series, bus, cable_end, coil, fuse, ground,
    ground_switch, roller_contact, three_winding, two_winding, varistor,
    voltage_indicator,
)

SERIES = "kso_t"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "library", "cells", SERIES)


def ct_row(c, y, xs=(-39, 0, 39)):
    c.tag("TA", min(xs) - 20, y + 33, "end", 3)
    for x in xs:
        coil(c, x, y, "left", n=3, r=11)


def indicator_tail(c, y=257, x=-76):
    cable_end(c, 0, y)
    c.line(x, y - 1, 0, y - 1)
    voltage_indicator(c, x, y - 1)


def cell_top():
    """Силовой выключатель и ТТ типа ТОП (опционально ТН на вводе)."""
    c = Cell("TOP", "Ячейка с силовым выключателем и ТТ типа ТОП (опционально — ТН на вводе)")
    bus(c)
    c.line(0, 0, 0, 75)
    breaker(c, 0, 75)
    blade(c, -16, 185, 0, 208)
    ground_switch(c, -75, 202, -34)
    c.line(0, 208, 0, 545)
    ct_row(c, 258)
    c.line(-76, 380, 0, 380)
    voltage_indicator(c, -76, 380)
    cable_end(c, 0, 496)
    c.dashed = True
    c.line(0, 380, 117, 380)
    c.line(117, 380, 117, 431)
    fuse(c, 117, 431, 46)
    c.line(117, 477, 117, 495)
    three_winding(c, 117, 515)
    return c


def cell_tsh():
    """Силовой выключатель и ТТ типа ТШ."""
    c = Cell("TSH", "Ячейка с силовым выключателем и ТТ типа ТШ")
    bus(c)
    c.line(0, 0, 0, 75)
    breaker(c, 0, 75)
    blade(c, -16, 185, 0, 208)
    ground_switch(c, -75, 202, -34)
    c.line(0, 208, 0, 496)
    indicator_tail(c, 257)
    ct_row(c, 372, (-47, 0, 48))
    return c


def cell_3pos():
    """Трёхпозиционный разъединитель-заземлитель."""
    c = Cell("3POS", "Ячейка с трёхпозиционным разъединителем-заземлителем")
    bus(c)
    c.line(0, 0, 0, 101)
    c.line(-14, 101, 14, 101)
    blade(c, -39, 140, 0, 180)
    ground_switch(c, -105, 181, -59)
    c.line(0, 180, 0, 494)
    indicator_tail(c, 257, -75)
    return c


def cell_3pos_vt():
    """Трёхпозиционный разъединитель-заземлитель и ТН."""
    c = Cell("3POS_VT", "Ячейка с трёхпозиционным разъединителем-заземлителем и ТН")
    bus(c)
    c.line(0, 0, 0, 101)
    c.line(-14, 101, 14, 101)
    blade(c, -39, 140, 0, 180)
    ground_switch(c, -105, 181, -59)
    c.line(0, 180, 0, 383)
    cable_end(c, 0, 257)
    c.line(-79, 256, 77, 256)
    voltage_indicator(c, -79, 256)
    varistor(c, 77, 256)
    fuse(c, 0, 383, 37)
    c.line(0, 420, 0, 455)
    three_winding(c, 0, 476)
    return c


def cell_rvz_vt():
    """Разъединитель РВЗ и ТН."""
    c = Cell("RVZ_VT", "Ячейка с разъединителем РВЗ и ТН")
    bus(c)
    c.line(0, 0, 0, 101)
    c.line(-14, 101, 14, 101)
    c.line(0, 64, -35, 64)
    c.line(-35, 52, -35, 76)
    ground_switch(c, 20, 64, 70)
    blade(c, -20, 123, -2, 156)
    c.line(-2, 156, -2, 196)
    c.dot(-2, 196, 3)
    c.line(-2, 196, 30, 196)
    c.line(30, 187, 30, 205)
    c.line(40, 123, 40, 170)
    c.line(-18, 123, 40, 123)
    blade(c, 40, 190, 62, 208, "QSG")
    c.line(-76, 256, 77, 256)
    voltage_indicator(c, -76, 256)
    varistor(c, 77, 256)
    c.line(-2, 196, -2, 256)
    fuse(c, 0, 383, 37)
    c.line(0, 256, 0, 383)
    c.line(0, 420, 0, 455)
    three_winding(c, 0, 476)
    return c


def cell_switch_fuse():
    """Выключатель нагрузки и предохранители."""
    c = Cell("LBS_F", "Ячейка с выключателем нагрузки и предохранителями")
    bus(c)
    c.line(0, 0, 0, 62)
    roller_contact(c, 0, 62)
    blade(c, -38, 100, 0, 140, "QFN")
    ground_switch(c, -102, 140, -62)
    c.line(0, 140, 0, 180)
    fuse(c, 0, 180, 48)
    c.line(0, 228, 0, 494)
    indicator_tail(c, 257, -76)
    return c


def cell_earth_bus():
    """Заземление сборных шин (показана одна секция из пары)."""
    c = Cell("EARTH_BUS", "Ячейка с заземлением сборных шин (одна половина пары по секциям)")
    c.line(-153, 0, 40, 0)
    c.line(40, -10, 40, 10)
    c.line(0, 0, 0, 101)
    c.line(-14, 101, 14, 101)
    blade(c, -41, 138, -1, 177, "QSG")
    c.line(-1, 177, -1, 219)
    c.dot(-1, 219, 3)
    ground(c, -1, 219, 15, 10)
    return c


def cell_rvfz_tr():
    """РВФЗ, силовой трансформатор и предохранители."""
    c = Cell("RVFZ_TR", "Ячейка с разъединителем РВФЗ, силовым трансформатором и предохранителями (одна половина пары)")
    c.line(-150, 0, 112, 0)
    c.line(112, -10, 112, 10)
    c.line(0, 0, 0, 101)
    c.line(-14, 101, 14, 101)
    blade(c, -18, 119, 0, 145)
    c.line(-18, 125, 58, 125)
    c.line(58, 125, 58, 175)
    c.line(0, 145, 0, 195)
    c.dot(0, 195, 3)
    c.line(0, 195, 28, 195)
    c.line(28, 186, 28, 204)
    blade(c, 50, 175, 72, 195, "QSG")
    ground_side_dots(c, 76, 195)
    c.line(0, 195, 0, 265)
    fuse(c, 0, 265, 39)
    c.line(0, 304, 0, 323)
    two_winding(c, 0, 338)
    return c


def ground_side_dots(c, x, y):
    for k, h in enumerate((9, 6, 3)):
        c.line(x + k * 6, y - h, x + k * 6, y + h)


def cell_cable_tr():
    """Силовой трансформатор, предохранители и кабельный ввод (половина пары)."""
    c = Cell("CABLE_TR", "Ячейка с силовым трансформатором, предохранителями и кабельным вводом (одна половина пары)")
    c.no_port = True
    c.line(-75, 195, -2, 195)
    c.line(-2, 195, -2, 0)
    c.line(-2, 0, 76, 0)
    c.line(76, 0, 76, 40)
    cable_end(c, 76, 40)
    c.line(76, 60, 76, 78)
    fuse(c, 76, 78, 39)
    c.line(76, 117, 76, 130)
    two_winding(c, 76, 145)
    return c


def cell_adapter_cabinet():
    """Переходной шкаф с кабельным подключением (половина пары)."""
    c = Cell("TRANSIT", "Переходной шкаф с кабельным подключением (одна половина пары)")
    c.line(-150, 0, 40, 0)
    c.line(40, -10, 40, 10)
    c.line(0, 0, 0, 369)
    cable_end(c, 0, 253)
    return c


GROUPS = {
    "TOP": "Вводные ячейки",
    "TSH": "Вводные ячейки",
    "3POS": "Секционные ячейки",
    "3POS_VT": "Ячейки ТН",
    "RVZ_VT": "Ячейки ТН",
    "LBS_F": "Отходящие линии",
    "EARTH_BUS": "Заземление шин",
    "RVFZ_TR": "Отходящие линии",
    "CABLE_TR": "Отходящие линии",
    "TRANSIT": "Секционные ячейки",
}


BUILDERS = [
    cell_top, cell_tsh, cell_3pos, cell_3pos_vt, cell_rvz_vt, cell_switch_fuse,
    cell_earth_bus, cell_rvfz_tr, cell_cable_tr, cell_adapter_cabinet,
]


def main():
    build_series(OUT, SERIES, "КСО-Т 6-20 кВ", "с адаптерным и безадаптерным подключением кабелей", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
