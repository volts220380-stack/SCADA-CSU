"""Создаёт шаблон Word «Бланк переключений» по образцу заказчика: templates/docx/switching_form.docx.

Шаблон дальше можно править в Word: генератор (backend/generators/docx/switching.py) только подставляет
поля {{org}}, {{mark}}, {{installation}}, {{task1}}…{{task4}}, {{notes1}}…{{notes3}} и строки таблицы.
Существующий файл не перезаписывается (в нём могут быть правки), для перевыпуска нужен ключ --force.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "docx", "switching_form.docx")
TEXT_W = 175.0  # ширина полосы набора, мм
COLS = (10.0, 56.0, 76.0, 33.0)


def element(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn("w:" + k), str(v))
    return e


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin, sec.right_margin = Mm(22), Mm(13)
    sec.top_margin, sec.bottom_margin = Mm(16), Mm(14)
    sec.footer_distance = Mm(6)

    borders = element("w:pgBorders", offsetFrom="page")
    for side in ("top", "left", "bottom", "right"):
        borders.append(element("w:" + side, val="single", sz=12, space=24, color="000000"))
    anchor = sec._sectPr.find(qn("w:pgMar"))
    anchor.addnext(borders)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.line_spacing = 1.0

    def p(text="", size=None, bold=False, align=None, before=0, after=0, color=None):
        par = doc.add_paragraph()
        par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(before), Pt(after)
        if align is not None:
            par.alignment = align
        if text:
            r = par.add_run(text)
            r.bold = bold
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = RGBColor.from_string(color)
        return par

    def field(label="", value="", before=6, parts=None):
        """Строка с линией для заполнения до правого поля; parts — несколько (подпись, значение, позиция конца)."""
        par = p(before=before)
        for lab, val, end in parts or [(label, value, TEXT_W)]:
            if lab:
                par.add_run(lab + " ")
            par.paragraph_format.tab_stops.add_tab_stop(Mm(end), WD_TAB_ALIGNMENT.LEFT)
            if val:
                par.add_run(val).underline = True
            par.add_run("\t").underline = True
            if end != TEXT_W:
                par.add_run(" ")
        return par

    center = WD_ALIGN_PARAGRAPH.CENTER
    p("{{mark}}", size=9, bold=True, align=center, color="C00000")
    field(value="{{org}}", before=4)
    p("(наименование организации)", size=9, align=center)
    p("БЛАНК ПЕРЕКЛЮЧЕНИЙ", size=15, bold=True, align=center, before=8)
    p("№ ______________", size=15, bold=True, align=center)
    p("«_____» ________________ 20_____ г.", before=6)
    p("Задание на переключение и бланк переключений для заполнения выдал:", before=12)
    field("Должность")
    field("Ф.И.О.")
    field(parts=[("Дата", "", 92.0), ("Время", "", TEXT_W)])
    field("Исполнители:", before=12)
    field(before=8)
    p("Ф.И.О., должность, группа по электробезопасности")
    field("Наименование электроустановок", "{{installation}}", before=10)
    p("РТ, ТП, РТП, КЛ")
    field("Задание на переключение:", "{{task1}}", before=10)
    for k in (2, 3, 4):
        field(value="{{task%d}}" % k, before=3)
    p(before=4)

    table = doc.add_table(rows=2, cols=4)
    table.style = "Table Grid"
    table.autofit = False
    heads = ("№\nп/п", "Наименование\nэлектроустановок",
             "Коммутационные аппараты, цепи РЗА.\nПоследовательность выполнения\nопераций с ними", "Примечание")
    for cell, text in zip(table.rows[0].cells, heads):
        cell.text = text
        cell.paragraphs[0].alignment = center
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        cell.paragraphs[0].runs[0].font.size = Pt(11)
    table.rows[0]._tr.get_or_add_trPr().append(element("w:tblHeader"))
    row = table.rows[1]  # образец строки: генератор копирует её на каждую операцию
    row._tr.get_or_add_trPr().append(element("w:cantSplit"))
    row.height = Mm(6.4)
    for k, cell in enumerate(row.cells):
        cell.text = " "
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        cell.paragraphs[0].runs[0].font.size = Pt(10)
        if k == 0:
            cell.paragraphs[0].alignment = center
    for r in table.rows:
        for cell, w in zip(r.cells, COLS):
            cell.width = Mm(w)
    for col, w in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), COLS):
        col.set(qn("w:w"), str(int(w * 56.693)))

    field("Отдельные указания:", "{{notes1}}", before=10)
    field(value="{{notes2}}", before=3)
    field(value="{{notes3}}", before=3)
    p("Время: начала переключений:           _______ час _______ мин.", before=12)
    p("              окончания переключений:   _______ час _______ мин.", before=4)
    p("Переключения производят работники:", before=10)

    def sign():
        par = field(parts=[("", "", 120.0), ("", "", TEXT_W)], before=14)
        par.paragraph_format.keep_with_next = True
        hint = p(size=9)
        hint.paragraph_format.tab_stops.add_tab_stop(Mm(60), WD_TAB_ALIGNMENT.CENTER)
        hint.paragraph_format.tab_stops.add_tab_stop(Mm(148), WD_TAB_ALIGNMENT.CENTER)
        hint.add_run("\t(Ф.И.О.)\t(подпись)").font.size = Pt(9)

    for _ in range(3):
        sign()
    p("Контролирующий работник (старший по должности, допущенный к выполнению переключений):", before=12)
    sign()
    note = p(before=12)
    r = note.add_run("Примечание: ")
    r.bold, r.font.size = True, Pt(10)
    note.add_run("После производства переключений необходимо:").font.size = Pt(10)
    for text in ("- сделать запись в оперативном журнале;",
                 "- сообщить вышестоящему оперативному персоналу и работнику, выдавшему задание на переключение;",
                 "- отразить произведенные переключения на оперативной схеме или схеме-макете."):
        p(text, size=10)
    return doc


if __name__ == "__main__":
    if os.path.exists(OUT) and "--force" not in sys.argv:
        sys.exit("Шаблон уже есть: %s (перезаписать: --force)" % os.path.normpath(OUT))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    build().save(OUT)
    print(os.path.normpath(OUT))
