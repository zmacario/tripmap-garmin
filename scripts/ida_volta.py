#!/usr/bin/env python3
"""Ida e volta de carro: da partida (casa ou `partida:` do roteiro.yaml) até o início da trilha.

Uso: ida_volta.py DIR_ROTEIRO WORK ENTRADA.osm.pbf CASA.env [CNES.osm]
     ida_volta.py --acesso DIR_ROTEIRO WORK ENTRADA.osm.pbf CASA.env   -> só até onde o carro chega (bin/tripmap access)
Grava saida/<nome>_ida_volta.gpx (trajeto + CASA + postos, hospitais e polícia ao longo da via) e
WORK/ida_volta.json (resumo para a ficha). A volta é o mesmo trajeto ao contrário.
Roteamento offline: grafo das vias de carro do OSM e menor caminho por tempo (scipy). Nada sai do Mac.
Privacidade: as coordenadas da partida nunca vão para o console nem para o relatório.
Saída 3 = sem coordenadas de partida.
"""
import json, math, re, subprocess, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import acesso  # noqa: E402
import saude  # noqa: E402
import atribuicao  # noqa: E402
import i18n  # noqa: E402
import trip  # noqa: E402
T = i18n.t   # "t" aqui são as tags do OSM ou o tempo
FUSAO = __import__("os").environ.get("CNES_FUSAO", "1") != "0"

VIAS = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
        "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link", "service", "track"]
VELOCIDADE = {"motorway": 100, "trunk": 80, "primary": 65, "secondary": 55, "tertiary": 45, "unclassified": 35,
              "residential": 25, "living_street": 10, "service": 15, "track": 12}
SO_NAS_PONTAS = {"service", "track"}   # só perto da partida e do destino
TRAVESSIA_KM = 2.0    # fim da trilha a mais disso do início: volta sai do fim (travessia)
# percurso: do trip.yaml (trip.py traduz route: out-and-back/traverse/loop). Sem o campo, a distância decide e avisa.
PERCURSO_VOLTA_IGUAL = {"ida-e-volta", "circuito"}
PERCURSO_TRAVESSIA = {"travessia"}
PONTAS_KM = 3.0
SEM_ASFALTO = {"unpaved", "dirt", "gravel", "ground", "earth", "sand", "mud", "grass", "fine_gravel", "compacted"}
MARGEM_KM = 15
MARGENS_KM = (15, 60, 150)   # sem caminho no recorte, tenta de novo com mais folga (estrada que dá a volta, fronteira)
MAX_PONTOS = 5000
A_PE_AVISO_KM = 0.15      # sem car_stop: caminhada entre a via de carro e a trilha que já merece aviso
SEM_COORD_KM = 10         # obstáculo a menos disso da casa sai sem coordenadas (a casa nunca é mostrada)
MAX_AVISOS_OBST = 4


def ler_env(arq):
    return trip.ler_env(arq)


def km_entre(lon1, lat1, lon2, lat2):
    la1, lo1, la2, lo2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(min(1, h)))


def velocidade(p):
    hw = p.get("highway", "")
    v = VELOCIDADE.get(hw.replace("_link", ""), 30) * (0.7 if hw.endswith("_link") else 1)
    m = re.match(r"\s*(\d+)", str(p.get("maxspeed", "")))
    if m and 5 <= int(m.group(1)) <= 130:
        v = int(m.group(1)) * 0.85
    if p.get("surface") in SEM_ASFALTO or hw == "track":
        v *= 0.6
    return max(v, 5)


def sentido(p):
    o = str(p.get("oneway", "")).lower()
    if o in ("yes", "true", "1") or p.get("junction") in ("roundabout", "circular"):
        return 1
    if o == "-1":
        return -1
    return 0


def osmium(*args):
    subprocess.run(["osmium", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def geojsonseq(arq):
    with open(arq, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().lstrip("\x1e")
            if linha:
                yield json.loads(linha)


def texto_obstaculo(o, chave="iv.obstacle", **mais):
    """Uma linha sobre um obstáculo: o que é, em que km da estrada, quanto falta e onde."""
    onde = f" ({o['lat']:.5f}, {o['lon']:.5f})" if o.get("lat") is not None else ""
    return T(chave, what=T("iv.obst." + o["tipo"]) + (f" ({o['nome']})" if o["nome"] else ""),
             km=f"{o['km']:.1f}", left=f"{o['faltam_km']:.1f}", **mais) + onde


def avisos_de(obst, desvio, volta=False, so_desvio=False):
    """Avisos do relatório: os obstáculos sérios mais perto da trilha, os portões sem informação num só, e o desvio."""
    chave = "iv.obstacle_back" if volta else "iv.obstacle"
    if so_desvio:
        obst = []
    graves = [o for o in obst if o["tipo"] in acesso.GRAVES or o["tipo"] == "rough"]
    graves.sort(key=lambda o: (o["tipo"] == "rough", o["km"] if volta else o["faltam_km"]))
    # Um portão e a via que começa nele, do mesmo tipo, dão a mesma linha: ela sai uma vez só
    textos = list(dict.fromkeys(texto_obstaculo(o, chave) for o in graves))
    out = textos[:MAX_AVISOS_OBST]
    if len(textos) > MAX_AVISOS_OBST:
        out.append(T("iv.more_obstacles", n=len(textos) - MAX_AVISOS_OBST))
    portoes = [o for o in obst if o["tipo"] == "gate"]
    if portoes:
        q = (min if volta else max)(portoes, key=lambda o: o["km"])
        out.append(texto_obstaculo(q, "iv.gates_back" if volta else "iv.gates", n=len(portoes)))
    if desvio:
        out.append(T("iv.detour_back" if volta else "iv.detour", km=f"{desvio['km_a_mais']:.1f}", min=desvio["min_a_mais"],
                     what="; ".join(dict.fromkeys(
                         T("iv.obst." + o["tipo"]) + (f" ({o['lat']:.5f}, {o['lon']:.5f})" if o["lat"] is not None else "")
                         for o in desvio["evita"][:3]))))
    return out


def cidade_proxima(r, work, entrada):
    """A cidade do OSM mais próxima do começo da trilha (a mais de 3 km; na falta, um povoado), como partida provisória."""
    q = r.get("carro_ate") or r["pontos"][0]
    regiao = work / "regiao.osm.pbf"
    osmium("tags-filter", "--overwrite", "-o", str(work / "cidades.osm.pbf"), str(regiao if regiao.exists() else entrada),
           "n/place=city,town,village")
    osmium("export", "--overwrite", "-f", "geojsonseq", "-o", str(work / "cidades.geojsonseq"), str(work / "cidades.osm.pbf"))
    cands = []
    for f in geojsonseq(work / "cidades.geojsonseq"):
        p, (x, y) = f["properties"], f["geometry"]["coordinates"][:2]
        km = km_entre(float(q["lon"]), float(q["lat"]), x, y)
        if p.get("name") and km > 3:
            cands.append((p["place"] == "village", km, {"nome": p["name"], "lat": y, "lon": x, "casa": False}))
    return min(cands, key=lambda c: c[:2])[2] if cands else None


def main(d, work, entrada, casa_env, cnes=None, margem=MARGENS_KM[0], so_acesso=False):
    t0 = time.time()
    aviso_percurso = []
    d, work = Path(d), Path(work)
    r = trip.ler(d)
    nome = r["nome_curto"]
    # Partida
    if r.get("partida"):
        p0 = r["partida"]; partida = {"nome": p0.get("nome", T("iv.start_name")), "lat": float(p0["lat"]), "lon": float(p0["lon"]), "casa": False}
    else:
        env = ler_env(casa_env)
        sem_casa = not (env.get("CASA_LAT") and env.get("CASA_LON"))
        if sem_casa and so_acesso:      # para conferir a chegada basta partir da cidade mais próxima da trilha
            partida_prov = cidade_proxima(r, work, entrada)
        if sem_casa and not (so_acesso and partida_prov):
            print(T("warn") + T("iv.no_start", file=Path(casa_env).name), file=sys.stderr)
            sys.exit(3)
        partida = partida_prov if sem_casa else \
            {"nome": T("iv.home_name"), "lat": float(env["CASA_LAT"]), "lon": float(env["CASA_LON"]), "casa": True}
        if sem_casa and margem == MARGENS_KM[0]:
            print(T("iv.access_from_town", name=partida["nome"], file=Path(casa_env).name))
    # Destino: início da trilha; num roteiro sem trilha (ex.: viagem de carro), o primeiro ponto do roteiro
    arq_trac = work / "tracado.geojson"
    if arq_trac.exists():
        trac = json.loads(arq_trac.read_text(encoding="utf-8"))["geometry"]
        c0 = trac["coordinates"][0] if trac["type"] == "LineString" else trac["coordinates"][0][0]
    else:
        c0 = (float(r["pontos"][0]["lon"]), float(r["pontos"][0]["lat"]))
    destino = {"nome": r["pontos"][0]["nome"], "lon": c0[0], "lat": c0[1]}
    carro_ate, carro_fim = r.get("carro_ate"), r.get("carro_fim")   # onde o usuário disse que o carro fica
    if carro_ate:
        destino = {"nome": carro_ate.get("nome") or T("iv.car_stop"), "lon": float(carro_ate["lon"]), "lat": float(carro_ate["lat"])}
    # Travessia: a trilha termina longe do início; a volta sai do fim da trilha
    fim = None
    if arq_trac.exists():
        c1 = trac["coordinates"][-1] if trac["type"] == "LineString" else trac["coordinates"][-1][-1]
        percurso = str(r.get("percurso") or "").strip().lower()
        km_fim = km_entre(c0[0], c0[1], c1[0], c1[1])
        if km_fim > TRAVESSIA_KM and percurso not in PERCURSO_VOLTA_IGUAL:
            if percurso not in PERCURSO_TRAVESSIA and margem == MARGENS_KM[0]:
                aviso_percurso.append(T("iv.assumed_traverse", km=f"{km_fim:.1f}"))
            ult = r["pontos"][min(r.get("trilha", {}).get("trecho", [0, len(r["pontos"]) - 1])[1], len(r["pontos"]) - 1)]
            fim = {"nome": ult["nome"], "lon": c1[0], "lat": c1[1]}
    if carro_fim and km_entre(destino["lon"], destino["lat"], float(carro_fim["lon"]), float(carro_fim["lat"])) > 0.3:
        fim = {"nome": carro_fim.get("nome") or T("iv.car_stop_end"), "lon": float(carro_fim["lon"]), "lat": float(carro_fim["lat"])}
    extremos = [partida, destino] + ([fim] if fim else [])
    proxima = next((m for m in MARGENS_KM if m > margem), None)

    def de_novo(motivo):
        """Sem caminho neste recorte: mais folga (a estrada pode dar a volta ou cruzar a fronteira longe)."""
        print(T("iv.retry", why=motivo, km=margem, km2=proxima), file=sys.stderr)
        return main(d, work, entrada, casa_env, cnes, margem=proxima, so_acesso=so_acesso)

    # Recorte e filtros
    lat_m = (partida["lat"] + destino["lat"]) / 2
    dlat, dlon = margem / 110.6, margem / (111.3 * math.cos(math.radians(lat_m)))
    bb = (min(q["lon"] for q in extremos) - dlon, min(q["lat"] for q in extremos) - dlat,
          max(q["lon"] for q in extremos) + dlon, max(q["lat"] for q in extremos) + dlat)
    w = work / "ida_volta"; w.mkdir(exist_ok=True)
    osmium("extract", "--overwrite", "-s", "complete_ways", "-b", ",".join(f"{v:.5f}" for v in bb),
           "-o", str(w / "area.osm.pbf"), str(entrada))
    osmium("tags-filter", "--overwrite", "-o", str(w / "vias.osm.pbf"), str(w / "area.osm.pbf"), "w/highway=" + ",".join(VIAS))
    osmium("export", "--overwrite", "-f", "geojsonseq", "--geometry-types=linestring", "-a", "type,id", "-o", str(w / "vias.geojsonseq"),
           str(w / "vias.osm.pbf"))
    osmium("tags-filter", "--overwrite", "-o", str(w / "pois.osm.pbf"), str(w / "area.osm.pbf"),
           "nw/amenity=fuel,hospital,clinic,police", "n/place=city,town")
    osmium("export", "--overwrite", "-f", "geojsonseq", "-o", str(w / "pois.geojsonseq"), str(w / "pois.osm.pbf"))

    # Portões e outros bloqueios nas vias (nós com barrier=*), pela coordenada, como os nós do grafo
    osmium("tags-filter", "--overwrite", "-R", "-o", str(w / "barreiras.osm.pbf"), str(w / "vias.osm.pbf"), "n/barrier")
    osmium("export", "--overwrite", "-f", "geojsonseq", "--geometry-types=point", "-a", "type,id",
           "-o", str(w / "barreiras.geojsonseq"), str(w / "barreiras.osm.pbf"))
    ident = lambda p: f"{p.get('@type', '')}/{p.get('@id', '')}"
    barreiras = {}
    for f in geojsonseq(w / "barreiras.geojsonseq"):
        p, c = f.get("properties", {}), f["geometry"]["coordinates"]
        tp = acesso.tipo_no(p)
        if tp:
            barreiras[(round(c[0], 7), round(c[1], 7))] = (tp, p.get("name", ""), ident(p))
    veiculo = str(r.get("veiculo") or "")
    # Perto da partida (casa, hotel) nada é obstáculo: quem sai dali tem passagem (condomínio, portão da garagem)
    def na_partida(lon, lat):
        k = km_entre(lon, lat, partida["lon"], partida["lat"])
        return k <= PONTAS_KM and k < km_entre(lon, lat, destino["lon"], destino["lat"])

    # Grafo: nós compartilhados por coordenada; peso = tempo (s)
    idx, coords = {}, []
    def no(c):
        k = (round(c[0], 7), round(c[1], 7))
        if k not in idx:
            idx[k] = len(coords); coords.append(k)
        return idx[k]
    ori, dst, peso, dist, sem_asf, via_de = [], [], [], [], [], []
    vias, geos, menores = [], [], set()     # vias[k] = (obstáculo ou None, nome, id); menores: nós em via pequena
    for f in geojsonseq(w / "vias.geojsonseq"):
        p = f.get("properties", {}); cs = f["geometry"]["coordinates"]
        hw = p.get("highway", "")
        if hw in SO_NAS_PONTAS and not any(
                km_entre(cs[i][0], cs[i][1], q["lon"], q["lat"]) <= PONTAS_KM for i in (0, -1) for q in extremos):
            continue
        v, s = velocidade(p), sentido(p)
        unp = p.get("surface") in SEM_ASFALTO or hw == "track"
        tv = acesso.tipo_via(p, veiculo)
        if tv and na_partida(*cs[0][:2]):
            tv = None
        vias.append((tv, p.get("name") or p.get("ref") or "", ident(p))); geos.append(LineString(cs))
        if hw in acesso.VIAS_MENORES:
            menores.update((round(c[0], 7), round(c[1], 7)) for c in cs)
        for a, b in zip(cs, cs[1:]):
            ia, ib = no(a), no(b)
            km = km_entre(a[0], a[1], b[0], b[1])
            t = km / v * 3600
            if s >= 0:
                ori.append(ia); dst.append(ib); peso.append(t); dist.append(km); sem_asf.append(unp); via_de.append(len(vias) - 1)
            if s <= 0:
                ori.append(ib); dst.append(ia); peso.append(t); dist.append(km); sem_asf.append(unp); via_de.append(len(vias) - 1)
    if not coords:
        if proxima:
            return de_novo(T("iv.no_roads"))
        print(T("warn") + T("iv.no_roads"), file=sys.stderr); sys.exit(4)
    n = len(coords)
    xy = np.array(coords)
    escala = math.cos(math.radians(lat_m))
    arvore = cKDTree(np.c_[xy[:, 0] * escala, xy[:, 1]])
    avisos = list(aviso_percurso)
    arv_vias = STRtree(geos)
    def prender(q, rot, na_trilha=False):
        dd, i = arvore.query([q["lon"] * escala, q["lat"]])
        # distância até a via, não até o nó dela: numa reta comprida os nós ficam longe um do outro
        pv = geos[int(arv_vias.nearest(Point(q["lon"], q["lat"])))]
        pv = pv.interpolate(pv.project(Point(q["lon"], q["lat"])))
        km = km_entre(q["lon"], q["lat"], pv.x, pv.y)
        if na_trilha and km > A_PE_AVISO_KM:
            avisos.append(T("iv.walk_not_counted", what=rot, km=f"{km:.1f}"))
        elif km > 1:
            avisos.append(T("iv.far_from_road", what=rot, km=f"{km:.1f}"))
        return int(i)
    i_ori = prender(partida, T("iv.the_start"))
    i_dst = prender(destino, T("iv.the_car_stop") if carro_ate else T("iv.the_trailhead"),
                    na_trilha=arq_trac.exists() and not carro_ate)
    # Arestas paralelas: fica a mais rápida
    ordem = np.lexsort((np.array(peso), np.array(dst), np.array(ori)))
    vistos, sel = set(), []
    for k in ordem:
        par = (ori[k], dst[k])
        if par not in vistos:
            vistos.add(par); sel.append(k)
    sel = np.array(sel)
    O, D = np.array(ori)[sel], np.array(dst)[sel]
    P, K, U, V = np.array(peso)[sel], np.array(dist)[sel], np.array(sem_asf)[sel], np.array(via_de)[sel]
    i_fim = prender(fim, T("iv.the_car_stop_end") if carro_fim else T("iv.the_trail_end"), na_trilha=not carro_fim) if fim else None
    # Obstáculos encarecem o caminho, mas não o fecham (acesso.py): a pena é cobrada ao entrar num trecho com obstáculo
    # (de um nó que também tem via livre) e ao passar por um portão ou bloqueio
    no_obst = {}
    for (x, y), b in barreiras.items():
        i = idx.get((x, y))
        if i is not None and not (b[0] == "gate" and (x, y) not in menores) and not na_partida(x, y):
            no_obst[i] = b
    pena_via = np.array([acesso.PENA_MIN.get(v[0], 0) * 60 for v in vias], dtype=float)[V]
    livre = np.zeros(n, dtype=bool); livre[O[pena_via == 0]] = True; livre[D[pena_via == 0]] = True
    pena_no = np.zeros(n)
    for i, b in no_obst.items():
        pena_no[i] = acesso.PENA_MIN[b[0]] * 60
    for i in (i_ori, i_dst, i_fim):
        if i is not None:
            livre[i] = True
    saindo = ~np.isin(O, [i for i in (i_ori, i_fim) if i is not None])   # quem começa no portão não passa por ele
    P_obst = P + np.where(livre[O], pena_via, 0) + np.where(pena_via > 0, P, 0) + pena_no[O] * saindo
    g = csr_matrix((P, (O, D)), shape=(n, n))              # tempo puro
    g_obst = csr_matrix((P_obst, (O, D)), shape=(n, n))    # tempo + penas: o que decide o caminho
    via_ar = {(int(a), int(b)): vias[v] for a, b, v in zip(O, D, V) if vias[v][0]}
    aresta = {(int(a), int(b)): (k, u, t) for a, b, k, u, t in zip(O, D, K, U, P)}
    kx, ky = 111.3 * escala, 110.6

    # Pontos de interesse do recorte (postos, hospitais, polícia, cidades)
    feic = []
    for f in geojsonseq(w / "pois.geojsonseq"):
        g_ = f.get("geometry") or {}
        c = g_.get("coordinates")
        if g_.get("type") != "Point":
            if not c:
                continue
            pts = c[0] if g_.get("type") == "Polygon" else (c[0][0] if g_.get("type") == "MultiPolygon" else c)
            c = [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]
        feic.append((f.get("properties", {}), c[0], c[1]))
    if cnes and Path(cnes).exists():
        for nd in ET.parse(cnes).getroot().iter("node"):
            feic.append(({t.get("k"): t.get("v") for t in nd.iter("tag")}, float(nd.get("lon")), float(nd.get("lat"))))

    def sem_dup(itens, fundir=False):
        """Tira duplicatas (até 150 m). Hospitais: o mesmo no OSM e no CNES (perto, ou nome parecido até 1,5 km)
        vira um só, com o telefone, o código CNES e o 24h de qualquer das fontes."""
        out = []
        for it in sorted(itens, key=lambda x: (x["km"], x["dist_m"])):
            igual = next((o for o in out if (saude.mesmo_estab(it, o) if fundir and FUSAO
                                             else km_entre(it["lon"], it["lat"], o["lon"], o["lat"]) <= 0.15)), None)
            if igual is None:
                out.append(it)
            elif fundir and FUSAO:
                saude.fundir(igual, it)
        return out

    def percorrer(i_a, i_b, volta=False):
        """Menor caminho de carro de i_a a i_b, com postos, hospitais, polícia e cidades ao longo dele.
        Destaque: o último posto da ida e o primeiro da volta."""
        def menor(grafo):
            tempos, pred = dijkstra(grafo, directed=True, indices=i_a, return_predecessors=True)
            if not np.isfinite(tempos[i_b]):
                return None
            cam = [i_b]
            while cam[-1] != i_a:
                cam.append(int(pred[cam[-1]]))
            return cam[::-1]
        def medir(cam):
            """(km acumulados, tempo total em s, obstáculos) do caminho."""
            acum, seg = [0.0], 0.0
            for a, b in zip(cam, cam[1:]):
                k, _, t = aresta[(a, b)]
                acum.append(acum[-1] + k); seg += t
            obst = acesso.obstaculos(cam, acum, lambda a, b: via_ar.get((a, b)), no_obst.get, coords, acum[-1])
            for o in obst if partida["casa"] else []:
                if km_entre(o["lon"], o["lat"], partida["lon"], partida["lat"]) <= SEM_COORD_KM:
                    o.update(lat=None, lon=None, osm="", nome="")
            return acum, seg, obst
        caminho = menor(g_obst)
        if caminho is None:
            return None
        _, seg_total, obst = medir(caminho)
        # O caminho mais rápido passaria por um obstáculo sério e este dá a volta: diz por quê
        desvio, direto = None, menor(g)
        if direto != caminho:
            ac_d, seg_d, obst_d = medir(direto)
            nele = {(o["tipo"], o["osm"]) for o in obst}
            evita = [o for o in obst_d if o["tipo"] in acesso.GRAVES and (o["tipo"], o["osm"]) not in nele]
            a_mais = sum(aresta[p][0] for p in zip(caminho, caminho[1:])) - ac_d[-1]
            if evita and (seg_total - seg_d >= 300 or a_mais >= 2):
                desvio = {"km_a_mais": round(a_mais, 1), "min_a_mais": round((seg_total - seg_d) / 60), "evita": evita}
        km_acum, prim_unp, ult_unp = [0.0], None, None
        for a, b in zip(caminho, caminho[1:]):
            k, u, _ = aresta[(a, b)]
            if u and prim_unp is None:
                prim_unp = km_acum[-1]
            km_acum.append(km_acum[-1] + k)
            if u:
                ult_unp = km_acum[-1]
        total_km, total_min = km_acum[-1], seg_total / 60
        linha = LineString([coords[i] for i in caminho])
        simp, tol = linha, 0.00001
        while len(simp.coords) > MAX_PONTOS:
            tol *= 2; simp = linha.simplify(tol, preserve_topology=False)
        if so_acesso:
            return {"km": total_km, "min": total_min, "obst": obst, "desvio": desvio}
        linha_km = LineString([(x * kx, y * ky) for x, y in linha.coords])
        fator = total_km / linha_km.length if linha_km.length else 1   # ajusta à soma geodésica

        def ao_longo(lon, lat):
            pk = Point(lon * kx, lat * ky)
            return linha_km.project(pk) * fator, linha_km.distance(pk)

        postos, hosp, pol, cidades = [], [], [], []
        for t, lon, lat in feic:
            a = t.get("amenity")
            if t.get("place") in ("city", "town") and t.get("name"):
                if re.match(r"Regi(ão|ón) ", t["name"]):   # divisão administrativa de uma cidade (ex. Niterói), não cidade
                    continue
                km, dd = ao_longo(lon, lat)
                if dd <= 3:
                    cidades.append({"nome": t["name"], "lat": lat, "lon": lon, "km": round(km, 1), "cidade": t["place"] == "city"})
                continue
            e_hosp = a == "hospital" or (a == "clinic" and t.get("emergency") == "yes")
            if a not in ("fuel", "police") and not e_hosp:
                continue
            km, dd = ao_longo(lon, lat)
            item = {"nome": t.get("name") or t.get("brand") or {"fuel": T("poi.fuel_unnamed"), "police": T("poi.police")}.get(a, T("poi.hospital")),
                    "lat": lat, "lon": lon, "km": round(km, 1), "dist_m": round(dd * 1000), "tel": t.get("phone", "")}
            if e_hosp:
                item.update({k: v for k, v in saude.de_tags(t, lon, lat).items() if k in ("cnes", "h24", "fonte")})
            if a == "fuel" and dd <= 0.3:
                postos.append(item)
            elif a == "police" and dd <= 0.2:
                pol.append(item)
            elif e_hosp and dd <= 5:
                hosp.append(item)
        postos, pol = sem_dup(postos), sem_dup(pol)
        hosp_unicos = sem_dup(hosp, fundir=True)
        hosp_sel = []
        for ini in np.arange(0, max(total_km, 0.1), 30):
            trecho = [h for h in hosp_unicos if ini <= h["km"] < ini + 30]
            if trecho:
                hosp_sel.append(min(trecho, key=lambda h: h["dist_m"]))
        # Cidades pelo caminho (para o mapa geral da ficha): as maiores, espaçadas de 25 km
        vias_cid = []
        for c in sorted(cidades, key=lambda c: (not c["cidade"], c["km"])):
            if all(abs(c["km"] - o["km"]) >= 25 for o in vias_cid):
                vias_cid.append(c)
        vias_cid.sort(key=lambda c: c["km"])
        # Todas as cidades percorridas (lista em ordem de passagem na ficha), sem repetir o nome
        percorridas = []
        for c in sorted(cidades, key=lambda c: c["km"]):
            if all(o["nome"] != c["nome"] for o in percorridas):
                percorridas.append(c)
        terra = None
        km_terra = ult_unp if volta else prim_unp
        if km_terra is not None:
            q = linha_km.interpolate(km_terra / fator)
            terra = {"km": round(km_terra, 1), "lat": q.y / ky, "lon": q.x / kx}
        # Destaque: o último posto da ida e o primeiro da volta, em todo o caminho. Num trajeto longo pode haver
        # trechos de terra no meio (ex.: Patagônia) e postos depois deles: o destaque é a última chance de abastecer.
        postos.sort(key=lambda p: p["km"])
        destaque = (postos[0] if volta else postos[-1]) if postos else None
        return {"km": total_km, "min": total_min, "simp": simp, "postos": postos, "hosp": hosp_sel, "pol": pol,
                "cidades": vias_cid, "percorridas": percorridas, "terra": terra, "destaque": destaque, "prim_unp": prim_unp, "ult_unp": ult_unp,
                "obst": obst, "desvio": desvio}

    ida = percorrer(i_ori, i_dst)
    if ida is None:
        if proxima:
            return de_novo(T("iv.no_path"))
        print(T("warn") + T("iv.no_path"), file=sys.stderr); sys.exit(4)
    vol = None
    if fim:
        vol = percorrer(i_fim, i_ori, volta=True)
        if vol is None and proxima:
            return de_novo(T("iv.no_path_back"))
        if vol is None:
            avisos.append(T("iv.no_path_back"))
    if margem > MARGENS_KM[0]:
        avisos.append(T("iv.wide_margin", km=margem))
    avisos += avisos_de(ida["obst"], ida["desvio"], so_desvio=so_acesso) + (
        avisos_de(vol["obst"], vol["desvio"], volta=True, so_desvio=so_acesso) if vol else [])
    if so_acesso:
        return imprimir_acesso(r, w, ida, vol, destino, fim, avisos)

    # Estacionamento/portaria final, do GPX da trilha
    finais = []
    gpx_trilha = trip.saida(d) / f"{nome}_rota.gpx"
    if gpx_trilha.exists():
        ns = {"g": "http://www.topografix.com/GPX/1/1"}
        for wp in ET.parse(gpx_trilha).getroot().findall("g:wpt", ns):
            nm = wp.findtext("g:name", "", ns)
            if (wp.findtext("g:type", "", ns) or "") in ("estacionamento", "portaria") or nm.split(" ")[0] in ("ESTAC", "PORT"):
                la, lo = float(wp.get("lat")), float(wp.get("lon"))
                if any(km_entre(lo, la, q["lon"], q["lat"]) <= 2 for q in ([destino] + ([fim] if fim else []))):
                    finais.append((nm, la, lo, wp.findtext("g:sym", "Parking Area", ns)))

    # GPX
    import gpxpy.gpx
    gpx = gpxpy.gpx.GPX(); gpx.name = T("iv.gpx_name", name=r["nome"]); atribuicao.atribuir_gpx(gpx)
    def wpt(nm, lat, lon, sym, desc=""):
        gpx.waypoints.append(gpxpy.gpx.GPXWaypoint(latitude=lat, longitude=lon, name=nm[:40], symbol=sym, description=desc))
    if partida["casa"]:
        wpt(T("gpx.prefix.casa"), partida["lat"], partida["lon"], "Residence", T("iv.start_desc"))
    else:
        wpt(f"{T('gpx.prefix.partida')} {partida['nome']}", partida["lat"], partida["lon"], "Flag, Blue", T("iv.start_desc"))
    sem_trilha = not arq_trac.exists()
    pre_dest = "destino" if sem_trilha else "carro" if carro_ate else "inicio"
    wpt(f"{T('gpx.prefix.' + pre_dest)} {destino['nome']}", destino["lat"], destino["lon"],
        {"destino": "Flag, Red", "carro": "Parking Area", "inicio": "Trail Head"}[pre_dest],
        T("iv.dest_desc", km=f"{ida['km']:.1f}", what=T({"destino": "iv.destination", "carro": "iv.car_stop", "inicio": "iv.trailhead"}[pre_dest])))
    n_obst = 0
    for t in (ida, vol):
        for o in t["obst"] if t else []:
            if o["tipo"] in acesso.GRAVES and o["lat"] is not None and n_obst < 20:
                n_obst += 1
                wpt(f"{T('gpx.prefix.obstaculo')} {T('gpx.obst.' + o['tipo'])}" + (f" {n_obst}" if n_obst > 1 else ""),
                    o["lat"], o["lon"], "Danger Area", texto_obstaculo(o, "iv.obstacle_back" if t is vol else "iv.obstacle"))
    if fim and vol:
        wpt(f"{T('gpx.prefix.fim')} {fim['nome']}", fim["lat"], fim["lon"], "Trail Head", T("iv.end_desc", km=f"{vol['km']:.1f}"))
    nomes, postos_gpx = set(), []
    def unico(nm):
        base, k = nm[:40], 2
        while nm[:40] in nomes:
            nm = f"{base[:36]} {k}"; k += 1
        nomes.add(nm[:40]); return nm[:40]
    # Hospitais escolhidos ainda sem telefone: consulta individual no CNES (cache em data/cnes/detalhe)
    tel_detalhe = saude.completar_telefones([h for t in (ida, vol) if t for h in t["hosp"]])
    for sentido_, t in (("ida", ida), ("volta", vol)):
        if not t:
            continue
        for pre, sym, itens in ((T("gpx.prefix.combustivel"), "Gas Station", t["postos"]), (T("gpx.prefix.hospital"), "Medical Facility", t["hosp"]),
                                (T("gpx.prefix.policia"), "Police Station", t["pol"])):
            for it in itens:
                if any(km_entre(it["lon"], it["lat"], o[0], o[1]) <= 0.15 for o in postos_gpx):
                    continue   # já entrou pela ida
                postos_gpx.append((it["lon"], it["lat"]))
                desc = T("iv.on_road_" + sentido_, km=f"{it['km']:.1f}", m=it["dist_m"]) + (f"; tel: {it['tel']}" if it["tel"] else "")
                if it.get("h24"):
                    desc += "; 24h"
                if itens is t["postos"] and t["destaque"] is it:
                    if sentido_ == "volta":
                        desc += "; " + T("iv.first_fuel_back" if t["ult_unp"] is not None and it["km"] >= t["ult_unp"]
                                         else "iv.first_fuel_back_any")
                    else:
                        desc += "; " + T("iv.last_fuel_paved" if t["prim_unp"] is not None and it["km"] <= t["prim_unp"]
                                         else "iv.last_fuel")
                wpt(unico(f"{pre} {it['nome']}"), it["lat"], it["lon"], sym, desc)
    for nm, la, lo, sym in finais:
        wpt(unico(nm), la, lo, sym, T("iv.near_trail"))
    def trilha_gpx(rotulo, t, desc):
        trk = gpxpy.gpx.GPXTrack(name=rotulo[:60], description=desc)
        gpx.tracks.append(trk)
        trk.segments.append(gpxpy.gpx.GPXTrackSegment([gpxpy.gpx.GPXTrackPoint(y, x) for x, y in t["simp"].coords]))
    if vol:
        trilha_gpx(f"{T('gpx.prefix.ida')} {partida['nome']} > {destino['nome']}", ida, f"{ida['km']:.1f} km, ~{ida['min']:.0f} min")
        trilha_gpx(f"{T('gpx.prefix.volta')} {fim['nome']} > {partida['nome']}", vol, f"{vol['km']:.1f} km, ~{vol['min']:.0f} min")
    else:
        trilha_gpx(f"{T('gpx.prefix.ida')} {partida['nome']} > {destino['nome']}", ida,
                   f"{ida['km']:.1f} km, ~{ida['min']:.0f} min" + T("iv.same_way_back"))
    arq = trip.saida(d) / f"{nome}_ida_volta.gpx"
    arq.write_text(gpx.to_xml(), encoding="utf-8")
    if partida["casa"]:
        arq.chmod(0o600)   # tem as coordenadas da casa

    def resumo_de(t, volta=False):
        u = t["destaque"]
        return {"km": round(t["km"], 1), "min": round(t["min"]), "pontos_trajeto": len(t["simp"].coords),
                "primeiro_sem_asfalto_km": None if t["prim_unp"] is None else round(t["prim_unp"], 1),
                "ultimo_sem_asfalto_km": None if t["ult_unp"] is None else round(t["ult_unp"], 1),
                ("primeiro_posto" if volta else "ultimo_posto"): u and {k: u[k] for k in ("nome", "km", "tel", "lat", "lon")},
                "inicio_terra" if not volta else "fim_terra": t["terra"], "cidades": t["cidades"],
                "cidades_percorridas": t["percorridas"],
                "postos": [{k: p[k] for k in ("nome", "km", "dist_m", "tel", "lat", "lon")} for p in t["postos"]],
                "hospitais": [{k: h[k] for k in ("nome", "km", "dist_m", "tel", "lat", "lon")} for h in t["hosp"]],
                "n_hospitais": len(t["hosp"]), "n_policia": len(t["pol"]),
                "hospitais_com_tel": sum(1 for h in t["hosp"] if h["tel"])}
    resumo = {"partida": "casa" if partida["casa"] else partida["nome"], "destino": destino["nome"], **resumo_de(ida)}
    if vol:
        resumo["volta"] = {"de": fim["nome"], **resumo_de(vol, volta=True)}
        # trajeto da volta, para a ficha desenhar (sem a ponta perto da partida: a ficha corta)
        resumo["volta"]["trajeto"] = [[round(x, 5), round(y, 5)] for x, y in vol["simp"].coords]
    # Obstáculos para o carro (sem os de perto da casa, que não têm coordenada) e onde ele fica
    resumo["obstaculos"], resumo["desvio"] = ida["obst"], ida["desvio"]
    if vol:
        resumo["volta"]["obstaculos"], resumo["volta"]["desvio"] = vol["obst"], vol["desvio"]
    if carro_ate:
        resumo["carro_ate"] = {k: destino[k] for k in ("nome", "lat", "lon")}
    resumo["tel_consulta_individual"] = tel_detalhe
    resumo["avisos"] = avisos
    resumo["calculo_s"] = round(time.time() - t0, 1)
    (work / "ida_volta.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    if partida["casa"]:
        (work / "ida_volta.json").chmod(0o600)
    with open(work / "ida_volta.txt", "w", encoding="utf-8") as f:
        f.write(f"ida_volta_km: {ida['km']:.1f}\nida_volta_min: {ida['min']:.0f}\nida_volta_postos: {len(ida['postos'])}\n"
                f"ida_volta_hospitais: {len(ida['hosp'])}\nida_volta_policia: {len(ida['pol'])}\n")
        if vol:
            f.write(f"volta_km: {vol['km']:.1f}\nvolta_min: {vol['min']:.0f}\nvolta_postos: {len(vol['postos'])}\n"
                    f"volta_hospitais: {len(vol['hosp'])}\nvolta_policia: {len(vol['pol'])}\n")
        f.write(f"ida_volta_hospitais_com_tel: {sum(1 for t in (ida, vol) if t for h in t['hosp'] if h['tel'])}\n"
                f"ida_volta_tel_consulta_individual: {tel_detalhe}\n")
        f.write(f"ida_volta_obstaculos: {sum(o['tipo'] in acesso.GRAVES for t in (ida, vol) if t for o in t['obst'])}\n")
        f.write(f"ida_volta_calculo_s: {time.time() - t0:.0f}\n")
        for a in avisos:
            f.write(f"aviso: {T('iv.report_prefix')}{a}\n")
    def hm(mi):
        h, m = divmod(int(round(mi)), 60); return f"{h}h{m:02d}"
    txt = T("iv.summary", km=f"{ida['km']:.1f}", time=hm(ida["min"]), fuel=len(ida["postos"]), hosp=len(ida["hosp"]), pol=len(ida["pol"]))
    if vol:
        txt += T("iv.summary_back", km=f"{vol['km']:.1f}", time=hm(vol["min"]), fuel=len(vol["postos"]), hosp=len(vol["hosp"]),
                 pol=len(vol["pol"]))
    else:
        txt += T("iv.same_way_back")
    print(T("iv.done", txt=txt, n=n, file=arq.name, kb=arq.stat().st_size // 1024, s=f"{time.time() - t0:.0f}"), file=sys.stderr)
    for a in avisos:
        print(T("warn") + a, file=sys.stderr)


def imprimir_acesso(r, w, ida, vol, destino, fim, avisos):
    """bin/tripmap access: o que o OSM diz sobre a chegada do carro, para perguntar antes de gerar."""
    # Estacionamentos perto da ponta: candidatos a car_stop
    osmium("tags-filter", "--overwrite", "-o", str(w / "estac.osm.pbf"), str(w / "area.osm.pbf"), "nwr/amenity=parking")
    osmium("export", "--overwrite", "-f", "geojsonseq", "-o", str(w / "estac.geojsonseq"), str(w / "estac.osm.pbf"))
    estac = []
    for f in geojsonseq(w / "estac.geojsonseq"):
        if not f.get("geometry") or acesso.acesso(f["properties"]) in ("no", "private"):
            continue
        c = shape(f["geometry"]).representative_point()
        estac.append((f["properties"].get("name") or T("poi.parking"), c.y, c.x))
    for t, q, volta in ((ida, destino, False), (vol, fim, True)):
        if not t:
            continue
        print(T("iv.access_back" if volta else "iv.access", name=q["nome"], lat=f"{q['lat']:.5f}", lon=f"{q['lon']:.5f}", km=f"{t['km']:.1f}"))
        for o in sorted(t["obst"], key=lambda o: o["km"] if volta else o["faltam_km"])[:12]:
            print("  - " + texto_obstaculo(o, "iv.obstacle_back" if volta else "iv.obstacle") + (f" [{o['osm']}]" if o["osm"] else ""))
        if not t["obst"]:
            print("  - " + T("iv.access_clear"))
        perto = sorted({(round(km_entre(q["lon"], q["lat"], x, y), 1), n_, round(y, 5), round(x, 5)) for n_, y, x in estac
                        if km_entre(q["lon"], q["lat"], x, y) <= 5})[:5]
        for km, n_, y, x in perto:
            print("  - " + T("iv.access_parking", name=n_, km=f"{km:.1f}", lat=f"{y:.5f}", lon=f"{x:.5f}"))
    for a in avisos:
        print(T("warn") + a)
    print(T("iv.access_set") if r.get("carro_ate") else T("iv.access_ask"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--acesso"] and len(sys.argv) >= 6:
        main(*sys.argv[2:6], so_acesso=True)
        sys.exit(0)
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    main(*sys.argv[1:6])
