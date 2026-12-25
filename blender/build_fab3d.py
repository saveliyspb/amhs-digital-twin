# -*- coding: utf-8 -*-
"""3D-объекты фабрики для модели AnyLogic: станки, рельсы OHT, тележка, контейнер FOUP.
Запуск: blender -b -P build_fab3d.py   (или python build_fab3d.py, если установлен модуль bpy)
Рядом должен лежать layout.json (координаты узлов, путей, станков и портов). Единицы - метры.
Начало координат: точка (0, 0) планировки SMAT2022, z = 0 - уровень рельсов, пол на z = -4."""
import bpy, json, math, os, collections
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "3d"); os.makedirs(OUT, exist_ok=True)
J = json.load(open(os.path.join(HERE, "layout.json"), encoding="utf-8"))
FLOOR = -4.0

# ---------------------------------------------------------------- материалы
def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
#        цвет, металличность, шероховатость, свечение
MATS = {
    "white": ("E9ECEE", 0, .42, 0), "light": ("C6CCD1", 0, .5, 0), "grey": ("878F97", .1, .5, 0),
    "dark": ("2B3036", .1, .55, 0), "steel": ("B9C0C6", .75, .32, 0), "glass": ("16303F", .2, .1, 0),
    "amber": ("E8A21C", 0, .25, .25), "screen": ("2F9BD8", 0, .3, .8), "red": ("D8322B", 0, .4, .5),
    "yellow": ("F2C21A", 0, .4, .3), "green": ("33B35A", 0, .4, .8), "black": ("14171A", 0, .6, 0),
    "rail": ("9FAAB4", .55, .38, 0), "yoke": ("6C7680", .4, .5, 0), "hid": ("F08A1D", 0, .5, 0),
    "foup": ("E07B16", 0, .3, 0), "foupdoor": ("3A2A1C", 0, .5, 0), "oht": ("F1F4F6", 0, .32, 0),
    "ohtblue": ("1769C4", 0, .35, 0), "led": ("49D7F5", 0, .3, 1.5),
    "floor": ("D3D6D8", 0, .6, 0), "aisle": ("E3E6E8", 0, .5, 0), "line": ("EBC034", 0, .6, 0),
}
# цвета участков - те же, что в build3D() исходной модели
AREA = {"Dry_Etch": "EB6834", "Litho": "2A78D6", "TF": "6250D6", "Dielectric": "6250D6", "Wet_Etch": "008300",
        "Litho_Met": "1BAF7A", "Def_Met": "1BAF7A", "TF_Met": "1BAF7A", "Diffusion": "EDA100", "Implant": "E87BA4",
        "Planar": "E34948", "STOCKER": "6B7A8F", "COMMIT": "3C444D", "COMPLETE": "3C444D"}
KIND = {"Dry_Etch": "etch", "Litho": "litho", "TF": "film", "Dielectric": "film", "Wet_Etch": "wet",
        "Litho_Met": "metro", "Def_Met": "metro", "TF_Met": "metro", "Diffusion": "furnace", "Implant": "implant",
        "Planar": "cmp", "STOCKER": "stocker", "COMMIT": "gate", "COMPLETE": "gate"}
for a, h in AREA.items():
    MATS["area_" + h] = (h, 0, .42, 0)

def bmat(name):
    m = bpy.data.materials.get(name)
    if m: return m
    h, metal, rough, em = MATS[name]; c = srgb(h) + [1]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = c
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if em:
        b.inputs["Emission Color"].default_value = c
        b.inputs["Emission Strength"].default_value = em
    m.diffuse_color = c; m.metallic = metal; m.roughness = rough
    return m

# ---------------------------------------------------------------- построитель сеток
class Mesh:
    def __init__(s): s.v = []; s.f = []; s.m = []; s.s = []
    def add(s, v, f, mat, smooth=False):
        o = len(s.v); s.v += [tuple(p) for p in v]
        s.f += [tuple(i + o for i in q) for q in f]; s.m += [mat] * len(f); s.s += [smooth] * len(f)
    def box(s, x0, x1, y0, y1, z0, z1, mat, bev=0, top=None, bottom=False):
        """Параллелепипед; bev - фаска вертикальных ребер и верхней кромки; top - другой материал крышки."""
        if x1 <= x0 or y1 <= y0 or z1 <= z0: return
        b = min(bev, (x1 - x0) / 3, (y1 - y0) / 3, (z1 - z0) / 3)
        if b <= 0:
            v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
            s.add(v, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)] + ([(3, 2, 1, 0)] if bottom else []), mat)
            s.add(v[4:], [(0, 1, 2, 3)], top or mat); return
        r = [(x0 + b, y0), (x1 - b, y0), (x1, y0 + b), (x1, y1 - b), (x1 - b, y1), (x0 + b, y1), (x0, y1 - b), (x0, y0 + b)]
        i = [(min(max(x, x0 + b), x1 - b), min(max(y, y0 + b), y1 - b)) for x, y in r]
        v = [(x, y, z0) for x, y in r] + [(x, y, z1 - b) for x, y in r]
        s.add(v, [(k, (k + 1) % 8, 8 + (k + 1) % 8, 8 + k) for k in range(8)] + ([tuple(range(7, -1, -1))] if bottom else []), mat)
        c = [(x0 + b, y0 + b, z1), (x1 - b, y0 + b, z1), (x1 - b, y1 - b, z1), (x0 + b, y1 - b, z1)]
        w = [(x, y, z1 - b) for x, y in r] + c
        s.add(w, [(0, 1, 9, 8), (1, 2, 9), (2, 3, 10, 9), (3, 4, 10), (4, 5, 11, 10), (5, 6, 11), (6, 7, 8, 11), (7, 0, 8)], mat)
        s.add(c, [(0, 1, 2, 3)], top or mat)
    def cyl(s, c, r, h, mat, axis="z", n=14, r2=None, cap=None, bottom=False):
        """Цилиндр или усеченный конус из центра основания c вдоль оси."""
        r2 = r if r2 is None else r2
        def P(a, rr, t):
            u, w = rr * math.cos(a), rr * math.sin(a)
            return {"z": (c[0] + u, c[1] + w, c[2] + t), "x": (c[0] + t, c[1] + u, c[2] + w), "y": (c[0] + w, c[1] + t, c[2] + u)}[axis]
        A = [2 * math.pi * (k + .5) / n for k in range(n)]
        lo = [P(a, r, 0) for a in A]; hi = [P(a, r2, h) for a in A]
        s.add(lo + hi, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], mat, True)
        s.add(hi, [tuple(range(n))], cap or mat)
        if bottom or axis != "z": s.add(lo, [tuple(range(n - 1, -1, -1))], cap or mat)
    def arr(s):
        return s.v, s.f, s.m, s.s

def to_blender(name, M):
    me = bpy.data.meshes.new(name)
    names = list(dict.fromkeys(M.m)); idx = {n: i for i, n in enumerate(names)}
    me.from_pydata(M.v, [], M.f)
    for n in names: me.materials.append(bmat(n))
    me.polygons.foreach_set("material_index", [idx[n] for n in M.m])
    me.polygons.foreach_set("use_smooth", M.s)
    me.update(); return me

# ---------------------------------------------------------------- станки
# Местные оси: +X - сторона портов (к рельсу), Y - вдоль отсека, z = 0 - пол.
XF, XB = 1.22, -1.20      # лицевая и задняя грани
def loadports(M, ports, acc):
    for px, py in ports:
        M.box(XF, XF + .05, py - .2, py + .2, .1, 1.52, "light")
        M.box(XF + .05, XF + .065, py - .155, py + .155, .95, 1.33, "dark")
        M.box(XF + .05, px + .21, py - .185, py + .185, .76, .86, "grey", top="dark")
        M.box(XF + .05, XF + .27, py - .15, py + .15, .1, .76, "light")
        M.box(XF + .05, XF + .062, py - .12, py + .12, 1.41, 1.45, "green")
def tower(M, x, y, z):
    M.cyl((x, y, z), .014, .12, "steel", n=6)
    for k, c in enumerate(("green", "yellow", "red")): M.cyl((x, y, z + .12 + k * .075), .036, .07, c, n=8)
def efem(M, y0, y1, ports, acc, h=2.12):
    M.box(.62, XF, y0, y1, .1, h, "white", .035)
    M.box(XF, XF + .012, y0 + .05, y1 - .05, h - .34, h - .14, acc)
    n = max(1, round((y1 - y0) / 1.0)); w = (y1 - y0) / n
    for k in range(n):
        M.box(.7, XF - .08, y0 + k * w + .07, y0 + (k + 1) * w - .07, h, h + .12, "light", .02, top="grey")
    loadports(M, ports, acc)
    lo = min(p[1] for p in ports) - .24; hi = max(p[1] for p in ports) + .24
    if y1 - hi > .42: a, b = hi + .02, min(hi + .44, y1 - .02)
    elif lo - y0 > .42: a, b = max(lo - .44, y0 + .02), lo - .02
    else: a = None
    if a is not None:
        M.box(XF, XF + .06, a, b, 1.2, 1.52, "dark"); M.box(XF + .06, XF + .066, a + .03, b - .03, 1.24, 1.49, "screen")
        M.box(XF, XF + .16, a, b, .98, 1.02, "grey")
    tower(M, XF - .06, y1 - .08, h)
def plinth(M, y0, y1): M.box(XB + .04, XF - .03, y0 + .03, y1 - .03, 0, .1, "black")
def slots(a, b, step):
    n = max(1, int((b - a) / step + .15)); w = (b - a) / n
    return [(a + k * w, a + (k + 1) * w) for k in range(n)]

def t_etch(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, .7, acc, .03, top="grey")
    M.box(-.18, .6, y0 + .12, y1 - .12, .7, 1.12, "steel", .05)                  # транспортная камера
    for a, b in slots(y0 + .1, y1 - .1, .8):
        c = (a + b) / 2
        M.cyl((.2, c, 1.12), .24, .05, "grey", n=16)
        M.box(XB + .04, -.24, c - .32, c + .32, .7, 1.16, "steel", .05)          # технологическая камера
        M.cyl((-.7, c, 1.16), .27, .2, acc, n=16, r2=.24)
        M.box(-.86, -.54, c - .16, c + .16, 1.36, 1.62, "dark", .02)             # согласующее устройство
        M.cyl((-.95, c + .22, 1.16), .035, .7, "steel", n=6)
        M.box(-1.06, -.84, c + .11, c + .33, 1.86, 1.9, "grey")
    for y in (y0, y1 - .05): M.box(XB + .01, XB + .06, y + (.01 if y == y0 else -.01), y + (.06 if y == y0 else .04), .7, 2.0, "light")
    M.box(XB, .62, y0, y0 + .07, 2.0, 2.12, acc, bottom=True); M.box(XB, .62, y1 - .07, y1, 2.0, 2.12, acc, bottom=True)
    M.box(XB, XB + .34, y0 + .07, y1 - .07, 1.94, 2.12, acc, bottom=True)

def t_film(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, .62, acc, .03, top="grey")
    M.box(-.1, .6, y0 + .15, y1 - .15, .62, 1.05, "steel", .05)
    for a, b in slots(y0 + .06, y1 - .06, .86):
        c = (a + b) / 2
        M.cyl((-.42, c, .62), .33, .62, "steel", n=18)
        M.cyl((-.42, c, 1.24), .35, .1, acc, n=18)
        M.cyl((-.42, c, 1.34), .15, .3, "grey", n=10)
        M.cyl((-.42, c, 1.64), .03, .5, "steel", n=6)
    M.box(XB, -.84, y0, y1, .62, 2.12, "white", .03, top=acc)                    # газовый шкаф
    for a, b in slots(y0 + .04, y1 - .04, .55): M.box(XB - .008, XB, a + .03, b - .03, .75, 1.95, "light", bottom=True)
    M.box(-.84, .62, y0 + .05, y0 + .12, 2.02, 2.1, acc, bottom=True); M.box(-.84, .62, y1 - .12, y1 - .05, 2.02, 2.1, acc, bottom=True)

def t_litho(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, 2.24, "white", .05, top="light")
    M.box(XB + .1, .5, y0 + .1, y1 - .1, 2.24, 2.3, acc, .02)
    for a, b in slots(y0 + .16, y1 - .16, 1.1): M.box(-.85, .2, a + .1, b - .1, 2.3, 2.42, "light", .02, top="grey")
    for y, s in ((y0, -1), (y1, 1)):
        lo, hi = sorted((y, y + s * .012))
        M.box(XB + .06, .55, lo, hi, .3, .85, acc); M.box(XB + .25, .3, lo, hi, 1.1, 1.65, "amber")
    M.box(XB - .012, XB, y0 + .06, y1 - .06, .3, .85, acc)
    for a, b in slots(y0 + .06, y1 - .06, .9): M.box(XB - .012, XB, a + .08, b - .08, 1.1, 1.65, "amber")

def t_wet(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, .92, acc, .03)
    M.box(XB + .08, .6, y0 + .03, y1 - .03, .92, 1.62, "glass")
    for a, b in slots(y0 + .03, y1 - .03, .6): M.box(XB + .05, XB + .09, a - .025, a + .025, .92, 1.62, "light")
    M.box(XB, .6, y0, y1, 1.62, 2.02, "white", .04, top="light")
    M.cyl((-.55, y0 + .15, 2.2), .15, y1 - y0 - .3, acc, axis="y", n=12, cap="grey")   # вытяжной коллектор
    for a, b in slots(y0 + .15, y1 - .15, 1.0): M.cyl((-.02, (a + b) / 2, 2.02), .1, .22, "steel", n=10); M.box(-.5, .04, (a + b) / 2 - .06, (a + b) / 2 + .06, 2.18, 2.28, "steel", bottom=True)

def t_furnace(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, 1.3, "white", .03, top="grey")
    M.box(XB - .01, XB, y0 + .06, y1 - .06, .25, 1.15, acc)
    for a, b in slots(y0 + .04, y1 - .04, .9):
        c = (a + b) / 2
        M.cyl((-.42, c, 1.3), .4, .95, "steel", n=20); M.cyl((-.42, c, 1.55), .415, .14, acc, n=20)
        M.cyl((-.42, c, 1.95), .415, .14, acc, n=20)
        M.cyl((-.42, c, 2.25), .4, .14, acc, n=20, r2=.22); M.cyl((-.42, c, 2.39), .07, .22, "grey", n=8)
    for y in (y0, y1 - .06): M.box(XB + .01, XB + .06, y + .005, y + .055, 1.3, 2.44, "light"); M.box(.5, .55, y + .005, y + .055, 1.3, 2.44, "light"); M.box(XB, .56, y, y + .06, 2.44, 2.5, acc, bottom=True)

def t_implant(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, .55, "light", .03, top="grey")
    m = (y0 + y1) / 2
    M.box(XB, -.35, y0 + .02, m + .05, .55, 2.05, acc, .05)                      # высоковольтный терминал
    M.box(XB + .15, -.5, y0 + .2, m - .13, 2.05, 2.17, "grey", .02)
    M.cyl((-.35, y0 + .42, 1.25), .13, .4, "steel", axis="x", n=12)              # ионопровод
    M.cyl((.22, y0 + .22, 1.25), .42, .26, "dark", axis="y", n=18, cap=acc)      # анализирующий магнит
    M.cyl((.22, y0 + .48, 1.25), .12, y1 - y0 - 1.1, "steel", axis="y", n=12)
    M.box(-.25, .58, y1 - .68, y1 - .04, .55, 1.75, "steel", .06)
    M.box(XB, -.35, m + .15, y1 - .02, .55, 1.6, "white", .04, top=acc)

def t_cmp(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc)
    M.box(XB, .6, y0, y1, .1, .85, acc, .03, top="light")
    for a, b in slots(y0 + .08, y1 - .08, .95):
        c = (a + b) / 2
        M.cyl((-.42, c, .85), .4, .07, "dark", n=20)                             # стол с полировальником
        M.cyl((-.28, c + .08, .97), .19, .1, "steel", n=14); M.cyl((-.28, c + .08, 1.07), .05, .75, "steel", n=8)
        M.box(-1.08, -.96, c - .05, c + .05, .85, 1.12, "grey"); M.box(-1.02, -.5, c - .04, c + .04, 1.06, 1.12, "steel", bottom=True)
    for a, b in slots(y0, y1, 1.6): M.box(XB, XB + .06, a, a + .06, .85, 1.8, "white")
    M.box(XB, XB + .06, y1 - .06, y1, .85, 1.8, "white")
    M.box(XB, .62, y0, y1, 1.8, 2.06, "white", .04, bottom=True)
    M.box(XB + .12, .48, y0 + .12, y1 - .12, 2.06, 2.12, acc, .02)

def t_metro(M, y0, y1, P, acc):
    efem(M, y0, y1, P, acc, 1.96)
    M.box(XB, .6, y0, y1, .1, .7, "light", .03, top="dark")
    M.box(XB + .08, .6, y0 + .08, y1 - .08, .7, 1.6, "white", .12, top=acc)
    for y, s in ((y0 + .08, -1), (y1 - .08, 1)):
        lo, hi = sorted((y, y + s * .012)); M.box(-.7, .2, lo, hi, .95, 1.35, "glass")
    M.box(XB + .068, XB + .08, y0 + .3, y1 - .3, .95, 1.35, "glass")
    M.box(XB - .01, XB, y0 + .06, y1 - .06, .22, .58, acc)
    M.cyl((-.35, (y0 + y1) / 2, 1.6), .26, .2, "steel", n=16, r2=.2); M.cyl((-.35, (y0 + y1) / 2, 1.8), .09, .22, "dark", n=10)

def t_stocker(M, y0, y1, P, acc):
    M.box(XB, XF, y0, y1, .1, 3.35, acc, .05, top="light")
    for y, s in ((y0, -1), (y1, 1)):
        lo, hi = sorted((y, y + s * .012))
        for a, b in slots(XB + .1, XF - .1, .75): M.box(a + .05, b - .05, lo, hi, .35, 3.1, "glass")
    for a, b in slots(y0 + .1, y1 - .1, .75):
        M.box(XB - .012, XB, a + .05, b - .05, .35, 3.1, "glass"); M.box(XF, XF + .012, a + .05, b - .05, 1.75, 3.1, "glass")
    for a, b in slots(y0 + .2, y1 - .2, 1.0): M.box(-.75, .75, a + .08, b - .08, 3.35, 3.47, "grey", .03)
    loadports(M, P, acc); tower(M, XF - .08, y1 - .1, 3.35)

def t_gate(M, y0, y1, P, acc, out=False):
    # порт запуска/выпуска: y - направление к пути
    s = 1 if P[0][1] > 0 else -1; c = "green" if not out else "ohtblue"
    for x in (-.98, .9):
        for y in (-.98, .9): M.box(x, x + .08, y, y + .08, 0, 2.0, "dark")
    M.box(-1.0, 1.0, -1.0, 1.0, 2.0, 2.12, c, .03, bottom=True)
    M.box(-.8, .8, *sorted((-.8 * s, 1.26 * s)), .1, .7, "grey", .03); M.box(-.75, .75, *sorted((-.75 * s, 1.24 * s)), .7, .8, "dark")
    for k in range(9): M.cyl((-.6, s * (-.65 + k * .22), .82), .045, 1.2, "steel", axis="x", n=8)
    M.box(-.85, -.78, *sorted((-.8 * s, 1.24 * s)), .8, .92, "yellow"); M.box(.78, .85, *sorted((-.8 * s, 1.24 * s)), .8, .92, "yellow")

def tool_mesh(area, y0, y1, ports):
    M = Mesh(); acc = "area_" + AREA[area]; k = KIND[area]
    if k == "gate": t_gate(M, y0, y1, ports, acc, area == "COMPLETE"); return M
    plinth(M, y0, y1); globals()["t_" + k](M, y0, y1, ports, acc); return M

def place_tools():
    """Местные габариты станков; наложения соседей из исходной планировки разводятся зазором 6 см."""
    T = J["tools"]
    for t in T: t["lo"], t["hi"] = -t["d"] / 2 + .02, t["d"] / 2 - .02
    cols = collections.defaultdict(list)
    for t in T: cols[round(t["x"], 1)].append(t)
    for c in cols.values():
        c.sort(key=lambda t: t["y"])
        for a, b in zip(c, c[1:]):
            A, B = a["y"] + a["hi"], b["y"] + b["lo"]
            if B - A < .06:
                m = (A + B) / 2
                m = max(m, a["y"] + max(p[1] for p in a["ports"]) + .24); m = min(m, b["y"] + min(p[1] for p in b["ports"]) - .24)
                a["hi"], b["lo"] = m - .03 - a["y"], m + .03 - b["y"]
    lib = {}; res = []
    for t in T:
        flip = KIND[t["area"]] != "gate" and t["ports"][0][0] < 0
        s = -1 if flip else 1
        P = sorted((round(p[0] * s, 2), round(p[1] * s, 2)) for p in t["ports"])
        lo, hi = (-t["hi"], -t["lo"]) if flip else (t["lo"], t["hi"])
        key = (t["area"], round(lo * 20) / 20, round(hi * 20) / 20, tuple(P))
        if key not in lib: lib[key] = tool_mesh(key[0], key[1], key[2], P)
        res.append((t, key, flip))
    return lib, res

# ---------------------------------------------------------------- рельсы
def sweep(M, pts, prof, mat, d0=None, d1=None):
    """Протягивает сечение prof [(смещение вправо, z)] вдоль ломаной pts."""
    p = np.array(pts, float); d = np.diff(p, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]
    nrm = np.stack([d[:, 1], -d[:, 0]], 1); N = []
    for i in range(len(p)):
        a = nrm[max(i - 1, 0)]; b = nrm[min(i, len(d) - 1)]
        if i == 0 and d0 is not None: a = b = np.array([d0[1], -d0[0]])          # торец строго поперек прямого участка
        if i == len(p) - 1 and d1 is not None: a = b = np.array([d1[1], -d1[0]])
        m = a + b; m /= np.linalg.norm(m); N.append(m / max(m @ b, .3))
    k = len(prof); v = [(*(p[i] + N[i] * o), z) for i in range(len(p)) for o, z in prof]
    f = [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for i in range(len(p) - 1) for j in range(k)]
    M.add(v, f, mat)
def rect(o, w, z0, z1): return [(o - w / 2, z0), (o - w / 2, z1), (o + w / 2, z1), (o + w / 2, z0)]
RAIL = [(rect(-.17, .06, -.09, 0), "rail"), (rect(.17, .06, -.09, 0), "rail"), (rect(.215, .03, -.075, -.03), "hid")]

def rails():
    n = {k: np.array(v) for k, v in J["nodes"].items()}; M = Mesh(); H = Mesh()
    I = collections.defaultdict(list); O = collections.defaultdict(list); L = [tuple(l) for l in J["links"]]
    for a, b in L: O[a].append(b); I[b].append(a)
    ln = {l: np.linalg.norm(n[l[1]] - n[l[0]]) for l in L}
    tin = collections.defaultdict(list); tout = collections.defaultdict(list)
    for k in n:
        for a in I[k]:
            for b in O[k]:
                u = (n[k] - n[a]) / ln[a, k]; v = (n[b] - n[k]) / ln[k, b]
                th = math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)
                if abs(th) < .02: t = 0
                elif abs(th) > 1.75: continue
                else:
                    # скругление стыка: отход от узла не больше 6 см, чтобы тележка не сходила с рельсов
                    R = .06 / (1 / math.cos(th / 2) - 1); t = min(R * math.tan(abs(th) / 2), .45 * ln[a, k], .45 * ln[k, b])
                    q = 5; c0, c1 = n[k] - u * t, n[k] + v * t
                    pts = [(1 - s) ** 2 * c0 + 2 * s * (1 - s) * n[k] + s * s * c1 for s in np.linspace(0, 1, q)]
                    for pr, m in RAIL: sweep(M, pts, [(o, z - .002) for o, z in pr], m, u, v)   # на 2 мм ниже прямых, чтобы грани не совпадали
                tin[a, k].append(t); tout[k, b].append(t)
    for (a, b) in L:
        u = (n[b] - n[a]) / ln[a, b]; w = np.array([u[1], -u[0]])
        p0 = n[a] + u * min(tout.get((a, b), [0])); p1 = n[b] - u * min(tin.get((a, b), [0]))
        for pr, m in RAIL: sweep(M, [p0, p1], pr, m)
        cnt = max(1, round(ln[a, b] / 2.4))
        for i in range(cnt):                                                     # подвесы
            c = n[a] + u * ln[a, b] * (i + .5) / cnt
            def obox(o0, o1, half, z0, z1, mat):
                q = [c + w * o + u * h for o, h in ((o0, -half), (o1, -half), (o1, half), (o0, half))]
                v = [(*x, z0) for x in q] + [(*x, z1) for x in q]
                f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)]
                H.add(v, f, mat)
            obox(-.27, -.235, .03, -.06, .17, "yoke"); obox(.235, .27, .03, -.06, .17, "yoke")
            obox(-.27, .27, .03, .17, .21, "yoke")
            if i % 2 == 0: obox(-.012, .012, .012, .21, .6, "yoke")
    return M, H

# ---------------------------------------------------------------- пол и разметка
def floor():
    M = Mesh(); M.box(-5, 307, -10, 160, FLOOR - .1, FLOOR, "floor")
    col = collections.defaultdict(list)
    for t in J["tools"]:
        if KIND[t["area"]] == "gate": continue
        s = 1 if t["ports"][0][0] > 0 else -1
        col[round(t["x"] + s * 1.63, 1), s].append((t["y"] - t["d"] / 2, t["y"] + t["d"] / 2))
    for (x, s), ys in col.items():
        ys.sort(); runs = [list(ys[0])]
        for a, b in ys[1:]:
            if a - runs[-1][1] < 4: runs[-1][1] = max(b, runs[-1][1])
            else: runs.append([a, b])
        for a, b in runs:
            xs = sorted((x + s * .45, x + s * .53)); M.box(*xs, a - .3, b + .3, FLOOR, FLOOR + .008, "line")
    return M

# ---------------------------------------------------------------- тележка OHT и контейнер FOUP (z = 0 - верх рельса)
def vehicle():
    M = Mesh(); L = .392
    for x in (-.2, .2):                                                          # ходовые каретки над рельсом
        M.box(x - .1, x + .1, -.1, .1, .02, .12, "dark", .015, bottom=True)
        M.box(x - .035, x + .035, -.035, .035, -.17, .02, "steel")
        for y in (-.19, .15): M.cyl((x, y, .055), .055, .04, "black", axis="y", n=12, cap="grey")
    M.box(-L + .015, L - .015, -.23, .23, -.27, -.15, "oht", .03, bottom=True)
    M.box(-L + .06, L - .06, -.232, .232, -.235, -.2, "ohtblue")
    for s in (-1, 1):                                                            # передний и задний обтекатели
        x = sorted((s * .235, s * L)); M.box(*x, -.235, .235, -.74, -.26, "oht", .035, bottom=True)
        g = sorted((s * L, s * (L + .004))); M.box(*g, -.15, .15, -.5, -.36, "glass", bottom=True)
        M.box(*g, -.15, .15, -.56, -.535, "led" if s > 0 else "red", bottom=True)
        for y in (-.236, .235): M.box(x[0] + .03, x[1] - .03, y, y + .001, -.68, -.6, "ohtblue")
    M.box(-.15, .15, -.15, .15, -.33, -.27, "dark", bottom=True)                 # подъемник и захват
    M.box(-.09, .09, -.09, .09, -.37, -.33, "steel", bottom=True)
    return M
def foup():
    M = Mesh()
    M.box(-.07, .07, -.07, .07, -.4, -.38, "foupdoor", bottom=True); M.box(-.03, .03, -.03, .03, -.42, -.4, "foupdoor")
    M.box(-.2, .2, -.165, .165, -.75, -.42, "foup", .04, bottom=True)
    M.box(-.17, .17, .165, .178, -.72, -.45, "foupdoor", bottom=True)
    for x in (-.215, .2): M.box(x, x + .015, -.08, .08, -.63, -.55, "foupdoor", bottom=True)
    M.box(-.18, .18, -.15, .15, -.765, -.75, "foupdoor", bottom=True)
    return M

# ---------------------------------------------------------------- сборка сцены и экспорт
def coll(name):
    c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c); return c
def obj(name, me, c, loc=(0, 0, 0), rot=0):
    o = bpy.data.objects.new(name, me); o.location = loc; o.rotation_euler = (0, 0, rot); c.objects.link(o); return o
def export(name, M):
    """glb: +Y вверх (стандарт glTF), модификаторы не нужны, одна сетка на файл, грани сгруппированы по материалам."""
    me = to_blender(name, M); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    p = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=p, export_format="GLB", use_selection=True, export_yup=True, export_texcoords=False,
                              export_animations=False, export_skins=False, export_morph=False, export_cameras=False, export_lights=False)
    tri = sum(len(f) - 2 for f in M.f); print("EXPORT %-18s %8d треуг. %6.1f МБ" % (name, tri, os.path.getsize(p) / 1e6))
    bpy.data.objects.remove(o); return me

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene; s.unit_settings.system = "METRIC"
    lib, placed = place_tools()
    R, H = rails(); rail_me = export("rails", R); hang_me = export("hangers", H); floor_me = export("floor", floor())
    veh_me = export("oht_vehicle", vehicle()); foup_me = export("foup", foup())
    groups = collections.defaultdict(Mesh); names = {"etch": "tools_etch", "litho": "tools_litho", "film": "tools_film", "wet": "tools_wet",
        "metro": "tools_metrology", "furnace": "tools_diffusion", "implant": "tools_implant", "cmp": "tools_cmp", "stocker": "tools_stocker", "gate": "tools_ports"}
    for t, key, flip in placed:
        A = lib[key]; G = groups[KIND[t["area"]]]; q = -1 if flip else 1
        off = len(G.v); G.v += [(x * q + t["x"], y * q + t["y"], z + FLOOR) for x, y, z in A.v]
        G.f += [tuple(i + off for i in f) for f in A.f]; G.m += A.m; G.s += A.s
    for k, G in groups.items(): export(names[k], G)
    # .blend: станки - связанные копии одного образца, чтобы правка образца меняла все такие станки
    cr, cf, ct, cv = coll("Рельсы"), coll("Пол"), coll("Станки"), coll("Тележка")
    obj("rails", rail_me, cr); obj("hangers", hang_me, cr); obj("floor", floor_me, cf)
    ml = {k: to_blender("tool_%s_%.2f" % (k[0], k[2] - k[1]), M) for k, M in lib.items()}
    sub = {}
    for t, key, flip in placed:
        if t["area"] not in sub:
            sub[t["area"]] = bpy.data.collections.new(t["area"]); ct.children.link(sub[t["area"]])
        obj(t["id"], ml[key], sub[t["area"]], (t["x"], t["y"], FLOOR), math.pi if flip else 0)
    ex = J["nodes"]; a, b = J["links"][0]
    v = obj("oht_vehicle", veh_me, cv, (*ex[a], 0), math.atan2(ex[b][1] - ex[a][1], ex[b][0] - ex[a][0])); f = obj("foup", foup_me, cv); f.parent = v
    print("Образцов станков:", len(lib), "станков:", len(placed))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "fab3d.blend"), compress=True)

if __name__ == "__main__":
    main()
