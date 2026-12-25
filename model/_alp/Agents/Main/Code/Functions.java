Level createFab()
{/*ALCODESTART::1796800000103*/
double PX = 10;
Network net = new Network(this, "fabNetwork");
nodeIdx = new HashMap<>();
zcuPath = new HashMap<>();
zcuReset = new HashMap<>();
zcuBusy = new HashMap<>();
zcuExit = new HashMap<>();
zcuOut = new HashMap<>();
Map<PointNode, String> stopZone = new HashMap<>();      // стоп-узел -> его зона ZCU

for (Tuple r : selectFrom(nodes).list()) {
    PointNode n = new PointNode();
    n.setRadius(0.3 * PX);
    n.setPos(r.get(nodes.x_m) * PX, (150 - r.get(nodes.y_m)) * PX);
    nodeById.put(r.get(nodes.node), n);
    nodeIdx.put(n, nodeIdx.size());
    if ("STOP".equals(r.get(nodes.zcu_type))) stopZone.put(n, r.get(nodes.zcu));
    if ("RESET".equals(r.get(nodes.zcu_type))) zcuReset.put(n, r.get(nodes.zcu));
    net.addAll(n);
}

List<Path> allPaths = new ArrayList<>();
List<int[]> edges = new ArrayList<>();
for (Tuple r : selectFrom(links).list()) {
    PointNode a = nodeById.get(r.get(links.from_node));
    PointNode b = nodeById.get(r.get(links.to_node));
    Path p = new Path();
    p.setBidirectional(false);
    p.addSegment(new MarkupSegmentLine(a.getX(), a.getY(), 0, b.getX(), b.getY(), 0));
    p.setSource(a);
    p.setTarget(b);
    p.setLimitSpeed(true);
    p.setMaxSpeed(r.get(links.max_speed_mps).doubleValue(), MPS);
    net.addAll(p);
    allPaths.add(p);
    if (stopZone.containsKey(a)) zcuPath.put(p, stopZone.get(a));
    zcuOut.put(a, p);
    edges.add(new int[] { nodeIdx.get(a), nodeIdx.get(b) });
}
for (Path p : zcuPath.keySet()) {                       // на какой узел RESET выводит путь от стоп-узла
    Node t = (Node) p.getTarget();
    if (!zcuReset.containsKey(t)) t = (Node) zcuOut.get(t).getTarget();   // путь через узел NONE
    zcuExit.put(p, t);
}
// в одиночных прогонах рельсы в 3D рисует объект 3d/rails.glb, линии сети остаются только на 2D-виде
Level lvl = new Level(this, "fabLevel",
    getExperiment() instanceof ExperimentSimulation ? SHAPE_DRAW_2D : SHAPE_DRAW_2D3D, 0);
lvl.add(net);
lvl.initialize();

double total = 0;
for (Path p : allPaths) total += p.length() / PX;
int[] deg = new int[nodeIdx.size()];
for (int[] e : edges) deg[e[0]]++;
adjTo = new int[deg.length][];
adjLen = new double[deg.length][];
for (int k = 0; k < deg.length; k++) { adjTo[k] = new int[deg[k]]; adjLen[k] = new double[deg[k]]; deg[k] = 0; }
for (int k = 0; k < edges.size(); k++) {
    int[] e = edges.get(k);
    adjTo[e[0]][deg[e[0]]] = e[1];
    adjLen[e[0]][deg[e[0]]++] = allPaths.get(k).length() / PX;
}
report("Сеть: узлов " + nodeById.size() + ", путей " + allPaths.size() + ", длина " + Math.round(total) + " м");
initData();
return lvl;
/*ALCODEEND*/}

double initData()
{/*ALCODESTART::1796800000221*/
nodesByGroup = new HashMap<>();
for (Tuple r : selectFrom(eqp_ports).list())
    nodesByGroup.computeIfAbsent(r.get(eqp_ports.tool_group), k -> new ArrayList<>())
                .add(nodeById.get(r.get(eqp_ports.node)));
for (Tuple r : selectFrom(entry_exit_ports).list())
    nodesByGroup.computeIfAbsent(r.get(entry_exit_ports.type), k -> new ArrayList<>())
                .add(nodeById.get(r.get(entry_exit_ports.node)));

flowFrom = new ArrayList<>();
flowTo = new ArrayList<>();
flowCum = new ArrayList<>();
totalRate = 0;
for (Tuple r : selectFrom(flows).list()) {
    totalRate += r.get(flows.lots_per_hour);
    flowFrom.add(r.get(flows.from_tool_group));
    flowTo.add(r.get(flows.to_tool_group));
    flowCum.add(totalRate);
}

Map<String, String> linkTo = new HashMap<>();
Map<String, String> nextNode = new HashMap<>();
for (Tuple r : selectFrom(links).list()) {
    linkTo.put(r.get(links.link), r.get(links.to_node));
    nextNode.putIfAbsent(r.get(links.from_node), r.get(links.to_node));
}
homes = new ArrayList<>();
Set<String> used = new HashSet<>();
for (Tuple r : selectFrom(vehicles).list()) {
    String n = linkTo.get(r.get(vehicles.link));
    while (used.contains(n)) n = nextNode.get(n);
    used.add(n);
    homes.add(nodeById.get(n));
}
if (nOHT > homes.size())
    error("nOHT = " + nOHT + ": базовых узлов в SMAT2022 только " + homes.size());
if (nOHT < homes.size()) {
    List<PointNode> sel = new ArrayList<>();
    for (int i = 0; i < nOHT; i++) sel.add(homes.get((int) Math.floor((double) i * homes.size() / nOHT)));
    homes = sel;
}
bayOfNode = new HashMap<>();
for (Tuple r : selectFrom(eqp_ports).list())
    bayOfNode.put(nodeById.get(r.get(eqp_ports.node)), r.get(eqp_ports.bay));
bufNodesByBay = new HashMap<>();
for (Tuple r : selectFrom(track_buffers).list())
    bufNodesByBay.computeIfAbsent(r.get(track_buffers.bay), k -> new ArrayList<>())
                 .add(nodeById.get(r.get(track_buffers.node)));
nodeBay = new HashMap<>();
for (Tuple r : selectFrom(links).list())
    nodeBay.putIfAbsent(nodeById.get(r.get(links.from_node)), r.get(links.bay));
for (Tuple r : selectFrom(track_buffers).list())
    nodeBay.put(nodeById.get(r.get(track_buffers.node)), r.get(track_buffers.bay));
for (Tuple r : selectFrom(eqp_ports).list())
    nodeBay.put(nodeById.get(r.get(eqp_ports.node)), r.get(eqp_ports.bay));
nodeName = new HashMap<>();
for (Map.Entry<String, PointNode> e : nodeById.entrySet()) nodeName.put(e.getValue(), e.getKey());
stopNodes = new HashSet<>();
for (Tuple r : selectFrom(nodes).list())
    if ("STOP".equals(r.get(nodes.zcu_type))) stopNodes.add(nodeById.get(r.get(nodes.node)));
report("Заявки: " + flowFrom.size() + " направлений, " + Math.round(totalRate)
        + " партий в час; базовых узлов " + homes.size());
/*ALCODEEND*/}

double pickPair()
{/*ALCODESTART::1796800000222*/
double u = uniform(0, totalRate);
int i = 0;
while (i < flowCum.size() - 1 && flowCum.get(i) < u) i++;
List<PointNode> from = nodesByGroup.get(flowFrom.get(i));
List<PointNode> to = nodesByGroup.get(flowTo.get(i));
nextFrom = from.get(uniform_discr(0, from.size() - 1));
if (toolRule == 0) {
    nextTo = to.get(uniform_discr(0, to.size() - 1));
    for (int k = 0; k < 10 && nextTo == nextFrom; k++)
        nextTo = to.get(uniform_discr(0, to.size() - 1));
} else
    nextTo = chooseTool(nextFrom, to);
// учет загрузки: назначения на узел, затухающие с постоянной 1 ч
double[] ld = toolLoad.computeIfAbsent(nextTo, k -> new double[2]);
ld[0] = ld[0] * Math.exp(-(time() - ld[1]) / 3600) + 1;
ld[1] = time();
/*ALCODEEND*/}

double initLot(Lot l)
{/*ALCODESTART::1796800000223*/
l.fromNode = nextFrom;
l.curNode = nextFrom;
l.tCreated = time();
String bay = bayOfNode.get(nextTo);
List<PointNode> bufs = bay == null ? null : bufNodesByBay.get(bay);   // у точки выпуска COMPLETE отсека нет
if (bufs != null && !bufs.isEmpty() && randomTrue((1 - t2t) / (1 + t2t))) {
    l.toNode = chooseBuffer(nextTo, bufs);
    l.finalNode = nextTo;
    l.legType = 1;      // оборудование -> буфер
} else {
    l.toNode = nextTo;
    l.finalNode = null;
    l.legType = 0;      // прямой рейс
}
/*ALCODEEND*/}

double report(String s)
{/*ALCODESTART::1796800000225*/
if (!writeJournal) return;
if (!s.startsWith("===") && !s.startsWith("Сеть") && !s.startsWith("Заявки"))
    s = "[" + nOHT + " OHT, режим ZCU " + zcuMode + ", правило " + toolRule + ", буфер " + bufferNear + "] " + s;
traceln(s);
try (java.io.Writer w = new java.io.OutputStreamWriter(
        new java.io.FileOutputStream("run_log.txt", true), java.nio.charset.StandardCharsets.UTF_8)) {
    w.write(s + System.lineSeparator());
} catch (Exception e) {
    traceln("Не удалось записать run_log.txt: " + e);
}
/*ALCODEEND*/}

double logMove(Lot l)
{/*ALCODESTART::1796800000311*/
PointNode from = l.curNode;
l.curNode = l.toNode;                  // следующий рейс партии начнется отсюда
if (l.tReq < warmup) return;
nMoves++;
if (l.legType == 0) nT2T++;
sumMove += time() - l.tReq;            // от заявки на рейс до конца выгрузки
sumWaitMove += l.tLoaded - l.tReq;     // ожидание тележки, порожний пробег, подъем FOUP
sumLoadedMove += time() - l.tLoaded;   // движение с грузом и опускание FOUP
sumWaitVeh += l.tSeized - l.tReq;      // ожидание свободной тележки (очередь заявок)
sumBusy += time() - l.tSeized;         // тележка занята рейсом: порожний пробег, подъем, движение, опускание
sumEmptyDist += l.d1 - l.d0;           // порожний пробег до места погрузки, м
sumLoadedDist += l.d2 - l.d1;          // пробег с грузом, м
moveTimes.add(time() - l.tReq);
if (movesOut != null)                  // журнал рейсов moves.csv
    movesOut.println(String.format(Locale.US, "%.2f;%.2f;%.2f;%d;%s;%s;%s;%s",
        l.tReq, l.tLoaded, time(), l.legType, nodeBay.get(from), nodeBay.get(l.toNode),
        nodeName.get(from), nodeName.get(l.toNode)));
if (nMoves % 2000 == 0)
    report(String.format("%.2f ч модели, %.0f с реального: рейсов %d (%.0f в час), прямых %.0f %%; "
        + "рейс %.1f с, до погрузки %.1f с, с грузом %.1f с",
        time() / 3600, (System.currentTimeMillis() - wallStart) / 1000.0, nMoves,
        nMoves / ((time() - warmup) / 3600), 100.0 * nT2T / nMoves,
        sumMove / nMoves, sumWaitMove / nMoves, sumLoadedMove / nMoves));
/*ALCODEEND*/}

double leaveBuffer(Lot l)
{/*ALCODESTART::1796800000312*/
l.toNode = l.finalNode;
l.finalNode = null;
l.legType = 2;
/*ALCODEEND*/}

double saveSummary(String file)
{/*ALCODESTART::1796800000631*/
double T = time() - warmup;                    // период сбора статистики, с
int n = Math.max(nMoves, 1);
List<Double> mt = new ArrayList<>(moveTimes);
Collections.sort(mt);
double p95 = mt.isEmpty() ? Double.NaN : mt.get((int) Math.max(0, Math.ceil(0.95 * mt.size()) - 1));
double busy = sumBusy / T;                     // среднее число тележек, занятых рейсами (закон Литтла)
String header = "finished;n_oht;zcu_stop;tool_rule;hoist_s;t2t;buffer_dwell_s;warmup_s;period_h;"
    + "moves;moves_per_h;t2t_share;move_mean_s;move_p95_s;wait_vehicle_s;to_load_s;loaded_s;"
    + "busy_vehicles;util_moves;util_fleet;empty_m;loaded_m;loaded_dist_share;"
    + "waiting_end;in_move_end;wall_s;flow_mult;zcu_pass;zcu_overlap;zcu_wait_n;zcu_wait_mean_s;buffer_near";
String row = String.format(Locale.US,
    "%s;%d;%d;%d;%.1f;%.2f;%.0f;%.0f;%.2f;%d;%.1f;%.4f;%.2f;%.2f;%.2f;%.2f;%.2f;%.2f;%.4f;%.4f;%.1f;%.1f;%.4f;%d;%d;%.0f;%.2f;%d;%d;%d;%.2f;%d",
    new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(new java.util.Date()),
    nOHT, zcuMode, toolRule, hoistTime, t2t, bufferDwellMean, warmup, T / 3600,
    nMoves, nMoves / (T / 3600), (double) nT2T / n,
    sumMove / n, p95, sumWaitVeh / n, sumWaitMove / n, sumLoadedMove / n,
    busy, busy / nOHT, oht.utilization(),
    sumEmptyDist / n, sumLoadedDist / n, sumLoadedDist / Math.max(sumEmptyDist + sumLoadedDist, 1e-9),
    nWaiting, nInMove, (System.currentTimeMillis() - wallStart) / 1000.0, flowMult,
    nZcuPass, nZcuOverlap, nZcuWait, sumZcuWait / Math.max(nZcuWait, 1), bufferNear);
synchronized (Main.class) {
    java.io.File f = new java.io.File(file);
    boolean fresh = !f.exists() || f.length() == 0;
    try (java.io.Writer w = new java.io.OutputStreamWriter(
            new java.io.FileOutputStream(f, true), java.nio.charset.StandardCharsets.UTF_8)) {
        if (fresh) w.write(header + System.lineSeparator());
        w.write(row + System.lineSeparator());
    } catch (Exception e) {
        traceln("Не удалось записать " + file + ": " + e);
    }
}
traceln(row);
/*ALCODEEND*/}

double[] distFrom(PointNode s)
{/*ALCODESTART::1796800000731*/
double[] d = distCache.get(s);
if (d != null) return d;
d = new double[adjTo.length];
Arrays.fill(d, Double.POSITIVE_INFINITY);
int src = nodeIdx.get(s);
d[src] = 0;
PriorityQueue<double[]> q = new PriorityQueue<>((x, y) -> Double.compare(x[0], y[0]));
q.add(new double[] { 0, src });
while (!q.isEmpty()) {
    double[] top = q.poll();
    int v = (int) top[1];
    if (top[0] > d[v]) continue;
    for (int k = 0; k < adjTo[v].length; k++) {
        int w = adjTo[v][k];
        double nd = d[v] + adjLen[v][k];
        if (nd < d[w]) { d[w] = nd; q.add(new double[] { nd, w }); }
    }
}
distCache.put(s, d);
return d;
/*ALCODEEND*/}

PointNode chooseTool(PointNode from,List<PointNode> to)
{/*ALCODESTART::1796800000732*/
List<PointNode> cand = new ArrayList<>();
for (PointNode n : to) if (n != from && !cand.contains(n)) cand.add(n);
if (cand.isEmpty()) cand.add(to.get(0));
PointNode best = null;
if (toolRule == 1) {
    double[] d = distFrom(from);
    double bestD = Double.POSITIVE_INFINITY;
    for (PointNode n : cand) {
        double x = d[nodeIdx.get(n)];
        if (x < bestD) { bestD = x; best = n; }
    }
    if (best == null) best = cand.get(uniform_discr(0, cand.size() - 1));   // недостижим ни один
} else {
    double bestL = Double.POSITIVE_INFINITY;
    int ties = 0;
    for (PointNode n : cand) {
        double[] v = toolLoad.get(n);
        double x = (v == null ? 0 : v[0] * Math.exp(-(time() - v[1]) / 3600)) / Collections.frequency(to, n);
        if (x < bestL - 1e-9) { bestL = x; best = n; ties = 1; }
        else if (Math.abs(x - bestL) <= 1e-9 && randomTrue(1.0 / ++ties)) best = n;
    }
}
return best;
/*ALCODEEND*/}

double build3D()
{/*ALCODESTART::1796800000811*/
double PX = 10;
double FLOOR = -4.0 * PX;                                 // пол на 4 м ниже рельсов
// 3D-объекты (Blender, папка 3d): только в одиночных прогонах, серии их не загружают; прямоугольники ниже - 2D-вид
boolean models3D = getExperiment() instanceof ExperimentSimulation;
ShapeDrawMode boxMode = models3D ? SHAPE_DRAW_2D : SHAPE_DRAW_2D3D;
if (models3D)
    for (String f : new String[] { "floor", "rails", "hangers", "tools_etch", "tools_litho", "tools_film", "tools_wet",
            "tools_metrology", "tools_diffusion", "tools_implant", "tools_cmp", "tools_stocker", "tools_ports" })
        presentation.add(new Shape3DObject(this, SHAPE_DRAW_3D, true, 0, 150 * PX, 0, Math.PI / 2, 1, true,
            "/ohtser/", "3d/" + f + ".glb", Shape3DObject.YZX_AXIS_ORDER, 0, -160 * PX, 312 * PX, 170 * PX));
Map<String, Color> areaColor = new HashMap<>();
areaColor.put("Dry_Etch", new Color(235, 104, 52));      // сухое травление
areaColor.put("Litho", new Color(42, 120, 214));         // литография
areaColor.put("TF", new Color(98, 80, 214));             // осаждение пленок
areaColor.put("Dielectric", new Color(98, 80, 214));     // осаждение пленок (диэлектрики)
areaColor.put("Wet_Etch", new Color(0, 131, 0));         // жидкостное травление
areaColor.put("Litho_Met", new Color(27, 175, 122));     // метрология
areaColor.put("Def_Met", new Color(27, 175, 122));
areaColor.put("TF_Met", new Color(27, 175, 122));
areaColor.put("Diffusion", new Color(237, 161, 0));      // диффузия
areaColor.put("Implant", new Color(232, 123, 164));      // имплантация
areaColor.put("Planar", new Color(227, 73, 72));         // планаризация (ХМП)
Map<String, String> areaOf = new HashMap<>();
for (Tuple r : selectFrom(toolgroups).list())
    areaOf.put(r.get(toolgroups.toolgroup), r.get(toolgroups.area));
presentation.add(new ShapeRectangle(boxMode, true, -5 * PX, -10 * PX, FLOOR - 1, 0,
    null, new Color(226, 226, 222), 312 * PX, 170 * PX, 1, 0, LINE_STYLE_SOLID));
for (Tuple r : selectFrom(equipment).list()) {
    String g = r.get(equipment.tool_group);
    double w = r.get(equipment.w_m), d = r.get(equipment.d_m), h;
    Color c;
    if ("STOCKER".equals(g)) { h = 3.5; c = new Color(107, 122, 143); }        // стокер
    else if ("COMMIT".equals(g) || "COMPLETE".equals(g)) { h = 1.5; c = new Color(20, 20, 20); }  // запуск/выпуск
    else { h = 2.4; c = areaColor.getOrDefault(areaOf.get(g), new Color(170, 190, 214)); }  // станок по участку
    presentation.add(new ShapeRectangle(boxMode, true,
        (r.get(equipment.x_m) - w / 2) * PX, (150 - r.get(equipment.y_m) - d / 2) * PX, FLOOR, 0,
        null, c, w * PX, d * PX, h * PX, 0, LINE_STYLE_SOLID));
}
/*ALCODEEND*/}

boolean zcuCanPass(OhtVehicle u,Path p)
{/*ALCODESTART::1797800000021*/
// режим 2: можно ли тележке выехать со стоп-узла на перекресток
if (zcuMode != 2) return true;
String z = zcuPath.get(p);
if (z == null) return true;                              // путь начинается не со стоп-узла
Set<OhtVehicle> s = zcuBusy.get(z);
boolean free = s == null || s.isEmpty() || (s.size() == 1 && s.contains(u));   // в зоне нет другой тележки
if (free && zcuExitClear(u, zcuExit.get(p))) return true;
if (u.zcuWaitFrom == 0) u.zcuWaitFrom = time();          // ждать у стоп-узла
return false;
/*ALCODEEND*/}

double zcuEnter(OhtVehicle u,Path p)
{/*ALCODESTART::1797800000022*/
// тележка выехала со стоп-узла: зона ZCU занята до узла RESET (учет ведется во всех режимах)
String z = zcuPath.get(p);
if (z == null) return;
zcuLeave(u);
Set<OhtVehicle> s = zcuBusy.computeIfAbsent(z, k -> new HashSet<>());
if (time() >= warmup) {
    nZcuPass++;
    if (!s.isEmpty()) nZcuOverlap++;                     // в зоне уже была другая тележка
    if (u.zcuWaitFrom > 0) { nZcuWait++; sumZcuWait += time() - u.zcuWaitFrom; }
}
u.zcuWaitFrom = 0;
s.add(u);
u.zcuZone = z;
// внутри зоны разъезд обеспечивает ZCU: ждущие у соседнего стоп-узла (до него около 1 м) не помеха
if (zcuMode == 2) u.ignoreCollisions(true);
/*ALCODEEND*/}

double zcuLeave(OhtVehicle u)
{/*ALCODESTART::1797800000023*/
if (u.zcuZone == null) return;
zcuBusy.get(u.zcuZone).remove(u);
u.zcuZone = null;
if (zcuMode == 2) u.ignoreCollisions(false);
/*ALCODEEND*/}

boolean zcuExitClear(OhtVehicle u,Node reset)
{/*ALCODESTART::1797800000024*/
// есть ли место за перекрестком: на узле RESET и на 0,95 м за ним (длина тележки 0,784 м + зазор 0,125 м)
// свободные тележки библиотека помехой не считает, поэтому и здесь они не учитываются
for (Agent a : reset.getTransporters())
    if (a != u && ((OhtVehicle) a).getState() != TransporterState.IDLE) return false;
PointNode r = (PointNode) reset;
for (Agent a : zcuOut.get(reset).getTransporters())
    if (a != u && ((OhtVehicle) a).getState() != TransporterState.IDLE
            && Math.hypot(a.getX() - r.getX(), a.getY() - r.getY()) < 9.5) return false;   // 10 пикселей = 1 м
return true;
/*ALCODEEND*/}

PointNode chooseBuffer(PointNode tool,List<PointNode> bufs)
{/*ALCODESTART::1797800000054*/
// 0 - случайный буфер отсека; n > 0 - случайный из n ближайших к станку по длине пути буфер -> станок
if (bufferNear <= 0) return bufs.get(uniform_discr(0, bufs.size() - 1));
List<PointNode> near = bufNear.get(tool);
if (near == null) {
    near = new ArrayList<>(new LinkedHashSet<>(bufs));
    int t = nodeIdx.get(tool);
    near.sort((a, b) -> Double.compare(distFrom(a)[t], distFrom(b)[t]));
    bufNear.put(tool, near);
}
return near.get(uniform_discr(0, Math.min(bufferNear, near.size()) - 1));
/*ALCODEEND*/}

