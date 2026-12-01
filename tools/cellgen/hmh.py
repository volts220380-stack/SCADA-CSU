"""Ячейки КСО ИРиС серии HMH (35 кВ): схемы сх.01-сх.12.

Источник: руководство по эксплуатации re_kso_35kv_hmh.pdf, раздел 4 «Конфигурации
ячеек HMH» (стр. 14-18). Схемы в PDF — мелкие растровые картинки (около 115-250 ppi),
геометрия перерисована вручную и нормирована по высоте шкафа; координаты в системе
КРУЭ (см. krue_adapter.py), начало — линия сборных шин (верхняя граница силового
отсека). Пунктир — механическая блокировка выключателя нагрузки и заземлителя.

Запуск из корня репозитория:
    python tools/cellgen/hmh.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import Cell, blade, build_series, cable_end, fuse, ground_switch  # noqa: E402

SERIES = "hmh"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "library", "cells", SERIES)


def fan(c, x, y, direction=1):
    """Знак земли «веером»: три вертикальные черты убывающей высоты."""
    for k, h in enumerate((9, 6, 3)):
        c.line(x + direction * k * 4, y - h, x + direction * k * 4, y + h)


def top_switch(c, bar=True):
    """Верх ячейки: шинный контакт, нож выключателя нагрузки, блокировка, заземлитель."""
    c.line(0, 0, 0, 30)
    if bar:
        c.line(-6, 30, 6, 30)
    else:
        c.poly([(-4, 18), (4, 18), (0, 30)], True)
    blade(c, -15, 35, 0, 65, "QFN")
    c.dashed = True
    c.line(-5, 49, 30, 49)
    c.line(30, 49, 30, 90)
    c.dashed = False
    c.line(22, 110, 41, 91)
    fan(c, 44, 91)
    c.line(0, 94, 16, 94)
    c.line(16, 89, 16, 99)


def lamp_branch(c, y, right_earth=False, right_stub=False):
    """Индикатор напряжения слева от оси, при необходимости заземлитель или выход справа."""
    c.line(0, y, -12, y)
    c.line(-15, y - 9, -15, y + 9)
    c.line(-19, y - 9, -19, y + 9)
    c.line(-19, y, -25, y)
    c.circle(-37, y, 12)
    c.line(-37 - 8.5, y - 8.5, -37 + 8.5, y + 8.5)
    c.line(-37 - 8.5, y + 8.5, -37 + 8.5, y - 8.5)
    fan(c, -52, y, -1)
    if right_earth:
        c.line(0, y, 16, y)
        c.line(16, y - 5, 16, y + 5)
        c.line(21, y + 7, 40, y - 10)
        fan(c, 43, y - 10)
    if right_stub:
        c.line(0, y, 16, y)


def winding2(c, x, y):
    c.circle(x, y, 17)
    c.circle(x, y + 16, 17)


def breaker_pole(c, y_x, bottom):
    """Силовой выключатель: крест и нож."""
    c.tag("Q", -22, y_x + 20, "end")
    c.line(-5, y_x - 5, 5, y_x + 5)
    c.line(-5, y_x + 5, 5, y_x - 5)
    blade(c, -17, y_x + 7, 0, y_x + 35, None)


def cell_01():
    c = Cell("SH01", "Ячейка вводная/отходящая линия с выкл. нагрузки (сх.01)")
    top_switch(c, bar=False)
    c.line(0, 65, 0, 350)
    lamp_branch(c, 296)
    cable_end(c, 0, 350)
    return c


def cell_02():
    c = Cell("SH02", "Ячейка защиты трансформатора предохранителями (сх.02)")
    top_switch(c)
    c.line(0, 65, 0, 132)
    fuse(c, 0, 132, 80)
    c.line(0, 212, 0, 350)
    lamp_branch(c, 295, right_earth=True)
    cable_end(c, 0, 350)
    return c


def cell_03():
    c = Cell("SH03", "Ячейка трансформатора напряжения (сх.03)")
    top_switch(c)
    c.line(0, 65, 0, 132)
    fuse(c, 0, 132, 80)
    c.line(0, 212, 0, 235)
    winding2(c, 0, 252)
    return c


def cell_04():
    c = Cell("SH04", "Ячейка вводная с силовым выключателем (сх.04)")
    top_switch(c)
    c.line(0, 65, 0, 145)
    breaker_pole(c, 145, 180)
    c.line(0, 180, 0, 378)
    c.circle(0, 230, 17)
    lamp_branch(c, 295, right_earth=True)
    cable_end(c, 0, 355)
    return c


def cell_05():
    c = Cell("SH05", "Ячейка вводная/отходящая с разъединителем (сх.05)")
    top_switch(c)
    c.line(0, 65, 0, 378)
    lamp_branch(c, 295)
    cable_end(c, 0, 350)
    return c


def cell_06():
    c = Cell("SH06", "Ячейка глухого ввода (сх.06)")
    c.line(0, 0, 0, 378)
    lamp_branch(c, 296)
    cable_end(c, 0, 356)
    return c


def cell_07():
    c = Cell("SH07", "Ячейка измерительная с ВН, ТТ и ТН (сх.07)")
    c.line(-67, 0, 0, 0)
    c.line(86, 0, 155, 0)
    top_switch(c)
    c.line(0, 65, 0, 175)
    c.circle(0, 130, 17)
    c.line(0, 175, 86, 175)
    c.line(86, 0, 86, 183)
    fuse(c, 86, 183, 68)
    c.line(86, 251, 86, 268)
    winding2(c, 86, 285)
    return c


def cell_08():
    c = Cell("SH08", "Ячейка шинного перехода (сх.08)")
    c.line(0, 0, 0, 378)
    lamp_branch(c, 295)
    cable_end(c, 0, 355)
    return c


def cell_09():
    c = Cell("SH09", "Ячейка секционного ВН с боковым выводом (сх.09)")
    c.line(-72, 0, 0, 0)
    c.line(0, 0, 0, 22)
    c.line(-8, 22, 8, 22)
    c.circle(0, 27, 5)
    blade(c, -14, 30, 0, 59, "QFN")
    c.dashed = True
    c.line(-4, 45, 32, 45)
    c.line(32, 45, 32, 70)
    c.dashed = False
    c.line(20, 71, 40, 51)
    fan(c, 43, 51)
    c.line(0, 59, 0, 334)
    c.line(0, 334, 72, 334)
    lamp_branch(c, 296, right_stub=True)
    return c


def cell_10():
    c = Cell("SH10", "Ячейка секционного выключателя с боковым выводом (сх.10)")
    c.line(-99, 0, 0, 0)
    top_switch(c)
    c.line(0, 65, 0, 145)
    breaker_pole(c, 145, 180)
    c.line(0, 180, 0, 310)
    c.circle(0, 230, 17)
    c.line(0, 310, 106, 310)
    lamp_branch(c, 285)
    return c


def cell_11():
    c = Cell("SH11", "Ячейка вводная/отходящая с силовым выключателем и ТН (сх.11)")
    top_switch(c)
    c.line(0, 65, 0, 113)
    breaker_pole(c, 113, 148)
    c.line(0, 148, 0, 376)
    c.circle(0, 181, 17)
    lamp_branch(c, 221, right_earth=True)
    c.line(0, 250, 65, 250)
    c.line(65, 250, 65, 261)
    fuse(c, 65, 261, 45)
    c.line(65, 306, 65, 312)
    winding2(c, 65, 328)
    cable_end(c, 0, 351)
    return c


def cell_12():
    c = Cell("SH12", "Ячейка вводная/отходящая с ВН, ТТ и ТН (сх.12)")
    top_switch(c)
    c.line(0, 65, 0, 369)
    c.circle(0, 128, 17)
    c.line(0, 165, 85, 165)
    c.line(85, 165, 85, 174)
    fuse(c, 85, 174, 65)
    c.line(85, 239, 85, 244)
    winding2(c, 85, 261)
    cable_end(c, 0, 346)
    return c


GROUPS = {
    "SH01": "Вводные и отходящие",
    "SH02": "Отходящие линии",
    "SH03": "Ячейки ТН",
    "SH04": "Вводные ячейки",
    "SH05": "Вводные и отходящие",
    "SH06": "Вводные ячейки",
    "SH07": "Ячейки ТН",
    "SH08": "Секционные ячейки",
    "SH09": "Секционные ячейки",
    "SH10": "Секционные ячейки",
    "SH11": "Вводные и отходящие",
    "SH12": "Вводные и отходящие",
}


BUILDERS = [cell_01, cell_02, cell_03, cell_04, cell_05, cell_06, cell_07, cell_08, cell_09, cell_10, cell_11, cell_12]


def main():
    build_series(OUT, SERIES, "КСО HMH 35 кВ", "схемы сх.01-сх.12", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
