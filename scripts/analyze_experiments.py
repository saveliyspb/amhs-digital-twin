"""Обработка серий с близким буфером (bufferNear = 3): таблицы для ВКР и рисунок 12.
Запуск: python scripts/analyze_experiments.py   (нужны pandas, scipy, matplotlib)
Итоги серий читаются из results/experiments_*.csv, журналы рейсов – из results/journals.
Таблицы записываются в results/tables.md, графики – в results/figures."""
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = Path(__file__).resolve().parents[1] / "results"
J = D / "journals"
F = D / "figures"
F.mkdir(exist_ok=True)
PRICE = 40000 * 62.6879 * 1.4 / 1e6          # млн руб. за тележку, как в приложении 2 ВКР
SMAT = [42.61, 76.17, 110.41, 115.82, 114.48, 141.44, 159.32, 159.34, 162.74, 169.62, 209.75]   # таблица 4 SMAT2022
NAMES = [str(i) for i in range(10)] + ["10 и более"]
RULE = {0: "Случайный", 1: "Ближайший", 2: "Наименее загруженный"}


def f(x, n=1):
    return "–" if pd.isna(x) else f"{x:.{n}f}".replace(".", ",").replace("-", "−")


def ci(x):
    x = np.asarray(x, float)
    return stats.t.ppf(.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan


def load(name, hours):
    d = pd.read_csv(D / name, sep=";")
    full = d.period_h > hours
    return d[full].copy(), len(d), int(full.sum())


def rows(path):
    """Среднее время рейса по числу отсеков: рейсы внутри одного ряда (A-A или B-B)."""
    m = pd.read_csv(path, sep=";")
    m["t"] = m.t_end - m.t_req
    a, b = m.from_bay.astype(str), m.to_bay.astype(str)
    ok = a.str.fullmatch(r"[AB]\d+") & b.str.fullmatch(r"[AB]\d+") & (a.str[0] == b.str[0])
    s = m[ok].copy()
    s["k"] = (a[ok].str[1:].astype(int) - b[ok].str[1:].astype(int)).abs().clip(upper=10)
    g = s.groupby("k").t
    z = a.str.fullmatch(r"[AB]\d+") & b.str.fullmatch(r"[AB]\d+")
    kk = (a[z].str[1:].astype(int) - b[z].str[1:].astype(int)).abs().clip(upper=10)
    return g.mean().values, np.array(SMAT)[kk].mean(), ok.mean(), m   # второе - SMAT2022 при составе всех рейсов модели


out = []
P = out.append
S = np.array(SMAT)

# --- калибровка и валидация -------------------------------------------------
cal = {}
for n in (0, 5, 3, 2, 1):
    r = [rows(p) for p in sorted(J.glob(f"calib_buf{n}_*.csv")) if p.stat().st_size > 1e6]
    cal[n] = (np.array([x[0] for x in r]), [x[1] for x in r], [x[2] for x in r], [x[3] for x in r])
P("## Таблица П2.2. Эксперимент BufferCalib: выбор буфера\n")
P("| Буфер | Повторов | Рейс внутри отсека, с (SMAT2022: 42,6) | Отклонение, % | Средняя относительная ошибка по 11 строкам, % | То же без строки «0», % |")
P("|---|---|---|---|---|---|")
for n, lab in [(0, "случайный из всех буферов отсека"), (5, "из 5 ближайших"), (3, "**из 3 ближайших**"), (2, "из 2 ближайших"), (1, "ближайший")]:
    m = cal[n][0]; e = np.abs(m.mean(0) - S) / S * 100
    P(f"| {lab} | {len(m)} | {f(m[:,0].mean())} ± {f(ci(m[:,0]))} | {f((m[:,0].mean()/S[0]-1)*100)} | {f(e.mean(),2)} | {f(e[1:].mean(),2)} |")
m = cal[3][0]; mean = m.mean(0); err = mean - S
P("\n## Таблица 15. Среднее время рейса в одном ряду отсеков\n")
P("| Число отсеков | Модель, с | SMAT2022, с | Отклонение, % |\n|---|---|---|---|")
for i in range(11):
    P(f"| {NAMES[i]} | {f(mean[i])} ± {f(ci(m[:,i]))} | {f(S[i])} | {f(err[i]/S[i]*100)} |")
mae, mre = np.abs(err).mean(), (np.abs(err) / S).mean() * 100
w = np.mean(cal[3][1])
allm = np.array([x.t.mean() for x in cal[3][3]])
free, _, _, _ = rows(J / "moves_rule0.csv")
stop1, _, _, one = rows(J / "moves_rule0_zcu.csv")
hour = one.groupby(((one.t_req - 3600) // 3600).astype(int)).t.agg(["mean", "size"]); hour = hour[hour["size"] > 600]["mean"]
worst = int(np.argmax(np.abs(err) / S))
P(f"\n- MAE {f(mae)} с, средняя относительная ошибка {f(mre)} %. Среднее отклонение со знаком {f(err.mean(),2)} с.")
P(f"- Наибольшее отклонение {f(abs(err[worst])/S[worst]*100)} % – строка «{NAMES[worst]}».")
P(f"- Без остановок у стоп-узлов средняя относительная ошибка {f((np.abs(free-S)/S).mean()*100)} %, рейс внутри отсека {f(free[0])} с.")
P(f"- Среднее время по всем рейсам {f(allm.mean())} ± {f(ci(allm))} с; значения SMAT2022 при составе рейсов модели дают {f(w)} с. Рейсов внутри одного ряда {f(np.mean(cal[3][2])*100)} %.")
P(f"- Средний рейс по часам 25-часового прогона: от {f(hour.min())} до {f(hour.max())} с ({len(hour)} ч).")

# --- правила выбора станка ---------------------------------------------------
r, n0, n1 = load("experiments_tool_rules.csv", 23.9)
P("\n## Таблица П2.3. Эксперимент ToolRulesB: правила выбора станка при 500 тележках\n")
P("| Правило | Остановки | Рейсов в час | Рейс, с | Без груза, м | С грузом, м | КИП |\n|---|---|---|---|---|---|---|")
for z in (1, 0):
    for k in (0, 1, 2):
        x = r[(r.zcu_stop == z) & (r.tool_rule == k)].iloc[0]
        P(f"| {RULE[k]} | {'Есть' if z else 'Нет'} | {f(x.moves_per_h)} | {f(x.move_mean_s)} | {f(x.empty_m)} | {f(x.loaded_m)} | {f(x.loaded_m/(x.loaded_m+x.empty_m),2)} |")

# --- число тележек -------------------------------------------------------------
d, a0, a1 = load("experiments_fleet.csv", 11.9)
d["uns"] = (d.waiting_end > 50) | (d.wait_vehicle_s > 60)
d["kip"] = d.loaded_m / (d.loaded_m + d.empty_m)


def table(x, keys):
    g = x.groupby(keys)
    t = g[["move_mean_s", "to_load_s", "busy_vehicles", "util_moves", "kip"]].mean()
    t["n"], t["ci"], t["uns"], t["q"] = g.size(), g.move_mean_s.apply(ci), g.uns.sum(), g.waiting_end.max()
    return t


fl = {z: table(d[d.zcu_stop == z], "n_oht").sort_index(ascending=False) for z in (1, 0)}
s1 = fl[1]; T500 = s1.loc[500, "move_mean_s"]
P("\n## Таблица 16. Показатели перевозок при разном числе тележек\n")
P("| Число OHT | Рейс, с | К 500 OHT | До конца погрузки, с | Загрузка, % | КИП |\n|---|---|---|---|---|---|")
for N in (500, 200, 160, 150, 100, 90):
    x = s1.loc[N]
    P(f"| {N} | {f(x.move_mean_s)} ± {f(x.ci)} | {f(x.move_mean_s/T500,3)} | {f(x.to_load_s)} | {f(x.util_moves*100,0)} | {f(x.kip,2)} |")


def nmin(col, k):
    """Наименьший парк, при котором порог соблюден и для него, и для всех больших парков серии."""
    best = 500
    for N, x in s1.iterrows():
        if N == 500: continue
        if x.uns > 0 or x.move_mean_s + (x.ci if col else 0) > (1 + k) * T500: break
        best = N
    return best


P("\n## Таблица 17. Наименьшее число тележек при разных порогах\n")
P("| Порог | По среднему | По верхней границе интервала | Загрузка парка, % | Экономия по среднему, млн руб. | Экономия по границе, млн руб. |\n|---|---|---|---|---|---|")
for k in (.05, .10, .15, .20):
    a, b = nmin(0, k), nmin(1, k)
    P(f"| {int(round(k*100))} % | {a} | {b} | {f(s1.loc[b,'util_moves']*100,0)} | {f((500-a)*PRICE)} | {f((500-b)*PRICE)} |")
P(f"\nЭкономия при 160 тележках {f(340*PRICE)} млн руб., при 180 – {f(320*PRICE)} млн руб.")
x = s1.loc[160]; dT = x.move_mean_s - T500; rate = d[d.uns == 0].moves_per_h.mean()
P(f"При 160 тележках рейс длиннее на {f(dT)} с ({f(dT/T500*100)} %). За цикл партии (455 рейсов) это {f(455*dT/3600)} ч, или {f(455*dT/3600/24/36.6*100,2)} % цикла; в пути на {f(rate/3600*dT)} партии больше. "
  f"При 500 тележках рейсы занимают {f(455*T500/3600)} ч, или {f(455*T500/3600/24/36.6*100)} % цикла.")
for z, num, name in [(1, "П2.4", "с остановками"), (0, "П2.5", "без остановок")]:
    P(f"\n## Таблица {num}. Число тележек, {name} у стоп-узлов\n")
    P("| Число OHT | Повторов | Рейс, с | До конца погрузки, с | Занято рейсами | Загрузка, % | КИП | Очередь в конце, не более | Повторов с растущей очередью |\n|---|---|---|---|---|---|---|---|---|")
    for N, x in fl[z].iterrows():
        dg = 0 if x.move_mean_s > 1000 else 1
        P(f"| {N} | {int(x.n)} | {f(x.move_mean_s,dg)} ± {f(x.ci,dg)} | {f(x.to_load_s,dg)} | {f(x.busy_vehicles)} | {f(x.util_moves*100,0)} | {f(x.kip,2)} | {int(x.q)} | {int(x.uns)} |")

# --- рост потока -----------------------------------------------------------------
q, b0, b1 = load("experiments_flow.csv", 11.9)
q["uns"] = (q.waiting_end > 50) | (q.wait_vehicle_s > 60)
q["kip"] = q.loaded_m / (q.loaded_m + q.empty_m)
g = table(q, ["flow_mult", "n_oht"])
P("\n## Таблица П2.6. Эксперимент FlowGrowthB: рост потока заявок\n")
P("| Поток | Число OHT | Повторов | Рейс, с | К 500 OHT при том же потоке | К 500 OHT при нынешнем потоке | Занято рейсами | Загрузка, % | КИП |\n|---|---|---|---|---|---|---|---|---|")
base = g.loc[(1.0, 500), "move_mean_s"]
for fm in sorted(q.flow_mult.unique()):
    for N in sorted(g.loc[fm].index, reverse=True):
        x = g.loc[(fm, N)]; R = g.loc[(fm, 500), "move_mean_s"]
        P(f"| {f(fm)} | {N} | {int(x.n)} | {f(x.move_mean_s)} ± {f(x.ci)} | {f(x.move_mean_s/R,2)} | {f(x.move_mean_s/base,2)} | {f(x.busy_vehicles)} | {f(x.util_moves*100,0)} | {f(x.kip,2)} |")
P(f"\nПрогонов с растущей очередью: {int(q.uns.sum())}; наибольшая очередь в конце прогона {int(q.waiting_end.max())}, наибольшее среднее ожидание тележки {f(q.wait_vehicle_s.max())} с.")

# --- проверка и состав -------------------------------------------------------------
al = pd.concat([d[d.uns == 0], q[q.uns == 0]])
al["alogic"] = al.util_fleet * al.n_oht                       # занятые тележки по статистике AnyLogic
al["calc"] = al.moves_per_h / 3600 * (al.move_mean_s - al.wait_vehicle_s)   # закон Литтла
lit = (al.calc / al.alogic - 1).abs() * 100
v = al.iloc[:int((d.uns == 0).sum())].query("n_oht == 500 and zcu_stop == 1").mean(numeric_only=True)
P("\n## Проверка и состав серий\n")
P(f"- Закон Литтла: расхождение в среднем {f(lit.mean(),2)} %, не более {f(lit.max(),2)} % по {len(al)} устойчивым прогонам.")
P(f"- 500 тележек: {f(v.moves_per_h)} рейса в час, рейс занимает тележку на {f(v.move_mean_s-v.wait_vehicle_s)} с, по расчету занято {f(v.calc)}, по статистике AnyLogic {f(v.alogic)}.")
P(f"- Рейсов в час при нынешнем потоке: {f(rate)} (по формуле (5) – 1306); доля прямых рейсов {f(al.t2t_share.mean(),3)}.")
P(f"- В устойчивых прогонах среднее ожидание тележки не более {f(al.wait_vehicle_s.max())} с.")
P(f"- Прогон 13 ч считается в среднем {f(al.wall_s.mean(),0)} с, от {f(al.wall_s.min(),0)} до {f(al.wall_s.max(),0)} с.")
c, c0, c1 = load("experiments_calib.csv", 23.9)
P("\n| Эксперимент | Всего / полных прогонов | Время прогона, ч |\n|---|---|---|")
P(f"| BufferCalib | {c0} / {c1} | 25 |\n| ToolRulesB | {n0} / {n1} | 25 |\n| FleetStops и FleetFree | {a0} / {a1} | 13 |\n| FlowGrowthB | {b0} / {b1} | 13 |")
(D / "tables.md").write_text("\n".join(out) + "\n", encoding="utf-8")

# --- рисунок 12 ----------------------------------------------------------------------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "xtick.labelsize": 9, "ytick.labelsize": 9,
                     "axes.spines.top": False, "axes.spines.right": False})
s = s1[s1.uns == 0].sort_index(); edge = s1[s1.uns > 0].index.max(); c_ = "#2A78D0"
fig, ax = plt.subplots(figsize=(7.0, 3.8))
ax.set_xscale("log"); ax.set_xlim(48, 540); ax.set_ylim(115, 158)
ax.axvspan(48, edge + 1, color="#E8E6E1", lw=0, zorder=0)
ax.text(63.5, 143, "очередь\nзаявок\nрастет", ha="center", va="center", color="#555555", fontsize=9)
ax.axhline(1.10 * T500, color=c_, ls=(0, (5, 3)), lw=1.1, zorder=1)
ax.text(530, 1.10 * T500 + .7, "+10 % к 500 OHT", ha="right", va="bottom", color="#1F5FA8", fontsize=9)
ax.errorbar(s.index, s.move_mean_s, yerr=s.ci, color=c_, marker="o", ms=4.5, lw=1.6, capsize=3, elinewidth=1.1, zorder=3)
tk = [50, 60, 80, 100, 120, 160, 200, 300, 500]
ax.set_xticks(tk); ax.set_xticklabels(map(str, tk)); ax.minorticks_off(); ax.set_yticks(range(120, 160, 10))
ax.set_xlabel("Число тележек OHT"); ax.set_ylabel("Среднее время рейса, с")
fig.savefig(F / "Рисунок 12 - время рейса от числа OHT.png", dpi=400, bbox_inches="tight")

# --- график валидации (таблица 15) -----------------------------------------------------
x = np.arange(11)
fig, ax = plt.subplots(figsize=(6.9, 3.9))
ax.grid(axis="y", color="#E2E2E2", lw=.6); ax.set_axisbelow(True)
ax.plot(x, S, color="#333333", marker="s", ms=4.5, lw=1.4, ls=(0, (4, 2)), zorder=3, label="SMAT2022")
ax.errorbar(x, mean, yerr=[ci(m[:, i]) for i in range(11)], color=c_, marker="o", ms=4.5, lw=1.6, capsize=3, elinewidth=1.1, zorder=4, label="модель")
ax.set_xticks(x); ax.set_xticklabels(NAMES); ax.set_xlim(-.4, 10.5); ax.set_ylim(0, 250); ax.set_yticks(range(0, 251, 50))
ax.set_xlabel("Число отсеков между началом и концом рейса"); ax.set_ylabel("Среднее время рейса, с")
ax.legend(loc="upper left", frameon=False, fontsize=9)
fig.savefig(F / "Сравнение с таблицей 4 SMAT2022.png", dpi=400, bbox_inches="tight")
