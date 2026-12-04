"""Бланки переключений (Word) по схеме проекта.

Типовые операции расписаны шаблонами шагов. Каждое действие с аппаратом проходит через модель состояний
(Scheme.set): если оно нарушает условие блокировки или предположение модели, бланк не выпускается. Условия
повторяют таблицы «Логика ОБР» (dwg/data/logic_obr.json, роли input, feeder, sv, sr, vt из чертежа КРУЭ V6);
**при изменении логики менять и Scheme.check**. Сверх таблиц модель запрещает оперировать разъединителем при
включённом выключателе своего присоединения. Дверцы отсеков моделью не проверяются, идут строками бланка.

Ничего из этого не утверждено: на каждом бланке стоит красная пометка «ПРОЕКТ».
Оформление — в шаблоне templates/docx/switching_form.docx (tools/make_switching_template.py).

    python backend/generators/docx/switching.py проект.json бланки.docx
"""
import copy
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "dwg"))

from docx import Document  # noqa: E402
from docx.enum.text import WD_BREAK  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.table import Table  # noqa: E402
from docx.text.paragraph import Paragraph  # noqa: E402

import logic  # noqa: E402
import structure  # noqa: E402

TEMPLATE = os.path.join(HERE, "..", "..", "..", "templates", "docx", "switching_form.docx")
SERIES = "krue_adapter"
MARK = "ПРОЕКТ — ПОСЛЕДОВАТЕЛЬНОСТЬ НЕ УТВЕРЖДЕНА. ПЕРЕД ПРИМЕНЕНИЕМ ПРОВЕРИТЬ ОПЕРАТИВНОМУ ПЕРСОНАЛУ"
NOTES = ("Исходная схема принята нормальной: вводы и отходящие линии включены, СВ отключен, СР и разъединитель СВ "
         "включены, заземлители отключены. Перед переключениями сверить с фактическим положением аппаратов.")
PAGE_ROWS = 32  # столько однострочных строк таблицы помещается в бланк на двух страницах


class Blocked(Exception):
    """Действие нарушает условие блокировки."""


class Unavailable(Exception):
    """Операцию нельзя составить для этой схемы."""


class Scheme:
    """Положения аппаратов и наличие напряжения. Выключатель: on/off; разъединители: on/off/gnd; QSG: on/off."""

    def __init__(self, cells, split, roles, ctxs):
        self.roles, self.ctxs, self.split = roles, ctxs, split
        self.pos, self.owner = {}, {}
        self.external = {}  # напряжение с питающей стороны ввода
        for i, role in enumerate(roles):
            c = ctxs[i]
            if role in ("input", "feeder", "sv"):
                self._add(c["Q"], "off" if role == "sv" else "on", i, "Q")
                self._add(c["QS"], "on", i, "QS")
            elif role in ("sr", "vt"):
                self._add(c["QFN"], "on", i, "QFN")
            if role == "vt":
                self._add(c["QSG"], "off", i, "QSG")
            if role == "input":
                self.external[i] = True

    def _add(self, name, position, cell, kind):
        if name:
            self.pos[name] = position
            self.owner[name] = (cell, kind)

    def index(self, role, section=None):
        return [i for i, r in enumerate(self.roles) if r == role and (section is None or self.section(i) == section)]

    def section(self, i):
        return logic.section_of(i, self.split)

    def is_on(self, name):
        return self.pos.get(name) == "on"

    def tie(self):
        """(ячейка СВ, ячейка СР) или None: секционирование из СВ и СР в разных секциях."""
        sv, sr = self.index("sv"), self.index("sr")
        if self.split is None or len(sv) != 1 or len(sr) != 1 or self.section(sv[0]) == self.section(sr[0]):
            return None
        c, d = self.ctxs[sv[0]], self.ctxs[sr[0]]
        return (sv[0], sr[0]) if c["Q"] and c["QS"] and d["QFN"] else None

    def bus(self, section):
        """Есть ли напряжение на сборных шинах секции."""
        def fed(sec):
            return any(self.external[i] and self.is_on(self.ctxs[i]["Q"]) and self.is_on(self.ctxs[i]["QS"])
                       for i in self.index("input", sec))
        if fed(section):
            return True
        tie = self.tie()
        if not tie:
            return False
        sv, sr = self.ctxs[tie[0]], self.ctxs[tie[1]]
        return all(self.is_on(n) for n in (sv["Q"], sv["QS"], sr["QFN"])) and fed(3 - section)

    def live(self, i):
        """Напряжение на участке, который контролирует индикатор DXN ячейки (кабель, ответвление ТН, перемычка)."""
        role, c, sec = self.roles[i], self.ctxs[i], self.section(i)
        connected = lambda: self.is_on(c["Q"]) and self.is_on(c["QS"]) and self.bus(sec)
        if role == "input":
            return self.external[i] or connected()
        if role == "feeder":
            return connected()
        if role == "vt":
            return self.is_on(c["QFN"]) and self.bus(sec)
        tie = self.tie()
        if not tie:
            return connected() if role == "sv" else self.is_on(c["QFN"]) and self.bus(sec)
        sv, sr = self.ctxs[tie[0]], self.ctxs[tie[1]]
        from_sv = self.is_on(sv["Q"]) and self.is_on(sv["QS"]) and self.bus(self.section(tie[0]))
        from_sr = self.is_on(sr["QFN"]) and self.bus(self.section(tie[1]))
        return from_sv or from_sr

    def check(self, name, new):
        """Причины, по которым аппарат нельзя перевести в положение new."""
        i, kind = self.owner[name]
        role, c, old = self.roles[i], self.ctxs[i], self.pos[name]
        why = []

        def need(ok, text):
            if not ok:
                why.append(text)

        if kind == "Q" and new == "on":
            need(self.pos.get(c["QS"]) != "gnd", "%s в положении «Заземлено»" % c["QS"])
            if role == "sv":
                need(self.pos.get(c["SR_QFN"]) != "gnd", "%s в положении «Заземлено»" % c["SR_QFN"])
                need(not self.is_on(c["QSG1"]) and not self.is_on(c["QSG2"]), "включен ЗН сборных шин")
            else:
                need(not self.is_on(c["QSG_SEC"]), "включен ЗН сборных шин %s" % c["QSG_SEC"])
        elif kind in ("QS", "QFN") and role != "vt":
            breaker = c["SV_Q"] if role == "sr" else c["Q"]
            need(not self.is_on(breaker), "включен выключатель %s" % breaker)
            if {old, new} == {"on", "off"}:
                other = c["SR_QFN"] if role == "sv" else c["SV_QS"] if role == "sr" else None
                if new == "on" and other:
                    need(self.pos.get(other) != "gnd", "%s в положении «Заземлено»" % other)
            elif new == "gnd":
                need(old == "off", "%s не отключен" % name)
                if role == "sv":
                    need(not self.is_on(c["SR_QFN"]), "%s включен" % c["SR_QFN"])
                need(not self.live(i), "есть напряжение на %s" % c["DXN"])
            elif old == "gnd":
                need(new == "off", "из положения «Заземлено» только в «Отключено»")
        elif kind == "QFN":
            if new == "gnd":
                need(old == "off", "%s не отключен" % name)
                need(not self.live(i), "есть напряжение на %s" % c["DXN"])
        elif kind == "QSG" and new == "on":
            sec = self.section(i)
            for n, (j, k) in self.owner.items():
                if k == "Q" and self.section(j) == sec:
                    need(not self.is_on(n), "включен выключатель %s" % n)
            if c["SEC_SR"]:
                need(not self.is_on(c["SEC_SR"]), "включен %s" % c["SEC_SR"])
            need(not self.bus(sec), "есть напряжение на шинах %d СШ" % sec)
        return why

    def set(self, name, new):
        why = self.check(name, new)
        if why:
            raise Blocked("%s → %s: %s" % (name, new, "; ".join(why)))
        self.pos[name] = new


class Blank:
    """Строки одного бланка: действия проверяются моделью по мере записи."""

    def __init__(self, scheme, names, numbers, kv):
        self.s, self.names, self.numbers, self.kv = scheme, names, numbers, kv
        self.rows = []

    def place(self, i):
        if i is None:
            return "РУ-%s кВ" % self.kv
        name = self.names[i]
        return "РУ-%s кВ, яч. %d%s" % (self.kv, self.numbers[i], " (%s)" % name if name else "")

    def bus_place(self, section):
        return "РУ-%s кВ, %d СШ" % (self.kv, section)

    def row(self, where, action, note=""):
        self.rows.append((where if isinstance(where, str) else self.place(where), action, note))

    def switch(self, name, new, note=""):
        i, kind = self.s.owner[name]
        old = self.s.pos[name]
        self.s.set(name, new)
        what = {"Q": "выключатель", "QS": "разъединитель", "QSG": "заземлитель сборных шин"}.get(kind)
        if kind == "QFN":
            what = {"sr": "секционный разъединитель", "vt": "разъединитель ТН"}.get(self.s.roles[i], "выключатель нагрузки")
        if new == "gnd":
            action, state = "Включить ЗН %s (%s в положение «Заземлено»)" % (name, name), "ЗН %s включен" % name
        elif old == "gnd":
            action, state = "Отключить ЗН %s" % name, "ЗН %s отключен" % name
        else:
            action = "%s %s %s" % ("Включить" if new == "on" else "Отключить", what, name)
            state = "%s %s" % (name, "включен" if new == "on" else "отключен")
        self.row(i, action, note)
        self.row(i, "Проверить по месту: %s" % state)

    def verify(self, name, position):
        """Аппарат уже должен быть в этом положении — в бланк идёт проверка."""
        if self.s.pos[name] != position:
            raise Blocked("%s ожидался в положении %s" % (name, position))
        self.row(self.s.owner[name][0], "Проверить: %s %s" % (name, "включен" if position == "on" else "отключен"))

    def voltage(self, where, indicator, present, actual, what):
        if present != actual:
            raise Blocked("по модели напряжение %s %s" % (what, "есть" if actual else "отсутствует"))
        self.row(where, "Проверить %s напряжения %s по индикатору %s" % ("наличие" if present else "отсутствие", what, indicator))


# ---------------------------------------------------------------- операции

def _need(ctx, *keys):
    lost = [k for k in keys if not ctx.get(k)]
    if lost:
        raise Unavailable("в схеме нет аппарата " + ", ".join(lost))


def feeder_out(b, i):
    c = b.s.ctxs[i]
    _need(c, "Q", "QS", "DXN")
    b.switch(c["Q"], "off")
    b.switch(c["QS"], "off")
    b.voltage(i, c["DXN"], False, b.s.live(i), "на кабеле")
    b.row(i, "Убедиться в отсутствии подачи напряжения по КЛ со стороны потребителя")
    b.switch(c["QS"], "gnd")
    b.row(i, "Вывесить плакаты «Не включать! Работают люди» на приводы %s и %s, «Заземлено»" % (c["Q"], c["QS"]))


def feeder_in(b, i):
    c = b.s.ctxs[i]
    b.row(i, "Убедиться в окончании работ, удалении людей и снятии переносных заземлений")
    b.row(i, "Проверить, что дверца кабельного отсека закрыта; снять плакаты")
    b.switch(c["QS"], "off")
    b.switch(c["QS"], "on")
    b.row(i, "Проверить, что дверца отсека приводов закрыта")
    b.switch(c["Q"], "on")
    b.voltage(i, c["DXN"], True, b.s.live(i), "на кабеле")


def _transfer(b):
    tie = b.s.tie()
    if not tie:
        raise Unavailable("нет секционирования из СВ и СР на границе секций")
    sv, sr = tie
    return sv, sr, b.s.ctxs[sv], b.s.ctxs[sr]


def input_out(b, i):
    c = b.s.ctxs[i]
    _need(c, "Q", "QS", "DXN")
    sv, sr, v, r = _transfer(b)
    sec = b.s.section(i)
    other = b.s.index("input", 3 - sec)
    if not other or len(b.s.index("input", sec)) != 1:
        raise Unavailable("перевод на СВ расписан для схемы с одним вводом на каждой секции")
    for k in (i, other[0]):
        b.voltage(k, b.s.ctxs[k]["DXN"], True, b.s.live(k), "на вводе")
    b.row(None, "Убедиться в допустимости параллельной работы вводов", "по режиму сети")
    b.row(sv, "Вывести АВР секционного выключателя", "по проекту РЗА")
    b.verify(r["QFN"], "on")
    b.verify(v["QS"], "on")
    b.switch(v["Q"], "on")
    b.row(sv, "Проверить наличие нагрузки на СВ")
    b.switch(c["Q"], "off")
    b.row(b.bus_place(sec), "Проверить наличие напряжения на шинах %d СШ" % sec)
    b.switch(c["QS"], "off")
    b.row(i, "Получить подтверждение об отключении КЛ ввода с питающей стороны")
    b.s.external[i] = False
    b.voltage(i, c["DXN"], False, b.s.live(i), "на кабеле ввода")
    b.switch(c["QS"], "gnd")
    b.row(i, "Вывесить плакаты «Не включать! Работают люди» на приводы %s и %s, «Заземлено»" % (c["Q"], c["QS"]))


def input_in(b, i):
    c = b.s.ctxs[i]
    sv, sr, v, r = _transfer(b)
    sec = b.s.section(i)
    b.row(i, "Убедиться в окончании работ, удалении людей и снятии переносных заземлений")
    b.row(i, "Проверить, что дверца кабельного отсека закрыта; снять плакаты")
    b.switch(c["QS"], "off")
    b.row(i, "Получить подтверждение о подаче напряжения на КЛ ввода с питающей стороны")
    b.s.external[i] = True
    b.voltage(i, c["DXN"], True, b.s.live(i), "на кабеле ввода")
    b.switch(c["QS"], "on")
    b.row(None, "Убедиться в допустимости параллельной работы вводов", "по режиму сети")
    b.row(i, "Проверить, что дверца отсека приводов закрыта")
    b.switch(c["Q"], "on")
    b.row(i, "Проверить наличие нагрузки на вводе")
    b.switch(v["Q"], "off")
    b.row(b.bus_place(sec), "Проверить наличие напряжения на шинах %d СШ" % sec)
    b.row(sv, "Ввести АВР секционного выключателя", "по проекту РЗА")


def _section(b, section):
    cells = [i for i in range(len(b.s.roles)) if b.s.section(i) == section]
    if any(b.s.roles[i] not in ("input", "feeder", "sv", "sr", "vt") for i in cells):
        raise Unavailable("в секции есть ячейки без утверждённой логики, заземление шин не расписывается")
    vts = b.s.index("vt", section)
    if len(vts) != 1:
        raise Unavailable("в секции нужна одна ячейка ТН с заземлителем сборных шин")
    _need(b.s.ctxs[vts[0]], "QFN", "QSG", "DXN", "DXN_BUS")
    for i in cells:
        if b.s.roles[i] in ("input", "feeder"):
            _need(b.s.ctxs[i], "Q", "QS", "DXN")
    tie = _transfer(b)
    return vts[0], b.s.index("feeder", section), b.s.index("input", section), tie


def section_out(b, section):
    vt, feeders, inputs, (sv, sr, v, r) = _section(b, section)
    t = b.s.ctxs[vt]
    b.row(sv, "Вывести АВР секционного выключателя", "по проекту РЗА")
    b.verify(v["Q"], "off")
    for i in feeders + inputs:
        b.switch(b.s.ctxs[i]["Q"], "off")
    for i in feeders + inputs:
        b.switch(b.s.ctxs[i]["QS"], "off")
    # перемычка отделяется разъединителем той секции, в которой он стоит
    b.switch(v["QS"] if b.s.section(sv) == section else r["QFN"], "off")
    b.row(vt, "Отключить автоматы вторичных цепей ТН", "цепи РЗА и учёта")
    b.switch(t["QFN"], "off")
    b.voltage(b.bus_place(section), t["DXN_BUS"], False, b.s.bus(section), "на шинах %d СШ" % section)
    b.switch(t["QSG"], "on")
    b.row(b.bus_place(section), "Вывесить плакаты «Не включать! Работают люди» на приводы отключенных аппаратов, «Заземлено»")


def section_in(b, section):
    vt, feeders, inputs, (sv, sr, v, r) = _section(b, section)
    t = b.s.ctxs[vt]
    b.row(b.bus_place(section), "Убедиться в окончании работ, удалении людей и снятии переносных заземлений; снять плакаты")
    b.switch(t["QSG"], "off")
    b.switch(t["QFN"], "on")
    b.row(vt, "Включить автоматы вторичных цепей ТН", "цепи РЗА и учёта")
    b.switch(v["QS"] if b.s.section(sv) == section else r["QFN"], "on")
    for i in inputs:
        b.switch(b.s.ctxs[i]["QS"], "on")
        b.row(i, "Проверить, что дверца отсека приводов закрыта")
        b.switch(b.s.ctxs[i]["Q"], "on")
    b.voltage(b.bus_place(section), t["DXN_BUS"], True, b.s.bus(section), "на шинах %d СШ" % section)
    for i in feeders:
        b.switch(b.s.ctxs[i]["QS"], "on")
        b.switch(b.s.ctxs[i]["Q"], "on")
    b.row(sv, "Ввести АВР секционного выключателя", "по проекту РЗА")


def vt_out(b, i):
    c = b.s.ctxs[i]
    _need(c, "QFN", "DXN")
    b.row(i, "Перевести цепи напряжения РЗА, учёта и АВР на другой ТН или вывести зависящие от них устройства", "по проекту РЗА")
    b.row(i, "Отключить автоматы вторичных цепей ТН (исключить обратную трансформацию)")
    b.switch(c["QFN"], "off")
    b.voltage(i, c["DXN"], False, b.s.live(i), "в ответвлении ТН")
    b.switch(c["QFN"], "gnd")
    b.row(i, "Вывесить плакаты «Не включать! Работают люди» на привод %s, «Заземлено»" % c["QFN"])


def vt_in(b, i):
    c = b.s.ctxs[i]
    b.row(i, "Убедиться в окончании работ и удалении людей; проверить, что дверца кабельного отсека закрыта; снять плакаты")
    b.switch(c["QFN"], "off")
    b.switch(c["QFN"], "on")
    b.voltage(i, c["DXN"], True, b.s.live(i), "в ответвлении ТН")
    b.row(i, "Включить автоматы вторичных цепей ТН")
    b.row(i, "Восстановить цепи напряжения РЗА, учёта и АВР", "по проекту РЗА")


def sv_out(b, i):
    sv, sr, v, r = _transfer(b)
    _need(v, "DXN")
    b.row(sv, "Вывести АВР секционного выключателя", "по проекту РЗА")
    b.verify(v["Q"], "off")
    b.switch(v["QS"], "off")
    b.switch(r["QFN"], "off")
    b.voltage(sv, v["DXN"], False, b.s.live(sv), "на перемычке СВ")
    b.switch(v["QS"], "gnd")
    b.row(sv, "Вывесить плакаты «Не включать! Работают люди» на приводы %s, %s и %s, «Заземлено»" % (v["Q"], v["QS"], r["QFN"]))


def sv_in(b, i):
    sv, sr, v, r = _transfer(b)
    b.row(sv, "Убедиться в окончании работ и удалении людей; проверить, что дверцы отсеков закрыты; снять плакаты")
    b.switch(v["QS"], "off")
    b.switch(v["QS"], "on")
    b.switch(r["QFN"], "on")
    b.verify(v["Q"], "off")
    b.row(sv, "Ввести АВР секционного выключателя", "по проекту РЗА")


# вид операции: (вывод в ремонт, ввод в работу, объект, добавка к заданию на вывод, на ввод)
KINDS = {
    "input": (input_out, input_in, "{name} (яч. {n})", " с переводом нагрузки {sec} СШ на СВ", " с восстановлением нормальной схемы"),
    "feeder": (feeder_out, feeder_in, "отходящую линию {name} (яч. {n})", "", ""),
    "sv": (sv_out, sv_in, "секционный выключатель (яч. {n})", "", ""),
    "vt": (vt_out, vt_in, "трансформатор напряжения {sec} СШ (яч. {n})", "", ""),
    "section": (section_out, section_in, "{sec} секцию шин", "", ""),
}


def prepare(project):
    """Разбор проекта: (данные схемы, роли, названия, номера, напряжение)."""
    series = project.get("series") or {}
    if series.get("folder") != SERIES:
        raise ValueError("Бланки переключений пока составляются только для серии КРУЭ с адаптерами: "
                         "для других серий нет правил блокировки")
    cells = project.get("cells") or []
    if not cells:
        raise ValueError("В проекте нет ячеек")
    _, blocks = structure.load_series(SERIES)
    split = project.get("split")
    if split is not None and not 0 < split <= len(cells):
        split = None
    kv = str(project.get("voltage", "10"))
    metas = [blocks[c["code"]].meta if c["code"] in blocks else None for c in cells]
    numbers = [structure.cell_no(i, split) for i in range(len(cells))]
    roles, names = logic.roles_and_names(cells, metas, split)
    ctxs = logic.build_contexts(cells, structure.designations(metas, split), roles, names, split, numbers, kv)
    return (cells, split, roles, ctxs), names, numbers, kv


def operations(project):
    """Все бланки, которые можно составить: (список {id, title, rows}, предупреждения)."""
    data, names, numbers, kv = prepare(project)
    cells, split, roles, _ = data
    targets = [(roles[i], i, logic.section_of(i, split)) for i in sorted(range(len(cells)), key=lambda i: numbers[i])
               if roles[i] in KINDS]
    targets += [("section", s, s) for s in ((1, 2) if split is not None else ())]
    out, warnings = [], []
    for i, role in enumerate(roles):
        if role not in ("input", "feeder", "sv", "sr", "vt"):
            warnings.append("ячейка %d (%s): бланки не составляются, для неё нет логики из чертежа-образца" % (numbers[i], cells[i]["code"]))
    for kind, target, sec in targets:
        make_out, make_in, what, tail_out, tail_in = KINDS[kind]
        section = kind == "section"
        fields = {"sec": sec, "name": "" if section else names[target], "n": "" if section else numbers[target]}
        scheme = Scheme(*data)
        # ввод в работу начинается с того состояния, в котором схему оставил вывод в ремонт
        for suffix, make, verb, tail in (("out", make_out, "Вывести в ремонт ", tail_out),
                                         ("in", make_in, "Ввести в работу ", tail_in)):
            title = " ".join((verb + (what + tail).format(**fields)).split())
            blank = Blank(scheme, names, numbers, kv)
            try:
                make(blank, target)
            except Unavailable as e:
                warnings.append("%s: бланк не составлен — %s" % (title, e))
                break
            except Blocked as e:
                warnings.append("%s: бланк не составлен, действие не проходит по блокировкам (%s)" % (title, e))
                break
            out.append({"id": "%s-%s-%d" % (kind, suffix, target), "title": title, "rows": blank.rows})
    return out, warnings


# ---------------------------------------------------------------- Word

def _replace(par, values):
    for key, value in values.items():
        mark = "{{%s}}" % key
        if mark not in par.text:
            continue
        if not any(mark in r.text for r in par.runs):  # Word при правке шаблона мог разрезать поле на куски
            par.runs[0].text = "".join(r.text for r in par.runs)
            for r in par.runs[1:]:
                r.text = ""
        for r in par.runs:
            if mark in r.text:
                r.text = r.text.replace(mark, value)


def _wrap(text, first, rest, count):
    lines, line = [], ""
    for word in text.split():
        limit = first if not lines else rest
        if line and len(line) + 1 + len(word) > limit:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    lines.append(line)
    lines[count - 1:] = [" ".join(lines[count - 1:])]
    return lines + [""] * (count - len(lines))


def _fill_table(table, rows):
    sample = table.rows[-1]._tr
    height = lambda r: max(1, -(-len(r[0]) // 30), -(-len(r[1]) // 40), -(-len(r[2]) // 16))
    used = sum(1 + 0.75 * (height(r) - 1) for r in rows)
    padded = list(rows) + [None] * max(0, int(PAGE_ROWS - used))
    for n, row in enumerate(padded, 1):
        tr = copy.deepcopy(sample)
        sample.addprevious(tr)
        texts = [t.paragraphs[0] for t in table.rows[n].cells]
        values = [str(n), row[0], row[1], row[2]] if row else ["", "", "", ""]
        for par, value in zip(texts, values):
            par.runs[0].text = value
    sample.getparent().remove(sample)


def build(project, ids=None, template=TEMPLATE):
    """Документ с выбранными бланками (все, если ids не заданы): (bytes, сведения)."""
    ops, warnings = operations(project)
    if ids is not None:
        ops = [o for o in ops if o["id"] in set(ids)]
    if not ops:
        raise ValueError("Нет ни одного бланка для выгрузки. " + "; ".join(warnings[:3]))
    stamp = project.get("stamp") or {}
    kv = str(project.get("voltage", "10"))
    installation = stamp.get("object") or "РУ-%s кВ" % kv
    doc = Document(template)
    body = doc.element.body
    original = [e for e in body if e.tag != qn("w:sectPr")]
    pristine = [copy.deepcopy(e) for e in original]
    for e in original:
        body.remove(e)
    end = body.find(qn("w:sectPr"))
    for k, op in enumerate(ops):
        if k:
            brk = doc.add_paragraph()
            brk.add_run().add_break(WD_BREAK.PAGE)
        parts = [copy.deepcopy(e) for e in pristine]
        for e in parts:
            end.addprevious(e)
        values = {"mark": MARK, "org": "", "installation": installation}
        values.update({"task%d" % n: t for n, t in enumerate(_wrap(op["title"], 52, 78, 4), 1)})
        values.update({"notes%d" % n: t for n, t in enumerate(_wrap(NOTES, 54, 80, 3), 1)})
        for e in parts:
            if e.tag == qn("w:p"):
                _replace(Paragraph(e, doc._body), values)
            elif e.tag == qn("w:tbl"):
                _fill_table(Table(e, doc._body), op["rows"])
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue(), {"blanks": len(ops), "warnings": warnings}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data, info = build(json.load(open(sys.argv[1], encoding="utf-8")))
    open(sys.argv[2], "wb").write(data)
    print("бланков: %d" % info["blanks"])
    for w in info["warnings"]:
        print(" -", w)
