"""Escolha de região e pacote regional (scripts/regiao.py) com um índice fictício da Geofabrik, sem internet."""
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
IDX = RAIZ / "tests" / "indice-teste.json"
PY = sys.executable


def rodar(*args):
    r = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return dict(ln.split("=", 1) for ln in r.stdout.splitlines() if "=" in ln)


def roteiro(pontos, casa=None, busca_km=10):
    d = Path(tempfile.mkdtemp())
    linhas = ["nome: T", "nome_curto: t", f"busca_km: {busca_km}", "pontos:"]
    linhas += [f"  - {{nome: P{i}, lat: {la}, lon: {lo}}}" for i, (la, lo) in enumerate(pontos)]
    (d / "roteiro.yaml").write_text("\n".join(linhas) + "\n")
    env = None
    if casa:
        env = d / "casa.env"; env.write_text(f"CASA_LAT={casa[0]}\nCASA_LON={casa[1]}\n")
    return d, env


# 1) Trilha no Sudeste com casa no Sudeste: o menor extrato (sudeste), país BR, pacote br
d, env = roteiro([(-22.46, -43.0), (-22.48, -43.05)], casa=(-22.9, -43.2))
o = rodar("escolher", str(d), str(IDX), str(env))
assert o["regioes"] == "brazil/sudeste" and o["pais"] == "BR" and o["pacote"] == "br", o
assert o["urls"].endswith("brazil/sudeste-latest.osm.pbf") and o["pontos_fora"] == "0", o
saida = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "escolher", str(d), str(IDX), str(env)],
                       capture_output=True, text=True).stdout
assert "-22.9" not in saida and "-43.2" not in saida, "a casa não pode aparecer na saída"

# 2) Casa no Sul e trilha no Sudeste: precisa do Brasil inteiro (o menor que cobre os dois)
d, env = roteiro([(-22.46, -43.0)], casa=(-27.6, -48.5))
o = rodar("escolher", str(d), str(IDX), str(env))
assert o["regioes"] == "brazil", o

# 3) Trilha no Chile: extrato do Chile, país CL, pacote cl
d, _ = roteiro([(-50.94, -73.0)])
o = rodar("escolher", str(d), str(IDX))
assert o["regioes"] == "chile" and o["pais"] == "CL" and o["pacote"] == "cl", o

# 3b) País sem pacote regional (Canadá): só OSM e fontes globais
d, _ = roteiro([(53.5, -113.5)])
o = rodar("escolher", str(d), str(IDX))
assert o["pais"] == "CA" and o["pacote"] == "nenhum", o

# 4) Pontos no mar: nenhum extrato cobre
d, _ = roteiro([(-30.0, -20.0)])
o = rodar("escolher", str(d), str(IDX))
assert o["regioes"] == "" and o["pontos_fora"] == "1", o

# 5) Roteiro que cruza a fronteira Chile-Argentina, longe do Brasil: dois extratos, juntos
d, _ = roteiro([(-50.0, -68.0), (-50.0, -66.0)], busca_km=5)
o = rodar("escolher", str(d), str(IDX))
assert set(o["regioes"].split(",")) == {"argentina", "chile"}, o
assert set(o["paises"].split(",")) == {"AR", "CL"}, o

# 6) Ponto solto (procurar.sh)
o = rodar("ponto", "-22.46", "-43.0", str(IDX))
assert o["regioes"] == "brazil/sudeste" and o["pais"] == "BR", o

# 6b) Perto de uma divisa (Lake Louise): Alberta + Colúmbia Britânica, não o Canadá inteiro
o = rodar("ponto", "51.42", "-116.18", str(IDX))
assert set(o["regioes"].split(",")) == {"canada/alberta", "canada/british-columbia"} and o["pais"] == "CA", o
# longe da divisa: só Alberta
o = rodar("ponto", "53.5", "-113.5", str(IDX))
assert o["regioes"] == "canada/alberta", o

# 7) Opções do pacote: br traz CNES e os números do Brasil; sem pacote vale o núcleo global (112)
env_br = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "env", "br"], capture_output=True, text=True).stdout
assert "FONTES_SAUDE='cnes osm'" in env_br and "SAMU=192;Bombeiros=193" in env_br and "parques.yaml" in env_br, env_br
assert "112" not in env_br and "FONTES_RELEVO=anadem,copernicus" in env_br, env_br
env_gl = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "env", "nenhum"], capture_output=True, text=True).stdout
assert "FONTES_SAUDE=osm" in env_gl and "=112" in env_gl and "PARQUES_PACOTE=''" in env_gl, env_gl
assert "FONTES_RELEVO=copernicus" in env_gl, env_gl
for iso, nome, num in (("ar", "Argentina", "911"), ("cl", "Chile", "131")):
    e = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "env", iso], capture_output=True, text=True).stdout
    assert f"PAIS_NOME={nome}" in e and num in e and "112" not in e and "name:es" in e, e
    assert "FONTES_RELEVO=anadem,copernicus" in e and "PARQUES_PACOTE=''" in e, e
    assert "FAMILIA_BASE=633" in e, e
# Mapa base por país: o extrato do país inteiro (não o de uma sub-região) e a caixa dele
p_ = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "pais", "br", str(IDX)], capture_output=True, text=True)
assert p_.returncode == 0 and "url=" in p_.stdout and "brazil-latest" in p_.stdout and "sudeste" not in p_.stdout, p_.stdout + p_.stderr
assert len(p_.stdout.split("bbox=")[1].split()) == 4, p_.stdout
assert subprocess.run([PY, "-I", str(RAIZ / "scripts" / "regiao.py"), "pais", "zz", str(IDX)], capture_output=True).returncode != 0
assert "FAMILIA_BASE=6320" in env_br, env_br
print("teste_regiao ok")
