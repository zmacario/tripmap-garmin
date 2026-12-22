"""Sem hospital na área de busca, o GPX recebe os mais próximos de SAUDE_LONGE (extrato inteiro e base oficial)."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PY = sys.executable
tmp = Path(tempfile.mkdtemp())
try:
    d = tmp / "rot"; w = tmp / "work"; d.mkdir(); w.mkdir()
    (d / "roteiro.yaml").write_text("nome: Trilha Longe\nnome_curto: trilha-longe\ntipo: trekking\n"
                                    "pontos:\n  - {nome: A, lat: -51.00, lon: -73.00}\n  - {nome: B, lat: -51.02, lon: -73.02}\n")
    poli = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
        [-73.1, -51.1], [-72.9, -51.1], [-72.9, -50.9], [-73.1, -50.9], [-73.1, -51.1]]]}}
    (w / "poligono.geojson").write_text(json.dumps(poli))
    (w / "tracado.geojson").write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": {
        "type": "LineString", "coordinates": [[-73.0, -51.0], [-73.02, -51.02]]}}))
    (w / "feicoes.geojsonseq").write_text(json.dumps({"type": "Feature", "properties": {"natural": "spring"},
                                                      "geometry": {"type": "Point", "coordinates": [-73.01, -51.01]}}) + "\n")
    # extrato: hospital a ~80 km e outro a ~400 km (fora do limite); base oficial: urgência a ~85 km, com telefone
    ext = w / "saude_extrato.geojsonseq"
    ext.write_text("\n".join(json.dumps({"type": "Feature", "properties": p, "geometry": {"type": "Point", "coordinates": c}})
                             for p, c in (({"amenity": "hospital", "name": "Hospital Perto"}, [-72.50, -51.70]),
                                          ({"amenity": "hospital", "name": "Hospital Muito Longe"}, [-70.0, -53.5]),
                                          ({"amenity": "clinic", "name": "Consultório"}, [-72.6, -51.6]))) + "\n")
    of = w / "saude_todos.osm"
    of.write_text("<?xml version='1.0'?><osm version='0.6'><node id='1' lat='-51.74' lon='-72.49'>"
                  "<tag k='amenity' v='clinic'/><tag k='emergency' v='yes'/><tag k='name' v='SAPU Natales'/>"
                  "<tag k='phone' v='+56 61 241 1000'/><tag k='ref:DEIS' v='1'/><tag k='tipo_oficial' v='SAPU'/></node>"
                  # hospital a ~125 m do SAPU, com outro código: são dois estabelecimentos, nada de fundir
                  "<node id='2' lat='-51.7411' lon='-72.4892'><tag k='amenity' v='hospital'/><tag k='emergency' v='yes'/>"
                  "<tag k='name' v='Hospital Natales'/><tag k='ref:DEIS' v='2'/></node></osm>")
    env = dict(os.environ, SAUDE_LONGE=f"{ext} {of}", POSTOS="")
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "gpx", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    g = (d / "output" / "trilha-longe_rota.gpx").read_text(encoding="utf-8")
    # com base oficial do país, só ela (o extrato passa da fronteira)
    assert "PS SAPU Natales" in g and "PS Hospital Natales" in g and "Hospital Perto" not in g, g
    assert "Muito Longe" not in g and "Consultório" not in g, g
    assert "tipo: SAPU" in g and "tel: +56 61 241 1000" in g, g
    pt = (w / "pontos.txt").read_text()
    assert "pontos_fonte_oficial_saude: 2" in pt and "nenhum hospital na área de busca" in pt, pt
    # sem base oficial: os do extrato OSM
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "gpx", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       env=dict(env, SAUDE_LONGE=str(ext)), capture_output=True, text=True)
    g = (d / "output" / "trilha-longe_rota.gpx").read_text(encoding="utf-8")
    assert p.returncode == 0 and "PS Hospital Perto" in g and "Muito Longe" not in g and "Consultório" not in g, p.stderr + g
    # contorno do país: do outro lado da fronteira só entra se não houver nada do mesmo lado
    ext.write_text(ext.read_text() + json.dumps({"type": "Feature", "properties": {"amenity": "hospital", "name": "Hospital Vizinho"},
                                                 "geometry": {"type": "Point", "coordinates": [-72.7, -51.4]}}) + "\n")
    pais = w / "pais.geojson"
    pais.write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
        [-75, -55], [-72.4, -55], [-72.4, -51.6], [-75, -51.6], [-75, -55]]]}}))   # (-72.7, -51.4) fica fora
    (w / "feicoes.geojsonseq").write_text(json.dumps({"type": "Feature", "properties": {"natural": "spring"},
                                                      "geometry": {"type": "Point", "coordinates": [-73.01, -51.01]}}) + "\n")
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "gpx", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       env=dict(env, SAUDE_LONGE=str(ext), PAIS_AREA=str(pais)), capture_output=True, text=True)
    g = (d / "output" / "trilha-longe_rota.gpx").read_text(encoding="utf-8")
    assert p.returncode == 0 and "PS Hospital Perto" in g and "Vizinho" not in g, p.stderr + g
    # na área só um posto de saúde marcado como hospital no OSM: entra, mas os hospitais de longe também
    (w / "feicoes.geojsonseq").write_text(json.dumps({"type": "Feature", "properties": {"amenity": "hospital", "name": "Puesto de Salud Huashao"},
                                                      "geometry": {"type": "Point", "coordinates": [-73.01, -51.01]}}) + "\n")
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "gpx", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       env=env, capture_output=True, text=True)
    g = (d / "output" / "trilha-longe_rota.gpx").read_text(encoding="utf-8")
    assert p.returncode == 0 and "Puesto de Salud Huashao" in g and "PS SAPU Natales" in g, p.stderr + g
    assert "só um posto de saúde" in (w / "pontos.txt").read_text()
    # com hospital na área, nada de longe entra
    (w / "feicoes.geojsonseq").write_text(json.dumps({"type": "Feature", "properties": {"amenity": "hospital", "name": "Hospital Local"},
                                                      "geometry": {"type": "Point", "coordinates": [-73.01, -51.01]}}) + "\n")
    p = subprocess.run([PY, "-I", str(RAIZ / "scripts" / "roteiro.py"), "gpx", str(d), str(w), str(w / "feicoes.geojsonseq")],
                       env=env, capture_output=True, text=True)
    g = (d / "output" / "trilha-longe_rota.gpx").read_text(encoding="utf-8")
    assert p.returncode == 0 and "Hospital Local" in g and "Hospital Perto" not in g, p.stderr
    assert "pontos_fonte_oficial_saude: 0" in (w / "pontos.txt").read_text()
    # siglas bolivianas: C.S.I. (centro de salud integral) e P.S. (puesto de salud) não são hospital
    sys.path.insert(0, str(RAIZ / "scripts")); import roteiro as rt   # noqa: E402
    assert not rt.e_forte({"amenity": "hospital", "name": "C.S.I. Apostol Santiago"})
    assert not rt.e_forte({"amenity": "hospital", "name": "P.S. Tambo Kasa"})
    assert rt.e_forte({"amenity": "hospital", "name": "Hospital Daniel Bracamonte"})
    # o OSM marca emergency=yes em posto de 1º nível: o nome ou a descrição decidem
    assert not rt.e_forte({"amenity": "hospital", "emergency": "yes", "name": "P.S. Tambo Kasa"})
    assert not rt.e_forte({"amenity": "hospital", "emergency": "yes", "name": "Tambo",
                           "description": "Puesto de Salud de 1er Nivel \nMinsalud CODSNIS 500184"})
    assert not rt.e_forte({"amenity": "hospital", "name": "C.S.C.I. Tambo Quemado"})
    assert rt.e_forte({"amenity": "clinic", "emergency": "yes", "name": "UPA 24h Centro"})
    assert rt.e_forte({"amenity": "clinic", "emergency": "yes", "name": "SAPU Natales", "ref:DEIS": "1"})
    print("teste_saude_longe ok")
finally:
    shutil.rmtree(tmp)
