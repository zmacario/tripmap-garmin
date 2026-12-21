#!/usr/bin/env python3
"""Limites oficiais de áreas protegidas que a trilha atravessa (nome e categoria), para a ficha.

Fontes (pacote regional, fontes.areas_protegidas):
  snaspe_cl: Chile, SNASPE (parques, reservas e monumentos naturais do Estado, CONAF), camada da IDE da
             Superintendencia del Medio Ambiente (ArcGIS REST, consulta pelo retângulo do roteiro)
  ign_ar:    Argentina, "area_protegida" do Instituto Geográfico Nacional (WFS, inclui os parques nacionais da APN)
  osm:       reserva quando a fonte oficial falha: áreas do próprio extrato (boundary=national_park/protected_area,
             leisure=nature_reserve); uso: areas_oficiais.py osm TRACADO SAIDA FEICOES.geojsonseq

Uso: areas_oficiais.py FONTE TRACADO.geojson SAIDA.geojson
Grava as áreas que tocam o traçado (ou o polígono do roteiro, sem traçado), com nome, categoria e fonte.
Cada consulta fica em cache (data/areas/<fonte>/, AREAS_CACHE muda a pasta): por AREAS_DIAS dias (30) o cache
responde sem ir ao servidor; depois disso consulta de novo e, se o servidor falhar, usa o cache antigo e avisa.
Falha sem cache só gera aviso: o mapa continua com as áreas do OSM.
"""
import json, math, os, sys, time, urllib.parse, urllib.request
from pathlib import Path

from shapely.geometry import LinearRing, MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
from nomes import nome_proprio  # noqa: E402
import fontes  # noqa: E402

UA = {"User-Agent": "tripmap-garmin/0.2"}
SMA = fontes.url("snaspe_cl")   # endereços em scripts/fontes.py
IGN = fontes.url("ign_ar")
FONTES = {"snaspe_cl": "SNASPE/CONAF (IDE SMA, Chile)", "ign_ar": "IGN Argentina (áreas protegidas)",
          "osm": "OpenStreetMap"}


def rotulo_fonte(fonte):
    """OSM como reserva de uma fonte oficial que falhou (AREAS_RESERVA=1) leva o aviso na ficha."""
    if fonte == "osm" and os.environ.get("AREAS_RESERVA", "1") == "1":
        return "OpenStreetMap (fonte oficial indisponível)"
    return FONTES[fonte]


def pegar(url, timeout=45):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.load(r)


def esri_para_shapely(geom):
    """Polígono do ArcGIS (rings: externos no sentido horário, buracos no anti-horário)."""
    fora, buracos = [], []
    for anel in geom.get("rings", []):
        if len(anel) < 4:
            continue
        (buracos if LinearRing(anel).is_ccw else fora).append(Polygon(anel))
    if not fora:
        return None
    g = unary_union(fora).buffer(0)
    return g.difference(unary_union(buracos)) if buracos else g


def snaspe_cl(bbox):
    q = {"geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope", "inSR": "4326",
         "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "true",
         "outSR": "4326", "maxAllowableOffset": "0.0005", "f": "json"}
    d = pegar(SMA + "?" + urllib.parse.urlencode(q))
    if "error" in d:
        raise RuntimeError(d["error"].get("message", "erro do ArcGIS"))
    out = []
    for f in d.get("features", []):
        a = f.get("attributes", {})
        g = esri_para_shapely(f.get("geometry") or {})
        nome = (a.get("NOMBRE_TOT") or a.get("NOMBRE_UNI") or "").strip()
        if g is not None and nome:
            out.append((nome, (a.get("CATEGORIA") or "").strip(), g))
    return out


def ign_ar(bbox):
    q = {"service": "WFS", "version": "1.1.0", "request": "GetFeature", "typeName": "ign:area_protegida",
         "outputFormat": "application/json", "srsName": "EPSG:4326", "bbox": ",".join(map(str, bbox)) + ",EPSG:4326"}
    d = pegar(IGN + "?" + urllib.parse.urlencode(q))
    out = []
    for f in d.get("features", []):
        p = f.get("properties", {})
        if not f.get("geometry"):
            continue
        g = shape(f["geometry"]).buffer(0)
        nome = (p.get("fna") or p.get("nam") or "").strip()
        if nome:
            out.append((nome, (p.get("gna") or "").strip(), g))
    return out


def pasta_cache(fonte):
    return Path(os.environ.get("AREAS_CACHE") or Path(__file__).resolve().parent.parent / "data" / "areas") / fonte


def ler_cache(fonte, bbox):
    """(áreas, idade em dias) da consulta guardada mais nova cujo retângulo cobre bbox, ou (None, None)."""
    melhor = None
    for arq in pasta_cache(fonte).glob("*.json"):
        try:
            d = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        b = d.get("bbox") or []
        if len(b) == 4 and b[0] <= bbox[0] and b[1] <= bbox[1] and b[2] >= bbox[2] and b[3] >= bbox[3]:
            if melhor is None or d["quando"] > melhor["quando"]:
                melhor = d
    if melhor is None:
        return None, None
    areas = [(a["nome"], a["categoria"], shape(a["geometry"])) for a in melhor["areas"]]
    return areas, (time.time() - melhor["quando"]) / 86400


def gravar_cache(fonte, bbox, areas):
    pasta = pasta_cache(fonte); pasta.mkdir(parents=True, exist_ok=True)
    d = {"bbox": list(bbox), "quando": time.time(),
         "areas": [{"nome": n, "categoria": c, "geometry": mapping(g)} for n, c, g in areas]}
    arq = pasta / ("_".join(f"{v:.2f}" for v in bbox) + ".json")
    tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); tmp.replace(arq)


def consultar(fonte, bbox):
    """Áreas no retângulo, pelo cache recente, pelo servidor ou, com o servidor fora, pelo cache antigo."""
    # retângulo arredondado para fora (0,05°): roteiros vizinhos aproveitam a mesma consulta
    bbox = (math.floor(bbox[0] * 20) / 20, math.floor(bbox[1] * 20) / 20, math.ceil(bbox[2] * 20) / 20, math.ceil(bbox[3] * 20) / 20)
    areas, idade = ler_cache(fonte, bbox)
    if areas is not None and idade <= float(os.environ.get("AREAS_DIAS", "30")):
        return areas, f"cache de {idade:.0f} dia(s)"
    try:
        novas = {"snaspe_cl": snaspe_cl, "ign_ar": ign_ar}[fonte](bbox)
    except Exception as e:   # servidor fora, resposta de erro ou JSON inválido
        if areas is None:
            raise
        print(f"AVISO: {fonte} indisponível ({str(e)[:80]}); usando o cache de {idade:.0f} dia(s)", file=sys.stderr)
        fontes.registrar(fonte, e, f"cache de {idade:.0f} dia(s)")
        return areas, f"cache antigo, {idade:.0f} dia(s)"
    gravar_cache(fonte, bbox, novas)
    return novas, "servidor"


def osm(arq_feicoes, alvo):
    out = []
    with open(arq_feicoes, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().lstrip("\x1e")
            if not linha:
                continue
            ft = json.loads(linha); p = ft.get("properties") or {}
            if not (p.get("boundary") in ("national_park", "protected_area") or p.get("leisure") == "nature_reserve"):
                continue
            if not p.get("name") or (ft.get("geometry") or {}).get("type") not in ("Polygon", "MultiPolygon"):
                continue
            g = shape(ft["geometry"]).buffer(0)
            if g.intersects(alvo):
                out.append((p["name"], p.get("protection_title") or "", g))
    linha_ = alvo.geom_type in ("LineString", "MultiLineString")   # mais traçado dentro primeiro
    # empate (as duas contêm o traçado inteiro): a área menor, que é a do parque, não a reserva da biosfera
    out.sort(key=lambda a: (-round(a[2].intersection(alvo).length if linha_ else a[2].intersection(alvo).area, 6), a[2].area))
    return out[:3]


def main(fonte, arq_tracado, saida, arq_feicoes=None):
    alvo = shape(json.loads(Path(arq_tracado).read_text(encoding="utf-8"))["geometry"])
    try:
        areas, origem = (osm(arq_feicoes, alvo), "extrato") if fonte == "osm" else consultar(fonte, alvo.bounds)
    except Exception as e:
        if fonte != "osm":
            fontes.registrar(fonte, e, "nome da área pelo OpenStreetMap")
        sys.exit(f"{fonte}: servidor indisponível e sem cache ({type(e).__name__}: {str(e)[:120]})")
    feats, vistos = [], set()
    for nome, cat, g in areas:
        if not g.intersects(alvo) or nome in vistos:
            continue
        vistos.add(nome)
        if isinstance(g, (Polygon, MultiPolygon)):
            g = g.simplify(0.0005)
        feats.append({"type": "Feature", "geometry": mapping(g),
                      "properties": {"nome": nome_proprio(nome), "categoria": cat, "fonte": rotulo_fonte(fonte)}})
    Path(saida).write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
    print(f"{fonte} ({origem}): {len(areas)} área(s) no retângulo, {len(feats)} tocando o traçado: "
          + "; ".join(f["properties"]["nome"] for f in feats), file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[1] not in FONTES or (sys.argv[1] == "osm") != (len(sys.argv) == 5):
        sys.exit(__doc__)
    main(*sys.argv[1:])
