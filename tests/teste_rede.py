#!/usr/bin/env python3
"""Traçado pela rede (trilha.rede): quando a trilha passa por uma via de acesso (ex.: estrada de serviço de um hotel),
o caminho deve usar essa via em vez de cair na ligação reta. Sem internet."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def way(i, hw, coords, nome=""):
    return json.dumps({"type": "Feature", "properties": {"@id": f"w{i}", "highway": hw, "name": nome},
                       "geometry": {"type": "LineString", "coordinates": coords}})


with tempfile.TemporaryDirectory() as t:
    t = Path(t); d = t / "roteiro"; w = t / "work"; d.mkdir()
    (d / "roteiro.yaml").write_text(
        "nome: Rede Teste\nnome_curto: rede-teste\ntipo: trekking\nmargem_km: 1\nbusca_km: 5\n"
        "pontos:\n  - {nome: Inicio, lat: -50.960, lon: -72.870}\n  - {nome: Mirador, lat: -50.940, lon: -72.950}\n"
        "trilha:\n  rede: true\n", encoding="utf-8")
    linhas = [
        way(1, "path", [[-72.870, -50.960], [-72.880, -50.958]]),           # trilha até o hotel
        way(2, "service", [[-72.880, -50.958], [-72.895, -50.955]]),        # acesso do hotel (não é trilha)
        way(3, "path", [[-72.895, -50.955], [-72.920, -50.948], [-72.950, -50.940]]),   # trilha até o mirador
        way(4, "primary", [[-72.870, -50.960], [-72.950, -50.940]]),        # rodovia: nunca serve de ligação
    ]
    (t / "f.geojsonseq").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "roteiro.py"), "poligono", str(d), str(w),
                        str(t / "f.geojsonseq")], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    tr = json.loads((w / "tracado.geojson").read_text(encoding="utf-8"))
    cs = tr["geometry"]["coordinates"]
    assert [-72.895, -50.955] in cs and [-72.92, -50.948] in cs, cs      # passou pelo acesso e pela trilha
    saida = p.stdout + p.stderr + "".join(f.read_text(encoding="utf-8") for f in w.glob("*.txt"))
    assert "estrada de acesso" in saida, saida
    assert "ligação reta" not in saida, saida
print("teste_rede ok")
