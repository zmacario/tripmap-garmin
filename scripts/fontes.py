#!/usr/bin/env python3
"""Catálogo das fontes de dados e registro das que falharam numa geração.

O catálogo (FONTES) diz, para cada id usado em regions/*/region.yaml (fontes.saude, fontes.areas_protegidas,
fontes.relevo), o nome que aparece para o usuário, o país (vazio = global), o endereço do serviço e um endereço
barato para testar se ele responde (scripts/validar_pacote.py --rede e, toda semana, scripts/verificar_links.py).
"espera" diz o que a resposta precisa ter: um tipo de arquivo (zip, tif, json) ou um texto da página; sem isso, uma
página de erro com código 200 passaria por boa. "so_local" marca as que recusam os servidores do GitHub, mas atendem
quem gera o mapa em casa (conferido em 2026-12-23). Endereço mudou? Corrija aqui: os scripts que baixam os dados leem daqui.

Registro de falhas: gerar_roteiro.sh exporta FONTES_FALHAS (um arquivo .jsonl na pasta de trabalho) e
FONTES_PACOTE. Cada script que cai numa reserva (cache antigo, fonte seguinte, OSM) chama registrar(). No fim, o
relatório e a ficha dizem qual fonte falhou e o que entrou no lugar. Sem FONTES_FALHAS, registrar() não faz nada.
O registro nunca guarda o roteiro, a partida nem a consulta completa: só o endereço base do serviço e o erro.

Registro de uso: gerar_roteiro.sh exporta também FONTES_USADAS (fontes_usadas.jsonl na pasta de trabalho). Cada script
chama usar() com a data dos dados (vazia se a origem não diz) e a do download; o bloco "Fontes e datas" do relatório
e da ficha sai dali. "dados" no catálogo é a data fixa de uma fonte que não muda.

Uso:
  fontes.py registrar FONTE RESERVA ERRO [--se-novo]   (para os scripts de shell)
  fontes.py relatorio ARQ.jsonl                         (bloco "fontes com falha" do fim da geração)
  fontes.py usar FONTE DADOS BAIXADO [DETALHE] [CONFERIDO]   (datas AAAA[-MM[-DD]] ou vazias)
  fontes.py datas ARQ.jsonl                             (aviso de responsabilidade e bloco "Fontes e datas")
"""
import json
import os
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
from i18n import t  # noqa: E402

REPO = "https://github.com/zmacario/tripmap-garmin"
CATEGORIAS = ("saude", "areas_protegidas", "relevo")

FONTES = {
    # --- saúde ---
    "cnes": {"nome": "CNES/DataSUS (Brasil)", "categoria": "saude", "pais": "BR",
             "url": "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos",
             "teste": "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos?codigo_uf=33&codigo_tipo_unidade=5&limit=1",
             "espera": "json", "so_local": True, "script": "scripts/fetch_cnes.py"},
    "deis_cl": {"nome": "DEIS/MINSAL (Chile)", "categoria": "saude", "pais": "CL",
                "url": "https://datos.gob.cl/api/3/action/package_show?id=3bf4cf7c-f638-4735-9a01-f65faae4beca",
                "espera": "json", "script": "scripts/saude_oficial.py"},
    "refes_ar": {"nome": "REFES/SISA (Argentina)", "categoria": "saude", "pais": "AR",
                 "url": "https://sisa.msal.gov.ar/datos/descargas/georef/files/refes_georef.zip",
                 "espera": "zip", "script": "scripts/saude_oficial.py"},
    "ipress_pe": {"nome": "IPRESS/SUSALUD (Perú)", "categoria": "saude", "pais": "PE",
                  "url": "https://www.datosabiertos.gob.pe/api/3/action/package_show?id=minsa-ipress",
                  "espera": "json", "script": "scripts/saude_oficial.py"},
    "asse_uy": {"nome": "ASSE, unidades asistenciales (Uruguay)", "categoria": "saude", "pais": "UY",
                "url": "https://catalogodatos.gub.uy/api/3/action/package_show?id=unidades-asistenciales-de-asse",
                "espera": "json", "script": "scripts/saude_oficial.py"},
    # --- áreas protegidas ---
    "curados": {"nome": "parques curados do pacote (dados/parques.yaml)", "categoria": "areas_protegidas", "pais": "",
                "local": True, "script": "regions/<país>/dados/parques.yaml"},
    "snaspe_cl": {"nome": "SNASPE/CONAF (IDE SMA, Chile)", "categoria": "areas_protegidas", "pais": "CL",
                  "url": "https://ideserver.sma.gob.cl/arcgis/rest/services/IDE/Areas_proteccion_oficial2/MapServer/41/query",
                  "teste": "https://ideserver.sma.gob.cl/arcgis/rest/services/IDE/Areas_proteccion_oficial2/MapServer/41?f=json",
                  "espera": "json", "script": "scripts/areas_oficiais.py"},
    "ign_ar": {"nome": "IGN Argentina (áreas protegidas)", "categoria": "areas_protegidas", "pais": "AR",
               "url": "https://wms.ign.gob.ar/geoserver/ows",
               "teste": "https://wms.ign.gob.ar/geoserver/ows?service=WFS&version=1.1.0&request=DescribeFeatureType&typeName=ign:area_protegida",
               "espera": "area_protegida", "script": "scripts/areas_oficiais.py"},
    "anp_pe": {"nome": "ANP do SERNANP (cópia de 2023 no ArcGIS Online do Banco Mundial)", "categoria": "areas_protegidas",
               "pais": "PE", "dados": "2023",
               "url": "https://services.arcgis.com/iQ1dY19aHwbSDYIF/ArcGIS/rest/services/Areas_naturales_protegidas/FeatureServer/0/query",
               "teste": "https://services.arcgis.com/iQ1dY19aHwbSDYIF/ArcGIS/rest/services/Areas_naturales_protegidas/FeatureServer/0?f=json",
               "espera": "json", "script": "scripts/areas_oficiais.py"},
    "snap_uy": {"nome": "SNAP, Ministerio de Ambiente (Uruguay)", "categoria": "areas_protegidas", "pais": "UY",
                "url": "https://www.ambiente.gub.uy/geoservicios/descargar-shape/c531?n=areas-protegidas-del-snap",
                "espera": "zip", "script": "scripts/areas_oficiais.py"},
    "siam_py": {"nome": "SIAM/MADES, áreas silvestres protegidas (Paraguay)", "categoria": "areas_protegidas", "pais": "PY",
                "url": "https://apps.mades.gov.py/siam/portal/indicadores/biodiversidad",
                "espera": "/siam/portal/area-protegida/", "script": "scripts/areas_oficiais.py"},
    "sernap_bo": {"nome": "SERNAP, áreas protegidas nacionais (Bolivia), cópia da MapBiomas Bolivia", "categoria": "areas_protegidas",
                  "pais": "BO",
                  "url": "https://drive.google.com/uc?export=download&id=1vioHwxZu1rNhuhhNabrTUI4NtCm45U0v",
                  "espera": "zip", "script": "scripts/areas_oficiais.py"},
    # --- relevo ---
    "anadem": {"nome": "ANADEM v1 (ANA/UFRGS)", "categoria": "relevo", "pais": "",
               "url": "https://metadados.snirh.gov.br/files/anadem_v1_tiles/",
               "teste": "https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_23K.tif",
               "espera": "tif", "so_local": True, "script": "scripts/relevo.py"},
    "copernicus": {"nome": "Copernicus DEM GLO-30", "categoria": "relevo", "pais": "", "dados": "2011-2015",
                   "url": "https://copernicus-dem-30m.s3.amazonaws.com/",
                   "teste": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S23_00_W044_00_DEM/"
                            "Copernicus_DSM_COG_10_S23_00_W044_00_DEM.tif",
                   "espera": "tif", "script": "scripts/relevo.py"},
    "view1": {"nome": "Viewfinder Panoramas 1\"", "categoria": "relevo", "pais": "",
              "url": "http://viewfinderpanoramas.org/dem1/", "teste": "http://viewfinderpanoramas.org/dem1/N46E007.zip", "espera": "zip", "script": "pyhgtmap (tools/venv)"},
    "view3": {"nome": "Viewfinder Panoramas 3\"", "categoria": "relevo", "pais": "",
              "url": "http://viewfinderpanoramas.org/dem3/", "teste": "http://viewfinderpanoramas.org/dem3/SF23.zip", "espera": "zip", "script": "pyhgtmap (tools/venv)"},
    "srtm1": {"nome": "NASA SRTM 1\" (Earthdata, com cadastro)", "categoria": "relevo", "pais": "",
              "url": "https://e4ftl01.cr.usgs.gov/MEASURES/SRTMGL1.003/", "script": "pyhgtmap (tools/venv)"},
    "srtm3": {"nome": "NASA SRTM 3\" (Earthdata, com cadastro)", "categoria": "relevo", "pais": "",
              "url": "https://e4ftl01.cr.usgs.gov/MEASURES/SRTMGL3.003/", "script": "pyhgtmap (tools/venv)"},
    # --- base de todos os pacotes ---
    "osm": {"nome": "OpenStreetMap (extrato da Geofabrik)", "categoria": "", "pais": "",
            "url": "https://download.geofabrik.de/", "teste": "https://download.geofabrik.de/index-v1.json",
            "espera": "json", "script": "scripts/baixar_osm.sh"},
    "natural_earth": {"nome": "Natural Earth (contorno dos países)", "categoria": "", "pais": "",
                      "url": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
                             "ne_10m_admin_0_countries.geojson",
                      "espera": "json", "script": "scripts/fronteira.py"},
}


def url(fonte):
    return FONTES[fonte].get("url", "")


def nome(fonte):
    return FONTES.get(fonte, {}).get("nome", fonte)


def ids_validos(categoria, pais=""):
    """Ids aceitos numa categoria de fontes para o país (globais + os do próprio país) e o osm."""
    pais = (pais or "").upper()
    ok = {k for k, v in FONTES.items() if v["categoria"] == categoria and v["pais"] in ("", pais)}
    return ok | ({"osm"} if categoria != "relevo" else set())


def limpar(texto):
    """Erro sem a consulta das URLs (que traz o retângulo do roteiro) e numa linha só."""
    texto = re.sub(r"(https?://[^\s?'\"]+)\?[^\s'\"]*", r"\1?…", str(texto))
    return " ".join(texto.split())[:200]


def registrar(fonte, erro, reserva, url_=None, se_novo=False):
    """Anota que FONTE falhou e que RESERVA entrou no lugar (no arquivo de FONTES_FALHAS, se definido)."""
    arq = os.environ.get("FONTES_FALHAS")
    if not arq:
        return
    if se_novo and any(x["fonte"] == fonte for x in ler(arq)):
        return
    # endereço do catálogo (fixo) como está; um endereço montado na hora perde a consulta
    u = url_.split("?")[0] if url_ else FONTES.get(fonte, {}).get("url", "")
    reg = {"fonte": fonte, "nome": nome(fonte), "pacote": os.environ.get("FONTES_PACOTE", ""),
           "url": u, "erro": limpar(erro), "reserva": reserva, "quando": time.strftime("%Y-%m-%d %H:%M")}
    with open(arq, "a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")


def ler(arq):
    """Falhas registradas, uma por fonte e endereço (a última reserva vence)."""
    if not arq or not Path(arq).is_file():
        return []
    vistos = {}
    for linha in Path(arq).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(linha)
        except ValueError:
            continue
        chave = (r.get("fonte"), r.get("url"))
        if chave in vistos:
            vistos[chave]["reserva"] = r.get("reserva", vistos[chave]["reserva"])
        else:
            vistos[chave] = r
    return list(vistos.values())


def dia(quando):
    """AAAA-MM-DD de um instante em segundos (mtime de um arquivo, por exemplo)."""
    return time.strftime("%Y-%m-%d", time.localtime(quando))


def usar(fonte, dados="", baixado="", detalhe="", conferido=""):
    """Anota que FONTE entrou neste roteiro, com a data dos dados e a do download (no arquivo de FONTES_USADAS)."""
    arq = os.environ.get("FONTES_USADAS")
    if not arq:
        return
    reg = {"fonte": fonte, "dados": str(dados or FONTES.get(fonte, {}).get("dados", "")), "baixado": str(baixado or ""),
           "conferido": str(conferido or ""), "detalhe": detalhe}
    with open(arq, "a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")


def data_local(s):
    """2026-12-22 no formato do idioma; mês, ano ou período ficam como estão."""
    try:
        return date.fromisoformat(s[:10]).strftime(t("date_format"))
    except ValueError:
        return f"{s[5:]}/{s[:4]}" if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s) else s


def usadas(arq):
    """Uma linha por fonte usada: o que é, nome, data dos dados e data do download. A data que falta é dita, não omitida."""
    regs = {}
    if arq and Path(arq).is_file():
        for linha in Path(arq).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(linha)
            except ValueError:
                continue
            regs[(r["fonte"], r.get("detalhe"))] = r
    ordem = ["osm", "emergencia"] + [k for k, v in FONTES.items() if v["categoria"]] + ["natural_earth"]
    linhas = []
    for r in sorted(regs.values(), key=lambda r: ordem.index(r["fonte"]) if r["fonte"] in ordem else len(ordem)):
        f, detalhe = r["fonte"], r.get("detalhe") or ""
        chave = FONTES.get(f, {}).get("categoria") or f
        nome_ = {"osm": t("sources.name_osm", what=detalhe), "emergencia": detalhe or t("sources.name_no_emergency"),
                 "curados": detalhe, "natural_earth": "Natural Earth", "anp_pe": t("sources.area_anp_pe")}.get(f) or nome(f)
        d = r.get("dados") or ""
        if not d:
            quando = t("sources.no_data_date")
        elif f == "emergencia" or not re.match(r"\d{4}-\d\d(-|$)", d):
            quando = t("sources.data_of", d=data_local(d))
        else:
            quando = t("sources.data_until", d=data_local(d))
        if r.get("conferido"):
            quando += ", " + t("sources.checked_on", d=data_local(r["conferido"]))
        elif f != "emergencia":
            quando += ", " + (t("sources.downloaded_on", d=data_local(r["baixado"])) if r.get("baixado")
                              else t("sources.no_download_date"))
        linhas.append(t("sources.dates_item", what=t(f"sources.what_{chave}"), name=nome_, dates=quando))
    return linhas


def data_osm(arq):
    """Data (no formato do idioma) dos dados do OSM usados; o extrato mais antigo, se houver vários; vazia se algum não diz."""
    if not arq or not Path(arq).is_file():
        return ""
    regs = [json.loads(x) for x in Path(arq).read_text(encoding="utf-8").splitlines() if x.strip()]
    ds = [r.get("dados") or "" for r in regs if r["fonte"] == "osm"]
    return data_local(min(ds)) if ds and all(ds) else ""


def datas(arq):
    print(t("sources.notice"))
    print(t("sources.dates_title") + ":")
    for linha in usadas(arq) or [t("sources.dates_missing")]:
        print("- " + linha)


def link_issue(r):
    """Issue já preenchida (modelo .github/ISSUE_TEMPLATE/broken-source.yml); só dados da fonte, nada do roteiro."""
    q = {"template": "broken-source.yml", "title": f"Broken source: {r['fonte']} ({r.get('pacote') or 'global'})",
         "labels": "broken-source", "pacote": r.get("pacote") or "global", "fonte": r["fonte"],
         "url": r.get("url", ""), "erro": r.get("erro", ""), "reserva": r.get("reserva", "")}
    return f"{REPO}/issues/new?" + urllib.parse.urlencode(q)


def relatorio(arq):
    falhas = ler(arq)
    print(f"fontes_com_falha: {len(falhas)}")
    if not falhas:
        return
    print(t("sources.header"))
    for r in falhas:
        pac = r.get("pacote") or "global"
        script = FONTES.get(r["fonte"], {}).get("script", "")
        print(t("sources.item", name=r["nome"], id=r["fonte"], pkg=pac))
        print("    " + t("sources.url", url=r.get("url") or "?"))
        print("    " + t("sources.error", err=r.get("erro") or "?"))
        print("    " + t("sources.fallback", what=r.get("reserva") or "?"))
        if script:
            if "rasterio" in (r.get("erro") or ""):
                print("    " + t("sources.fix_rasterio"))
            else:
                print("    " + t("sources.fix", script=script))
        print("    " + t("sources.report", url=link_issue(r)))
    print(t("sources.recheck") + " ".join(sorted({r.get('pacote') for r in falhas if r.get('pacote')})))
    print(t("sources.contrib"))


def resumo_ficha(arq):
    """Uma linha curta para a ficha: o que falhou e o que entrou no lugar."""
    todas = ler(arq)
    antigo = "".join(t("sources.osm_old", what=r.get("reserva") or "?") for r in todas if r["fonte"] == "osm")
    falhas = [r for r in todas if FONTES.get(r["fonte"], {}).get("categoria")]
    if not falhas:
        return antigo.strip()
    partes = [t("sources.used", name=r["nome"], what=r.get("reserva") or t("sources.a_fallback")) for r in falhas]
    txt = t("sources.unavailable_many" if len(falhas) > 1 else "sources.unavailable_one") + "; ".join(partes) + "."
    if any(FONTES[r["fonte"]]["categoria"] == "saude" for r in falhas):
        txt += t("sources.health_incomplete")
    return txt + antigo


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 4 and a[0] == "registrar":
        if a[1] not in FONTES:
            sys.exit(f"fonte desconhecida: {a[1]}")
        registrar(a[1], a[3], a[2], se_novo="--se-novo" in a[4:])
    elif len(a) == 2 and a[0] == "relatorio":
        relatorio(a[1])
    elif 4 <= len(a) <= 6 and a[0] == "usar":
        usar(*a[1:])
    elif len(a) == 2 and a[0] == "datas":
        datas(a[1])
    else:
        sys.exit(__doc__)
