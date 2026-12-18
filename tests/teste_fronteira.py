"""fronteira.py: escolhe o país pelo ISO2 no arquivo do Natural Earth em cache (sem rede)."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp())
try:
    quad = lambda x0, y0, x1, y1: {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    (tmp / "ne_10m_admin_0_countries.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"ISO_A2_EH": "CL", "ISO_A2": "CL", "NAME": "Chile"}, "geometry": quad(-76, -56, -72.4, -17)},
        {"type": "Feature", "properties": {"ISO_A2_EH": "AR", "ISO_A2": "AR", "NAME": "Argentina"}, "geometry": quad(-72.4, -56, -53, -21)}]}))
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "fronteira.py"), "cl", str(tmp / "cl.geojson"), "--cache", str(tmp)],
                       capture_output=True, text=True)
    assert p.returncode == 0 and "Chile" in p.stderr, p.stderr
    from shapely.geometry import Point, shape
    g = shape(json.loads((tmp / "cl.geojson").read_text())["geometry"])
    assert g.covers(Point(-72.5, -51.73)) and not g.covers(Point(-72.33, -51.53))   # Natales sim, Río Turbio não
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "fronteira.py"), "XX", str(tmp / "x.geojson"), "--cache", str(tmp)],
                       capture_output=True, text=True)
    assert p.returncode != 0
    print("teste_fronteira ok")
finally:
    shutil.rmtree(tmp)
