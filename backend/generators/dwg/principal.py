"""Лист «Принципиальная схема» ячейки: цепи модуля МСЗП, приводов и их блокировки.

Повторяет листы принципиальных схем чертежа заказчика КРУЭ V6. Геометрия и тексты — данные
data/principal.json: три вида схемы (ввод / отходящая линия / СВ, ТН с ЗСШ, СР) с подстановками вида
@N@ (номер ячейки и модуля), @Q@, @QS@, @QFN@, @QSG@, @DXN@, @DXNB@ (лампа сборных шин), @SEC@,
@PREV@ и @NEXT@ (соседи по кольцу связи), @TIE@ (уточнение для СВ). Описки копирования исходного
чертежа (чужие обозначения аппаратов в текстах) при выгрузке заменены на обозначения своей ячейки.
Для остальных видов ячеек принципиальных схем в чертеже нет, и лист не формируется.
Координаты в мм от левого нижнего угла листа А3, y вверх.
"""
import json
import os
import re

from ezdxf.enums import MTextEntityAlignment as MA
from ezdxf.enums import TextEntityAlignment as TA

from sheet import draw_sheet_next

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "Принципиальная схема"
LAYER = "PRIN"
STYLES = {"ISO": ("PRIN_ISO", "isocpeur.ttf"), "ARIAL": ("PRIN_ARIAL", "arial.ttf")}
# роль ячейки (logic.py) -> вид схемы и аппараты, без которых её не составить
KINDS = {
    "input": ("breaker", ("Q", "QS", "DXN")),
    "feeder": ("breaker", ("Q", "QS", "DXN")),
    "sv": ("breaker", ("Q", "QS", "DXN")),
    "vt": ("vt", ("QFN", "QSG", "DXN", "DXN_BUS")),
    "sr": ("sr", ("QFN", "DXN")),
}
_data = None


def load():
    global _data
    if _data is None:
        _data = json.load(open(os.path.join(HERE, "data", "principal.json"), encoding="utf-8"))
    return _data


def prepare(pages, numbers):
    """Дополняет страницы logic.plan() ключом principal (вид схемы и подстановки) и возвращает предупреждения.

    numbers — номера всех ячеек проекта слева направо: по ним идёт кольцо связи модулей.
    """
    warnings = []
    for page in pages:
        page["principal"] = None
        i, n, ctx = page["index"], page["number"], page["ctx"]
        kind = KINDS.get(page["role"])
        if not kind:
            warnings.append("ячейка %d: принципиальная схема и клеммные ряды не сделаны, в чертеже-образце нет таких листов для этой ячейки" % n)
            continue
        key, need = kind
        lost = [k for k in need if not ctx.get(k)]
        if lost:
            warnings.append("ячейка %d: принципиальная схема и клеммные ряды не сделаны, в схеме ячейки нет аппаратов %s" % (n, ", ".join(lost)))
            continue
        page["principal"] = (key, {
            "N": str(n), "SEC": ctx["SEC"],
            "Q": ctx["Q"], "QS": ctx["QS"], "QFN": ctx["QFN"], "QSG": ctx["QSG"],
            "DXN": ctx["DXN"], "DXNB": ctx["DXN_BUS"],
            "TIE": " перемычки" if page["role"] == "sv" else "",
            "PREV": "от P3 SPL%d ячейки %d" % (numbers[i - 1], numbers[i - 1]) if i else "от контроллера",
            "NEXT": "к P1 SPL%d ячейки %d" % (numbers[i + 1], numbers[i + 1]) if i + 1 < len(numbers) else "в контроллер",
        })
    return warnings


def _fill(s, values):
    return re.sub(r"@([A-Z]+)@", lambda m: values[m.group(1)], s)


def add_entity(layout, e, ox, values, layer):
    t = e["t"]
    a = {"layer": layer}
    if "c" in e:
        a["color"] = e["c"]
    if t == "Line":
        x1, y1, x2, y2 = e["p"]
        layout.add_line((ox + x1, y1), (ox + x2, y2), dxfattribs=a)
    elif t == "Polyline":
        layout.add_lwpolyline([(ox + x, y, w0, w1, bulge) for x, y, w0, w1, bulge in e["pts"]], format="xyseb",
                              close=e["closed"], dxfattribs=a)
    elif t == "Circle":
        layout.add_circle((ox + e["p"][0], e["p"][1]), e["r"], dxfattribs=a)
    elif t == "Arc":
        layout.add_arc((ox + e["p"][0], e["p"][1]), e["r"], e["a"][0], e["a"][1], dxfattribs=a)
    elif t == "Ellipse":
        layout.add_ellipse((ox + e["p"][0], e["p"][1]), major_axis=e["m"], ratio=e["r"], start_param=e["a"][0],
                           end_param=e["a"][1], dxfattribs=a)
    elif t == "Text":
        a.update(style=STYLES[e["style"]][0], width=e["wf"])
        text = layout.add_text(_fill(e["s"], values), height=e["h"], rotation=e["rot"], dxfattribs=a)
        hm, vm = e["hm"], e["vm"]
        if hm == 4:
            align = TA.MIDDLE
        else:
            align = getattr(TA, {0: "", 1: "BOTTOM_", 2: "MIDDLE_", 3: "TOP_"}[vm] + {0: "LEFT", 1: "CENTER", 2: "RIGHT"}[hm])
        text.set_placement((ox + e["p"][0], e["p"][1]), align=align)
    elif t == "MText":
        a.update(style=STYLES[e["style"]][0], char_height=e["h"], rotation=e["rot"])
        if e["w"]:
            a["width"] = e["w"]
        layout.add_mtext(_fill(e["s"], values), dxfattribs=a).set_location((ox + e["p"][0], e["p"][1]),
                                                                          attachment_point=MA(e["att"]))
    elif t == "Hatch":
        h = layout.add_hatch(color=e.get("c", 256), dxfattribs={"layer": layer})
        for loop in e["loops"]:
            if "poly" in loop:
                h.paths.add_polyline_path([(ox + x, y, b) for x, y, b in loop["poly"]], is_closed=True)
                continue
            path = h.paths.add_edge_path()
            for c in loop["curves"]:
                if "line" in c:
                    x1, y1, x2, y2 = c["line"]
                    path.add_line((ox + x1, y1), (ox + x2, y2))
                else:
                    x, y, r, a0, a1 = c["arc"]
                    path.add_arc((ox + x, y), r, a0, a1)
    elif t == "Insert":
        layout.add_blockref(e["block"], (ox + e["p"][0], e["p"][1]),
                            dxfattribs=dict(a, xscale=e["s"][0], yscale=e["s"][1], rotation=e["rot"]))
        for att in e["atts"]:
            add_entity(layout, att, ox, values, layer)
    else:
        raise ValueError("Неизвестный объект принципиальной схемы: %s" % t)


def setup(doc, blocks=None):
    if LAYER not in doc.layers:
        doc.layers.add(LAYER, color=7)
    for name, font in STYLES.values():
        if name not in doc.styles:
            doc.styles.add(name, font=font)
    if blocks is None:
        blocks = load()["blocks"]
    missing = [name for name in blocks if name not in doc.blocks]
    for name in missing:  # сначала все заготовки: блоки вставляют друг друга
        doc.blocks.new(name)
    for name in missing:
        for e in blocks[name]:
            add_entity(doc.blocks.get(name), e, 0.0, {}, "0")


def draw(doc, msp, ox, page, number):
    """Лист принципиальной схемы одной ячейки; page["principal"] заполняет prepare()."""
    key, values = page["principal"]
    draw_sheet_next(doc, msp, ox, [TITLE, page["title"][0]], number)
    setup(doc)
    for e in load()["sheets"][key]:
        add_entity(msp, e, ox, values, LAYER)
