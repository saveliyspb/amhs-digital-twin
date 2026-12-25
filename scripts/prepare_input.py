"""Подготовка входных таблиц модели AnyLogic из наборов SMT2020 и SMAT2022.

Запуск (из корня репозитория):
    python scripts/prepare_input.py <SMT2020.xlsx> <SMAT2022.xlsx> <выход.xlsx>
Пример для набора 4:
    python scripts/prepare_input.py \
        "data/SMT_2020_Model_Data_-_LVHM_E.xlsx" \
        "data/SMAT_2022_Model_Data_-_LVHM_E.xlsx" \
        "model/входные_данные_LVHM_E.xlsx"

Нужен только openpyxl. Скрипт:
  1) переводит единицы SMAT2022 в метры и м/с (координаты и смещения в файле в мм);
  2) собирает листы для импорта в базу данных AnyLogic (узлы, звенья пути, порты,
     буферы, OHT, группы оборудования, маршруты, запуск партий);
  3) считает поток перевозок «группа оборудования -> группа оборудования» в партиях
     в час по маршрутам и плану запуска SMT2020 (шаги Delay_32 пропускаются: в SMAT2022
     вместо них буферы и стокеры). Учитываются вероятность выполнения шага
     (выборочный контроль, столбец PROCESSING PROBABILITY) и переделка (REWORK PROBABILITY:
     партия возвращается к шагу STEP FOR REWORK и проходит участок маршрута повторно);
  4) для каждого порта указывает ближайший узел сети (столбцы node, snap_m), чтобы в AnyLogic
     везти партию от узла к узлу;
  5) печатает аналитическую оценку для верификации: среднее расстояние перевозки
     с грузом по кратчайшему пути и время движения без разгона, подъема FOUP и ожиданий.
Длины звеньев считаются по прямой между узлами (у дуг поворота это хорда, чуть короче дуги).
"""
import sys, math, heapq, random, collections
import openpyxl

MM = 1000.0
DAY_MIN = 1440.0
UNIT_MIN = {"sec": 1 / 60, "min": 1, "hr": 60, "h": 60, "day": DAY_MIN}


def table(wb, name):
    rows = [r for r in wb[name].iter_rows(values_only=True) if any(c is not None for c in r)]
    head = [str(h).strip() if h is not None else "" for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:]]


def main(smt_path, smat_path, out_path):
    smt = openpyxl.load_workbook(smt_path, read_only=True, data_only=True)
    smat = openpyxl.load_workbook(smat_path, read_only=True, data_only=True)

    # ---------- SMAT2022: сеть, оборудование, порты, OHT ----------
    nodes = {r["NAME"]: r for r in table(smat, "Address")}
    rails = {r["NAME"]: r for r in table(smat, "Rail")}
    bays = table(smat, "Bay")
    equipment = {r["NAME"]: r for r in table(smat, "Equipment")}
    ports = table(smat, "Port")
    vtypes = table(smat, "VehicleType")
    vehicles = table(smat, "Vehicle")

    def length_m(r):
        a, b = nodes[r["FROM_NODE"]], nodes[r["TO_NODE"]]
        return math.hypot(a["POSITION_X"] - b["POSITION_X"], a["POSITION_Y"] - b["POSITION_Y"]) / MM

    link_len = {k: length_m(r) for k, r in rails.items()}

    def snap(p):
        # ближайший конец звена для порта: (узел, расстояние до него, м)
        r, off = rails[p["RAILLINE_NAME"]], p["DISTANCE"] / MM
        rest = link_len[p["RAILLINE_NAME"]] - off
        return (r["FROM_NODE"], off) if off <= rest else (r["TO_NODE"], rest)
    out_edges = collections.defaultdict(list)
    for k, r in rails.items():
        out_edges[r["FROM_NODE"]].append((r["TO_NODE"], link_len[k], link_len[k] / r["MAX_SPEED"]))

    special = {"STOCKER", "COMMIT", "COMPLETE"}
    tg_ports = collections.defaultdict(list)       # группа -> порты оборудования
    buffers = collections.Counter()                 # (звено, тип) -> число мест
    stocker_ports, entry_exit = [], []
    for p in ports:
        e = equipment.get(p["EQP_NAME"])
        if p["PORT_TYPE"] in ("LSTB", "RSTB", "UTB"):
            buffers[(p["RAILLINE_NAME"], p["PORT_TYPE"])] += 1
        elif p["PORT_TYPE"] in ("COMMIT", "COMPLETE"):
            entry_exit.append(p)
            tg_ports[p["PORT_TYPE"]].append(p)
        elif e is not None and e["TOOL_GROUP"] == "STOCKER":
            stocker_ports.append(p)
        elif e is not None:
            tg_ports[e["TOOL_GROUP"]].append(p)

    # ---------- SMT2020: группы, маршруты, запуск ----------
    toolgroups = [r for r in table(smt, "Toolgroups") if r.get("TOOLGROUP")]
    routes = {}
    route_rows = []
    for s in smt.sheetnames:
        if s.startswith("Route_"):
            rs = [r for r in table(smt, s) if r.get("TOOLGROUP")]
            routes[s] = [r for r in rs if not str(r["TOOLGROUP"]).startswith("Delay")]
            route_rows += rs
    release = []
    for r in table(smt, "Lotrelease"):
        if r.get("RELEASE INTERVAL") is None:
            continue
        iv = r["RELEASE INTERVAL"] * UNIT_MIN[str(r["R UNITS"]).strip()]
        release.append((r["PRODUCT NAME"], r["ROUTE NAME"], r["LOT NAME/TYPE"], r["PRIORITY"],
                        r["WAFERS PER LOT"], iv, r["LOTS PER RELEASE"], r["LOTS PER RELEASE"] * 60.0 / iv))
    eng_sheets = [s for s in smt.sheetnames if s.startswith("Lotrelease") and "Engineering" in s]
    if eng_sheets:   # инженерные партии (наборы 3 и 4) заданы списком дат запуска
        eng = table(smt, eng_sheets[0])
        dates = [r["START DATE"] for r in eng if r.get("START DATE")]
        hours = (max(dates) - min(dates)).total_seconds() / 3600.0
        for route, n in collections.Counter(r["ROUTE NAME"] for r in eng).items():
            release.append(("engineering", route, "Engineering (все типы)", None, None,
                            None, None, n / hours))

    def col(r, prefix):
        for k, v in r.items():
            if k.upper().startswith(prefix):
                return v
        return None

    def pct(v):
        return 0.0 if v in (None, "") else float(v) / 100.0

    def transitions(seq):
        # ожидаемое число перевозок a -> b на одну партию; seq - [(группа, вероятность шага)].
        # Шаг i выполнен, шаги между i и j пропущены, шаг j выполнен
        out = collections.Counter()
        for i, (a, pa) in enumerate(seq):
            skip = 1.0
            for b, pb in seq[i + 1:]:
                out[(a, b)] += pa * skip * pb
                skip *= 1.0 - pb
                if skip < 1e-12:
                    break
        return out

    def route_flows(steps):
        prob = [1.0 if col(r, "PROCESSING PROBABILITY") in (None, "") else pct(col(r, "PROCESSING PROBABILITY"))
                for r in steps]
        seq = [("COMMIT", 1.0)] + [(r["TOOLGROUP"], p) for r, p in zip(steps, prob)] + [("COMPLETE", 1.0)]
        out = transitions(seq)
        index = {str(r["STEP"]).strip(): i for i, r in enumerate(steps)}
        for k, r in enumerate(steps):     # переделка: после шага k (выполнен) с вероятностью rw
            rw = pct(col(r, "REWORK PROBABILITY"))
            back = index.get(str(r.get("STEP FOR REWORK") or "").strip())
            if rw <= 0 or back is None or back > k:
                continue
            w = prob[k] * rw
            out[(r["TOOLGROUP"], steps[back]["TOOLGROUP"])] += w      # возврат к шагу переделки
            sub = [(steps[back]["TOOLGROUP"], 1.0)] + [(steps[i]["TOOLGROUP"], prob[i]) for i in range(back + 1, k)] \
                + [(r["TOOLGROUP"], 1.0)] if back < k else [(r["TOOLGROUP"], 1.0)]
            for key, v in transitions(sub).items():
                out[key] += w * v
        return out

    flows = collections.Counter()
    for _, route, _, _, _, _, _, lots_h in release:
        for key, v in route_flows(routes[route]).items():
            flows[key] += v * lots_h
    flows = collections.Counter({k: v for k, v in flows.items() if k[0] != k[1] or v > 0})

    # ---------- аналитическая оценка перевозки с грузом ----------
    cache = {}

    def dijkstra(src):
        if src in cache:
            return cache[src]
        dist = {src: (0.0, 0.0)}
        pq = [(0.0, 0.0, src)]
        while pq:
            d, t, u = heapq.heappop(pq)
            if dist[u][0] < d:
                continue
            for v, l, tt in out_edges[u]:
                nd = d + l
                if v not in dist or nd < dist[v][0]:
                    dist[v] = (nd, t + tt)
                    heapq.heappush(pq, (nd, t + tt, v))
        cache[src] = dist
        return dist

    def port_to_port(p, q):
        rp, rq = rails[p["RAILLINE_NAME"]], rails[q["RAILLINE_NAME"]]
        sp, sq = p["DISTANCE"] / MM, q["DISTANCE"] / MM
        if p["RAILLINE_NAME"] == q["RAILLINE_NAME"] and sq >= sp:
            return sq - sp, (sq - sp) / rp["MAX_SPEED"]
        d0 = link_len[p["RAILLINE_NAME"]] - sp
        d, t = dijkstra(rp["TO_NODE"])[rq["FROM_NODE"]]
        return d0 + d + sq, d0 / rp["MAX_SPEED"] + t + sq / rq["MAX_SPEED"]

    rnd = random.Random(1)
    total = sum(flows.values())
    acc_d = acc_t = 0.0
    flow_rows = []
    for (a, b), lots_h in sorted(flows.items(), key=lambda x: -x[1]):
        ds, ts = [], []
        for _ in range(30):
            d, t = port_to_port(rnd.choice(tg_ports[a]), rnd.choice(tg_ports[b]))
            ds.append(d); ts.append(t)
        md, mt = sum(ds) / len(ds), sum(ts) / len(ts)
        acc_d += lots_h * md; acc_t += lots_h * mt
        flow_rows.append((a, b, round(lots_h, 4), round(md, 1), round(mt, 1)))

    # ---------- запись ----------
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "README"
    for line in [
        ("Источник", smt_path), ("Источник", smat_path),
        ("Единицы", "координаты, длины, смещения - м; скорость - м/с; ускорение - м/с2; время - мин; потоки - партий в час"),
        ("Длина звена", "по прямой между узлами (у дуг - хорда)"),
        ("Потоки", "по маршрутам SMT2020 без шагов Delay_32, с учетом вероятности выполнения шагов "
                   "(выборочный контроль) и переделки; COMMIT - вход партий, COMPLETE - выход"),
    ]:
        ws.append(line)

    def sheet(name, head, rows):
        s = wb.create_sheet(name); s.append(head)
        for r in rows:
            s.append(list(r))

    sheet("nodes", ["node", "x_m", "y_m", "zcu", "zcu_type"],
          [(k, n["POSITION_X"] / MM, n["POSITION_Y"] / MM, n["ZCU_NAME"], n["ZCU_TYPE"]) for k, n in nodes.items()])
    sheet("links", ["link", "bay", "from_node", "to_node", "length_m", "max_speed_mps", "curve"],
          [(k, r["BAY_NAME"], r["FROM_NODE"], r["TO_NODE"], round(link_len[k], 4), r["MAX_SPEED"], r["CURVE"])
           for k, r in rails.items()])
    sheet("bays", ["bay", "type", "reticle", "neighbors"],
          [(b["NAME"], b["TYPE"], b["RETICLE"], b["NEIGHBOR_BAY"]) for b in bays])
    sheet("equipment", ["eqp", "tool_group", "bay", "x_m", "y_m", "w_m", "d_m"],   # w, d - ширина по X, глубина по Y
          [(k, e["TOOL_GROUP"], e["BAY"], e["POSITION_X"] / MM, e["POSITION_Y"] / MM, e["WIDTH"] / MM, e["HEIGHT"] / MM)
           for k, e in equipment.items()])
    sheet("eqp_ports", ["port", "eqp", "tool_group", "bay", "link", "offset_m", "node", "snap_m"],
          [(p["NAME"], p["EQP_NAME"], tg, equipment[p["EQP_NAME"]]["BAY"], p["RAILLINE_NAME"],
            p["DISTANCE"] / MM) + snap(p)
           for tg, ps in tg_ports.items() if tg not in ("COMMIT", "COMPLETE") for p in ps])
    sheet("stocker_ports", ["port", "stocker", "bay", "link", "offset_m", "node", "snap_m"],
          [(p["NAME"], p["EQP_NAME"], equipment[p["EQP_NAME"]]["BAY"], p["RAILLINE_NAME"],
            p["DISTANCE"] / MM) + snap(p) for p in stocker_ports])
    sheet("entry_exit_ports", ["port", "type", "link", "offset_m", "node", "snap_m"],
          [(p["NAME"], p["PORT_TYPE"], p["RAILLINE_NAME"], p["DISTANCE"] / MM) + snap(p) for p in entry_exit])
    sheet("track_buffers", ["link", "bay", "buffer_type", "places", "node"],
          [(l, rails[l]["BAY_NAME"], t, n, rails[l]["TO_NODE"]) for (l, t), n in sorted(buffers.items())])
    sheet("vehicle_type", ["type", "length_m", "max_speed_mps", "accel_mps2", "decel_mps2", "min_gap_m"],
          [(v["NAME"], v["SIZE"] / MM, v["MAX_SPEED"] / MM, v["ACCELERATION"] / MM, v["DECELERATION"] / MM,
            v["MIN_DISTANCE"] / MM) for v in vtypes])
    sheet("vehicles", ["oht", "type", "link", "offset_m"],
          [(v["NAME"], v["TYPE"], v["RAILLINE_NAME"], v["DISTANCE"] / MM) for v in vehicles])
    tg_keys = ["AREA", "TOOLGROUP", "NUMBER OF TOOLS", "CASCADINGTOOL", "BACTHINGTOOL", "LOADINGTIME",
               "LT UNITS", "UNLOADINGTIME", "ULT UNITS"]
    sheet("toolgroups", tg_keys, [[r.get(k) for k in tg_keys] for r in toolgroups])
    rk = ["ROUTE", "STEP", "AREA", "TOOLGROUP", "PROCESSING UNIT", "PROCESSINGTIME DISTRIBUTION", "MEAN",
          "OFFSET", "PT UNITS"]
    sheet("route_steps", rk, [[r.get(k) for k in rk] for r in route_rows])
    sheet("release", ["product", "route", "lot_type", "priority", "wafers_per_lot", "interval_min",
                      "lots_per_release", "lots_per_hour"], release)
    sheet("flows", ["from_tool_group", "to_tool_group", "lots_per_hour", "mean_loaded_distance_m",
                    "mean_loaded_time_s_no_accel"], flow_rows)
    wb.save(out_path)

    # ---------- сводка для проверки ----------
    net_len = sum(link_len.values())
    n_tools = sum(1 for e in equipment.values() if e["TOOL_GROUP"] not in special)
    print(f"Узлов {len(nodes)}, звеньев {len(rails)}, длина пути {net_len / 1000:.2f} км, "
          f"дуг {sum(1 for r in rails.values() if r['CURVE'])}")
    print(f"Отсеков (bay) {len(bays)}, единиц оборудования {n_tools} в {len(tg_ports) - 2} группах, "
          f"стокеров {sum(1 for e in equipment.values() if e['TOOL_GROUP'] == 'STOCKER')}, "
          f"мест в буферах на пути {sum(buffers.values())}, OHT {len(vehicles)}")
    print(f"Запуск: {sum(r[7] for r in release) * 168:.0f} партий в неделю; "
          f"перевозок по маршрутам (без буферов) {total:.0f} в час")
    snaps = [snap(p)[1] for ps in tg_ports.values() for p in ps] + [snap(p)[1] for p in stocker_ports]
    print(f"Порт -> ближайший узел: в среднем {sum(snaps) / len(snaps):.1f} м, максимум {max(snaps):.1f} м, "
          f"узлов с портами {len({snap(p)[0] for ps in tg_ports.values() for p in ps})}")
    print(f"Перевозка с грузом, среднее по потоку: {acc_d / total:.1f} м, "
          f"движение без разгона и подъема FOUP {acc_t / total:.1f} с")
    print(f"Записано: {out_path}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
