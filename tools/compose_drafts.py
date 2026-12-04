"""Сборка ПРОЕКТНЫХ листов для видов ячеек, которых нет в чертеже-образце КРУЭ V6.

Листы собираются из фрагментов образца ячейки ТН с ЗСШ (data/principal.json, terminals.json,
external.json): нужные сигналы переставляются на свободные места и перенумеровываются по тем же
правилам, что в образце. Результат — backend/generators/dwg/data/drafts.json. Эти листы требуют
утверждения инженером; после правок инженера менять drafts.json (или этот скрипт) и пересобирать.

    python tools/compose_drafts.py           # пересобрать drafts.json
    python tools/compose_drafts.py --check   # только проверка: сборка ТН с ЗСШ совпадает с образцом
"""
import copy
import json
import math
import os
import re
import sys

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend", "generators", "dwg", "data")

# сигналы образца ТН с ЗСШ в порядке образца: датчики (2 входа), одиночные (1 вход), замки (выходы)
V_SENSORS = ["vn", "zn", "zssh", "dd", "dk"]
V_SINGLES = ["dxn", "dxnb", "dqy12", "dqy34", "sq_vn", "sq_zn", "sq_zssh"]
V_LOCKS = ["ya_vn", "ya_zn", "ya_zssh"]
VT = (V_SENSORS, V_SINGLES, V_LOCKS)
KINDS = {
    # ТН с заземлителем шин в своей ветви, без отдельной лампы напряжения шин
    "gcvt": (V_SENSORS, ["dxn", "dqy12", "dqy34", "sq_vn", "sq_zn", "sq_zssh"], V_LOCKS),
    # заземлитель сборных шин
    "g": (["zssh", "dd"], ["dxnb", "dqy12", "dqy34", "sq_zssh"], ["ya_zssh"]),
    # ячейка без коммутационных аппаратов
    "d": (["dk"], ["dxn", "dqy12", "dqy34"], []),
}
TOKEN = re.compile(r"DI\d+|XT2\.\d+|XT1\.\d(?!\d)|@N@6\d\d-1|98\d-@N@|@N@\d\d(?!\d)|YA\d|SQ\d|K\d|DO\d|X1:\d")


def load(name):
    return json.load(open(os.path.join(DATA, name + ".json"), encoding="utf-8"))


# ---------------------------------------------------------------- геометрия
def box(e):
    t = e["t"]
    if t == "Line":
        x1, y1, x2, y2 = e["p"]
        return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
    if t == "Polyline":
        xs, ys = [q[0] for q in e["pts"]], [q[1] for q in e["pts"]]
    elif t == "Hatch":
        xs, ys = [], []
        for loop in e["loops"]:
            for q in loop.get("poly", []):
                xs.append(q[0]); ys.append(q[1])
            for c in loop.get("curves", []):
                if "line" in c:
                    xs += c["line"][0::2]; ys += c["line"][1::2]
                else:
                    xs.append(c["arc"][0]); ys.append(c["arc"][1])
    elif t in ("Circle", "Arc"):
        x, y = e["p"][:2]
        return x - e["r"], y - e["r"], x + e["r"], y + e["r"]
    else:
        x, y = e["p"][:2]
        return x, y, x, y
    return min(xs), min(ys), max(xs), max(ys)


def center(e):
    x0, y0, x1, y1 = box(e)
    return (x0 + x1) / 2, (y0 + y1) / 2


def moved(e, dx, dy):
    e = copy.deepcopy(e)
    r = lambda v: round(v, 3)
    if e["t"] == "Line":
        e["p"] = [r(e["p"][0] + dx), r(e["p"][1] + dy), r(e["p"][2] + dx), r(e["p"][3] + dy)]
    elif e["t"] == "Polyline":
        e["pts"] = [[r(q[0] + dx), r(q[1] + dy)] + q[2:] for q in e["pts"]]
    elif e["t"] == "Hatch":
        for loop in e["loops"]:
            if "poly" in loop:
                loop["poly"] = [[r(q[0] + dx), r(q[1] + dy)] + q[2:] for q in loop["poly"]]
            for c in loop.get("curves", []):
                if "line" in c:
                    v = c["line"]
                    c["line"] = [r(v[0] + dx), r(v[1] + dy), r(v[2] + dx), r(v[3] + dy)]
                else:
                    c["arc"][0] = r(c["arc"][0] + dx); c["arc"][1] = r(c["arc"][1] + dy)
    else:
        e["p"] = [r(e["p"][0] + dx), r(e["p"][1] + dy)] + e["p"][2:]
        for a in e.get("atts", []):
            a["p"] = [r(a["p"][0] + dx), r(a["p"][1] + dy)] + a["p"][2:]
    return e


def renamed(e, table):
    if "s" in e and e["t"] in ("Text", "MText"):
        e["s"] = TOKEN.sub(lambda m: table.get(m.group(0), m.group(0)), e["s"])
    for a in e.get("atts", []):
        renamed(a, table)
    return e


def line(x1, y1, x2, y2, proto=None):
    e = {"t": "Line", "p": [round(v, 3) for v in (x1, y1, x2, y2)]}
    if proto and "c" in proto:
        e["c"] = proto["c"]
    return e


def text(proto, s, x, y):
    e = copy.deepcopy(proto)
    e["s"], e["p"] = s, [round(x, 3), round(y, 3)] + proto["p"][2:]
    return e


# ---------------------------------------------------------------- нумерация
class Layout:
    """Номера входов, проводов, клемм и кабелей для набора сигналов (правила образца)."""

    def __init__(self, kind):
        self.sensors, self.singles, self.locks = kind
        self.ns, self.nr = len(self.sensors), len(self.singles)
        self.di_count = 2 * self.ns + self.nr

    @staticmethod
    def wire(di):
        return "@N@6%02d-1" % (2 * di + 1)

    def inputs(self, s):
        """Номера входов DI сигнала и строки XT2 их проводов."""
        if s in self.sensors:
            i = self.sensors.index(s) + 1
            return [(2 * i - 1, i), (2 * i, self.ns + self.nr + i)]
        j = self.singles.index(s) + 1
        return [(2 * self.ns + j, self.ns + j)]

    def lock_row(self, s):
        return self.di_count + 8 + self.locks.index(s)

    def cable(self, s):
        order = self.sensors + self.singles + self.locks
        return "@N@%02d" % (order.index(s) + 1)

    def power_rows(self, s):
        """Строки XT1: «+» и «−» (None, если провода нет)."""
        if s in self.sensors:
            return (1, 5) if self.sensors.index(s) == 0 else (2, 6)
        return (3 if self.singles.index(s) < 4 else 4), None

    def xt2_rows(self):
        used = [row for s in self.sensors + self.singles for _, row in self.inputs(s)]
        used += [self.lock_row(s) for s in self.locks]
        return max(used + [12])


def renaming(old, new, s):
    """Замены обозначений во фрагменте сигнала s при переносе из раскладки old в new."""
    t = {"@N@" + old.cable(s)[3:]: new.cable(s)}
    if s in old.locks:
        a, b = old.locks.index(s) + 1, new.locks.index(s) + 1
        for fmt in ("YA%d", "K%d", "DO%d", "X1:%d", "98%d-@N@"):
            t[fmt % a] = fmt % b
        t["XT2.%d" % old.lock_row(s)] = "XT2.%d" % new.lock_row(s)
        return t
    for (di0, row0), (di1, row1) in zip(old.inputs(s), new.inputs(s)):
        t["DI%d" % di0] = "DI%d" % di1
        t[old.wire(di0)] = new.wire(di1)
        t["XT2.%d" % row0] = "XT2.%d" % row1
    (p0, m0), (p1, m1) = old.power_rows(s), new.power_rows(s)
    t["XT1.%d" % p0] = "XT1.%d" % p1
    if m0:
        t["XT1.%d" % m0] = "XT1.%d" % m1
    if s.startswith("sq"):
        number = lambda lay: [x for x in lay.singles if x.startswith("sq")].index(s) + 1
        t["SQ%d" % number(old)] = "SQ%d" % number(new)
    return t


# ---------------------------------------------------------------- принципиальная схема
P_SINGLE_BANDS = {"dxn": (121.5, 140.2), "dxnb": (103.0, 121.5), "dqy12": (85.0, 103.0), "dqy34": (67.0, 85.0),
                  "sq_vn": (49.0, 67.0), "sq_zn": (31.0, 49.0), "sq_zssh": (10.0, 31.0)}
P_SINGLE_DI = {"dxn": 132.5, "dxnb": 112.5, "dqy12": 94.5, "dqy34": 76.5, "sq_vn": 58.5, "sq_zn": 40.5, "sq_zssh": 22.5}


def principal_y(lay):
    """Высота первого входа каждого левого сигнала."""
    ys, y = {}, None
    for i, s in enumerate(lay.sensors):
        ys[s] = y = 252.2 - 24 * i
    prev = None
    for s in lay.singles:
        y -= 23.7 if prev is None else (20.0 if prev.startswith("dxn") else 18.0)
        ys[s] = y
        prev = s
    return ys


def principal(base, kind):
    old, new = Layout(VT), Layout(kind)
    old_y, new_y = principal_y(old), dict(principal_y(new))
    old_y.update(P_SINGLE_DI)
    if kind == VT:
        new_y.update(P_SINGLE_DI)
    bands = {s: (old_y[s] - 16, old_y[s] + 8) for s in V_SENSORS}
    bands.update(P_SINGLE_BANDS)
    lock_y = lambda k: 258.3 - 18 * k
    fragments, out, longs = {}, [], []
    for e in base:
        x0, y0, x1, y1 = box(e)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if y1 - y0 > 22 and x1 < 200:
            longs.append(e)
            continue
        if 66 <= cx < 245:
            s = next((s for s, (a, b) in bands.items() if a <= cy < b), None)
            if s:
                fragments.setdefault(s, []).append(e)
                continue
        elif cx >= 245:
            vertical = e["t"] == "Line" and x1 - x0 < 0.2
            if vertical and x0 > 359 and cy < 266:
                continue  # перемычки шинки «−» между замками строятся заново
            if (x0 >= 278.4 and x1 <= 279.8) and e["t"] in ("Line", "Circle", "Hatch"):
                continue  # шинка контактов реле строится заново
            k = next((k for k in range(3) if lock_y(k) - 9 <= cy < min(lock_y(k) + 9, 264.5)), None)
            if k is not None and cx >= 280 and y1 - y0 <= 22:
                fragments.setdefault(V_LOCKS[k], []).append(e)
                continue
            if not new.locks and cy > 213.3 and not (276 <= cx <= 296.2 and (cy >= 264.5 or y1 - y0 > 40)) \
                    and not (y1 - y0 > 40 and x0 >= 276):
                continue  # без замков выходные цепи не рисуются
        out.append(e)
    for s in new.sensors + new.singles:
        table = renaming(old, new, s)
        dy = new_y[s] - old_y[s]
        out += [renamed(moved(e, 0, dy), table) for e in fragments[s]]
    for k, s in enumerate(new.locks):
        table = renaming(old, new, s)
        dy = lock_y(k) - lock_y(old.locks.index(s))
        out += [renamed(moved(e, 0, dy), table) for e in fragments[s]]
    bottom = new_y[(new.singles or new.sensors)[-1]]
    for e in longs:
        e = copy.deepcopy(e)
        x0, y0, x1, y1 = box(e)
        if e["t"] == "Line":  # шинка «+» и общая точка входов
            e["p"] = [e["p"][0], max(e["p"][1], e["p"][3]), e["p"][2], round(bottom, 3)]
        else:  # контур модуля
            low = round(bottom - 6.7, 3)
            e["pts"] = [[q[0], low if q[1] - y0 < 1 else q[1]] + q[2:] for q in e["pts"]]
        out.append(e)
    junction = [e for e in base if e["t"] in ("Circle", "Hatch") and abs(center(e)[0] - 279.1) < 0.2
                and abs(center(e)[1] - 258.3) < 0.2]
    for k in range(1, len(new.locks)):
        out.append(line(279.1, lock_y(k), 279.1, lock_y(k - 1)))
        out.append(line(359.9, lock_y(k) + 0.8, 359.9, lock_y(k - 1) - 0.8))
        out += [moved(e, 0, lock_y(k - 1) - 258.3) for e in junction]
    return out


# ---------------------------------------------------------------- клеммные ряды
def terminals(base, kind):
    lay = Layout(kind)
    rows = lay.xt2_rows()
    di_y = lambda k: 118.656 + 5 * (k - 1)
    do_y = lambda k: 168.656 + 5 * k
    xt_y = lambda i: 168.656 - 5 * (i - 1)
    find = lambda s, x: next(e for e in base if e.get("s") == s and abs(e["p"][0] - x) < 0.5)
    di_term, di_wire = find("XT2.1", 78.17), find("@N@603-1", 110.17)
    do_wire, do_term = find("981-@N@", 164.17), find("XT2.25", 191.97)
    tb_wire, tb_pin, tb_num = find("@N@603-1", 261.17), find("А@N@:DI1", 286.17), find("1", 301.13) \
        if False else next(e for e in base if e.get("s") == "1" and e["p"][1] < 171)
    link = find("@N@603-1", 226.42)
    spare_l = [e for e in base if abs(center(e)[1] - 214.4) < 1.6 and 100 < center(e)[0] < 119.3]
    spare_r = [e for e in base if abs(center(e)[1] - 214.4) < 1.6 and 162 < center(e)[0] < 182]
    ring = next(e for e in base if e["t"] == "Circle" and abs(e["p"][0] - 298.67) < 0.1 and abs(e["p"][1] - 168.656) < 0.1)
    out = []
    for e in base:
        x0, y0, x1, y1 = box(e)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        tall = y1 - y0 > 40
        if not tall and 70 <= x0 and x1 <= 119.3 and 115 <= cy <= 219:
            continue
        if not tall and 162.1 <= x0 and x1 <= 204.3 and 170 <= cy <= 186:
            continue
        if not tall and 204 <= x0 and x1 <= 356.5 and cy < 171:
            continue
        if not lay.locks:  # без выходов нет и цепей замков
            if 162.1 <= x0 and x1 <= 204.3 and 166 <= cy < 171:
                continue
            if 204 <= x0 and x1 <= 346 and 181 <= cy <= 196 and (e["t"] == "Text" and ("88" in e["s"] or "COM1" in e["s"])
                                                                or e["t"] == "Line" and x0 < 246 and y1 - y0 < 3):
                continue
        e = copy.deepcopy(e)
        if tall and e["t"] == "Line" and x1 - x0 < 0.1:
            top = max(e["p"][1], e["p"][3])
            if abs(x0 - 74.17) < 0.1:
                e["p"] = [e["p"][0], 93.156, e["p"][2], round(di_y(lay.di_count) - 2.5, 3)]
            elif abs(x0 - 204.17) < 0.1:
                last = max([r for s in lay.sensors + lay.singles for _, r in lay.inputs(s)]
                           + [lay.lock_row(s) for s in lay.locks])
                e["p"] = [e["p"][0], top, e["p"][2], round(min(83.156, xt_y(last) + 2.5), 3)]
            elif x0 > 245 and y0 < 100:
                e["p"] = [e["p"][0], top, e["p"][2], round(171.156 - 5 * rows, 3)]
        out.append(e)
    if not lay.locks:
        out += [moved(e, 0, 168.656 - 213.656) for e in spare_r]  # COM1 — резерв
    used = {}
    for s in lay.sensors + lay.singles:
        for di, row in lay.inputs(s):
            used[row] = (lay.wire(di), "А@N@:DI%d" % di)
            y = di_y(di)
            out += [line(76.67, y, 119.17, y), line(74.17, y - 2.5, 76.67, y),
                    text(di_term, "XT2.%d" % row, 78.17, y + 0.694), text(di_wire, lay.wire(di), 110.17, y + 0.694)]
    for k in range(lay.di_count + 1, 21):
        out += [moved(e, 0, di_y(k) - 213.656) for e in spare_l]
    for k in range(1, 4):
        y = do_y(k)
        if k <= len(lay.locks):
            row = lay.lock_row(lay.locks[k - 1])
            used[row] = ("98%d-@N@" % k, "А@N@:DO%d" % k)
            out += [line(162.17, y, 204.17, y), text(do_wire, "98%d-@N@" % k, 164.17, y + 0.704),
                    text(do_term, "XT2.%d" % row, 191.97, y + 0.704)]
        else:
            out += [moved(e, 0, y - 213.656) for e in spare_r]
    for i in range(1, rows + 1):
        y = xt_y(i)
        bottom = y - 2.5
        out += [line(246.17, bottom, 356.17, bottom), moved(ring, 0, y - 168.656), text(tb_num, str(i), 301.13, y - 1.256)]
        if i in used:
            wire, pin = used[i]
            out += [line(206.67, y, 246.17, y), line(204.17, y + 2.5, 206.67, y), text(link, wire, 226.42, y + 0.694),
                    text(tb_wire, wire, 261.17, y - 1.806), text(tb_pin, pin, 286.17, y - 1.806)]
    return out


# ---------------------------------------------------------------- внешние подключения
COLUMN = lambda j: 287.041 - 8.6 * j
V_CABLES = ["lv1", "lv2", "lv3", "lv4"] + V_SENSORS + V_SINGLES + V_LOCKS
XT1_Y = lambda i: 374.43 - 5 * i if i <= 8 else 369.43 - 5 * i
XT2_Y = lambda i: 304.43 - 5 * i
LV_ROWS = {"lv1": (1, 5), "lv2": (9, 11), "lv3": (1, 5), "lv4": (1, 5)}


def external_strip(base, kind):
    old, lay = Layout(VT), Layout(kind)
    rows = lay.xt2_rows()
    low = 301.93 - 5 * rows
    cables = ["lv1"] + (["lv2"] if lay.locks else []) + ["lv3", "lv4"] + lay.sensors + lay.singles + lay.locks
    fragments, out = {}, []
    triangle = [e for e in base if e["t"] in ("Polyline", "Hatch") and abs(center(e)[0] - 286.04) < 0.2
                and abs(center(e)[1] - 368.43) < 0.2]
    wire_proto = next(e for e in base if e.get("s") == "@N@603-1")
    for e in base:
        x0, y0, x1, y1 = box(e)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if cx > 126.5 and cy < 162 and y1 < 160:
            j = next((j for j in range(len(V_CABLES)) if COLUMN(j) - 5.6 < cx <= COLUMN(j) + 3.0), None)
            if j is not None:
                fragments.setdefault(V_CABLES[j], []).append(e)
                continue
        if x1 > 127.6 and cy < 378 and x1 <= 296 and x0 > 100:
            continue  # провода и ответвления строятся заново
        if x1 <= 127.6 and x0 >= 22 and y0 >= 160:
            if e["t"] in ("Text", "MText") and cy < 302 and ("@N@6" in e["s"] or "98" in e["s"]):
                continue
            if not lay.locks and e["t"] in ("Text", "MText") and re.match(r"88\d-", e["s"]):
                continue
            tall = y1 - y0 > 40
            if tall and abs(y0 - 166.93) < 0.2:
                e = copy.deepcopy(e)
                e["p"] = [e["p"][0], max(e["p"][1], e["p"][3]), e["p"][2], round(low, 3)]
            elif cy < low - 0.1 and y1 - y0 < 40:
                continue
        out.append(e)
    junctions = {}  # y строки -> кабели, подключённые к ней
    for j, s in enumerate(cables):
        x = COLUMN(j)
        if s.startswith("lv"):
            ys = [XT1_Y(i) for i in LV_ROWS[s]]
            table = {"@N@%02d" % (2 * V_CABLES.index(s) + 1): "@N@%02d" % (2 * j + 1)}
        else:
            table = renaming(old, lay, s)
            if s in lay.locks:
                ys = [XT1_Y(11), XT2_Y(lay.lock_row(s))]
            else:
                ys = [XT1_Y(i) for i in lay.power_rows(s) if i] + [XT2_Y(r) for _, r in lay.inputs(s)]
        dx = x - COLUMN(V_CABLES.index(s))
        out += [renamed(moved(e, dx, 0), table) for e in fragments[s]]
        out.append(line(x, 153.843, x, max(ys)))
        for y in ys:
            junctions.setdefault(round(y, 3), []).append(x)
            out += [moved(e, x - 287.041, y - 369.43) for e in triangle]
    for y, xs in junctions.items():
        out.append(line(127.5, y, max(xs), y))
    for s in lay.sensors + lay.singles:
        for di, row in lay.inputs(s):
            out.append(text(wire_proto, lay.wire(di), wire_proto["p"][0], wire_proto["p"][1] - 5 * (row - 1)))
    for k, s in enumerate(lay.locks):
        out.append(text(wire_proto, "98%d-@N@" % (k + 1), wire_proto["p"][0], wire_proto["p"][1] - 5 * (lay.lock_row(s) - 1)))
    return out


ROW_TOP = [415.0, 300.0, 189.0, 101.5]
COL_LEFT = [0.0, 95.4, 190.8]
# где стоит фрагмент в образце ТН: (ряд, колонка)
V_PLACES = {"vn": (0, 0), "zn": (0, 1), "zssh": (0, 2), "dd": (1, 0), "dk": (1, 1), "dxn": (1, 2),
            "dxnb": (2, 0), "dqy12": (2, 1), "dqy34": (2, 2), "sq_vn": (3, 0), "sq_zn": (3, 1), "sq_zssh": (3, 2)}
PLACES = {
    "vt": V_PLACES,
    "gcvt": {"vn": (0, 0), "zn": (0, 1), "zssh": (0, 2), "dd": (1, 0), "dk": (1, 1), "dxn": (1, 2),
             "dqy12": (2, 0), "dqy34": (2, 1), "sq_vn": (2, 2), "sq_zn": (3, 0), "sq_zssh": (3, 1)},
    "g": {"zssh": (0, 0), "dd": (0, 1), "dxnb": (0, 2), "dqy12": (1, 0), "dqy34": (1, 1), "sq_zssh": (1, 2)},
    "d": {"dk": (0, 0), "dxn": (0, 2), "dqy12": (1, 0), "dqy34": (1, 1)},
}
LOCK_OF = {"vn": "ya_vn", "zn": "ya_zn", "zssh": "ya_zssh"}


def external_devices(base, kind, name):
    old, lay = Layout(VT), Layout(kind)
    fragments, out = {}, []
    place_to = {v: k for k, v in V_PLACES.items()}
    for e in base:
        cx, cy = center(e)
        row = next((r for r in range(4) if cy > (ROW_TOP[r + 1] if r < 3 else 22.0) and cy <= ROW_TOP[r]), None)
        if row is None or cx < 21:
            out.append(e)
            continue
        col = 0 if cx < (117 if row > 1 else 112) else (1 if cx < 197 else 2)
        s = place_to[(row, col)]
        if row == 0 and cy < 361:  # под датчиком в верхнем ряду — замок привода и его кабель
            if cx - COL_LEFT[col] < 84.5:
                s = LOCK_OF[s]
        fragments.setdefault(s, []).append(e)
    for s, (row, col) in PLACES[name].items():
        src = V_PLACES[s]
        dx, dy = COL_LEFT[col] - COL_LEFT[src[1]], ROW_TOP[row] - ROW_TOP[src[0]]
        if s == "dxnb" and col == 2:  # реле шире остальных приборов: у правого края ставится как реле кабеля
            dx -= 15.6
        out += [renamed(moved(e, dx, dy), renaming(old, lay, s)) for e in fragments[s]]
        lock = LOCK_OF.get(s)
        if lock in lay.locks:
            out += [renamed(moved(e, dx, dy), renaming(old, lay, lock)) for e in fragments[lock]]
    return out


# ---------------------------------------------------------------- сборка и проверка
def same(a, b):
    """Совпадение объектов с допуском 0,15 мм."""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(i, j) for i, j in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 0.15
    return a == b


def normal(e):
    if e["t"] == "Line":
        e = dict(e)
        first, second = sorted([e["p"][:2], e["p"][2:]], key=lambda q: (round(q[0]), q[1]))
        e["p"] = first + second
    return e


def compare(name, built, base):
    rest = [normal(e) for e in built]
    lost = []
    for e in map(normal, base):
        i = next((i for i, other in enumerate(rest) if same(e, other)), None)
        if i is None:
            lost.append(e)
        else:
            rest.pop(i)
    print("%s: в образце %d, собрано %d, пропало %d, лишних %d" % (name, len(base), len(built), len(lost), len(rest)))
    for sign, items in (("−", lost), ("+", rest)):
        for e in items[:12]:
            print(" ", sign, json.dumps(e, ensure_ascii=False)[:150])


def build(name, kind, p, t, x):
    return (principal(p["sheets"]["vt"], kind), terminals(t["sheets"]["vt"], kind),
            [external_strip(x["sheets"]["vt"][0], kind), external_devices(x["sheets"]["vt"][1], kind, name)])


def main():
    p, t, x = load("principal"), load("terminals"), load("external")
    if "--check" in sys.argv:
        a, b, c = build("vt", VT, p, t, x)
        compare("принципиальная", a, p["sheets"]["vt"])
        compare("клеммные ряды", b, t["sheets"]["vt"])
        compare("внешние: клеммы", c[0], x["sheets"]["vt"][0])
        compare("внешние: приборы", c[1], x["sheets"]["vt"][1])
        return
    result = {"source": "Проект: собрано tools/compose_drafts.py из образца ТН с ЗСШ, требует утверждения",
              "principal": {}, "terminals": {}, "external": {}}
    for name, kind in KINDS.items():
        a, b, c = build(name, kind, p, t, x)
        result["principal"][name], result["terminals"][name], result["external"][name] = a, b, c
    with open(os.path.join(DATA, "drafts.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    print("drafts.json:", ", ".join(KINDS))


if __name__ == "__main__":
    main()
