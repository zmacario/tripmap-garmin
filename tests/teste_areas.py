#!/usr/bin/env python3
"""scripts/areas_oficiais.py sem internet: respostas falsas do ArcGIS (Chile) e do WFS do IGN (Argentina)."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import areas_oficiais as ao  # noqa: E402

# anel externo no sentido horário e um buraco no anti-horário (convenção do ArcGIS)
EXT = [[-73.5, -51.3], [-73.5, -50.7], [-72.6, -50.7], [-72.6, -51.3], [-73.5, -51.3]]
BUR = [[-73.0, -51.0], [-72.9, -51.0], [-72.9, -50.9], [-73.0, -50.9], [-73.0, -51.0]]
g = ao.esri_para_shapely({"rings": [EXT, BUR]})
assert g is not None and abs(g.area - (0.9 * 0.6 - 0.01)) < 1e-9, g.area

ARCGIS = {"features": [
    {"attributes": {"NOMBRE_TOT": "Parque Nacional Torres Del Paine", "CATEGORIA": "Parque Nacional"},
     "geometry": {"rings": [EXT]}},
    {"attributes": {"NOMBRE_TOT": "Reserva Longe", "CATEGORIA": "Reserva Nacional"},
     "geometry": {"rings": [[[-70, -40], [-70, -39], [-69, -39], [-69, -40], [-70, -40]]]}}]}
WFS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"fna": "Parque Nacional Los Glaciares", "gna": "Parque Nacional"},
     "geometry": {"type": "Polygon", "coordinates": [[[-73.5, -50.7], [-72.7, -50.7], [-72.7, -49.2], [-73.5, -49.2], [-73.5, -50.7]]]}}]}

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    os.environ["AREAS_CACHE"] = str(t / "cache")
    trac = t / "tracado.geojson"
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString",
                                "coordinates": [[-72.87, -50.96], [-72.95, -50.94]]}}))
    ao.pegar = lambda url, timeout=90: ARCGIS
    ao.main("snaspe_cl", trac, t / "cl.geojson")
    fs = json.loads((t / "cl.geojson").read_text())["features"]
    assert [f["properties"]["nome"] for f in fs] == ["Parque Nacional Torres del Paine"], fs
    assert fs[0]["properties"]["fonte"].startswith("SNASPE"), fs

    # cache: recente responde sem servidor; vencido e servidor fora, usa o antigo; sem cache e servidor fora, erro
    def fora(url, timeout=90):
        raise RuntimeError("Error performing query operation")
    ao.pegar = fora
    ao.main("snaspe_cl", trac, t / "cl2.geojson")
    assert json.loads((t / "cl2.geojson").read_text())["features"][0]["properties"]["nome"].endswith("Paine")
    os.environ["AREAS_DIAS"] = "-1"
    ao.main("snaspe_cl", trac, t / "cl3.geojson")
    assert json.loads((t / "cl3.geojson").read_text())["features"], "cache antigo não usado"
    del os.environ["AREAS_DIAS"]
    try:
        ao.main("ign_ar", trac, t / "x.geojson"); raise AssertionError("sem cache deveria falhar")
    except SystemExit as e:
        assert "sem cache" in str(e), e

    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString",
                                "coordinates": [[-72.886, -49.327], [-73.009, -49.272]]}}))
    ao.pegar = lambda url, timeout=90: WFS
    ao.main("ign_ar", trac, t / "ar.geojson")
    fs = json.loads((t / "ar.geojson").read_text())["features"]
    assert fs and fs[0]["properties"]["categoria"] == "Parque Nacional", fs
    # reserva pelo OSM (fonte oficial fora e sem cache)
    fe = t / "feicoes.geojsonseq"
    fe.write_text("\n".join(json.dumps(x) for x in (
        {"type": "Feature", "properties": {"boundary": "national_park", "name": "Parque Nacional Los Glaciares"},
         "geometry": WFS["features"][0]["geometry"]},
        {"type": "Feature", "properties": {"boundary": "protected_area", "name": "Parque Nacional Los Glaciares"},
         "geometry": WFS["features"][0]["geometry"]},
        {"type": "Feature", "properties": {"boundary": "protected_area", "name": "Reserva de Biosfera Grande"},
         "geometry": {"type": "Polygon", "coordinates": [[[-75, -52], [-70, -52], [-70, -48], [-75, -48], [-75, -52]]]}},
        {"type": "Feature", "properties": {"leisure": "park", "name": "Praça"}, "geometry": WFS["features"][0]["geometry"]})) + "\n")
    ao.main("osm", trac, t / "osm.geojson", fe)
    fs = json.loads((t / "osm.geojson").read_text())["features"]
    assert [f["properties"]["nome"] for f in fs] == ["Parque Nacional Los Glaciares", "Reserva de Biosfera Grande"] and "OpenStreetMap" in fs[0]["properties"]["fonte"], fs
print("teste_areas ok")
