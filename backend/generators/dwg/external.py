"""Листы «Клеммные ряды внешних подключений» ячейки: два листа А3 вертикально.

Повторяет листы «Внешние подключения» чертежа заказчика КРУЭ V6: первый — клеммы ХТ1, ХТ2 и кабели
ячейки с их назначением и марками, второй — подключение датчиков, реле, контактов и замков по этим
кабелям. Данные — data/external.json в том же виде, что data/principal.json: три вида (ввод / отходящая
линия / СВ, ТН с ЗСШ, СР) с теми же подстановками, что у принципиальной схемы (principal.prepare).
Описки копирования образца при выгрузке исправлены (см. CLAUDE.md).
Координаты в мм от левого нижнего угла листа, y вверх.
"""
import json
import os

import principal
from sheet import draw_sheet_next

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "Внешние подключения"
WIDTH = 297.0     # лист А3 вертикально
SHEETS = 2
# место красной пометки проектного листа: (x, y верха, ширина, высота букв)
MARKS = ((25.0, 135.0, 98.0, 4.0), (100.0, 40.0, 76.0, 3.5))
_data = None


def load():
    global _data
    if _data is None:
        _data = json.load(open(os.path.join(HERE, "data", "external.json"), encoding="utf-8"))
    return _data


def draw(doc, msp, ox, page, number, which=(0, 1)):
    """Оба листа (или только перечисленные в which) одной ячейки начиная с ox; page["principal"] заполняет principal.prepare().

    Возвращает новые смещение и номер листа.
    """
    key, values = page["principal"]
    principal.setup(doc, load()["blocks"])
    sheets = principal.sheet_entities(load(), "external", key)
    for k, entities in ((k, sheets[k]) for k in which):
        draw_sheet_next(doc, msp, ox, [TITLE, page["title"][0]], number, portrait=True)
        for e in entities:
            principal.add_entity(msp, e, ox, values, principal.LAYER)
        principal.draw_mark(msp, ox, page, *MARKS[k])
        ox, number = ox + WIDTH, number + 1
    return ox, number
