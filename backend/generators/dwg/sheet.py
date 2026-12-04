"""Лист A3: рамка, основная надпись по ГОСТ 2.104 (форма 1) и колонтитулы.

Линии рамки, штампа и логотипа выгружены из чертежа заказчика (extract_sheet.py → data/sheet_a3.json),
подписи граф и поля штампа пишутся текстом. Координаты в мм, начало в левом нижнем углу листа, y вверх.
"""
import json
import os

from ezdxf.enums import TextEntityAlignment as TA

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 420.0, 297.0
FRAME = (20.0, 5.0, 415.0, 292.0)   # левый, нижний, правый, верхний край рамки
LOGO_TEXT = ["Системы", "Защиты", "Персонала"]

# графы штампа: x границ колонок левого блока
COLS = [230.0, 240.0, 250.0, 260.0, 270.0, 285.0, 295.0]
ROW0 = 5.0  # нижний край штампа


def _load():
    return json.load(open(os.path.join(HERE, "data", "sheet_a3.json"), encoding="utf-8"))


def _text(msp, text, x, y, h, align=TA.MIDDLE_CENTER, style="GOST", rotation=0, layer="SHEET", width=1.0):
    t = msp.add_text(text, height=h, rotation=rotation, dxfattribs={"layer": layer, "style": style, "width": width})
    t.set_placement((x, y), align=align)
    return t


def draw_sheet_next(doc, msp, ox, title_lines, page, portrait=False):
    """Последующий лист (форма 2а), как листы логики в чертеже заказчика; ox — смещение листа по x.

    portrait=True — лист А3 вертикально (297×420): та же форма, штамп и правый край сдвинуты
    влево на 123 мм, верхний край поднят на 123 мм.
    """
    _prepare(doc)
    data = json.load(open(os.path.join(HERE, "data", "sheet_a3_next.json"), encoding="utf-8"))
    d = W - H if portrait else 0.0
    fx = lambda x: x - d if x >= 230.0 else x    # штамп и правая сторона
    fy = lambda y: y + d if y >= 285.0 else y    # верхняя сторона
    for x1, y1, x2, y2, w in data["lines"]:
        msp.add_line((ox + fx(x1), fy(y1)), (ox + fx(x2), fy(y2)), dxfattribs={"layer": "SHEET_THICK" if w >= 0.5 else "SHEET"})
    t = lambda label, x, y, h=2.5, **kw: _text(msp, label, ox + (x - d if x >= 230.0 else x), y, h, **kw)
    for label, x in (("Изм.", 233.5), ("Лист", 241.9), ("№ докум.", 258.5), ("Подп.", 277.5), ("Дата", 290.0)):
        t(label, x, 7.5, width=0.8)
    t("Лист", 410.0, 16.5, width=0.8)
    t(str(page), 410.0, 9.0, 3.5)
    t("Копировал", 311.5, 2.2, width=0.8)
    t("Формат", 375.0, 2.2, width=0.8)
    t("А3", 404.0, 2.2)
    for i, line in enumerate(title_lines[:2]):
        t(line, 350.0, 15.0 - i * 5.0 if len(title_lines) > 1 else 12.5, 3.5 if len(title_lines) > 1 else 5.0)
    for label, x, y in (("Инв. № подл.", 10.5, 17.5), ("Подп. и дата", 10.5, 47.5), ("Взам. инв. №", 10.5, 77.5), ("Согласовано", 7.5, 120.0)):
        t(label, x, y, rotation=90)


def _prepare(doc):
    """Слои и стили листа."""
    for name, lw in (("SHEET", 25), ("SHEET_THICK", 50)):
        if name not in doc.layers:
            doc.layers.add(name, color=7)
        doc.layers.get(name).dxf.lineweight = lw
    for name, font in (("GOST", "GOST_A_Italic.ttf"), ("ARIALB", "arialbd.ttf"), ("ARIALNB", "ARIALNB.TTF"),
                       ("TNR", "times.ttf"), ("TNRB", "timesbd.ttf")):
        if name not in doc.styles:
            doc.styles.add(name, font=font)


def draw_sheet(doc, msp, stamp):
    """Рисует рамку и штамп; stamp — словарь полей (отсутствующие остаются пустыми)."""
    _prepare(doc)
    if "SHEET" not in doc.layers:
        doc.layers.add("SHEET", color=7)
    doc.layers.get("SHEET").dxf.lineweight = 25
    if "SHEET_THICK" not in doc.layers:
        doc.layers.add("SHEET_THICK", color=7)
    doc.layers.get("SHEET_THICK").dxf.lineweight = 50
    if "GOST" not in doc.styles:
        doc.styles.add("GOST", font="GOST_A_Italic.ttf")
    if "ARIALB" not in doc.styles:
        doc.styles.add("ARIALB", font="arialbd.ttf")

    # внешняя граница листа (как в чертеже заказчика, тонкая линия по формату A3)
    msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True, dxfattribs={"layer": "SHEET"})
    for ln in _load()["lines"]:
        pts = [tuple(p) for p in ln["p"]]
        layer = "SHEET_THICK" if ln["w"] >= 0.5 else "SHEET"
        if len(pts) == 2 or pts[0] == pts[-1] or len(set(pts)) == 2:
            msp.add_line(pts[0], pts[1] if pts[1] != pts[0] else pts[-2], dxfattribs={"layer": layer})
        else:
            msp.add_lwpolyline(pts, dxfattribs={"layer": layer})

    h35 = 3.5
    s = lambda k: (stamp or {}).get(k, "") or ""
    # шапка таблицы изменений
    for i, label in enumerate(["Изм.", "Кол.уч.", "Лист", "№ док.", "Подп.", "Дата"]):
        _text(msp, label, (COLS[i] + COLS[i + 1]) / 2, 37.5, 3.0, width=0.8)
    # строки подписей (снизу вверх: Утв., Н.контр., Пров., Разраб.)
    rows = [("Утв.", "utv", 12.5), ("Н.контр.", "nkontr", 17.5), ("Пров.", "prov", 27.5), ("Разраб.", "razrab", 32.5)]
    for label, key, y in rows:
        _text(msp, label, COLS[0] + 1.0, y, h35, align=TA.MIDDLE_LEFT)
        _text(msp, s(key), COLS[2] + 1.0, y, h35, align=TA.MIDDLE_LEFT)
    # основные графы
    _text(msp, s("code"), 355.0, 54.9, 7.0)
    _text(msp, s("object"), 355.0, 42.5, 7.0)
    _text(msp, s("title"), 297.5, 12.5, 4.0, align=TA.MIDDLE_LEFT, width=0.85)
    for x0, x1, label, key in ((365.0, 380.0, "Стадия", "stage"), (380.0, 395.0, "Лист", "sheet"), (395.0, 415.0, "Листов", "sheets")):
        _text(msp, label, (x0 + x1) / 2, 32.4, h35)
        _text(msp, str(s(key)), (x0 + x1) / 2, 24.9, 5.0)
    for i, line in enumerate(LOGO_TEXT):
        _text(msp, line, 381.5, 17.3 - i * 4.8, 4.0, align=TA.MIDDLE_LEFT, style="ARIALB", width=0.85)
    _text(msp, "Формат", 372.5, 2.2, 3.0)
    _text(msp, "A3", 404.0, 2.2, 3.5)

    # левая полоса (текст повёрнут на 90°)
    vt = lambda label, x, y: _text(msp, label, x, y, h35, rotation=90)
    vt("Инв. № подл.", 10.5, 17.5)
    vt("Подп. и дата", 10.5, 47.5)
    vt("Взам. инв. №", 10.5, 77.5)
    vt("Согласовано", 7.5, 120.0)
