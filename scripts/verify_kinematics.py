# Верификация движения: время рейса с грузом в модели против расчета по кратчайшему пути
# Запуск: python scripts/verify_kinematics.py <входные_данные.xlsx> <moves.csv> [hoist_s]
# Таблица 14 ВКР: python scripts/verify_kinematics.py model/входные_данные_LVHM_E.xlsx results/journals/moves_rule0.csv
# Расчет: кратчайший по длине путь (Дейкстра) между узлами рейса; профиль скорости с разгоном 2 м/с2,
# торможением 3,5 м/с2, ограничением 5 м/с на прямой и 1 м/с на повороте; старт и финиш с нуля;
# плюс опускание FOUP. Это время одной тележки в пустой сети - нижняя граница для модели.
import sys, math, heapq, openpyxl, pandas as pd
xl, mv = sys.argv[1], sys.argv[2]
hoist = float(sys.argv[3]) if len(sys.argv) > 3 else 10.0
wb = openpyxl.load_workbook(xl, read_only=True)
def sheet(n):
    rows = list(wb[n].iter_rows(values_only=True)); return [dict(zip(rows[0], r)) for r in rows[1:]]
vt = sheet("vehicle_type")[0]
A, D = float(vt["accel_mps2"]), float(vt["decel_mps2"])
xy = {r["node"]: (r["x_m"], r["y_m"]) for r in sheet("nodes")}
adj = {}
for r in sheet("links"):
    a, b = r["from_node"], r["to_node"]
    L = math.dist(xy[a], xy[b])                      # как в модели: прямой отрезок между узлами
    adj.setdefault(a, []).append((b, L, float(r["max_speed_mps"])))

def shortest(s, t):
    # список звеньев кратчайшего пути: (длина, предел скорости)
    dist, prev = {s: 0.0}, {}
    h = [(0.0, s)]
    while h:
        d, u = heapq.heappop(h)
        if u == t: break
        if d > dist[u]: continue
        for v, L, vm in adj.get(u, []):
            nd = d + L
            if nd < dist.get(v, 1e18):
                dist[v] = nd; prev[v] = (u, L, vm); heapq.heappush(h, (nd, v))
    seg, u = [], t
    while u != s:
        p, L, vm = prev[u]; seg.append((L, vm)); u = p
    return seg[::-1]

def seg_time(L, v0, v1, vm):
    # время на отрезке длины L: вход v0, выход v1, предел vm, разгон A, торможение D
    vp2 = (2 * A * D * L + D * v0 * v0 + A * v1 * v1) / (A + D)
    vp = min(math.sqrt(max(vp2, 0)), vm)
    s_acc = (vp * vp - v0 * v0) / (2 * A); s_dec = (vp * vp - v1 * v1) / (2 * D)
    return (vp - v0) / A + (vp - v1) / D + max(L - s_acc - s_dec, 0) / vp

def travel(seg):
    n = len(seg)
    if n == 0: return 0.0, 0.0
    cap = [0.0] + [min(seg[i][1], seg[i + 1][1]) for i in range(n - 1)] + [0.0]
    v = cap[:]
    for i in range(n):                                # разгон вперед
        v[i + 1] = min(v[i + 1], math.sqrt(v[i] ** 2 + 2 * A * seg[i][0]), seg[i][1])
    for i in range(n - 1, -1, -1):                    # торможение назад
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * D * seg[i][0]))
    return sum(seg_time(seg[i][0], v[i], v[i + 1], seg[i][1]) for i in range(n)), sum(L for L, _ in seg)

d = pd.read_csv(mv, sep=";")
cache = {}
calc, length, lcurve = [], [], []
for a, b in zip(d.from_node, d.to_node):
    if (a, b) not in cache:
        seg = shortest(a, b) if a != b else []
        t, L = travel(seg)
        cache[(a, b)] = (t, L, sum(x for x, vm in seg if vm < 5))
    t, L, Lc = cache[(a, b)]; calc.append(t + hoist); length.append(L); lcurve.append(Lc)
d["calc_s"] = calc; d["len_m"] = length; d["curve_m"] = lcurve
d["model_s"] = d.t_end - d.t_loaded
d["diff_s"] = d.model_s - d.calc_s
moved = d[d.len_m > 0]
straight = moved[moved.curve_m == 0]; curved = moved[moved.curve_m > 0]
def q(x): return "5% {:.2f}; 25% {:.2f}; медиана {:.2f}; 75% {:.2f}; 95% {:.2f}".format(*x.quantile([0.05, 0.25, 0.5, 0.75, 0.95]))
print(f"файл: {mv}")
print(f"рейсов {len(d)}, пар узлов {len(cache)}; разгон {A} м/с2, торможение {D} м/с2, опускание FOUP {hoist} с")
same = d[d.len_m == 0]
print(f"\n1. Рейсы без перемещения (узел погрузки = узлу выгрузки): {len(same)}; время с грузом в модели {same.model_s.min():.2f}-{same.model_s.max():.2f} с (опускание FOUP)")
print(f"\n2. Рейсы по путям без поворотов: {len(straight)}")
print("   разница модель - расчет, с:", q(straight.diff_s))
for th in (0.5, 1.0):
    print(f"   |разница| <= {th} с: {(straight.diff_s.abs() <= th).mean():.1%}")
print(f"\n3. Рейсы с поворотами: {len(curved)}; поворотов на пути с грузом в среднем {curved.curve_m.mean():.1f} м")
print("   разница модель - расчет, с:", q(curved.diff_s))
print(f"\n4. Все рейсы с перемещением: {len(moved)}; путь с грузом {moved.len_m.mean():.1f} м; время с грузом: модель {moved.model_s.mean():.2f} с, расчет {moved.calc_s.mean():.2f} с")
print("   разница модель - расчет, с:", q(moved.diff_s))
print(f"   длина поворотов на пути с грузом: в среднем {d.curve_m.mean():.1f} м, 95% {d.curve_m.quantile(0.95):.1f} м, макс {d.curve_m.max():.1f} м")
print(f"   поправка дуги +11 % при 1 м/с: в среднем {0.111*d.curve_m.mean():.2f} с, 95% {0.111*d.curve_m.quantile(0.95):.2f} с, макс {0.111*d.curve_m.max():.2f} с")
if "leg" in d:
    dr = d[d.leg == 0]
    print(f"\n5. Прямые рейсы (leg 0): {len(dr)}; средний путь с грузом по сети {dr.len_m.mean():.1f} м")
