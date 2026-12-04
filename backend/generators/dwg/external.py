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
_data = None


def load():
    global _data
    if _data is None:
        _data = json.load(open(os.path.join(HERE, "data", "external.json"), encoding="utf-8"))
    return _data


def draw(doc, msp, ox, page, number):
    """Оба листа одной ячейки начиная с ox; page["principal"] заполняет principal.prepare().

    Возвращает новые смещение и номер листа.
    """
    key, values = page["principal"]
    principal.setup(doc, load()["blocks"])
    for entities in load()["sheets"][key]:
        draw_sheet_next(doc, msp, ox, [TITLE, page["title"][0]], number, portrait=True)
        for e in entities:
            principal.add_entity(msp, e, ox, values, principal.LAYER)
        ox, number = ox + WIDTH, number + 1
    return ox, number
