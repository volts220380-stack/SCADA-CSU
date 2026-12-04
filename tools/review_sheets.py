"""Файлы на проверку: проектные листы ячеек, которых нет в чертеже-образце, по файлу на название листа.

    python tools/review_sheets.py [--dxf] [--out папка]

Ячейки берутся из docs/review/review_project.json; в файлы попадают только ячейки, листы которых требуют
утверждения. Уже существующие файлы НЕ перезаписываются (в них могут быть правки инженера): выпустить
заново можно в другую папку (--out) или удалив старые файлы.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend", "generators", "dwg"))

import blockdiag  # noqa: E402
import external  # noqa: E402
import logic  # noqa: E402
import principal  # noqa: E402
import structure  # noqa: E402
import terminals  # noqa: E402
from sheet import draw_sheet_next  # noqa: E402

REVIEW = os.path.join(ROOT, "docs", "review")
TITLES = ["Логика ОБР", "Блок-схемы логики ОБР", "Принципиальная схема", "Клеммные ряды",
          "Клеммные ряды внешних подключений", "Внешние подключения"]


def pages_for_review(project):
    folder = project["series"]["folder"]
    _, blocks = structure.load_series(folder)
    cells, split = project["cells"], project.get("split")
    metas = [blocks[c["code"]].meta for c in cells]
    labels = structure.designations(metas, split)
    numbers = [structure.cell_no(i, split) for i in range(len(cells))]
    pages, _ = logic.plan(cells, labels, metas, split, numbers, str(project.get("voltage", "10")), assume=True)
    principal.prepare(pages, numbers, drafts=True)
    return blocks, labels, [p for p in pages if p["draft"] or p["principal_draft"]]


def build(title, project):
    blocks, labels, pages = pages_for_review(project)
    codes = sorted({p["code"] for p in pages})
    doc = structure.build_dxf({"series": project["series"], "cells": [{"code": c} for c in codes], "split": None},
                              None, sheet=False)
    msp = doc.modelspace()
    msp.delete_all_entities()
    ox, number, voltage = 0.0, 1, str(project.get("voltage", "10"))
    for page in pages:
        i = page["index"]
        if title == TITLES[0]:
            draw_sheet_next(doc, msp, ox, page["title"], number)
            structure.draw_cell_scheme(msp, ox, page["code"], blocks[page["code"]], labels[i], page["number"])
            logic.draw_table(msp, ox, page, voltage)
        elif title == TITLES[1]:
            blockdiag.draw(doc, msp, ox, page, number)
        elif not page["principal_draft"]:
            continue
        elif title == TITLES[2]:
            principal.draw(doc, msp, ox, page, number)
        elif title == TITLES[3]:
            terminals.draw(doc, msp, ox, page, number)
        else:
            ox, number = external.draw(doc, msp, ox, page, number, which=(TITLES.index(title) - 4,))
            continue
        ox, number = ox + structure.SHEET_W, number + 1
    return doc, number - 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=REVIEW)
    ap.add_argument("--dxf", action="store_true", help="выпустить DXF вместо DWG")
    a = ap.parse_args()
    project = json.load(open(os.path.join(REVIEW, "review_project.json"), encoding="utf-8"))
    os.makedirs(a.out, exist_ok=True)
    for k, title in enumerate(TITLES):
        path = os.path.join(a.out, "%d. %s.%s" % (k + 1, title, "dxf" if a.dxf else "dwg"))
        if os.path.exists(path):
            print("%s: уже есть, не перезаписан" % path)
            continue
        doc, sheets = build(title, project)
        structure.save_doc(doc, path)
        print("%s: листов %d" % (path, sheets))


if __name__ == "__main__":
    main()
