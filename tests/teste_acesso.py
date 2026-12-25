#!/usr/bin/env python3
"""Até onde o carro chega: portões, proibições e 4x4 do OSM no cálculo do carro, e o traçado a pé começando onde o
carro para (car_stop). Vias sintéticas, sem internet. Uso: python3 -I tests/teste_acesso.py"""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import acesso  # noqa: E402

os.environ.update(TRIPMAP_LANG="pt-BR", CNES_DETALHE="0")

# ---- Classificação das tags ----
for tags, esperado in [({"access": "no"}, "forbidden"), ({"access": "no", "motor_vehicle": "yes"}, None),
                       ({"access": "yes", "motorcar": "no"}, "forbidden"), ({"access": "private"}, "private"),
                       ({"access": "private;customers"}, "customers"), ({"access": "customers"}, "customers"), ({"access": "customers;yes"}, None), ({"motor_vehicle": "agricultural;forestry"}, "private"),
                       ({"access": "destination"}, None), ({"4wd_only": "yes"}, "4x4"), ({"smoothness": "horrible"}, "4x4"),
                       ({"smoothness": "impassable"}, "forbidden"), ({"tracktype": "grade5"}, "rough"), ({}, None)]:
    assert acesso.tipo_via(tags) == esperado, (tags, acesso.tipo_via(tags))
assert acesso.tipo_via({"4wd_only": "yes"}, "4x4") is None and acesso.tipo_via({"access": "no"}, "4x4") == "forbidden"
for tags, esperado in [({"barrier": "gate"}, "gate"), ({"barrier": "gate", "access": "yes"}, None),
                       ({"barrier": "gate", "locked": "yes"}, "gate_locked"), ({"barrier": "gate", "access": "private"}, "gate_private"),
                       ({"barrier": "lift_gate", "access": "no"}, "gate_locked"), ({"barrier": "bollard"}, "barrier"),
                       ({"barrier": "bollard", "motor_vehicle": "yes"}, None), ({"barrier": "cattle_grid"}, None),
                       ({"barrier": "toll_booth"}, None), ({"barrier": "gate", "access": "customers"}, "customers"), ({"barrier": "bollard", "access": "customers"}, None)]:
    assert acesso.tipo_no(tags) == esperado, (tags, acesso.tipo_no(tags))

# ---- Vias: partida P --primária--> J --terra--> G --terra--> H (início da trilha) --trilha--> M (morro)
#      e, se pedido, um desvio J -> D -> H, mais longo e sem obstáculo
P, J, G, H, D, M = (-43.20, -22.50), (-43.00, -22.50), (-42.98, -22.50), (-42.96, -22.50), (-42.98, -22.56), (-42.93, -22.50)
NOS = {1: P, 2: J, 3: G, 4: H, 5: D, 6: M}


def osm(t, no_g=None, via_g=None, desvio=False, cidade=False):
    tag = lambda d: "".join(f"<tag k='{k}' v='{v}'/>" for k, v in (d or {}).items())
    way = lambda i, nds, **kw: f"<way id='{i}' version='1'>" + "".join(f"<nd ref='{n}'/>" for n in nds) + tag(kw) + "</way>"
    x = "<osm version='0.6'>" + "".join(f"<node id='{i}' version='1' lat='{c[1]}' lon='{c[0]}'>{tag(no_g) if i == 3 else ''}</node>"
                                       for i, c in NOS.items())
    x += way(10, [1, 2], highway="primary", name="Rodovia") + way(11, [2, 3], highway="unclassified", name="Estrada do Vale")
    x += way(12, [3, 4], highway="unclassified", name="Estrada do Vale", **(via_g or {})) + way(13, [4, 6], highway="path")
    if desvio:
        x += way(14, [2, 5, 4], highway="unclassified", name="Estrada de Cima")
    if cidade:
        x = x.replace(f"<node id='7' version='1' lat='{P[1]}' lon='{P[0]}'>",
                      f"<node id='7' version='1' lat='{P[1]}' lon='{P[0]}'><tag k='place' v='town'/><tag k='name' v='Vila'/>")
    (t / "a.osm").write_text(x + "</osm>")
    for args in (["sort", "--overwrite", "-o", "a.osm.pbf", "a.osm"],
                 ["export", "--overwrite", "-f", "geojsonseq", "-a", "type,id", "-o", "f.geojsonseq", "a.osm.pbf"]):
        subprocess.run(["osmium", *args], cwd=t, check=True, capture_output=True)


def gerar(t, extra="", gpx=None, trilha="trail: {network: true}", pontos=((H, "Inicio"), (M, "Morro")), so_acesso=False, partida=P):
    """Roda o traçado e a ida e volta; devolve (km a pé, carro.json, ida_volta.json, avisos, traçado, saída padrão)."""
    d = t / "trip"; w = t / "work"
    subprocess.run(["rm", "-rf", str(d), str(w)], check=True)
    (d / "output").mkdir(parents=True)
    casa = "" if partida is None else f"start: {{name: Hotel, lat: {partida[1]}, lon: {partida[0]}}}\n"
    (d / "trip.yaml").write_text("name: Teste\nshort_name: teste\ntype: trekking\nmargin_km: 1\nsearch_km: 10\n" + casa
                                 + "points:\n" + "".join(f"  - {{name: {n}, lat: {c[1]}, lon: {c[0]}}}\n" for c, n in pontos)
                                 + (trilha if gpx is None else "trail: {}") + "\n" + extra)
    if gpx:
        (d / "source-gpx").mkdir(); (d / "source-gpx" / "a.gpx").write_text(gpx)
    def rodar(*a):
        p = subprocess.run([sys.executable, "-I", *map(str, a)], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr
        return p
    p1 = rodar(RAIZ / "scripts/roteiro.py", "poligono", d, w, t / "f.geojsonseq")
    p2 = rodar(RAIZ / "scripts/ida_volta.py", *(["--acesso"] if so_acesso else []), d, w, t / "a.osm.pbf", t / "casa.env")
    txt = (w / "poligono.txt").read_text()
    km = float(txt.split("tracado_km: ")[1].split()[0])
    iv = json.loads((w / "ida_volta.json").read_text()) if not so_acesso else {}
    g = json.loads((w / "tracado.geojson").read_text())["geometry"]
    return km, json.loads((w / "carro.json").read_text()), iv, p1.stderr + p2.stderr, g, p2.stdout


def gpx(trechos):
    """GPX com horários: [(de, até, km/h)], um ponto a cada ~50 m."""
    h, pts = datetime(2026, 1, 1, 8, tzinfo=timezone.utc), []
    for a, b, v in trechos:
        km = abs(b[0] - a[0]) * 102.8
        n = int(km / 0.05)
        for i in range(n + 1):
            pts.append((a[0] + (b[0] - a[0]) * i / n, a[1], h + timedelta(hours=km * i / n / v)))
        h = pts[-1][2] + timedelta(seconds=20)
    return ("<gpx version='1.1' creator='t' xmlns='http://www.topografix.com/GPX/1/1'><trk><trkseg>"
            + "".join(f"<trkpt lat='{y}' lon='{x:.6f}'><time>{q:%Y-%m-%dT%H:%M:%SZ}</time></trkpt>" for x, y, q in pts)
            + "</trkseg></trk></gpx>")


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp); (t / "casa.env").write_text("")
    tipos = lambda iv: [o["tipo"] for o in iv["obstaculos"]]

    # Sem obstáculo: caminho direto, nenhum aviso do carro
    osm(t); km0, _, iv, av, _, _ = gerar(t)
    assert not iv["obstaculos"] and iv["desvio"] is None and "OpenStreetMap mostra" not in av, av
    direto = iv["km"]
    # Portão fechado sem outro caminho: o trajeto continua inteiro e o aviso diz onde está
    osm(t, no_g={"barrier": "gate", "locked": "yes"}); _, _, iv, av, _, _ = gerar(t)
    assert tipos(iv) == ["gate_locked"] and iv["km"] == direto, iv
    o = iv["obstaculos"][0]
    assert abs(o["faltam_km"] - 2.05) < 0.1 and (o["lon"], o["lat"]) == G and "portão marcado como fechado" in av, (o, av)
    gp = (t / "trip/output/teste_ida_volta.gpx").read_text()
    assert "OBSTACULO portao fechado" in gp, gp[:3000]
    # Com um desvio: o carro dá a volta e o aviso diz por quê
    osm(t, no_g={"barrier": "gate", "locked": "yes"}, desvio=True); _, _, iv, av, _, _ = gerar(t)
    assert not iv["obstaculos"] and iv["desvio"]["km_a_mais"] > 5 and "desvio de" in av and "portão marcado como fechado" in av, (iv, av)
    # Portão sem informação: não vale um desvio desses, só avisa
    osm(t, no_g={"barrier": "gate"}, desvio=True); _, _, iv, av, _, _ = gerar(t)
    assert tipos(iv) == ["gate"] and iv["km"] == direto and "sem informação se abre" in av, (iv, av)
    # Via proibida, particular e 4x4; com vehicle: 4x4 o piso ruim deixa de contar
    for via, tipo in (({"motor_vehicle": "no"}, "forbidden"), ({"access": "private"}, "private"), ({"4wd_only": "yes"}, "4x4")):
        osm(t, via_g=via); _, _, iv, av, _, _ = gerar(t)
        assert tipos(iv) == [tipo] and iv["km"] == direto, (via, iv)
    assert not gerar(t, "vehicle: 4x4\n")[2]["obstaculos"]
    # Partida junto do portão (condomínio, garagem): não é obstáculo nem aparece
    osm(t, no_g={"barrier": "gate", "access": "private"}); _, _, iv, av, _, _ = gerar(t, partida=(-42.981, -22.50))
    assert not iv["obstaculos"], iv
    # Casa a menos de 10 km do obstáculo: o aviso sai sem coordenada
    (t / "casa.env").write_text("CASA_LAT=-22.50\nCASA_LON=-43.02\n")
    osm(t, no_g={"barrier": "gate", "locked": "yes"}); _, _, iv, av, _, _ = gerar(t, partida=None)
    assert tipos(iv) == ["gate_locked"] and iv["obstaculos"][0]["lat"] is None and "-42.98" not in av, (iv, av)
    (t / "casa.env").write_text("")

    # O carro para no portão: a caminhada começa ali, somada pela estrada (não em linha reta)
    CS = f"car_stop: {{name: Portao, lat: {G[1]}, lon: {G[0]}}}\n"
    km, carro, iv, av, g, _ = gerar(t, CS)
    assert abs(carro["a_pe_km"] - 2.05) < 0.1 and abs(km - km0 - 2.05) < 0.11, (km, km0, carro)
    assert not iv["obstaculos"] and abs(direto - iv["km"] - 2.05) < 0.15 and iv["carro_ate"]["nome"] == "Portao", iv
    assert abs(g["coordinates"][0][0] - G[0]) < 1e-4 and "somados à caminhada" in av, av
    # O mesmo num traçado que volta ao início: a caminhada até o carro entra na ida e na volta, sem o traçado se partir
    km, carro, _, _, g, _ = gerar(t, CS + "route: loop\n", pontos=((H, "Inicio"), (M, "Morro"), (H, "Inicio de novo")))
    assert g["type"] == "LineString" and abs(carro["a_pe_fim_km"] - 2.05) < 0.1 and abs(km - 2 * km0 - 4.1) < 0.2, (km, carro)
    # Carro a menos de 1 km da trilha, sem car_stop: antes não avisava
    perto = ((-42.955, -22.50), "Inicio")
    osm(t); _, _, _, av, _, _ = gerar(t, trilha="trail: {names: [nada]}", pontos=(perto, (M, "Morro")))
    assert "essa caminhada não está na distância" in av, av

    # GPX gravado desde o carro, ida e volta: avisa sem car_stop; com ele, o trecho dirigido sai nas duas pontas
    g_carro = gpx([(J, H, 35), (H, M, 4), (M, H, 4), (H, J, 35)])
    km, carro, _, av, _, _ = gerar(t, gpx=g_carro)
    assert km > 14 and "primeiros 4" in av and "últimos 4" in av and "velocidade de carro" in av, (km, av)
    km, carro, iv, av, g, _ = gerar(t, f"car_stop: {{name: Inicio, lat: {H[1]}, lon: {H[0]}}}\nroute: out-and-back\n", gpx=g_carro)
    assert abs(km - 2 * km0) < 0.4 and carro["cortado_km"] > 3.9 and carro["cortado_fim_km"] > 3.9, (km, km0, carro)
    assert g["type"] == "LineString" and "velocidade de carro" not in av and abs(iv["km"] - direto) < 0.3, (av, iv["km"], direto)
    # car_stop escrito no começo do GPX por engano: o aviso continua
    _, _, _, av, _, _ = gerar(t, f"car_stop: {{name: Errado, lat: {J[1]}, lon: {J[0]}}}\n", gpx=g_carro)
    assert "velocidade de carro" in av, av
    # Caminhada comum: nenhum aviso de velocidade, nada cortado (nem quando a trilha passa de novo perto do carro)
    ida = f"car_stop: {{name: Inicio, lat: {H[1]}, lon: {H[0]}}}\nroute: out-and-back\n"
    km, carro, _, av, _, _ = gerar(t, ida, gpx=gpx([(H, (-42.954, -22.5), 4), ((-42.954, -22.5), (-42.9595, -22.5), 4), ((-42.9595, -22.5), M, 4)]))
    assert carro["cortado_km"] + carro["cortado_fim_km"] < 0.2 and "velocidade" not in av, (carro, av)

    # bin/tripmap access: a pergunta e os fatos, sem gerar nada
    osm(t, no_g={"barrier": "gate", "locked": "yes"}); *_, out = gerar(t, so_acesso=True)
    assert "portão marcado como fechado" in out and "-22.50000, -42.98000" in out and "car_stop: {name, lat, lon}" in out, out
    assert not (t / "trip/output/teste_ida_volta.gpx").exists()
    # Sem partida legível (sandbox, arquivo vazio): confere a partir da cidade mais próxima, e a via de clientes aparece
    NOS[7] = P
    osm(t, via_g={"access": "customers"}, cidade=True); *_, out = gerar(t, so_acesso=True, partida=None)
    assert "conferi a partir de Vila" in out and "só para clientes" in out and "car_stop" in out, out
    # O traçado começa por 2 km de estrada: avisa que talvez dê para ir de carro; com car_stop, não
    osm(t); curto = ((G, "Portao"), (M, "Morro"))
    g_pe = gpx([(G, M, 4)])
    assert "talvez passe" in gerar(t, gpx=g_pe, pontos=curto)[3]
    assert "talvez passe" not in gerar(t, CS, gpx=g_pe, pontos=curto)[3]
    # car_stop mal escrito para com mensagem clara
    (t / "trip/trip.yaml").write_text("name: T\nshort_name: t\npoints: [{name: A, lat: -22.5, lon: -42.96}]\ncar_stop: Portao\n")
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts/roteiro.py"), "bbox", str(t / "trip")], capture_output=True, text=True)
    assert p.returncode and "car_stop precisa de lat e lon" in p.stderr, p.stderr
# Portão só para clientes no começo de uma via só para clientes: um aviso, não dois iguais
sys.path.insert(0, str(RAIZ / "scripts"))
import ida_volta
_o = {"tipo": "customers", "km": 9.9, "km_fim": 9.9, "faltam_km": 0.1, "lat": -22.5, "lon": -42.98, "nome": "", "osm": "node/1"}
assert len(ida_volta.avisos_de([_o, dict(_o, km_fim=10.0, osm="way/2")], None)) == 1
assert len(ida_volta.avisos_de([_o, dict(_o, km=5.0, faltam_km=5.0)], None)) == 2
print("teste_acesso ok")
