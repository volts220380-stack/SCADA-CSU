"""Лист «Клеммные ряды» ячейки: выводы модуля МСЗП и таблица клемм ХТ1, ХТ2.

Повторяет листы клеммных рядов чертежа заказчика КРУЭ V6. Данные — data/terminals.json, в том же виде,
что и data/principal.json: три вида (ввод / отходящая линия / СВ, ТН с ЗСШ, СР) с подстановкой номера
ячейки @N@. Вид ячейки и подстановки те же, что у принципиальной схемы (principal.prepare), поэтому
лист есть ровно у тех ячеек, у которых есть принципиальная схема, в том числе проектные виды (data/drafts.json).
Координаты в мм от левого нижнего угла листа А3, y вверх.
"""
import json
import os

import principal
from sheet import draw_sheet_next

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "Клеммные ряды"
_data = None


def load():
    global _data
    if _data is None:
        _data = json.load(open(os.path.join(HERE, "data", "terminals.json"), encoding="utf-8"))
    return _data


def draw(doc, msp, ox, page, number):
    """Лист клеммных рядов одной ячейки; page["principal"] заполняет principal.prepare()."""
    key, values = page["principal"]
    draw_sheet_next(doc, msp, ox, [TITLE, page["title"][0]], number)
    principal.setup(doc)
    for e in principal.sheet_entities(load(), "terminals", key):
        principal.add_entity(msp, e, ox, values, principal.LAYER)
    principal.draw_mark(msp, ox, page, 30.0, 60.0, 200.0, 7.0)
