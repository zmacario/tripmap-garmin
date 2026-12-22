"""Rotas de fuga: a saída guarda o caminho a pé do traçado até a estrada, para a ficha desenhá-lo."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PY = sys.executable
tmp = Path(tempfile.mkdtemp())
try:
    d = tmp / "rot"; w = tmp / "work"; d.mkdir(); w.mkdir()
    (d / "roteiro.yaml").write_text("nome: Trilha Fuga\nnome_curto: trilha-fuga\ntipo: trekking\n"
                                    "pontos:\n  - {nome: A, lat: -10.00, lon: -70.00}\n  - {nome: B, lat: -10.00, lon: -69.95}\n")
    # traçado de ~5,5 km para leste; no km ~2,7 sai uma trilha de 2 trechos para o norte até uma estrada
    (w / "tracado.geojson").write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": {
        "type": "LineString", "coordinates": [[-70.0, -10.0], [-69.975, -10.0], [-69.95, -10.0]]}}))
    f = lambda hw, cs, **kw: json.dumps({"type": "Feature", "properties": {"highway": hw, **kw},
                                         "geometry": {"type": "LineString", "coordinates": cs}})
    (w / "feicoes.geojsonseq").write_text("\n".join([
        f("path", [[-69.975, -10.0], [-69.975, -9.995], [-69.974, -9.99]]),
        f("unclassified", [[-69.98, -9.99], [-69.974, -9.99], [-69.97, -9.99]], name="Camino Vecinal")]) + "\n")
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "saidas", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       capture_output=True, text=True)
    sa = json.loads((w / "saidas.json").read_text())
    assert p.returncode == 0 and len(sa) == 1, p.stderr + str(sa)
    s = sa[0]
    assert s["estrada"] == "Camino Vecinal" and 1.0 <= s["ate_estrada_km"] <= 1.3, s
    cam = s["caminho"]
    assert len(cam) == 3 and abs(cam[0][1] + 10.0) < 1e-4 and abs(cam[-1][1] + 9.99) < 1e-4, cam   # do traçado até a estrada
    print("teste_saidas ok")
finally:
    shutil.rmtree(tmp)
