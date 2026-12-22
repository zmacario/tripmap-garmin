#!/usr/bin/env python3
"""scripts/areas_oficiais.py sem internet: respostas falsas do ArcGIS (Chile) e do WFS do IGN (Argentina)."""
import io
import json
import os
import sys
import zipfile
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

    # Peru: cópia do SERNANP no ArcGIS (GeoJSON); o nome ganha a categoria na frente
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString",
                                "coordinates": [[-77.60, -9.30], [-77.55, -9.32]]}}))
    huas = {"type": "Polygon", "coordinates": [[[-77.8, -9.6], [-77.2, -9.6], [-77.2, -8.6], [-77.8, -8.6], [-77.8, -9.6]]]}
    ao.pegar = lambda url, timeout=90: {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"ANP_NOMB": "Huascarán", "ANP_CATE": "Parque Nacional", "Clase": "ANP Nacional"},
         "geometry": huas}]}
    ao.main("anp_pe", trac, t / "pe.geojson")
    fs = json.loads((t / "pe.geojson").read_text())["features"]
    assert [f["properties"]["nome"] for f in fs] == ["Parque Nacional Huascarán"], fs

    # Uruguai: shapefile c531 montado aqui (um polígono ingresado e uma proposta em círculo)
    import struct
    def shp_dbf(regs, campos=(("estadoavan", 40), ("nombre", 60), ("categoria", 30)), cod="latin-1"):
        cab = 32 + 32 * len(campos) + 1; tam = 1 + sum(c[1] for c in campos)
        dbf = bytearray(struct.pack("<B3BIHH20x", 3, 126, 12, 21, len(regs), cab, tam))
        for n, l in campos:
            dbf += n.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([l, 0]) + b"\0" * 14
        dbf += b"\r"
        corpo = b""
        for i, (at, anel) in enumerate(regs, 1):
            dbf += b" " + b"".join(at[n].encode(cod).ljust(l) for n, l in campos)
            pts = b"".join(struct.pack("<dd", x, y) for x, y in anel)
            c = struct.pack("<i4dii", 5, 0, 0, 0, 0, 1, len(anel)) + struct.pack("<i", 0) + pts
            corpo += struct.pack(">ii", i, len(c) // 2) + c
        shp = struct.pack(">i20xi", 9994, (100 + len(corpo)) // 2) + struct.pack("<ii4d4d", 1000, 5, 0, 0, 0, 0, 0, 0, 0, 0) + corpo
        return shp, bytes(dbf)
    horario = [(-54.6, -33.0), (-54.6, -32.8), (-54.3, -32.8), (-54.3, -33.0), (-54.6, -33.0)]   # sentido horário = externo
    shp, dbf = shp_dbf([({"estadoavan": "Ingresada al SNAP", "nombre": "Quebrada de los Cuervos y Sierras del Yerbal",
                          "categoria": "Paisaje Protegido"}, horario),
                        ({"estadoavan": "Propuesta en elaboración/estudio", "nombre": "Proposta Teste", "categoria": "N/A"}, horario)])
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as z:
        z.writestr("c531Polygon.shp", shp); z.writestr("c531Polygon.dbf", dbf); z.writestr("c531Polygon.cst", "ISO-8859-1")
    ao.pegar_bytes = lambda url, timeout=60: zbuf.getvalue()
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-54.46, -32.93], [-54.45, -32.92]]}}))
    ao.main("snap_uy", trac, t / "uy.geojson")
    fs = json.loads((t / "uy.geojson").read_text())["features"]
    assert [f["properties"]["nome"] for f in fs] == ["Quebrada de los Cuervos y Sierras del Yerbal"], fs
    assert fs[0]["properties"]["categoria"] == "Paisaje Protegido", fs

    # Paraguai: lista do SIAM e página de cada área com o GeoJSON numa string JS
    ybycui = json.dumps({"type": "GeometryCollection", "geometries": [{"type": "MultiPolygon", "coordinates": [[[
        [-56.90, -26.10], [-56.90, -26.00], [-56.75, -26.00], [-56.75, -26.10], [-56.90, -26.10]]]]}]})
    js = json.dumps(ybycui)   # string JSON escapada, como a página publica
    paginas = {
        "/siam/portal/indicadores/biodiversidad": '<table><tr><td>ASP_008</td><td>Ybycuí</td><td>PARAGUARI</td><td>5.000</td>'
            '<td>Areas Silvestres Protegidas del Sub Sistema Público</td><td><a href="/siam/portal/area-protegida/8">ver</a></td></tr>'
            '<tr><td>ASP_099</td><td>Sem Geometria</td><td>X</td><td>1</td><td>Privado</td>'
            '<td><a href="/siam/portal/area-protegida/99">ver</a></td></tr></table>',
        "/siam/portal/area-protegida/8": '<script>// geojsonasp = "lixo"\n let geoJsonAsp = ' + js + ';\n</script>'
            '<table><tr><th>CATEGORIA DE MANEJO</th><th>INSTRUMENTO</th><th>FECHA</th></tr>'
            '<tr><td>Reserva</td><td>Decreto antigo</td><td>01/01/1960</td></tr>'
            '<tr><td>Parque Nacional</td><td>Decreto Nº 32.772</td><td>16/05/1973</td></tr></table>',
        "/siam/portal/area-protegida/99": '<script>let geoJsonAsp = "";</script>'}
    ao.pegar_bytes = lambda url, timeout=60: paginas[url.split("apps.mades.gov.py", 1)[1]].encode()
    ao.time.sleep = lambda s_: None
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-56.85, -26.08], [-56.84, -26.07]]}}))
    ao.main("siam_py", trac, t / "py.geojson")
    fs = json.loads((t / "py.geojson").read_text())["features"]
    assert [(f["properties"]["nome"], f["properties"]["categoria"]) for f in fs] == [("Ybycuí", "Parque Nacional")], fs
    assert (Path(os.environ["AREAS_CACHE"]) / "siam_py" / "nacional.json").exists()

    # Bolívia: shapefile da MapBiomas (UTF-8, Nombre/Categoria); área com duas categorias vem em duas partes
    campos_bo = (("Nombre", 60), ("Categoria", 60))
    tt = [(-65.87, -18.17), (-65.87, -18.03), (-65.67, -18.03), (-65.67, -18.17), (-65.87, -18.17)]
    longe = [(-68.0, -14.0), (-68.0, -13.0), (-67.0, -13.0), (-67.0, -14.0), (-68.0, -14.0)]
    shp, dbf = shp_dbf([({"Nombre": "Toro Toro", "Categoria": "Parque Nacional"}, tt),
                        ({"Nombre": "Madidi", "Categoria": "Área Natural de Manejo Integrado"}, longe)], campos_bo, "utf-8")
    # a MapBiomas grava PolygonZ (tipo 15): mesmo XY, com Z e M depois dos pontos
    def para_z(shp):
        out, pos = bytearray(shp[:100]), 100
        out[32:36] = struct.pack("<i", 15)
        while pos + 8 <= len(shp):
            n_, tam = struct.unpack(">ii", shp[pos:pos + 8]); c = bytearray(shp[pos + 8: pos + 8 + tam * 2]); pos += 8 + tam * 2
            n_pts = struct.unpack("<i", c[40:44])[0]
            c[0:4] = struct.pack("<i", 15); c += struct.pack("<2d", 0, 0) + b"\0" * 8 * n_pts + struct.pack("<2d", 0, 0) + b"\0" * 8 * n_pts
            out += struct.pack(">ii", n_, len(c) // 2) + c
        out[24:28] = struct.pack(">i", len(out) // 2)
        return bytes(out)
    shp = para_z(shp)
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as z:
        z.writestr("04_PROTECTED_AREAS_NATIONAL.shp", shp); z.writestr("04_PROTECTED_AREAS_NATIONAL.dbf", dbf)
        z.writestr("04_PROTECTED_AREAS_NATIONAL.cpg", "UTF-8")
    ao.pegar_bytes = lambda url, timeout=60: zbuf.getvalue()
    trac.write_text(json.dumps({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-65.7655, -18.1217], [-65.7723, -18.1140]]}}))
    ao.main("sernap_bo", trac, t / "bo.geojson")
    fs = json.loads((t / "bo.geojson").read_text())["features"]
    assert [(f["properties"]["nome"], f["properties"]["categoria"]) for f in fs] == [("Parque Nacional Toro Toro", "Parque Nacional")], fs
    assert "MapBiomas" in fs[0]["properties"]["fonte"], fs
    # o Google Drive devolveu HTML (aviso de vírus, cota): falha clara, e o gerar_roteiro cai no OSM
    ao.pegar_bytes = lambda url, timeout=60: b"<html>Google Drive</html>"
    try:
        ao.sernap_bo((-65.8, -18.2, -65.7, -18.1)); raise AssertionError("aceitou HTML no lugar do zip")
    except RuntimeError:
        pass
print("teste_areas ok")
