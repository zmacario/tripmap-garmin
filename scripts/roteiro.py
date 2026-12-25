#!/usr/bin/env python3
"""Lógica dos roteiros (chamada por gerar_roteiro.sh e procurar.sh).

Subcomandos:
  bbox     DIR                      -> imprime "minlon minlat maxlon maxlat" da região de busca
  poligono DIR WORK FEICOES.geojsonseq [MEMBROS.geojsonseq] -> traçado + polígono (geojson e .poly) em WORK
  membros  DIR ROTAS.opl           -> ways ("w<id>") das relações de rota escolhidas no roteiro.yaml
  gpx      DIR WORK FEICOES.geojsonseq [CNES.osm] -> saida/<nome>_rota.gpx com pontos críticos
  procurar TEXTO FEICOES.geojsonseq [ROTAS.opl] -> lista feições e rotas com nome parecido
  saidas   DIR WORK FEICOES.geojsonseq -> rotas de fuga do traçado até estradas (WORK/saidas.json)

Dependências: pyyaml, shapely, gpxpy (instaladas por setup.sh em tools/venv).
"""
import json, math, os, re, sys, unicodedata, warnings
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
# shapely 2.1+: aviso a cada uso de ops.transform, que segue funcionando; no console só confunde o usuário
warnings.filterwarnings("ignore", message=".*shapely.ops.transform", category=DeprecationWarning)
from shapely.geometry import LineString, MultiLineString, Point, Polygon, MultiPolygon, mapping, shape
from shapely.ops import transform, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import saude  # noqa: E402
import atribuicao  # noqa: E402
import i18n  # noqa: E402
import trip  # noqa: E402
import acesso  # noqa: E402
import fontes  # noqa: E402
T = i18n.t   # "t" aqui são as tags do OSM

KM_GRAU_LAT = 110.54


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def ler_roteiro(d):
    r = trip.ler(d)
    for campo in ("nome", "nome_curto", "pontos"):
        if not r.get(campo):
            sys.exit(T("trip.missing_field", field=campo))
    for campo in trip.PARADAS:
        if r.get(campo) is not None and not trip.parada_valida(r[campo]):
            sys.exit(T("trip.bad_car_stop", field={"carro_ate": "car_stop", "carro_fim": "car_stop_end"}[campo]))
    r.setdefault("margem_km", 5)
    r.setdefault("busca_km", 30)
    r.setdefault("trilha", {})
    return r


def projetores(lat0):
    """Projeção local equiretangular em km (boa o bastante para buffers de alguns km)."""
    k = math.cos(math.radians(lat0)) * 111.32
    ida = lambda x, y, z=None: (x * k, y * KM_GRAU_LAT)
    volta = lambda x, y, z=None: (x / k, y / KM_GRAU_LAT)
    return ida, volta


def bbox_pontos(r, extra_km):
    pts = r["pontos"] + trip.paradas(r)
    lats = [p["lat"] for p in pts]; lons = [p["lon"] for p in pts]
    dlat = extra_km / KM_GRAU_LAT
    dlon = extra_km / (111.32 * math.cos(math.radians(sum(lats) / len(lats))))
    return min(lons) - dlon, min(lats) - dlat, max(lons) + dlon, max(lats) + dlat


def feicoes(arq):
    with open(arq, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().lstrip("\x1e")
            if linha:
                yield json.loads(linha)


# ---------------- relações de rota (OPL) ----------------

def _opl_txt(v):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), v)


def relacoes(arq_opl):
    """Lê relações de um arquivo OPL (osmium cat -f opl): [(id, tags, [ids de ways membros])]."""
    out = []
    if not arq_opl or not Path(arq_opl).exists():
        return out
    for linha in open(arq_opl, encoding="utf-8"):
        partes = linha.split()
        if not partes or not partes[0].startswith("r"):
            continue
        tags, ways = {}, []
        for p in partes[1:]:
            if p.startswith("T") and len(p) > 1:
                for kv in p[1:].split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1); tags[_opl_txt(k)] = _opl_txt(v)
            elif p.startswith("M") and len(p) > 1:
                ways += [m.split("@")[0][1:] for m in p[1:].split(",") if m.startswith("w")]
        out.append((partes[0][1:], tags, ways))
    return out


def cmd_membros(d, arq_opl):
    """Imprime 'w<ID>' das ways das relações de rota escolhidas em trilha.nomes / trilha.osm_relacoes."""
    r = ler_roteiro(d)
    padroes = [re.compile(sem_acento(p)) for p in r["trilha"].get("nomes", [])]
    ids = set(str(i) for i in r["trilha"].get("osm_relacoes", []))
    for rid, tags, ways in relacoes(arq_opl):
        nome = sem_acento(tags.get("name", ""))
        if rid in ids or (nome and any(x.search(nome) for x in padroes)):
            print(T("trip.relation", id=rid, name=tags.get("name", ""), n=len(ways)), file=sys.stderr)
            for w in ways:
                print(f"w{w}")


# ---------------- traçado ----------------

def tracado_gpx(d):
    import gpxpy
    linhas = []
    for g in sorted(trip.gpx_origem(d).glob("*.gpx")):
        gpx = gpxpy.parse(g.read_text(encoding="utf-8", errors="replace"))
        for t in gpx.tracks:
            for s in t.segments:
                pts = [(p.longitude, p.latitude) for p in s.points]
                if len(pts) > 1:
                    linhas.append(LineString(pts))
        for rt in gpx.routes:
            pts = [(p.longitude, p.latitude) for p in rt.points]
            if len(pts) > 1:
                linhas.append(LineString(pts))
    return linhas


def tracado_osm(r, arq_feicoes, arq_membros=None):
    """Trilhas do OSM: ways de relações de rota escolhidas (arq_membros) e ways cujo nome casa
    com trilha.nomes, perto dos pontos do roteiro."""
    padroes = [re.compile(sem_acento(p)) for p in r["trilha"].get("nomes", [])]
    ids = set(str(i) for i in r["trilha"].get("osm_ways", []))
    perto = Polygon.from_bounds(*bbox_pontos(r, 3))
    linhas = []
    if arq_membros and Path(arq_membros).exists():
        for f in feicoes(arq_membros):
            g = f.get("geometry") or {}
            if g.get("type") == "LineString":
                linhas.append(shape(g))
    rede = bool(r["trilha"].get("rede"))   # usa toda a rede de trilhas perto dos pontos (trilhas sem nome no OSM)
    if not padroes and not ids and not rede:
        return linhas
    for f in feicoes(arq_feicoes):
        g = f.get("geometry") or {}
        if g.get("type") != "LineString":
            continue
        p = f.get("properties", {})
        hw = p.get("highway", "")
        if hw not in ("path", "footway", "track", "bridleway", "steps"):
            continue
        nome = sem_acento(p.get("name", ""))
        ok = rede or str(p.get("@id", "")) in ids or (nome and any(x.search(nome) for x in padroes))
        if ok:
            linha = shape(g)
            if linha.intersects(perto):
                linhas.append(linha)
    return linhas


# Vias usadas só para ligar pedaços de trilha quando a rede de trilhas sozinha não liga dois pontos
# (ex.: trilha que passa por acesso de hotel/serviço). Rodovias grandes ficam de fora.
VIAS_LIGACAO = ("service", "unclassified", "residential", "living_street", "tertiary", "pedestrian")


def vias_ligacao(r, arq_feicoes):
    perto = Polygon.from_bounds(*bbox_pontos(r, 3))
    out = []
    for f in feicoes(arq_feicoes):
        g = f.get("geometry") or {}
        if g.get("type") == "LineString" and f.get("properties", {}).get("highway") in VIAS_LIGACAO:
            linha = shape(g)
            if linha.intersects(perto):
                out.append(linha)
    return out


def recortar_entre(linhas, a, b, ida, volta, tol_km=0.03):
    """Menor caminho pela rede de linhas entre os pontos a e b (lon, lat). Devolve (LineString, aviso)."""
    import heapq
    chave = lambda x, y: (round(x, 6), round(y, 6))
    viz = {}; coord = {}
    def liga(u, v, w):
        viz.setdefault(u, []).append((v, w)); viz.setdefault(v, []).append((u, w))
    for l in linhas:
        cs = list(l.coords)
        for (x1, y1), (x2, y2) in zip(cs, cs[1:]):
            u, v = chave(x1, y1), chave(x2, y2)
            coord[u] = ida(x1, y1); coord[v] = ida(x2, y2)
            liga(u, v, math.dist(coord[u], coord[v]))
    if not coord:
        return None, T("trip.nothing_to_cut")
    # emenda pontas soltas muito próximas (ways que não compartilham nó)
    pontas = [k for k, vs in viz.items() if len(vs) == 1]
    for i, u in enumerate(pontas):
        for v in pontas[i + 1:]:
            d = math.dist(coord[u], coord[v])
            if d <= tol_km:
                liga(u, v, d)
    def mais_perto(p):
        q = ida(*p)
        k = min(coord, key=lambda c: math.dist(coord[c], q))
        return k, math.dist(coord[k], q)
    (s0, d0), (s1, d1) = mais_perto(a), mais_perto(b)
    dist = {s0: 0.0}; ant = {}; fila = [(0.0, s0)]
    while fila:
        d, u = heapq.heappop(fila)
        if u == s1:
            break
        if d > dist.get(u, 1e18):
            continue
        for v, w in viz.get(u, []):
            nd = d + w
            if nd < dist.get(v, 1e18):
                dist[v] = nd; ant[v] = u; heapq.heappush(fila, (nd, v))
    if s1 not in dist:
        return None, T("trip.not_connected")
    cam = [s1]
    while cam[-1] != s0:
        cam.append(ant[cam[-1]])
    cam.reverse()
    if len(cam) < 2:
        return None, T("trip.same_place")
    aviso = None
    if max(d0, d1) > 1.0:
        aviso = T("trip.point_far", km=f"{max(d0, d1):.1f}")
    return LineString([volta(*coord[c]) for c in cam]), aviso


# ---------------- onde o carro para (car_stop) ----------------

NA_TRILHA_KM = 0.15       # o carro parado a até isso do traçado está "na trilha"
VIAS_CAMINHADA = ("path", "footway", "track", "bridleway", "steps", "secondary") + VIAS_LIGACAO
GPX_CARRO_KMH = 18        # mais rápido que isso por JANELA_KM seguidos: não é caminhada
JANELA_KM = 0.4
ESTRADA_INICIO_KM = 0.5   # traçado que começa seguindo estrada por mais que isso: pergunta se é de carro


def caminho_a_pe(arq_feicoes, a, b, ida, volta):
    """Caminhada de a até b (lon, lat) por trilhas e estradas do OSM: (LineString de a até b, km em linha reta)."""
    x = [a[0], b[0]]; y = [a[1], b[1]]
    folga = max(0.03, math.dist(a, b))
    perto = Polygon.from_bounds(min(x) - folga, min(y) - folga, max(x) + folga, max(y) + folga)
    vias = [shape(f["geometry"]) for f in feicoes(arq_feicoes) if (f.get("geometry") or {}).get("type") == "LineString"
            and f.get("properties", {}).get("highway") in VIAS_CAMINHADA]
    linha, _ = recortar_entre([v for v in vias if v.intersects(perto)], a, b, ida, volta)
    cs = [tuple(a)] + (list(linha.coords) if linha is not None else []) + [tuple(b)]
    km = lambda p, q: math.dist(ida(*p), ida(*q))
    reta = km(a, b) if linha is None else km(cs[0], cs[1]) + km(cs[-2], cs[-1])
    # a rede do OSM pode dar uma volta absurda (falta a ligação no mapa): a reta avisada é mais honesta
    if linha is not None and transform(ida, linha).length + reta > max(3.0, 6 * km(a, b)):
        cs, reta = [tuple(a), tuple(b)], km(a, b)
    return LineString([c for i, c in enumerate(cs) if i == 0 or c != cs[i - 1]]), reta


def passagens(linha, pt, tol=NA_TRILHA_KM):
    """Onde a linha (em km) passa a até tol do ponto: km do lugar mais próximo de cada passagem."""
    n = max(2, int(linha.length / 0.02) + 1)
    kms = [linha.length * i / (n - 1) for i in range(n)]
    out, atual = [], None
    for k in kms:
        dd = linha.interpolate(k).distance(pt)
        if dd > tol:
            atual = None
        elif atual is None:
            out.append([k, dd]); atual = out[-1]
        elif dd < atual[1]:
            atual[0], atual[1] = k, dd
    return [k for k, _ in out]


def trecho_da_linha(linha, k0, k1):
    from shapely.ops import substring
    return substring(linha, k0, k1)


def ajustar_ao_carro(r, linhas, arq_feicoes, ida, volta):
    """O traçado a pé começa onde o carro para (car_stop) e, numa travessia, termina onde ele espera (car_stop_end).
    Se o carro avança pela trilha, tira o trecho dirigido (ex.: GPX gravado desde o carro); se para antes dela, soma a
    caminhada até o início. Devolve (linhas, info para carro.json, km em linha reta, avisos)."""
    ate, fim = r.get("carro_ate"), r.get("carro_fim")
    info = {"cortado_km": 0.0, "a_pe_km": 0.0, "cortado_fim_km": 0.0, "a_pe_fim_km": 0.0}
    avisos, reta = [], 0.0
    if not linhas or not (ate or fim):
        return linhas, info, reta, avisos
    ls = [transform(ida, l) for l in linhas]
    metas = [Point(ida(p["lon"], p["lat"])) for p in r["pontos"][1:]]   # o carro nunca come o destino da caminhada
    def mantem(antes, depois):
        return depois.length >= 0.1 and all(depois.distance(m) <= max(0.3, antes.distance(m) + 0.2) for m in metas)
    fechado = Point(ls[0].coords[0]).distance(Point(ls[-1].coords[-1])) <= 0.3
    pt = lambda q: Point(ida(float(q["lon"]), float(q["lat"])))
    # O fim primeiro: os km das passagens do início não mudam quando a ponta de lá é cortada
    q_fim = fim or (ate if r.get("percurso") != "travessia" else None)
    juntar_fim = None
    if q_fim:
        ps = passagens(ls[-1], pt(q_fim)); L = ls[-1].length
        corte = trecho_da_linha(ls[-1], 0, ps[-1]) if ps else None
        # sem car_stop_end, só corta o fim se o traçado volta ao carro: a caminhada fica entre duas passagens
        volta_ao_carro = fim or (len(ps) > 1 and ps[-1] - ps[0] >= 0.5 and (metas or ps[-1] > L / 2))
        if corte is not None and volta_ao_carro and mantem(ls[-1], corte):
            info["cortado_fim_km"] = L - ps[-1]; ls[-1] = corte
        elif fim and ps:
            avisos.append(T("trip.car_not_cut", name=fim.get("nome", "car_stop_end")))
        elif not ps and (fim or fechado):
            juntar_fim = q_fim
    juntar_ini = None
    if ate:
        ps = passagens(ls[0], pt(ate))
        corte = trecho_da_linha(ls[0], ps[0], ls[0].length) if ps else None
        if corte is not None and mantem(ls[0], corte):
            info["cortado_km"] = ps[0]; ls[0] = corte
        elif ps:
            avisos.append(T("trip.car_not_cut", name=ate.get("nome", "car_stop")))
        else:
            juntar_ini = ate
    linhas = [transform(volta, l) for l in ls]
    def ligar(q, borda, nome):
        nonlocal reta
        cam, rt = caminho_a_pe(arq_feicoes, (float(q["lon"]), float(q["lat"])), borda, ida, volta)
        reta += rt if rt > 0.1 else 0.0
        if rt > 0.1:
            avisos.append(T("trip.car_walk_straight", name=nome, km=f"{rt:.1f}"))
        return cam, transform(ida, cam).length
    if juntar_ini:
        info["inicio_trilha"] = list(linhas[0].coords[0][:2])
        cam, info["a_pe_km"] = ligar(ate, linhas[0].coords[0][:2], ate.get("nome", "car_stop"))
        linhas[0] = LineString(list(cam.coords) + [c[:2] for c in linhas[0].coords[1:]])
    if juntar_fim:
        cam, info["a_pe_fim_km"] = ligar(juntar_fim, linhas[-1].coords[-1][:2], juntar_fim.get("nome", "car_stop"))
        linhas[-1] = LineString([c[:2] for c in linhas[-1].coords[:-1]] + list(cam.coords)[::-1])
    return linhas, info, reta, avisos


def gpx_dirigido(d):
    """GPX com horários: quanto do começo e do fim foi gravado em velocidade de carro.
    Devolve ((km, lat, lon), (km, lat, lon)): onde o carro parou na ida e onde foi retomado na volta (km 0 = nada)."""
    import gpxpy
    pts = []
    for g in sorted(trip.gpx_origem(d).glob("*.gpx")):
        for t in gpxpy.parse(g.read_text(encoding="utf-8", errors="replace")).tracks:
            pts += [p for s in t.segments for p in s.points if p.time]
    def ponta(ps):
        km = [0.0]
        for a, b in zip(ps, ps[1:]):
            km.append(km[-1] + a.distance_2d(b) / 1000)
        fim, j, k_fim = 0.0, 0, 0
        for i in range(len(ps)):
            if km[i] > fim + 1.0:          # 1 km sem voltar a andar depressa: daí em diante é a pé
                break
            while j < len(ps) - 1 and km[j] - km[i] < JANELA_KM:
                j += 1
            h = abs((ps[j].time - ps[i].time).total_seconds()) / 3600
            if km[j] - km[i] >= JANELA_KM and h > 0 and (km[j] - km[i]) / h >= GPX_CARRO_KMH:
                fim, k_fim = km[j], j
        return (fim, ps[k_fim].latitude, ps[k_fim].longitude) if fim >= 0.5 else (0.0, None, None)
    if len(pts) < 3:
        return (0.0, None, None), (0.0, None, None)
    return ponta(pts), ponta(pts[::-1])


def km_por_estrada(linha, arq_feicoes, ida):
    """Quantos km do começo do traçado seguem uma via em que pode passar carro (tolera falhas de até 200 m)."""
    from shapely.strtree import STRtree
    lk = transform(ida, linha)
    cx = Polygon.from_bounds(*linha.bounds).buffer(0.002) if linha.length else None
    vias = []
    for f in feicoes(arq_feicoes):
        g, t = f.get("geometry") or {}, f.get("properties", {})
        if g.get("type") == "LineString" and t.get("highway") in VIAS_LIGACAO + ("track", "secondary", "primary") \
                and t.get("highway") != "pedestrian" and acesso.tipo_via(t) not in ("forbidden", "private"):
            l = shape(g)
            if cx is None or l.intersects(cx):
                vias.append(transform(ida, l))
    if not vias:
        return 0.0
    arv = STRtree(vias); ult = 0.0; k = 0.0
    while k <= lk.length and k - ult <= 0.2:
        p = lk.interpolate(k)
        if vias[int(arv.nearest(p))].distance(p) <= 0.025:
            ult = k
        k += 0.05
    return ult


def cmd_poligono(d, work, arq_feicoes, arq_membros=None):
    r = ler_roteiro(d); work = Path(work); work.mkdir(parents=True, exist_ok=True)
    avisos = []
    linhas = tracado_gpx(d)
    origem = "gpx"
    if not linhas:
        linhas = tracado_osm(r, arq_feicoes, arq_membros); origem = "osm"
    if not linhas:
        pts = [(p["lon"], p["lat"]) for p in r["pontos"]]
        linhas = [LineString(pts)] if len(pts) > 1 else []
        origem = "pontos"
        if r.get("tipo") == "carro" or not (r["trilha"].get("nomes") or r["trilha"].get("osm_ways")
                                              or r["trilha"].get("osm_relacoes") or r["trilha"].get("rede")):
            linhas, origem = [], "sem-trilha"   # roteiro só de destino (ex.: viagem de carro): área em volta dos pontos
        else:
            avisos.append(T("trip.straight_only"))
    lat0 = sum(p["lat"] for p in r["pontos"]) / len(r["pontos"])
    ida, volta = projetores(lat0)
    reta_km = 0.0   # quanto do traçado é ligação reta (sem trilha no OSM): a ficha avisa
    if origem == "pontos" and linhas:
        reta_km = transform(ida, linhas[0]).length
    trecho = r["trilha"].get("trecho")  # [índice do ponto inicial, índice do ponto final]
    if origem == "osm" and r["trilha"].get("rede"):
        # Pela rede: menor caminho passando por todos os pontos do trecho, na ordem do roteiro
        i0, i1 = (int(trecho[0]), int(trecho[1])) if trecho else (0, len(r["pontos"]) - 1)
        seq = r["pontos"][i0:i1 + 1]
        partes, vias = [], None
        for pa, pb in zip(seq, seq[1:]):
            l, aviso = recortar_entre(linhas, (pa["lon"], pa["lat"]), (pb["lon"], pb["lat"]), ida, volta, tol_km=0.05)
            if l is None:   # tenta de novo deixando a trilha passar por vias de acesso (serviço, vicinais)
                vias = vias_ligacao(r, arq_feicoes) if vias is None else vias
                if vias:
                    l, aviso = recortar_entre(linhas + vias, (pa["lon"], pa["lat"]), (pb["lon"], pb["lat"]), ida, volta,
                                              tol_km=0.05)
                    if l is not None:
                        avisos.append(f"{pa['nome']} > {pb['nome']}: " + T("trip.uses_roads"))
            if l is None:
                avisos.append(T("trip.no_trail_between", a=pa["nome"], b=pb["nome"]))
                l = LineString([(pa["lon"], pa["lat"]), (pb["lon"], pb["lat"])])
                reta_km += transform(ida, l).length
            elif aviso:
                avisos.append(f"{pa['nome']} > {pb['nome']}: {aviso}")
            partes.append(list(l.coords))
        cs = partes[0] + [c for pt in partes[1:] for c in pt[1:]] if partes else []
        if len(cs) > 1:
            linhas = [LineString(cs)]; origem = "osm-rede"
            print(T("trip.network", seq=" > ".join(p["nome"] for p in seq)), file=sys.stderr)
        trecho = None
    if origem == "osm" and trecho:
        pa, pb = r["pontos"][int(trecho[0])], r["pontos"][int(trecho[1])]
        recorte, aviso = recortar_entre(linhas, (pa["lon"], pa["lat"]), (pb["lon"], pb["lat"]), ida, volta)
        if recorte is not None:
            linhas = [recorte]; origem = "osm-recortado"
            print(T("trip.cut", a=pa["nome"], b=pb["nome"]), file=sys.stderr)
        if aviso:
            avisos.append(aviso)
    # O traçado a pé vai de onde o carro para até onde ele é retomado
    dirigido = gpx_dirigido(d) if origem == "gpx" else ((0.0, None, None),) * 2
    if linhas and not r.get("carro_ate") and max(x[0] for x in dirigido) == 0:
        km_est = km_por_estrada(linhas[0], arq_feicoes, ida)
        if km_est >= ESTRADA_INICIO_KM:
            avisos.append(T("trip.starts_on_road", km=f"{km_est:.1f}"))
    linhas, carro, reta_carro, av_carro = ajustar_ao_carro(r, linhas, arq_feicoes, ida, volta)
    reta_km += reta_carro; avisos += av_carro
    for (km_d, la_, lo_), cortado, chave in ((dirigido[0], carro["cortado_km"], "trip.gpx_driven"),
                                             (dirigido[1], carro["cortado_fim_km"], "trip.gpx_driven_end")):
        if km_d > cortado + 0.5:
            avisos.append(T(chave, km=f"{km_d:.1f}", lat=f"{la_:.5f}", lon=f"{lo_:.5f}"))
    (work / "carro.json").write_text(json.dumps(carro), encoding="utf-8")
    geoms = [transform(ida, l) for l in linhas] + [transform(ida, Point(p["lon"], p["lat"])) for p in r["pontos"] + trip.paradas(r)]
    area = unary_union(geoms).buffer(float(r["margem_km"]), resolution=8).simplify(0.05)
    poly = transform(volta, area)
    # Uma linha só fica como está: unary_union a partiria onde ela se cruza ou volta sobre si mesma (ida e volta no GPX)
    trac = None if not linhas else linhas[0] if len(linhas) == 1 else MultiLineString(linhas) if origem == "gpx" \
        else transform(volta, unary_union([transform(ida, l) for l in linhas]))
    (work / "poligono.geojson").write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": mapping(poly)}))
    if trac is not None:
        (work / "tracado.geojson").write_text(json.dumps({"type": "Feature", "properties": {"origem": origem}, "geometry": mapping(trac)}))
    # .poly (formato osmosis) para o pyhgtmap
    partes = list(poly.geoms) if isinstance(poly, MultiPolygon) else [poly]
    out = ["roteiro"]
    for i, p in enumerate(partes, 1):
        out.append(str(i)); out += [f"   {x:.7f}   {y:.7f}" for x, y in p.exterior.coords]; out.append("END")
    out.append("END")
    (work / "poligono.poly").write_text("\n".join(out) + "\n")
    km2 = area.area
    comp = sum(transform(ida, l).length for l in linhas)
    (work / "poligono.txt").write_text(
        f"tracado_origem: {origem}\ntracado_km: {comp:.1f}\ntracado_reta_km: {reta_km:.1f}\n"
        + "".join(f"{k}: {carro[c]:.1f}\n" for k, c in (("carro_cortado_do_tracado_km", "cortado_km"), ("carro_a_pe_ate_a_trilha_km", "a_pe_km"),
                                                       ("carro_cortado_do_fim_km", "cortado_fim_km"), ("carro_a_pe_no_fim_km", "a_pe_fim_km"))
                  if carro[c] >= 0.1)
        + f"area_km2: {km2:.0f}\n" + "".join(f"aviso: {a}\n" for a in avisos))
    if carro["cortado_km"] + carro["cortado_fim_km"] >= 0.1:
        print(T("trip.car_cut", km=f"{carro['cortado_km'] + carro['cortado_fim_km']:.1f}"), file=sys.stderr)
    if carro["a_pe_km"] + carro["a_pe_fim_km"] >= 0.1:
        print(T("trip.car_walk", km=f"{carro['a_pe_km'] + carro['a_pe_fim_km']:.1f}"), file=sys.stderr)
    print(T("trip.track", origin=origem, km=f"{comp:.1f}", km2=f"{km2:.0f}"), file=sys.stderr)
    for a in avisos:
        print(T("warn") + a, file=sys.stderr)


# ---------------- pontos críticos e GPX ----------------

def e_portaria(t):
    """Portaria/guarita/centro de visitantes de parque. Clubes, lojas e 'sedes' genéricas ficam de fora."""
    if t.get("amenity") == "ranger_station":
        return True
    if t.get("leisure") or t.get("shop") or t.get("club") or t.get("sport") or t.get("office") == "company":
        return False
    nome = sem_acento(t.get("name", ""))
    return re.search(r"\b(portaria|guarita|centro de visitantes|posto de informac|porteria|guarderia|guardaparques?|"
                     r"centro de (bienvenida|informes|informacion)|seccional|ranger)", nome) is not None


# Hospedagem comercial não é abrigo de montanha (no OSM há pousadas marcadas como alpine_hut)
NAO_ABRIGO = (r"\b(pousada|hotel|hostel|albergue|b ?& ?b|bed|inn|chale|chales|suites?|resort|camping|hospedagem|onibus|"
              r"restaurante|villagio|vila|sitio|fazenda|rink|cafe|bar)\b")
NOMES_LUGAR = set()   # nomes de cidades/bairros da região (cmd_gpx preenche): abrigo com nome só de lugar fica de fora


def e_abrigo(t):
    """Abrigo de montanha do OSM, só como complemento dos curados em regions/br/dados/parques.yaml (entra "não verificado").
    Filtro estrito: alpine_hut, wilderness_hut ou shelter com nome de abrigo/refúgio/rancho; nada de hospedagem,
    ponto de ônibus, quiosque, nem nome que seja só de cidade. Os mapas .img continuam sem abrigos."""
    nome = sem_acento(t.get("name", "")).strip()
    if not re.search(r"\b(abrigo|refugio|rancho)\b", nome):
        return False
    if re.search(NAO_ABRIGO, nome) or nome in NOMES_LUGAR or re.search(r"\bonibus\b", nome):
        return False
    if t.get("tourism") in ("wilderness_hut", "alpine_hut"):
        return True
    return t.get("amenity") == "shelter" and t.get("shelter_type", "") not in (
        "public_transport", "picnic_shelter", "pavilion", "sun_shelter", "changing_rooms", "field_shelter", "gazebo")


# descrição curta para pontos sem nome no OSM (no idioma do usuário, sem acento: vai para o aparelho)
DESCRICAO_TIPO = [
    ("natural", "spring", "spring"), ("amenity", "drinking_water", "drinking_water"), ("man_made", "water_tap", "water_tap"),
    ("amenity", "water_point", "water_point"), ("amenity", "parking", "parking"), ("tourism", "camp_site", "camp_site"),
    ("amenity", "hospital", "hospital"), ("amenity", "clinic", "clinic"), ("amenity", "police", "police"),
    ("amenity", "fire_station", "fire_station"), ("amenity", "ranger_station", "ranger_station"), ("amenity", "fuel", "fuel_unnamed"),
    ("emergency", "ambulance_station", "ambulance"), ("emergency", "mountain_rescue", "mountain_rescue"),
]


def curto(s, n):
    """Corta o nome em até n caracteres sem partir palavra (o aparelho mostra nomes curtos)."""
    s = " ".join(s.split())
    if len(s) <= n:
        return s
    c = s[:n + 1].rsplit(" ", 1)[0] if " " in s[:n + 1] else s[:n]
    return c.rstrip(" ,;:-(") or s[:n]


def descricao_tipo(t):
    return next((T(f"poi.{d}") for k, v, d in DESCRICAO_TIPO if t.get(k) == v), "")


# Posto de guarda-parque marcado como polícia no OSM não é polícia (ex.: "Ranger office" em Torres del Paine)
GUARDAPARQUE = re.compile(r"\b(ranger|guardaparques?|guarda ?parques?|conaf|icmbio)\b")

# categoria -> (teste das tags, símbolo Garmin, prefixo do nome, máximo, só dentro do polígono?)
CATEGORIAS = [
    ("hospital", lambda t: t.get("amenity") == "hospital" or (t.get("amenity") == "clinic" and t.get("emergency") == "yes"),
     "Medical Facility", "PS", 4, False),
    ("policia", lambda t: t.get("amenity") == "police" and not GUARDAPARQUE.search(sem_acento(t.get("name", ""))),
     "Police Station", "POL", 3, False),
    ("bombeiros", lambda t: t.get("amenity") == "fire_station", "Building", "BOMB", 2, False),
    ("resgate", lambda t: t.get("emergency") in ("mountain_rescue", "ambulance_station"), "Medical Facility", "RESG", 3, False),
    ("portaria", lambda t: e_portaria(t), "Trail Head", "PORT", 10, True),
    ("estacionamento", lambda t: t.get("amenity") == "parking", "Parking Area", "ESTAC", 8, True),
    ("agua", lambda t: t.get("amenity") in ("drinking_water", "water_point") or t.get("natural") == "spring" or t.get("man_made") == "water_tap",
     "Drinking Water", "AGUA", 40, True),
    ("abrigo", lambda t: e_abrigo(t), "Lodge", "ABRIGO", 10, True),
    ("camping", lambda t: t.get("tourism") == "camp_site", "Campground", "CAMP", 10, True),
    ("cume", lambda t: t.get("natural") == "peak" and t.get("name"), "Summit", "CUME", 15, True),
    ("combustivel", lambda t: t.get("amenity") == "fuel", "Gas Station", "POSTO", 3, False),
]


# código do estabelecimento em cada base oficial de saúde (fetch_cnes.py e saude_oficial.py)
REFS_OFICIAIS = ("ref:CNES", "ref:DEIS", "ref:REFES", "ref:IPRESS", "ref:ASSE")


POSTO_SAUDE = re.compile(r"\b(puesto|posta|postos?|centros? de salud|centros? de saude|ubs|usf|unidade basica|"
                         r"policlinica|consultorio|dispensario|caps|cesfam|cecosf)\b"
                         r"|(?<![\w.])(c\.\s?s\.(\s?c\.)?(\s?i\.)?|p\.\s?s\.)")   # siglas: C.S., C.S.I., C.S.C.I. (centro de salud), P.S. (puesto)
NIVEL_1 = re.compile(r"\b(1er|1o|primer) nivel\b|\bpuestos? de salud\b")   # descrição do OSM (ex.: Bolívia)


def e_forte(t):
    """Hospital ou urgência em que dá para confiar numa emergência (não um posto de saúde de horário reduzido)."""
    if any(t.get(k) for k in REFS_OFICIAIS):       # base oficial: vale a classificação dela (urgência ou hospital)
        return t.get("emergency") == "yes" or t.get("amenity") == "hospital"
    # OSM: nome ou descrição de posto vencem o emergency=yes (ex.: "P.S. Tambo Kasa", "Puesto de Salud de 1er Nivel")
    if POSTO_SAUDE.search(sem_acento(t.get("name", ""))) or NIVEL_1.search(sem_acento(t.get("description", ""))):
        return False
    return t.get("emergency") == "yes" or t.get("amenity") == "hospital"


def codigos_diferentes(a, b):
    """Dois pontos com código oficial (CNES, DEIS, REFES) diferente nunca são o mesmo estabelecimento."""
    return any(a.get(k) and b.get(k) and a[k] != b[k] for k in REFS_OFICIAIS)


def centro(geom):
    g = shape(geom)
    return g if g.geom_type == "Point" else g.representative_point()


def ler_cnes(arq):
    if not arq or not Path(arq).exists():
        return []
    out = []
    for n in ET.parse(arq).getroot().iter("node"):
        t = {tg.get("k"): tg.get("v") for tg in n.iter("tag")}
        out.append({"type": "Feature", "properties": t,
                    "geometry": {"type": "Point", "coordinates": [float(n.get("lon")), float(n.get("lat"))]}})
    return out


def ler_parques():
    # PARQUES: arquivo do pacote regional do roteiro (gerar_roteiro.sh define); sem pacote, nenhum parque curado
    arq = os.environ.get("PARQUES")
    if not arq or not Path(arq).exists():
        return []
    arq = Path(arq)
    if not arq.exists():
        return []
    return (yaml.safe_load(arq.read_text(encoding="utf-8")) or {}).get("parques") or []


def cmd_gpx(d, work, arq_feicoes, arq_cnes=None):
    import gpxpy.gpx
    r = ler_roteiro(d); work = Path(work)
    poly = shape(json.loads((work / "poligono.geojson").read_text())["geometry"])
    tr_arq = work / "tracado.geojson"
    trac = shape(json.loads(tr_arq.read_text())["geometry"]) if tr_arq.exists() else poly.centroid
    lat0 = poly.centroid.y
    ida, _ = projetores(lat0)
    trac_km = transform(ida, trac)
    achados = {c[0]: [] for c in CATEGORIAS}
    todas = list(feicoes(arq_feicoes)) + ler_cnes(arq_cnes)
    NOMES_LUGAR.update(sem_acento(f["properties"]["name"]).strip() for f in todas
                       if f.get("properties", {}).get("place") and f["properties"].get("name"))
    for f in todas:
        t = f.get("properties", {})
        if not f.get("geometry"):
            continue
        for cat, teste, sym, pre, maximo, so_dentro in CATEGORIAS:
            if teste(t):
                pt = centro(f["geometry"])
                if so_dentro and not poly.contains(pt):
                    break
                dist = trac_km.distance(transform(ida, pt))
                achados[cat].append((dist, pt, t, sym, pre))
                break
    # Contorno do país do roteiro (fronteira.py): o que vem de longe fica, de preferência, do mesmo lado da fronteira
    pa_arq = os.environ.get("PAIS_AREA", "")
    pais_area = shape(json.loads(Path(pa_arq).read_text())["geometry"]) if pa_arq and Path(pa_arq).exists() else None
    def mesmo_pais(lst):
        if pais_area is None:
            return lst
        from shapely.prepared import prep
        pp = prep(pais_area)
        return [x for x in lst if pp.covers(x[1])] or lst
    # Combustível longe da área de busca (ex.: parque a 60 km da cidade): os postos mais próximos do país inteiro,
    # até POSTOS_MAX_KM, vindos de POSTOS (geojsonseq só com amenity=fuel, feito por gerar_roteiro.sh)
    arq_postos = os.environ.get("POSTOS", "")
    if len(achados["combustivel"]) < 2 and arq_postos and Path(arq_postos).exists():
        vistos = {(round(p.x, 5), round(p.y, 5)) for _, p, _, _, _ in achados["combustivel"]}
        longe = []
        for f in feicoes(arq_postos):
            t = f.get("properties", {})
            if f.get("geometry") and t.get("amenity") == "fuel":
                pt = centro(f["geometry"])
                if (round(pt.x, 5), round(pt.y, 5)) not in vistos:
                    longe.append((trac_km.distance(transform(ida, pt)), pt, t, "Gas Station", "POSTO"))
        longe = sorted([x for x in longe if x[0] <= float(os.environ.get("POSTOS_MAX_KM", "250"))], key=lambda x: x[0])
        achados["combustivel"] += mesmo_pais(longe)[:8]   # o mesmo posto às vezes vem como nó e prédio: a fusão abaixo junta
    # Nenhum hospital ou pronto-atendimento na área de busca (ex.: Torres del Paine, 90 km de Puerto Natales): os mais
    # próximos do extrato e da base oficial do país, até SAUDE_MAX_KM (SAUDE_LONGE: arquivos separados por espaço)
    # "Forte": hospital de verdade ou urgência confirmada. Um posto de saúde do OSM marcado como hospital (ex.: Puesto de
    # Salud Huashao, I-1, só de manhã, perto da Laguna 69) não basta: completa com os hospitais mais próximos.
    avisos_longe = []
    if not any(e_forte(x[2]) for x in achados["hospital"]):
        fracos = sorted(achados["hospital"], key=lambda x: x[0])
        # o posto mais perto fica, avisando no tipo que não é hospital (a ficha mostra entre parênteses)
        achados["hospital"] = [(d_, p_, t_ if t_.get("tipo_oficial") else dict(t_, tipo_oficial=T("gpx.health_post")), s_, pr_)
                               for d_, p_, t_, s_, pr_ in fracos[:2]]
        teste_h = e_forte
        longe = []
        for arq_l in os.environ.get("SAUDE_LONGE", "").split():
            if not Path(arq_l).exists():
                continue
            for f in (ler_cnes(arq_l) if arq_l.endswith(".osm") else feicoes(arq_l)):
                t = f.get("properties", {})
                if f.get("geometry") and teste_h(t):
                    pt = centro(f["geometry"])
                    longe.append((trac_km.distance(transform(ida, pt)), pt, t, "Medical Facility", "PS"))
        longe = sorted([x for x in longe if x[0] <= float(os.environ.get("SAUDE_MAX_KM", "250"))], key=lambda x: x[0])
        # Com base oficial do país, só ela: o extrato da Geofabrik passa da fronteira (ex.: o do Chile tem Río Turbio,
        # na Argentina, mais perto de Torres del Paine em linha reta que Puerto Natales, mas atrás de uma aduana)
        oficial_ = [x for x in longe if any(x[2].get(k) for k in REFS_OFICIAIS)]
        longe = mesmo_pais(oficial_ or longe)
        # sem nome ("hospital 52 km") só fica se nenhum com nome estiver até 20 km mais longe
        com_nome = [x[0] for x in longe if x[2].get("name")]
        longe = [x for x in longe if x[2].get("name") or not any(d_ <= x[0] + 20 for d_ in com_nome)]
        achados["hospital"] += longe[:8]
        if longe:
            avisos_longe = [T("trip.no_hospital", km=f"{longe[0][0]:.0f}") + (T("trip.only_post") if fracos else "")]
    gpx = gpxpy.gpx.GPX(); gpx.name = r["nome"]; atribuicao.atribuir_gpx(gpx)
    nomes_vistos = set(); avisos = avisos_longe; contagem = {}
    # Parques cadastrados (regions/br/dados/parques.yaml): portarias e abrigos curados dentro do polígono
    parques = []
    for pq in ler_parques():
        dentro = lambda lst: [x for x in lst or [] if x.get("lat") is not None and
                              poly.contains(Point(float(x["lon"]), float(x["lat"])))]
        port_, abr_ = dentro(pq.get("portarias")), dentro(pq.get("abrigos"))
        if port_ or abr_:
            parques.append({**pq, "portarias": port_, "abrigos": abr_})
    curados = [(pq, a_) for pq in parques for a_ in pq["abrigos"]]
    oficiais = 0
    for cat, _, _, _, maximo, _ in CATEGORIAS:
        itens = sorted(achados[cat], key=lambda x: x[0])
        if cat == "abrigo":   # o do OSM a até 200 m de um curado é o mesmo abrigo: fica o curado
            itens = [it for it in itens if all(transform(ida, it[1]).distance(transform(ida, Point(float(a_["lon"]), float(a_["lat"])))) > 0.2
                                               for _, a_ in curados)]
            maximo = max(0, maximo - len(curados))
        # remove duplicatas muito próximas; hospitais: o mesmo no OSM e no CNES (perto, ou nome parecido até
        # 1,5 km) vira um só, com o telefone, o código CNES e o 24h de qualquer das fontes
        filtrados = []
        fundir = cat == "hospital" and os.environ.get("CNES_FUSAO", "1") != "0"
        for it in itens:
            if fundir:
                d_it = {"lon": it[1].x, "lat": it[1].y, "nome": it[2].get("name")}
                igual = next((o for o in filtrados if saude.mesmo_estab(d_it, {"lon": o[1].x, "lat": o[1].y, "nome": o[2].get("name")})
                              and not codigos_diferentes(it[2], o[2])), None)
            else:
                igual = next((o for o in filtrados if transform(ida, it[1]).distance(transform(ida, o[1])) <= 0.15), None)
            if igual is None:
                filtrados.append((it[0], it[1], dict(it[2]), it[3], it[4]))
            elif fundir:
                for k in ("phone", *REFS_OFICIAIS, "tipo_oficial", "opening_hours"):
                    if not igual[2].get(k) and it[2].get(k):
                        igual[2][k] = it[2][k]
        filtrados = filtrados[:maximo]
        if cat == "hospital":   # ainda sem telefone e com código CNES: consulta individual (cache)
            itens_tel = [{"tel": t.get("phone", ""), "cnes": t.get("ref:CNES", "")} for _, _, t, _, _ in filtrados]
            tel_detalhe = saude.completar_telefones(itens_tel)
            for (_, _, t, _, _), it in zip(filtrados, itens_tel):
                if it["tel"] and not t.get("phone"):
                    t["phone"] = it["tel"]
                if it.get("h24"):
                    t["opening_hours"] = "24/7"
            contagem_tel = (sum(1 for f in filtrados if f[2].get("phone")), tel_detalhe)
        contagem[cat] = len(filtrados)
        oficiais += sum(1 for f in filtrados if any(f[2].get(k) for k in REFS_OFICIAIS))
        for dist, pt, t, sym, pre in filtrados:
            rotulo = t.get("name") or t.get("brand") or f"{descricao_tipo(t)} {dist:.1f}km".strip()
            nome = curto(f"{T('gpx.prefix.' + cat)} {rotulo}".strip(), 40)
            base, k = nome, 2
            while nome in nomes_vistos:
                nome = f"{curto(base, 37)} {k}"; k += 1
            nomes_vistos.add(nome)
            desc = [T("gpx.from_track", km=f"{dist:.1f}")] + ([T("gpx.unverified") + " (OSM)"] if cat == "abrigo" else [])
            for chave, rot in (("tipo_oficial", "type"), ("phone", "tel"), ("opening_hours", "hours"), ("fee", "fee"),
                               ("drinking_water", "potable"), ("ele", "altitude")):
                if t.get(chave):
                    desc.append(f"{T('gpx.field.' + rot)}: {t[chave]}")
            gpx.waypoints.append(gpxpy.gpx.GPXWaypoint(latitude=round(pt.y, 6), longitude=round(pt.x, 6), name=nome, symbol=sym,
                                                       description="; ".join(desc), type=cat))
    # Parques cadastrados à mão (regions/br/dados/parques.yaml): portarias dentro do polígono entram como PORT,
    # e o parque vai para WORK/parques.json (a ficha mostra contatos, regras, fonte e data da verificação)
    for pq in parques:
        for a_ in pq["abrigos"]:
            p_ = Point(float(a_["lon"]), float(a_["lat"]))
            desc = [T("gpx.from_track", km=f"{trac_km.distance(transform(ida, p_)):.1f}"), pq["nome"]]
            for chave, rot in (("capacidade", "capacity"), ("reserva", "booking"), ("agua", "water"), ("altitude", "altitude")):
                if a_.get(chave) not in (None, ""):
                    desc.append(f"{T('gpx.field.' + rot)}: {a_[chave]}")
            desc.append(T("gpx.curated", date=a_.get("verificado_em") or pq.get("verificado_em", "?")))
            nome = f"{T('gpx.prefix.abrigo')} {a_['nome']}"[:40]
            nomes_vistos.add(nome)
            gpx.waypoints.append(gpxpy.gpx.GPXWaypoint(latitude=p_.y, longitude=p_.x, name=nome, symbol="Lodge",
                                                       description="; ".join(desc), type="abrigo"))
            contagem["abrigo"] = contagem.get("abrigo", 0) + 1
        for pt_ in pq["portarias"]:
            p_ = Point(float(pt_["lon"]), float(pt_["lat"]))
            dist = trac_km.distance(transform(ida, p_))
            desc = [T("gpx.from_track", km=f"{dist:.1f}"), f"{pq['nome']}"]
            if pt_.get("horario"):
                desc.append(f"{T('gpx.field.hours')}: {pt_['horario']}")
            tel = (pq.get("contatos") or {}).get("administracao")
            if tel:
                desc.append(f"tel: {tel}")
            if pt_.get("coord_aproximada"):
                desc.append(T("gpx.approx"))
            nome = f"{T('gpx.prefix.portaria')} {pt_['nome']}"[:40]
            if nome in nomes_vistos:
                continue
            nomes_vistos.add(nome)
            gpx.waypoints.append(gpxpy.gpx.GPXWaypoint(latitude=p_.y, longitude=p_.x, name=nome, symbol="Trail Head",
                                                       description="; ".join(desc), type="portaria"))
            contagem["portaria"] = contagem.get("portaria", 0) + 1
    if any(re.search(r"reserva", pq.get("regras") or "", re.I) for pq in parques):
        for w in gpx.waypoints:
            if w.type == "abrigo" and f"{T('gpx.field.booking')}:" not in (w.description or ""):
                w.description += "; " + T("gpx.booking_required")
    for pq in parques:
        fontes.usar("curados", detalhe=pq["nome"], conferido=pq.get("verificado_em") or "")
    (work / "parques.json").write_text(json.dumps(parques, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for cat in (("hospital",) if r.get("tipo") == "carro" else ("hospital", "portaria", "agua")):
        if contagem.get(cat, 0) == 0:
            avisos.append(T("trip.none_of", cat=T("trip.cat." + cat)))
    if achados["hospital"] and min(a[0] for a in achados["hospital"]) > 40:
        avisos.append(T("trip.hospital_far"))
    sai_arq = work / "saidas.json"     # rotas de fuga, de cmd_saidas
    if sai_arq.exists():
        for sa in json.loads(sai_arq.read_text(encoding="utf-8")):
            gpx.waypoints.append(gpxpy.gpx.GPXWaypoint(
                latitude=sa["lat"], longitude=sa["lon"], name=f"{T('gpx.prefix.saida')} km {sa['km']:.1f}", symbol="Trail Head",
                type="saida", description=T("gpx.escape", km=f"{sa['ate_estrada_km']:.1f}", road=sa["estrada"])))
    # trilha (roteiro sem trilha, ex. viagem de carro: o GPX fica só com os pontos)
    linhas = list(trac.geoms) if isinstance(trac, MultiLineString) else ([trac] if isinstance(trac, LineString) else [])
    if linhas:
        trk = gpxpy.gpx.GPXTrack(name=r["nome"]); gpx.tracks.append(trk)
    for l in linhas:
        seg = gpxpy.gpx.GPXTrackSegment([gpxpy.gpx.GPXTrackPoint(y, x) for x, y in l.coords]); trk.segments.append(seg)
    saida = trip.saida(d); saida.mkdir(exist_ok=True)
    arq = saida / f"{r['nome_curto']}_rota.gpx"
    arq.write_text(gpx.to_xml(), encoding="utf-8")
    with open(work / "pontos.txt", "w") as f:
        for cat, n in contagem.items():
            f.write(f"pontos_{cat}: {n}\n")
        f.write(f"pontos_abrigo_curados: {len(curados)}\n")
        f.write(f"pontos_fonte_oficial_saude: {oficiais}\n")
        if "contagem_tel" in locals():
            f.write(f"pontos_hospital_com_tel: {contagem_tel[0]}\npontos_hospital_tel_consulta_individual: {contagem_tel[1]}\n")
        for a in avisos:
            f.write(f"aviso: {a}\n")
    print(T("trip.gpx", file=arq.name, n=sum(contagem.values())), file=sys.stderr)
    for a in avisos:
        print(T("warn") + a, file=sys.stderr)


VIAS_PE = ("path", "footway", "steps", "bridleway")


def cmd_saidas(d, work, arq_feicoes):
    """Rotas de fuga: trilhas do OSM que saem do traçado e chegam a uma estrada (inclusive estrada de terra)
    sem voltar pelo próprio traçado. Grava WORK/saidas.json (uma saída por trecho de 2 km, a mais curta)."""
    import heapq
    r = ler_roteiro(d); work = Path(work)
    tr_arq = work / "tracado.geojson"
    if not tr_arq.exists() or r.get("tipo") == "carro":
        return
    g = json.loads(tr_arq.read_text())["geometry"]
    cs = g["coordinates"] if g["type"] == "LineString" else max(g["coordinates"], key=len)
    lat0 = sum(c[1] for c in cs) / len(cs)
    ida, volta = projetores(lat0)
    trac = LineString([ida(*c) for c in cs]); total = trac.length
    ch = lambda c: (round(c[0], 6), round(c[1], 6))
    viz, pos, estrada = {}, {}, {}
    perto_trac = lambda q: trac.distance(Point(q)) <= 0.03
    for f in feicoes(arq_feicoes):
        geo = f.get("geometry") or {}
        if geo.get("type") != "LineString":
            continue
        t = f.get("properties", {}); hw = t.get("highway", "")
        if not hw:
            continue
        pts = [ida(*c) for c in geo["coordinates"]]
        if hw in VIAS_PE:
            for a, b, ca, cb in zip(pts, pts[1:], geo["coordinates"], geo["coordinates"][1:]):
                if perto_trac(a) and perto_trac(b):
                    continue          # trecho do próprio traçado
                u, v = ch(ca), ch(cb); pos[u], pos[v] = a, b
                w = math.dist(a, b)
                viz.setdefault(u, []).append((v, w)); viz.setdefault(v, []).append((u, w))
        else:                          # estrada (de terra ou asfalto): qualquer nó dela serve de saída
            if sum(perto_trac(q) for q in pts) > len(pts) / 2:
                continue                  # estrada que é parte do próprio traçado (ex.: acesso de terra)
            rot = t.get("name") or (T("trip.dirt_road") if hw == "track" else T("trip.road", hw=hw))
            for c, q in zip(geo["coordinates"], pts):
                estrada[ch(c)] = (rot, q)
    # Busca a partir das estradas: distância a pé de cada nó de trilha até a estrada mais próxima
    dist, origem, ante, fila = {}, {}, {}, []      # ante: o nó seguinte rumo à estrada (para refazer o caminho)
    for k, (rot, q) in estrada.items():
        if True:
            dist[k] = 0.0; origem[k] = k; fila.append((0.0, k))
    heapq.heapify(fila)
    while fila:
        dd, u = heapq.heappop(fila)
        if dd > dist.get(u, 1e18) or dd > 15:
            continue
        for v, w in viz.get(u, []):
            if dd + w < dist.get(v, 1e18):
                dist[v] = dd + w; origem[v] = origem[u]; ante[v] = u; heapq.heappush(fila, (dd + w, v))
    # Entradas no traçado: nós de trilha (ou de estrada) a até 30 m dele, longe do início e do fim
    cand = []
    for k, dd in dist.items():
        q = pos.get(k) or estrada[k][1]
        if not perto_trac(q):
            continue
        km = trac.project(Point(q))
        if km < 1.5 or km > total - 1.5:
            continue
        rot, qe = estrada[origem[k]]
        lon, lat = volta(*q); elon, elat = volta(*qe)
        cam, u = [k], k                            # o caminho a pé, do traçado até a estrada (para a ficha desenhar)
        while u in ante and len(cam) < 5000:
            u = ante[u]; cam.append(u)
        cand.append({"km": round(km, 1), "lat": round(lat, 5), "lon": round(lon, 5), "ate_estrada_km": round(dd, 1),
                     "estrada": rot, "estrada_lat": round(elat, 5), "estrada_lon": round(elon, 5),
                     "caminho": [[c[0], c[1]] for c in cam]})
    saidas = []
    for ini in range(0, int(total) + 2, 2):
        trecho = [c for c in cand if ini <= c["km"] < ini + 2]
        if trecho:
            m = min(trecho, key=lambda c: c["ate_estrada_km"])
            if not saidas or m["estrada_lat"] != saidas[-1]["estrada_lat"] or m["ate_estrada_km"] < saidas[-1]["ate_estrada_km"] - 1:
                saidas.append(m)
    (work / "saidas.json").write_text(json.dumps(saidas, ensure_ascii=False, indent=1), encoding="utf-8")
    print(T("trip.escapes", n=len(saidas)) +
          (T("trip.escapes_shortest", km=f"{min(s_['ate_estrada_km'] for s_ in saidas):.1f}") if saidas else ""), file=sys.stderr)
    if not saidas:
        print(T("warn") + T("trip.no_escapes"), file=sys.stderr)


def cmd_bbox(d):
    r = ler_roteiro(d)
    print(" ".join(f"{v:.5f}" for v in bbox_pontos(r, float(r["busca_km"]))))


def cmd_procurar(texto, arq_feicoes, arq_opl=None):
    alvo = re.compile(sem_acento(texto))
    for rid, tags, ways in relacoes(arq_opl):
        if alvo.search(sem_acento(tags.get("name", ""))):
            print(f"-\t-\troute={tags.get('route', '?')}\t{tags['name']} ({len(ways)} trechos)\trelation/{rid}")
    vistos = set()
    for f in feicoes(arq_feicoes):
        p = f.get("properties", {}); nome = p.get("name")
        if not nome or not alvo.search(sem_acento(nome)) or not f.get("geometry"):
            continue
        chave = (p.get("@type"), p.get("@id"))
        if chave in vistos:   # ways fechadas saem como linha e como área: mostra uma vez
            continue
        vistos.add(chave)
        pt = centro(f["geometry"])
        tipo = next((f"{k}={p[k]}" for k in ("natural", "highway", "amenity", "tourism", "leisure", "boundary", "barrier", "route", "place") if k in p), "?")
        print(f"{pt.y:.5f}\t{pt.x:.5f}\t{tipo}\t{nome}\t{p.get('@type', '')}/{p.get('@id', '')}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    c, a = sys.argv[1], sys.argv[2:]
    {"bbox": cmd_bbox, "poligono": cmd_poligono, "gpx": cmd_gpx, "procurar": cmd_procurar, "membros": cmd_membros, "saidas": cmd_saidas}[c](*a)
