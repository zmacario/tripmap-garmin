#!/usr/bin/env python3
"""Limites oficiais de áreas protegidas que a trilha atravessa (nome e categoria), para a ficha.

Fontes (pacote regional, fontes.areas_protegidas):
  snaspe_cl: Chile, SNASPE (parques, reservas e monumentos naturais do Estado, CONAF), camada da IDE da
             Superintendencia del Medio Ambiente (ArcGIS REST, consulta pelo retângulo do roteiro)
  ign_ar:    Argentina, "area_protegida" do Instituto Geográfico Nacional (WFS, inclui os parques nacionais da APN)
  anp_pe:    Peru, ANP do SERNANP (nacionais, regionais e privadas). O WFS do SERNANP estava fora do ar (HTTP 500,
             dez/2026); usa a cópia de 2023 publicada no ArcGIS Online do Banco Mundial (consulta por retângulo)
  snap_uy:   Uruguai, áreas do SNAP (Ministerio de Ambiente, camada c531): shapefile nacional pequeno (~2 MB);
             só as "Ingresada al SNAP" (as propostas são círculos aproximados)
  siam_py:   Paraguai, áreas silvestres protegidas do SIAM/MADES: não há consulta por retângulo; lê a lista e a
             página de cada área (~140, uns 10 min, uma requisição por vez) e guarda o país inteiro por
             AREAS_NACIONAL_DIAS dias (180)
  sernap_bo: Bolívia, áreas protegidas nacionais do SERNAP na cópia da MapBiomas Bolivia (CC BY 4.0): shapefile
             nacional pequeno (~1,4 MB, Google Drive); o GeoBolivia (WFS) não responde e o SERNAP não publica vetores
  osm:       reserva quando a fonte oficial falha: áreas do próprio extrato (boundary=national_park/protected_area,
             leisure=nature_reserve); uso: areas_oficiais.py osm TRACADO SAIDA FEICOES.geojsonseq

Uso: areas_oficiais.py FONTE TRACADO.geojson SAIDA.geojson
Grava as áreas que tocam o traçado (ou o polígono do roteiro, sem traçado), com nome, categoria e fonte.
Cada consulta fica em cache (data/areas/<fonte>/, AREAS_CACHE muda a pasta): por AREAS_DIAS dias (30) o cache
responde sem ir ao servidor; depois disso consulta de novo e, se o servidor falhar, usa o cache antigo e avisa.
Falha sem cache só gera aviso: o mapa continua com as áreas do OSM.
"""
import io, json, math, os, re, struct, sys, time, urllib.parse, urllib.request, zipfile
from pathlib import Path

from shapely.geometry import LinearRing, MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
from nomes import nome_proprio  # noqa: E402
import fontes  # noqa: E402
from i18n import t  # noqa: E402

UA = {"User-Agent": "tripmap-garmin/0.2"}
SMA = fontes.url("snaspe_cl")   # endereços em scripts/fontes.py
IGN = fontes.url("ign_ar")
FONTES = {"snaspe_cl": "SNASPE/CONAF (IDE SMA, Chile)", "ign_ar": "IGN Argentina (áreas protegidas)",
          "anp_pe": t("sources.area_anp_pe"), "snap_uy": "SNAP, Ministerio de Ambiente (Uruguay)",
          "siam_py": "SIAM/MADES (Paraguay)", "sernap_bo": "SERNAP (Bolivia), via MapBiomas Bolivia, CC BY 4.0",
          "osm": "OpenStreetMap"}


def rotulo_fonte(fonte):
    """OSM como reserva de uma fonte oficial que falhou (AREAS_RESERVA=1) leva o aviso na ficha."""
    if fonte == "osm" and os.environ.get("AREAS_RESERVA", "1") == "1":
        return t("sources.area_osm_fallback")
    return FONTES[fonte]


def pegar(url, timeout=45):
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


def pegar_bytes(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def anp_pe(bbox):
    q = {"geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope", "inSR": "4326",
         "spatialRel": "esriSpatialRelIntersects", "outFields": "ANP_CATE,ANP_NOMB,Clase,ANPC_NOMB,ANPC_CAT",
         "returnGeometry": "true", "outSR": "4326", "maxAllowableOffset": "0.0005", "f": "geojson"}
    d = pegar(fontes.url("anp_pe") + "?" + urllib.parse.urlencode(q))
    if "error" in d:
        raise RuntimeError(d["error"].get("message", "erro do ArcGIS"))
    out = []
    for f in d.get("features", []):
        p = f.get("properties") or {}
        nome = (p.get("ANP_NOMB") or p.get("ANPC_NOMB") or "").strip()
        cat = (p.get("ANP_CATE") or p.get("ANPC_CAT") or "").strip()
        if nome and f.get("geometry"):
            # o nome da cópia vem sem a categoria (ex.: "Huascarán"): a ficha mostra "Parque Nacional Huascarán"
            if cat and not nome.lower().startswith(cat.lower()):
                nome = f"{cat} {nome}"
            out.append((nome, cat or (p.get("Clase") or ""), shape(f["geometry"]).buffer(0)))
    return out


def ler_shapefile(shp, dbf, cod="latin-1"):
    """[(atributos, anéis)] de um shapefile de polígonos (tipo 5, ou 15/25 com Z/M), sem bibliotecas externas."""
    n_reg, tam_cab, tam_reg = struct.unpack("<IHH", dbf[4:12])
    campos, pos = [], 32
    while dbf[pos] != 0x0D:
        nome_c = dbf[pos:pos + 11].split(b"\0")[0].decode("ascii")
        campos.append((nome_c, chr(dbf[pos + 11]), dbf[pos + 16])); pos += 32
    regs = []
    for i in range(n_reg):
        r = dbf[tam_cab + i * tam_reg: tam_cab + (i + 1) * tam_reg]
        if r[:1] == b"*":
            regs.append(None); continue
        at, p_ = {}, 1
        for nome_c, tipo, tam in campos:
            v = r[p_:p_ + tam].decode(cod, "replace").replace("\x00", "").strip(); p_ += tam
            at[nome_c] = v
        regs.append(at)
    if struct.unpack(">i", shp[0:4])[0] != 9994:
        raise ValueError("não é um shapefile")
    out, pos, k = [], 100, 0
    while pos + 8 <= len(shp):
        _, tam = struct.unpack(">ii", shp[pos:pos + 8]); conteudo = shp[pos + 8: pos + 8 + tam * 2]; pos += 8 + tam * 2
        at = regs[k] if k < len(regs) else None; k += 1
        if at is None or struct.unpack("<i", conteudo[:4])[0] not in (5, 15, 25):
            continue                             # 15/25 = PolygonZ/PolygonM (MapBiomas): o XY vem igual, o Z/M depois
        n_partes, n_pts = struct.unpack("<ii", conteudo[36:44])
        partes = list(struct.unpack(f"<{n_partes}i", conteudo[44:44 + 4 * n_partes])) + [n_pts]
        base = 44 + 4 * n_partes
        pts = [struct.unpack("<dd", conteudo[base + 16 * j: base + 16 * j + 16]) for j in range(n_pts)]
        out.append((at, [pts[partes[j]:partes[j + 1]] for j in range(n_partes)]))
    return out


def snap_uy(bbox):
    with zipfile.ZipFile(io.BytesIO(pegar_bytes(fontes.url("snap_uy"), timeout=90))) as z:
        nomes_z = z.namelist()
        ler = lambda ext: z.read(next(n for n in nomes_z if n.lower().endswith(ext)))
        cst = next((n for n in nomes_z if n.lower().endswith((".cst", ".cpg"))), None)
        cod = z.read(cst).decode("ascii", "ignore").strip() if cst else "latin-1"
        regs = ler_shapefile(ler(".shp"), ler(".dbf"), cod or "latin-1")
    caixa = Polygon([(bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[2], bbox[3]), (bbox[0], bbox[3])])
    out = []
    for at, aneis in regs:
        if not at.get("estadoavan", "").lower().startswith("ingresada"):
            continue                           # propostas: círculo aproximado, sem limite legal
        g = esri_para_shapely({"rings": [list(a) for a in aneis]})
        if g is not None and at.get("nombre") and g.intersects(caixa):
            cat = at.get("categoria", "")
            out.append((at["nombre"], "" if cat in ("N/A", "") else cat, g))
    return out


def sernap_bo(bbox):
    dados = pegar_bytes(fontes.url("sernap_bo"), timeout=90)
    if not dados.startswith(b"PK"):            # o Google Drive às vezes devolve uma página HTML em vez do arquivo
        raise RuntimeError("o link da MapBiomas não devolveu o zip das áreas protegidas")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        nomes_z = z.namelist()
        ler = lambda ext: z.read(next(n for n in nomes_z if n.lower().endswith(ext)))
        cpg = next((n for n in nomes_z if n.lower().endswith((".cpg", ".cst"))), None)
        cod = z.read(cpg).decode("ascii", "ignore").strip() if cpg else "utf-8"
        regs = ler_shapefile(ler(".shp"), ler(".dbf"), cod or "utf-8")
    caixa = Polygon([(bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[2], bbox[3]), (bbox[0], bbox[3])])
    out = []
    for at, aneis in regs:
        g = esri_para_shapely({"rings": [list(a) for a in aneis]})
        nome = at.get("Nombre") or at.get("NAME_STD") or ""
        if g is not None and nome and g.intersects(caixa):
            cat = at.get("Categoria", "")       # "Toro Toro" -> "Parque Nacional Toro Toro", como no Peru
            nome_c = nome if not cat or nome.lower().startswith(cat.lower()) else f"{cat} {nome}"
            out.append((nome_c, cat, g))      # área com duas categorias vem em duas partes (ex.: Madidi PN e ANMI)
    return out


SIAM_BASE = "https://apps.mades.gov.py"


def siam_nacional():
    """Todas as áreas do SIAM (nome, categoria, geometria), lidas página a página. Uma requisição por vez."""
    html = pegar_bytes(fontes.url("siam_py"), timeout=60).decode("utf-8", "replace")
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)
    itens = []
    for ln in linhas:
        tds = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", ln, re.S)]
        m = re.search(r'href="(/siam/portal/area-protegida/\d+)"', ln)
        if m and len(tds) >= 5:
            itens.append((tds[1], tds[4], m.group(1)))
    if not itens:
        raise RuntimeError("lista do SIAM sem áreas (o formato da página mudou?)")
    print(t("cli.siam_reading", n=len(itens), days=os.environ.get('AREAS_NACIONAL_DIAS', '180')), file=sys.stderr)
    out, falhas = [], 0
    for nome, tipo, caminho in itens:
        try:
            pg = pegar_bytes(SIAM_BASE + caminho, timeout=60).decode("utf-8", "replace")
        except Exception:   # noqa: BLE001  (uma página fora não derruba o país inteiro)
            falhas += 1; continue
        m = re.search(r'let geoJsonAsp\s*=\s*"((?:[^"\\]|\\.)*)"', pg)
        if not m or not m.group(1):
            continue                           # área sem geometria publicada
        try:
            g = shape(json.loads(json.loads('"' + m.group(1) + '"'))).buffer(0)
        except (ValueError, TypeError, AttributeError):
            continue
        cats = []
        tab = re.search(r"CATEGORIA DE MANEJO.*?</table>", pg, re.S | re.I)
        if tab:
            for ln in re.findall(r"<tr[^>]*>(.*?)</tr>", tab.group(0), re.S):
                tds = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", ln, re.S)]
                if len(tds) >= 3:
                    d_ = re.match(r"(\d{2})/(\d{2})/(\d{4})", tds[2])
                    cats.append(((d_.group(3) + d_.group(2) + d_.group(1)) if d_ else "", tds[0]))
        cat = max(cats)[1] if cats else ""
        out.append({"nome": nome, "categoria": cat, "geometry": mapping(g.simplify(0.0003))})
        time.sleep(0.3)
    if not out:
        raise RuntimeError("nenhuma área do SIAM com geometria")
    if falhas:
        print(t("warn") + t("cli.siam_pages_failed", n=falhas), file=sys.stderr)
    return out


def siam_py(bbox):
    arq = pasta_cache("siam_py") / "nacional.json"
    dias = float(os.environ.get("AREAS_NACIONAL_DIAS", "180"))
    dados = None
    if arq.exists():
        d = json.loads(arq.read_text(encoding="utf-8"))
        if (time.time() - d["quando"]) / 86400 <= dias:
            dados = d["areas"]
    if dados is None:
        try:
            dados = siam_nacional()
            arq.parent.mkdir(parents=True, exist_ok=True)
            tmp = arq.with_suffix(".tmp")
            tmp.write_text(json.dumps({"quando": time.time(), "areas": dados}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(arq)
        except Exception as e:
            if not arq.exists():
                raise
            d = json.loads(arq.read_text(encoding="utf-8"))   # nacional antigo: melhor que nada
            dados = d["areas"]
            fontes.registrar("siam_py", e, t("sources.cache_days", n=f"{(time.time() - d['quando']) / 86400:.0f}"))
    caixa = Polygon([(bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[2], bbox[3]), (bbox[0], bbox[3])])
    return [(a["nome"], a["categoria"], shape(a["geometry"])) for a in dados if shape(a["geometry"]).intersects(caixa)]


def pasta_cache(fonte):
    return Path(os.environ.get("AREAS_CACHE") or Path(__file__).resolve().parent.parent / "data" / "areas") / fonte


def ler_cache(fonte, bbox):
    """(áreas, idade em dias) da consulta guardada mais nova cujo retângulo cobre bbox, ou (None, None)."""
    melhor = None
    for arq in pasta_cache(fonte).glob("*.json"):
        try:
            d = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        b = d.get("bbox") or []
        if len(b) == 4 and b[0] <= bbox[0] and b[1] <= bbox[1] and b[2] >= bbox[2] and b[3] >= bbox[3]:
            if melhor is None or d["quando"] > melhor["quando"]:
                melhor = d
    if melhor is None:
        return None, None
    areas = [(a["nome"], a["categoria"], shape(a["geometry"])) for a in melhor["areas"]]
    return areas, (time.time() - melhor["quando"]) / 86400


def gravar_cache(fonte, bbox, areas):
    pasta = pasta_cache(fonte); pasta.mkdir(parents=True, exist_ok=True)
    d = {"bbox": list(bbox), "quando": time.time(),
         "areas": [{"nome": n, "categoria": c, "geometry": mapping(g)} for n, c, g in areas]}
    arq = pasta / ("_".join(f"{v:.2f}" for v in bbox) + ".json")
    tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); tmp.replace(arq)


def anotar_uso(fonte, quando):
    """Data do download para o bloco "Fontes e datas" (a do SIAM é a da lista nacional, mais velha que a consulta)."""
    nacional = pasta_cache(fonte) / "nacional.json"
    if nacional.is_file():
        quando = min(quando, json.loads(nacional.read_text(encoding="utf-8"))["quando"])
    fontes.usar(fonte, baixado=fontes.dia(quando))


def consultar(fonte, bbox):
    """Áreas no retângulo, pelo cache recente, pelo servidor ou, com o servidor fora, pelo cache antigo."""
    # retângulo arredondado para fora (0,05°): roteiros vizinhos aproveitam a mesma consulta
    bbox = (math.floor(bbox[0] * 20) / 20, math.floor(bbox[1] * 20) / 20, math.ceil(bbox[2] * 20) / 20, math.ceil(bbox[3] * 20) / 20)
    areas, idade = ler_cache(fonte, bbox)
    if areas is not None and idade <= float(os.environ.get("AREAS_DIAS", "30")):
        anotar_uso(fonte, time.time() - idade * 86400)
        return areas, f"cache de {idade:.0f} dia(s)"
    try:
        novas = {"snaspe_cl": snaspe_cl, "ign_ar": ign_ar, "anp_pe": anp_pe, "snap_uy": snap_uy, "siam_py": siam_py,
                 "sernap_bo": sernap_bo}[fonte](bbox)
    except Exception as e:   # servidor fora, resposta de erro ou JSON inválido
        if areas is None:
            raise
        print(t("warn") + t("cli.source_cache_days", src=fonte, err=str(e)[:80], days=f"{idade:.0f}"), file=sys.stderr)
        fontes.registrar(fonte, e, t("sources.cache_days", n=f"{idade:.0f}"))
        anotar_uso(fonte, time.time() - idade * 86400)
        return areas, f"cache antigo, {idade:.0f} dia(s)"
    gravar_cache(fonte, bbox, novas)
    anotar_uso(fonte, time.time())
    return novas, "servidor"


def osm(arq_feicoes, alvo):
    out = []
    with open(arq_feicoes, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip().lstrip("\x1e")
            if not linha:
                continue
            ft = json.loads(linha); p = ft.get("properties") or {}
            if not (p.get("boundary") in ("national_park", "protected_area") or p.get("leisure") == "nature_reserve"):
                continue
            if not p.get("name") or (ft.get("geometry") or {}).get("type") not in ("Polygon", "MultiPolygon"):
                continue
            g = shape(ft["geometry"]).buffer(0)
            if g.intersects(alvo):
                out.append((p["name"], p.get("protection_title") or "", g))
    linha_ = alvo.geom_type in ("LineString", "MultiLineString")   # mais traçado dentro primeiro
    # empate (as duas contêm o traçado inteiro): a área menor, que é a do parque, não a reserva da biosfera
    out.sort(key=lambda a: (-round(a[2].intersection(alvo).length if linha_ else a[2].intersection(alvo).area, 6), a[2].area))
    return out[:3]


def main(fonte, arq_tracado, saida, arq_feicoes=None):
    alvo = shape(json.loads(Path(arq_tracado).read_text(encoding="utf-8"))["geometry"])
    try:
        areas, origem = (osm(arq_feicoes, alvo), "extrato") if fonte == "osm" else consultar(fonte, alvo.bounds)
    except Exception as e:
        if fonte != "osm":
            fontes.registrar(fonte, e, t("sources.area_from_osm"))
        sys.exit(t("cli.source_no_cache", src=fonte, err=f"{type(e).__name__}: {str(e)[:120]}"))
    feats, vistos = [], set()
    for nome, cat, g in areas:
        if not g.intersects(alvo) or nome in vistos:
            continue
        vistos.add(nome)
        if isinstance(g, (Polygon, MultiPolygon)):
            g = g.simplify(0.0005)
        feats.append({"type": "Feature", "geometry": mapping(g),
                      "properties": {"nome": nome_proprio(nome), "categoria": cat, "fonte": rotulo_fonte(fonte)}})
    Path(saida).write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
    print(t("cli.areas_found", src=fonte, origin=origem, n=len(areas), k=len(feats),
            names="; ".join(f["properties"]["nome"] for f in feats)), file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[1] not in FONTES or (sys.argv[1] == "osm") != (len(sys.argv) == 5):
        sys.exit(__doc__)
    main(*sys.argv[1:])
