#!/usr/bin/env python3
"""Limites oficiais de áreas protegidas que a trilha atravessa (nome e categoria), para a ficha.

Fontes (pacote regional, fontes.areas_protegidas):
  snaspe_cl: Chile, SNASPE (parques, reservas e monumentos naturais do Estado, CONAF), camada da IDE da
             Superintendencia del Medio Ambiente (ArcGIS REST, consulta pelo retângulo do roteiro)
  ign_ar:    Argentina, "area_protegida" do Instituto Geográfico Nacional (WFS, inclui os parques nacionais da APN)

Uso: areas_oficiais.py FONTE TRACADO.geojson SAIDA.geojson
Grava as áreas que tocam o traçado (ou o polígono do roteiro, sem traçado), com nome, categoria e fonte.
Falha de rede só gera aviso: o mapa continua com as áreas do OSM.
"""
import json, sys, urllib.parse, urllib.request
from pathlib import Path

from shapely.geometry import LinearRing, MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
from nomes import nome_proprio  # noqa: E402

UA = {"User-Agent": "tripmap-garmin/0.2"}
SMA = "https://ideserver.sma.gob.cl/arcgis/rest/services/IDE/Areas_proteccion_oficial2/MapServer/41/query"
IGN = "https://wms.ign.gob.ar/geoserver/ows"
FONTES = {"snaspe_cl": "SNASPE/CONAF (IDE SMA, Chile)", "ign_ar": "IGN Argentina (áreas protegidas)"}


def pegar(url, timeout=90):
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


def main(fonte, arq_tracado, saida):
    alvo = shape(json.loads(Path(arq_tracado).read_text(encoding="utf-8"))["geometry"])
    x1, y1, x2, y2 = alvo.bounds
    areas = {"snaspe_cl": snaspe_cl, "ign_ar": ign_ar}[fonte]((x1, y1, x2, y2))
    feats, vistos = [], set()
    for nome, cat, g in areas:
        if not g.intersects(alvo) or nome in vistos:
            continue
        vistos.add(nome)
        if isinstance(g, (Polygon, MultiPolygon)):
            g = g.simplify(0.0005)
        feats.append({"type": "Feature", "geometry": mapping(g),
                      "properties": {"nome": nome_proprio(nome), "categoria": cat, "fonte": FONTES[fonte]}})
    Path(saida).write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
    print(f"{fonte}: {len(areas)} área(s) no retângulo, {len(feats)} tocando o traçado: "
          + "; ".join(f["properties"]["nome"] for f in feats), file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in FONTES:
        sys.exit(__doc__)
    main(*sys.argv[1:])
