"""Листы шкафа ГШСЗП: «Принципиальная схема ГШСЗП» (А3), «Внутренние схемы ГШСЗП» и «Цепи сигнализации
ГШСЗП» (А4). Идут после листа схемы и одинаковы во всех проектах.

Повторяют листы 2-4 чертежа заказчика КРУЭ V6; содержимое — данные data/gshszp.json в том же виде, что
data/principal.json, рамки строятся генератором. Координаты в мм от левого нижнего угла листа, y вверх.
"""
import json
import os

import power
import principal
from sheet import draw_sheet_next

HERE = os.path.dirname(os.path.abspath(__file__))
COUNT = 3
POWER_SOURCE = 0  # индекс листа, с которого подаётся питание шинок ОБ (на него ссылается «Цепи питания и связи»)
_data = None


def load():
    global _data
    if _data is None:
        _data = json.load(open(os.path.join(HERE, "data", "gshszp.json"), encoding="utf-8"))
    return _data


def draw(doc, msp, ox, number):
    """Все три листа начиная с ox и номера number. Возвращает новые смещение и номер листа."""
    data = load()
    comm = power._data()
    power._prepare(doc, comm)
    principal.setup(doc, data["blocks"])
    for sheet in data["sheets"]:
        width = sheet["width"]
        if width > 300:
            draw_sheet_next(doc, msp, ox, [sheet["title"]], number)
        else:
            power.draw_frame(power._Pen(msp, ox), comm, width, "А4", number, sheet["title"])
        for e in sheet["entities"]:
            principal.add_entity(msp, e, ox, {}, principal.LAYER)
        ox, number = ox + width, number + 1
    return ox, number
