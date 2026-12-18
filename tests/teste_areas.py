#!/usr/bin/env python3
"""scripts/areas_oficiais.py sem internet: respostas falsas do ArcGIS (Chile) e do WFS do IGN (Argentina)."""
import json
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
    trac = t / "tracado.geojson"
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString",
                                "coordinates": [[-72.87, -50.96], [-72.95, -50.94]]}}))
    ao.pegar = lambda url, timeout=90: ARCGIS
    ao.main("snaspe_cl", trac, t / "cl.geojson")
    fs = json.loads((t / "cl.geojson").read_text())["features"]
    assert [f["properties"]["nome"] for f in fs] == ["Parque Nacional Torres del Paine"], fs
    assert fs[0]["properties"]["fonte"].startswith("SNASPE"), fs

    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString",
                                "coordinates": [[-72.886, -49.327], [-73.009, -49.272]]}}))
    ao.pegar = lambda url, timeout=90: WFS
    ao.main("ign_ar", trac, t / "ar.geojson")
    fs = json.loads((t / "ar.geojson").read_text())["features"]
    assert fs and fs[0]["properties"]["categoria"] == "Parque Nacional", fs
print("teste_areas ok")
