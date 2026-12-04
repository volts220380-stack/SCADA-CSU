"""Листы «Логика ОБР» (программная оперативная блокировка) для ячеек проекта.

Тексты условий лежат в data/logic_obr.json (взяты из таблиц чертежа заказчика КРУЭ V6) и содержат
подстановки: {Q}, {QS}, {QFN}, {QSG}, {DXN}, {DXN_BUS}, {N}, {SEC}, {KV}, {QSG_SEC}, {QSG1}, {QSG2},
{SV_Q}, {SV_QS}, {SR_QFN}, {SEC_BREAKERS}, {SEC_DISCONNECTORS}, {SEC_SR}. Строка, для которой в схеме нет нужного аппарата
(например, в секции нет заземлителя шин), пропускается и попадает в список предупреждений.

Роли ячеек: input (ввод), feeder (отходящая линия), sv (СВ), sr (СР/СВН), vt (ТН + ЗСШ), а также
черновые по РЭ: load (линия с выключателем нагрузки, функция C), bus_earth (заземлитель шин, функция G).
Роль и название можно задать в проекте (cells[i].role / cells[i].name), иначе определяются по составу
аппаратов, как defaultRoles() в frontend/app.js.
"""
import json
import os
import re

from ezdxf.enums import MTextEntityAlignment as MA

HERE = os.path.dirname(os.path.abspath(__file__))


def load_templates():
    return json.load(open(os.path.join(HERE, "data", "logic_obr.json"), encoding="utf-8"))


def section_of(i, split):
    return 1 if split is None or i < split else 2


def roles_and_names(cells, metas, split):
    """Роли и названия ячеек (по порядку на поле)."""
    roles = []
    for c, m in zip(cells, metas):
        kinds = {t["kind"] for t in (m or {}).get("tags", [])}
        if c["code"] == "SV":
            roles.append("sv")
        elif c["code"] == "SR":
            roles.append("sr")
        elif "TV" in kinds and "QSG" in kinds:
            roles.append("vt")
        elif "Q" in kinds:
            roles.append("feeder")
        elif {"QFN", "DXN"} <= kinds and not kinds & {"FU", "TV"}:
            roles.append("load")
        elif "QSG" in kinds and not kinds & {"QFN", "QS", "TV"}:
            roles.append("bus_earth")
        else:
            roles.append(None)
    # вводы: первая выключательная ячейка секции 1 и последняя выключательная ячейка секции 2
    for sec in (1, 2):
        idx = [i for i, r in enumerate(roles) if r == "feeder" and section_of(i, split) == sec]
        if idx:
            roles[idx[0] if sec == 1 else idx[-1]] = "input"
    for i, c in enumerate(cells):
        if c.get("role"):
            roles[i] = None if c["role"] == "none" else c["role"]
    names, inputs, feeders = [], 0, 0
    for i, r in enumerate(roles):
        sec = section_of(i, split)
        if r == "input":
            inputs += 1
            auto = "Ввод-%d" % inputs
        elif r in ("feeder", "load"):
            feeders += 1
            auto = "Ф-%d" % feeders
        else:
            auto = {"sv": "СВ", "sr": "СВН", "vt": "ТН-%d+ЗНСШ-%d" % (sec, sec), "bus_earth": "ЗСШ-%d" % sec}.get(r, "")
        names.append(cells[i].get("name") or auto)
    return roles, names


def build_contexts(cells, labels, roles, names, split, numbers, kv):
    """Подстановки для каждой ячейки. labels — результат designations() по ячейкам."""
    def by_kind(i, kind):
        return [l["text"] for l in labels[i] if l["text"].rstrip("0123456789") == kind]

    first = lambda i, kind: (by_kind(i, kind) or [None])[0]
    qsg, breakers, sv_q, sv_qs, sr_qfn, sr_sec = {}, {1: [], 2: []}, None, None, None, None
    disconnectors, loads = {1: [], 2: []}, {1: [], 2: []}
    for i, r in enumerate(roles):
        sec = section_of(i, split)
        breakers[sec] += by_kind(i, "Q")
        if r in ("input", "feeder", "sv"):
            disconnectors[sec] += by_kind(i, "QS")
        if r in ("load", "sr"):
            disconnectors[sec] += by_kind(i, "QFN")
        if r == "load":
            loads[sec] += by_kind(i, "QFN")
        if r in ("vt", "bus_earth") and sec not in qsg:
            qsg[sec] = first(i, "QSG")
        if r == "sv" and sv_q is None:
            sv_q, sv_qs = first(i, "Q"), first(i, "QS")
        if r == "sr" and sr_qfn is None:
            sr_qfn, sr_sec = first(i, "QFN"), sec
    out = []
    for i, r in enumerate(roles):
        sec = section_of(i, split)
        # DXN кабеля (order 0) и DXN сборных шин (order > 0)
        dxn = [l["text"] for l in sorted(labels[i], key=lambda l: l["order"]) if l["text"].rstrip("0123456789") == "DXN"]
        out.append({
            "NAME": names[i], "N": str(numbers[i]), "SEC": str(sec), "KV": kv,
            "Q": first(i, "Q"), "QS": first(i, "QS"), "QFN": first(i, "QFN"), "QSG": first(i, "QSG"),
            "DXN": dxn[0] if dxn else None, "DXN_BUS": dxn[1] if len(dxn) > 1 else None,
            "QSG_SEC": qsg.get(sec), "QSG1": qsg.get(1), "QSG2": qsg.get(2),
            "SV_Q": sv_q, "SV_QS": sv_qs, "SR_QFN": sr_qfn,
            "SEC_BREAKERS": ", ".join(breakers[sec]) or None,
            "SEC_DISCONNECTORS": ", ".join(disconnectors[sec]) or None,
            "SEC_LOADS": ", ".join(loads[sec]) or "",
            "SEC_SR": sr_qfn if sr_sec == sec else "",   # пустая строка: условие к этой секции не относится
        })
    return out


def fill(text, ctx, missing=None):
    """Подставляет значения; None — аппарата нет в схеме (строка пропускается с предупреждением)."""
    keys = re.findall(r"\{(\w+)\}", text)
    values = [ctx.get(k) for k in keys]
    if any(v is None for v in values):
        if missing is not None:
            missing.append(text)
        return None
    if any(v == "" for v in values):
        return None
    return text.format(**{k: ctx[k] for k in keys})


def fill_locks(locks, ctx):
    """Замки для блок-схемы с подставленными аппаратами.

    Условия без нужного аппарата выпадают так же, как в таблице (предупреждение уже выдано по её строке).
    """
    out = []
    for lock in locks:
        title = fill(lock["title"], ctx)
        groups = [[t for t in (fill(line, ctx) for line in group) if t] for group in lock["groups"]]
        groups = [g for g in groups if g]
        if title and groups:
            out.append({"title": title, "groups": groups})
    return out


def plan(cells, labels, metas, split, numbers, kv, assume=False):
    """Список листов логики и предупреждения.

    assume=True добавляет листы-предположения (блок assumptions шаблонов) для видов ячеек КРУЭ с адаптерами,
    по которым нет ни чертежа, ни РЭ; на каждом крупная красная пометка. Роль, заданная в проекте вручную,
    важнее предположения.
    """
    tpl = load_templates()
    roles, names = roles_and_names(cells, metas, split)
    guesses = [tpl["assumptions"].get(c["code"]) if assume and not c.get("role") else None for c in cells]
    for i, guess in enumerate(guesses):  # роль в расчёте условий секции (чьи аппараты учитывать)
        if guess and guess["context_role"]:
            roles[i] = guess["context_role"]
    ctxs = build_contexts(cells, labels, roles, names, split, numbers, kv)
    pages, warnings = [], []
    for i, role in enumerate(roles):
        n = numbers[i]
        guess = guesses[i]
        if not guess and role not in tpl["roles"]:
            warnings.append("ячейка %d (%s): лист логики не сделан, нет правил для этой ячейки" % (n, cells[i]["code"]))
            continue
        rows, locks = [], []
        for row in (guess["rows"] if guess else tpl["roles"][role]):
            device = fill(row["device"], ctxs[i])
            if not device:
                warnings.append("ячейка %d (%s): нет аппарата %s" % (n, cells[i]["code"], row["device"].strip("{}")))
                continue
            missing, lines = [], []
            for line in tpl["lines"][row["lines"]]:
                done = fill(line, ctxs[i], missing)
                if done:
                    lines.append(done)
            for line in missing:
                warnings.append("ячейка %d, %s: пропущено условие «%s» (нет аппарата в схеме)" % (n, device, line.lstrip("- ")))
            rows.append({"name": fill(row["name"], ctxs[i]) or row["name"], "device": device, "lines": lines})
            locks += fill_locks(tpl["diagrams"].get(row["lines"], []), ctxs[i])
        if role == "vt" and ctxs[i]["SEC_LOADS"]:
            warnings.append("ячейка %d: в условии заземлителя шин не учтены выключатели нагрузки %s секции (по РЭ п. 7.3.2 они должны быть отключены)" % (n, ctxs[i]["SEC_LOADS"]))
        if rows:
            draft = tpl["drafts"].get(role, {})
            if guess:
                draft = {"title": "Логика ОБР (ПРЕДПОЛОЖЕНИЕ)",
                         "footnotes": ["Предположение %s. Не подтверждено ни чертежом, ни РЭ; применять нельзя без согласования." % guess["basis"]]}
            if guess:
                warnings.append("ячейка %d (%s): лист — ПРЕДПОЛОЖЕНИЕ, не утверждённая логика; без согласования не применять" % (n, cells[i]["code"]))
            elif draft:
                warnings.append("ячейка %d: лист составлен по РЭ как черновик, требует согласования" % n)
            pages.append({"index": i, "code": cells[i]["code"], "number": n, "name": names[i], "rows": rows, "draft": bool(draft), "assumption": bool(guess), "locks": locks,
                          "role": None if guess else role, "ctx": ctxs[i],
                          "footnotes": draft.get("footnotes", tpl["footnotes"]),
                          "title": ["Ячейка %d%s. Модуль A%d" % (n, " (%s)" % names[i] if names[i] else "", n), draft.get("title", "Логика ОБР")]})
    return pages, warnings


# ---------------------------------------------------------------- таблица

TABLE_X, TABLE_TOP = 148.6, 258.2
COLS = (35.08, 23.65, 192.54)
HEAD_H, SUB_H = 13.3, 6.94
TEXT_H = 1.75
LINE = 2.95  # шаг строк многострочного текста, мм


def draw_table(msp, ox, page, kv):
    tpl = load_templates()
    x = [ox + TABLE_X]
    for w in COLS:
        x.append(x[-1] + w)

    def text(s, px, py, h, style, align, width, layer="TEXT"):
        s = s.replace("\n", "\\P")
        m = msp.add_mtext(s, dxfattribs={"layer": layer, "style": style, "char_height": h, "width": width})
        m.set_location((px, py), attachment_point=align)

    rows = page["rows"]
    heights = [HEAD_H, SUB_H] + [max(len(r["lines"]) * LINE + 0.9, 9.0) for r in rows]
    ys = [TABLE_TOP]
    for h in heights:
        ys.append(ys[-1] - h)
    for y in ys:
        msp.add_line((x[0], y), (x[3], y), dxfattribs={"layer": "SHEET"})
    for xx in x:
        msp.add_line((xx, ys[0]), (xx, ys[-1]), dxfattribs={"layer": "SHEET"})
    for k in (0, 1):
        text(tpl["headers"][k], (x[k] + x[k + 1]) / 2, (ys[0] + ys[1]) / 2, 2.2, "ARIALNB", MA.MIDDLE_CENTER, COLS[k] - 2)
    text(tpl["headers"][2], (x[2] + x[3]) / 2, (ys[0] + ys[1]) / 2, 5.0, "ARIALNB", MA.MIDDLE_CENTER, COLS[2] - 2)
    text(tpl["title"].format(KV=kv), (x[2] + x[3]) / 2, (ys[1] + ys[2]) / 2, 2.8, "ARIALNB", MA.MIDDLE_CENTER, COLS[2] - 2)
    for k, row in enumerate(rows):
        top, bot = ys[2 + k], ys[3 + k]
        mid = (top + bot) / 2
        text(row["name"], (x[0] + x[1]) / 2, mid, 2.0, "TNR", MA.MIDDLE_CENTER, COLS[0] - 2)
        text(row["device"], (x[1] + x[2]) / 2, mid, 2.0, "TNRB", MA.MIDDLE_CENTER, COLS[1] - 2)
        text("\n".join(row["lines"]), x[2] + 0.8, mid, TEXT_H, "TNR", MA.MIDDLE_LEFT, COLS[2] - 1.5)
    if page.get("assumption"):
        m = msp.add_mtext(tpl["assumption_warning"], dxfattribs={"layer": "TEXT", "style": "ARIALNB", "char_height": 6.0, "width": sum(COLS), "color": 1})
        m.set_location((x[0], ys[-1] - 14.0), attachment_point=MA.TOP_LEFT)
    elif page.get("draft"):
        m = msp.add_mtext(tpl["draft_warning"], dxfattribs={"layer": "TEXT", "style": "ARIALNB", "char_height": 6.0, "width": sum(COLS), "color": 1})
        m.set_location((x[0], ys[-1] - 20.0), attachment_point=MA.TOP_LEFT)
    text("\n".join(page["footnotes"]), x[0], ys[-1] - 2.0, 2.5, "TNR", MA.TOP_LEFT, sum(COLS))
