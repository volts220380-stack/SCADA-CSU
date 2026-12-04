"""Ячейки КРУ ИРиС (выкатные) 6/10/20/35 кВ.

Источник: презентация «ИРиС КРУ», раздел «Схемы главных цепей». Схемы в этой
презентации векторные, поэтому геометрия берётся из PDF как есть (см. extract_kru.py,
данные в data/kru_cells.json). Цвета исходной схемы сохранены как слои DXF:
STD — стандартные компоненты, OPT — опции, ALT — альтернативные решения.

В документе ячейки не подписаны, поэтому коды KRU_1..KRU_6 условные: инженеру нужно
дать им настоящие названия (поле title в KRU_TITLES ниже).

Запуск из корня репозитория:
    python tools/cellgen/kru.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import Cell, build_series  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SERIES = "kru"
OUT = os.path.join(HERE, "..", "..", "library", "cells", SERIES)
K = 5.6  # пункты PDF -> «пиксели» системы КРУЭ (масштаб подобран по ширине шины)

KRU_TITLES = {
    "KRU_1": "Ячейка с выкатным выключателем (ввод/линия), ТТ, ТН и опциями",
    "KRU_2": "Ячейка с выкатным выключателем и выводом на шинный мост справа",
    "KRU_3": "Ячейка с выкатным выключателем, шинный мост с левой стороны",
    "KRU_4": "Ячейка трансформатора напряжения",
    "KRU_5": "Кабельная ячейка с ТН и шинным мостом слева",
    "KRU_6": "Ячейка с разъединителем и силовым трансформатором",
}


def build(code):
    data = json.load(open(os.path.join(HERE, "data", "kru_cells.json"), encoding="utf-8"))["cells"][code]
    c = Cell(code, KRU_TITLES[code])
    c.no_port = True  # ячейки в источнике не подписаны, вывод для перемычки не определён
    for it in data:
        c.layer = it[-1]
        if it[0] == "circle":
            c.circle(it[1] * K, it[2] * K, it[3] * K)
        else:
            c.poly([(x * K, y * K) for x, y in it[1]])
    return c


def _builder(code):
    return lambda: build(code)


GROUPS = {
    "KRU_1": "Вводные и отходящие",
    "KRU_2": "Вводные и отходящие",
    "KRU_3": "Вводные и отходящие",
    "KRU_4": "Ячейки ТН",
    "KRU_5": "Отходящие линии",
    "KRU_6": "Прочие",
}


BUILDERS = [_builder(k) for k in KRU_TITLES]


def main():
    build_series(OUT, SERIES, "КРУ 6-35 кВ", "выкатные ячейки, схемы главных цепей (стандарт/опции/альтернативы)", BUILDERS, GROUPS)


if __name__ == "__main__":
    main()
