"""Ячейки КРУС ИРиС 6/10 кВ (сухой воздух), адаптерное исполнение.

Источник: презентация «ИРиС КРУС Сухой воздух», стр. 10 и 18 (схемы моноблоков и
ячеек совпадают). Схема в PDF растровая, геометрия перерисована вручную в системе
координат КРУЭ (см. krue_adapter.py).

Запуск из корня репозитория:
    python tools/cellgen/krus.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (  # noqa: E402
    Cell, blade, breaker, build_series, bus, cable_end, coil, fuse,
    ground_switch, three_winding, varistor, voltage_indicator,
)

SERIES = "krus"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "library", "cells", SERIES)


def arrow(c, x1, x2, y):
    """Горизонтальная стрелка, остриё в точке x2."""
    c.line(x1, y, x2, y)
    d = 1 if x2 > x1 else -1
    c.poly([(x2 - d * 8, y - 4), (x2, y), (x2 - d * 8, y + 4)])


def sensor_branches(c, left_x=-77, right=True, source=True, y=250):
    """Заделка ▽, индикатор слева, датчик напряжения слева и ОПН справа (если заданы)."""
    cable_end(c, 0, y + 10)
    c.line(left_x, y, 0, y)
    voltage_indicator(c, left_x, y)
    if source:
        sx = left_x - 40
        c.line(sx, y, left_x, y)
        arrow(c, sx - 40, sx, y)
        c.rect(sx - 125, y - 7, sx - 84, y + 7)
        c.circle(sx - 210 + 14, y, 14)
        c.circle(sx - 184 + 14, y, 14)
        c.line(sx - 125, y, sx - 135, y)
    if right:
        arrow(c, 76, 35, y)
        c.line(0, y, 35, y)
        c.line(88, y + 3, 88, y + 25)
        varistor(c, 88, y + 25)


def cell_v():
    c = Cell("V", "Вводная ячейка с вакуумным выключателем и трансформаторами тока")
    bus(c)
    c.line(0, 0, 0, 71)
    breaker(c, 0, 71)
    blade(c, -20, 175, -2, 203)
    ground_switch(c, -75, 197, -28)
    c.line(-2, 203, -2, 535)
    sensor_branches(c)
    c.tag("TA", -54, 445, "end", 3)
    for x, tops, side in ((-40, (368, 401, 445), "left"), (0, (368, 401, 445, 498), "right"), (38, (368, 401, 445), "right")):
        for t in tops:
            coil(c, x, t, side)
    return c


def cell_c():
    c = Cell("C", "Кабельная ячейка с вакуумным выключателем и трансформаторами тока")
    bus(c)
    c.line(0, 0, 0, 81)
    breaker(c, 0, 81)
    c.circle(0, 98, 6)
    blade(c, -19, 185, -4, 213)
    ground_switch(c, -76, 208, -30)
    c.line(-4, 213, 0, 250)
    c.line(0, 250, 0, 535)
    sensor_branches(c)
    c.tag("TA", -58, 460, "end", 3)
    for x in (-44, 0, 36):
        coil(c, x, 443, "left", n=2, r=9)
    return c


def cell_gvt():
    c = Cell("Gvt", "Заземляющая ячейка с трансформатором напряжения")
    bus(c)
    c.line(0, 0, 0, 100)
    c.line(-17, 100, 17, 100)
    blade(c, -39, 133, 0, 175)
    ground_switch(c, -101, 175, -59)
    c.line(0, 175, 0, 373)
    cable_end(c, 0, 250)
    c.line(-82, 250, 78, 250)
    voltage_indicator(c, -82, 250)
    varistor(c, 78, 250)
    fuse(c, 0, 373, 40)
    c.line(0, 413, 0, 422)
    three_winding(c, 0, 443)
    return c


def cell_g():
    c = Cell("G", "Заземляющая ячейка")
    bus(c)
    c.line(0, 0, 0, 100)
    c.line(-17, 100, 17, 100)
    blade(c, -39, 133, 0, 175)
    ground_switch(c, -101, 175, -59)
    c.line(0, 175, 0, 366)
    cable_end(c, 0, 250)
    c.line(-77, 250, 0, 250)
    voltage_indicator(c, -77, 250)
    return c


def cell_d():
    c = Cell("D", "Секционная или проходная ячейка без коммутационного аппарата")
    bus(c)
    c.line(0, 0, 0, 532)
    cable_end(c, 0, 250)
    c.line(-77, 250, 0, 250)
    voltage_indicator(c, -77, 250)
    return c


GROUPS = {
    "V": "Вводные ячейки",
    "C": "Отходящие линии",
    "Gvt": "Ячейки ТН",
    "G": "Заземление шин",
    "D": "Секционные ячейки",
}


BUILDERS = [cell_v, cell_c, cell_gvt, cell_g, cell_d]


def main():
    build_series(OUT, SERIES, "КРУС 6-10 кВ", "сухой воздух, адаптерное исполнение", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
