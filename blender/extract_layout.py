"""Готовит layout.json (узлы, пути, станки и порты) для build_fab3d.py из входных таблиц модели.
Запуск из папки blender: python extract_layout.py ../model/входные_данные_LVHM_E.xlsx"""
import openpyxl,math,collections,json,sys
wb=openpyxl.load_workbook(sys.argv[1],read_only=True,data_only=True)
D={ws.title:list(ws.iter_rows(values_only=True)) for ws in wb}
n={r[0]:[round(r[1],4),round(r[2],4)] for r in D['nodes'][1:]}
L={r[0]:r for r in D['links'][1:]}
def pos(l,o):
    a,b=n[L[l][2]],n[L[l][3]];t=o/math.dist(a,b);return a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
P=collections.defaultdict(list)
for r in D['eqp_ports'][1:]:P[r[1]].append(pos(r[4],r[5]))
for r in D['stocker_ports'][1:]:P[r[1]].append(pos(r[3],r[4]))
for r in D['entry_exit_ports'][1:]:P[r[0].replace('_Port','')].append(pos(r[2],r[3]))
ar={r[1]:r[0] for r in D['toolgroups'][1:]}
json.dump(dict(nodes=n,links=[[r[2],r[3]] for r in L.values()],
 tools=[dict(id=r[0],area=ar.get(r[1],r[1]),x=round(r[3],4),y=round(r[4],4),w=round(r[5],4),d=round(r[6],4),
   ports=[[round(a-r[3],3),round(b-r[4],3)] for a,b in P[r[0]]]) for r in D['equipment'][1:]]),open('layout.json','w'))
