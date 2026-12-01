"""Ячейки КСО ИРиС серии SM6 (6/10 кВ): функции C, V, Cvt.

Источник: руководство по эксплуатации re_kso_iris_sm6.pdf, раздел 2.4 «Конфигурации
ячеек КСО» (однолинейные схемы функций C, V и Cvt, стр. 15-17). Схемы в PDF
растровые, геометрия перерисована вручную; координаты в системе КРУЭ (см.
krue_adapter.py). Пунктир на схемах — механические блокировки.

Запуск из корня репозитория:
    python tools/cellgen/sm6.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (  # noqa: E402
    Cell, build_series, cable_end, ground, ground_switch, two_winding,
)

SERIES = "sm6"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "library", "cells", SERIES)


def motor_small(c, x, y, r=11):
    c.circle(x, y, r)
    c.line(x - 5, y + 4, x - 5, y - 4)
    c.line(x - 5, y - 4, x, y + 1)
    c.line(x, y + 1, x + 5, y - 4)
    c.line(x + 5, y - 4, x + 5, y + 4)


def lamp(c, x, y, r=10):
    c.circle(x, y, r)
    d = r * 0.7071
    c.line(x - d, y - d, x + d, y + d)
    c.line(x - d, y + d, x + d, y - d)


def earth_t(c, x, y0, y1):
    """Заземлитель шины: вертикаль с поперечными чертами сверху и снизу."""
    c.line(x, y0, x, y1)
    c.line(x - 12, y0, x + 12, y0)
    c.line(x - 8, y0 + 5, x + 8, y0 + 5)
    c.line(x - 7, y1, x + 7, y1)


def feed(c, y_end, motor_x=47, with_motor=True):
    """Спуск от шины со шинным контактом (кружок) и приводом M."""
    c.line(17, 0, 17, y_end - 5)
    c.circle(17, y_end, 4)
    c.line(0, y_end + 4, 17, y_end + 4)
    if with_motor:
        c.line(17, y_end + 4, motor_x - 11, y_end + 4)
        motor_small(c, motor_x, y_end + 4)


def side_indicator(c, y, x=18):
    """Индикатор напряжения: ответвление вправо, конденсатор, лампа, земля."""
    c.line(0, y, x, y)
    c.line(x, y, x, y + 8)
    c.line(x - 8, y + 8, x + 8, y + 8)
    c.line(x - 8, y + 12, x + 8, y + 12)
    c.line(x, y + 12, x, y + 18)
    lamp(c, x + 16, y + 34, 10)
    c.line(x + 6, y + 34, x, y + 34)
    c.line(x, y + 18, x, y + 52)
    ground(c, x, y + 52, 9, 6)


def chevrons(c, x, y, up):
    for k in (0, 7):
        yy = y + k
        if up:
            c.poly([(x - 8, yy + 8), (x, yy), (x + 8, yy + 8)])
        else:
            c.poly([(x - 8, yy), (x, yy + 8), (x + 8, yy)])


def cell_c():
    c = Cell("C", "Ячейка с выключателем нагрузки (функция C)")
    c.line(-27, 0, 55, 0)
    feed(c, 85)
    c.line(0, 73, 0, 468)
    c.circle(0, 109, 3)
    earth_t(c, -15, 42, 78)
    side_indicator(c, 192)
    cable_end(c, 0, 441)
    return c


def cell_v():
    c = Cell("V", "Ячейка с выкатным силовым выключателем и выключателем нагрузки (функция V)")
    c.line(-31, 0, 64, 0)
    feed(c, 99, 47)
    c.line(0, 108, 0, 546)
    c.circle(0, 134, 3)
    earth_t(c, -17, 49, 96)
    chevrons(c, 0, 150, True)
    c.line(-10, 186, 0, 216)
    c.line(-4, 183, 4, 189)
    c.line(-4, 189, 4, 183)
    c.dashed = True
    c.line(-9, 201, 20, 201)
    c.dashed = False
    motor_small(c, 31, 201)
    chevrons(c, 0, 246, False)
    side_indicator(c, 282)
    c.circle(0, 374, 12)
    c.line(0, 399, 32, 399)
    c.line(32, 399, 32, 423)
    two_winding(c, 32, 435)
    c.line(-21, 420, 0, 420)
    c.line(-27, 435, -21, 462)
    ground(c, -21, 470, 9, 6)
    c.dashed = True
    c.line(0, 111, -35, 111)
    c.line(-35, 111, -35, 441)
    c.line(-35, 441, -27, 441)
    c.dashed = False
    cable_end(c, 0, 516)
    return c


def cell_cvt():
    c = Cell("Cvt", "Измерительная ячейка с выключателем нагрузки и ТН (функция Cvt)")
    c.line(-40, 0, 77, 0)
    c.line(18, 0, 18, 102)
    c.circle(18, 106, 4)
    c.line(18, 112, 39, 112)
    c.rect(39, 100, 63, 124)
    motor_small(c, 89, 112, 14)
    c.line(63, 112, 75, 112)
    c.line(0, 96, 0, 529)
    c.circle(0, 136, 3)
    c.rect(-6, 185, 7, 231)
    ground_switch(c, -62, 73, -18)
    c.dashed = True
    c.line(0, 112, -43, 112)
    c.line(-43, 112, -43, 456)
    c.line(3, 208, 51, 208)
    c.line(51, 208, 51, 124)
    c.line(0, 433, -27, 433)
    c.line(-27, 433, -27, 450)
    c.dashed = False
    c.line(0, 324, 10, 324)
    c.line(10, 316, 10, 332)
    c.line(14, 316, 14, 332)
    c.line(14, 324, 22, 324)
    lamp(c, 34, 324, 10)
    c.line(44, 324, 52, 324)
    c.line(52, 316, 52, 332)
    for k, h in enumerate((8, 5, 2)):
        c.line(56 + k * 4, 324 - h, 56 + k * 4, 324 + h)
    c.line(-27, 450, -21, 468)
    ground(c, -24, 478, 8, 5)
    two_winding(c, 0, 545)
    return c


GROUPS = {
    "C": "Отходящие линии",
    "V": "Вводные ячейки",
    "Cvt": "Ячейки ТН",
}


BUILDERS = [cell_c, cell_v, cell_cvt]


def main():
    build_series(OUT, SERIES, "КСО SM6 6-20 кВ", "функции C, V, Cvt", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
