#!/usr/bin/env python3
"""Catálogo das fontes de dados e registro das que falharam numa geração.

O catálogo (FONTES) diz, para cada id usado em regions/*/region.yaml (fontes.saude, fontes.areas_protegidas,
fontes.relevo), o nome que aparece para o usuário, o país (vazio = global), o endereço do serviço e um endereço
barato para testar se ele responde (scripts/validar_pacote.py --rede). Endereço mudou? Corrija aqui: os scripts
que baixam os dados leem daqui.

Registro de falhas: gerar_roteiro.sh exporta FONTES_FALHAS (um arquivo .jsonl na pasta de trabalho) e
FONTES_PACOTE. Cada script que cai numa reserva (cache antigo, fonte seguinte, OSM) chama registrar(). No fim, o
relatório e a ficha dizem qual fonte falhou e o que entrou no lugar. Sem FONTES_FALHAS, registrar() não faz nada.
O registro nunca guarda o roteiro, a partida nem a consulta completa: só o endereço base do serviço e o erro.

Uso:
  fontes.py registrar FONTE RESERVA ERRO [--se-novo]   (para os scripts de shell)
  fontes.py relatorio ARQ.jsonl                         (bloco "fontes com falha" do fim da geração)
"""
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path

REPO = "https://github.com/zmacario/tripmap-garmin"
CATEGORIAS = ("saude", "areas_protegidas", "relevo")

FONTES = {
    # --- saúde ---
    "cnes": {"nome": "CNES/DataSUS (Brasil)", "categoria": "saude", "pais": "BR",
             "url": "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos",
             "teste": "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos?codigo_uf=33&codigo_tipo_unidade=5&limit=1",
             "script": "scripts/fetch_cnes.py"},
    "deis_cl": {"nome": "DEIS/MINSAL (Chile)", "categoria": "saude", "pais": "CL",
                "url": "https://datos.gob.cl/api/3/action/package_show?id=3bf4cf7c-f638-4735-9a01-f65faae4beca",
                "script": "scripts/saude_oficial.py"},
    "refes_ar": {"nome": "REFES/SISA (Argentina)", "categoria": "saude", "pais": "AR",
                 "url": "https://sisa.msal.gov.ar/datos/descargas/georef/files/refes_georef.zip",
                 "script": "scripts/saude_oficial.py"},
    "ipress_pe": {"nome": "IPRESS/SUSALUD (Perú)", "categoria": "saude", "pais": "PE",
                  "url": "https://www.datosabiertos.gob.pe/api/3/action/package_show?id=minsa-ipress",
                  "script": "scripts/saude_oficial.py"},
    "asse_uy": {"nome": "ASSE, unidades asistenciales (Uruguay)", "categoria": "saude", "pais": "UY",
                "url": "https://catalogodatos.gub.uy/api/3/action/package_show?id=unidades-asistenciales-de-asse",
                "script": "scripts/saude_oficial.py"},
    # --- áreas protegidas ---
    "curados": {"nome": "parques curados do pacote (dados/parques.yaml)", "categoria": "areas_protegidas", "pais": "",
                "local": True, "script": "regions/<país>/dados/parques.yaml"},
    "snaspe_cl": {"nome": "SNASPE/CONAF (IDE SMA, Chile)", "categoria": "areas_protegidas", "pais": "CL",
                  "url": "https://ideserver.sma.gob.cl/arcgis/rest/services/IDE/Areas_proteccion_oficial2/MapServer/41/query",
                  "teste": "https://ideserver.sma.gob.cl/arcgis/rest/services/IDE/Areas_proteccion_oficial2/MapServer/41?f=json",
                  "script": "scripts/areas_oficiais.py"},
    "ign_ar": {"nome": "IGN Argentina (áreas protegidas)", "categoria": "areas_protegidas", "pais": "AR",
               "url": "https://wms.ign.gob.ar/geoserver/ows",
               "teste": "https://wms.ign.gob.ar/geoserver/ows?service=WFS&version=1.1.0&request=DescribeFeatureType&typeName=ign:area_protegida",
               "script": "scripts/areas_oficiais.py"},
    "anp_pe": {"nome": "ANP do SERNANP (cópia de 2023 no ArcGIS Online do Banco Mundial)", "categoria": "areas_protegidas",
               "pais": "PE",
               "url": "https://services.arcgis.com/iQ1dY19aHwbSDYIF/ArcGIS/rest/services/Areas_naturales_protegidas/FeatureServer/0/query",
               "teste": "https://services.arcgis.com/iQ1dY19aHwbSDYIF/ArcGIS/rest/services/Areas_naturales_protegidas/FeatureServer/0?f=json",
               "script": "scripts/areas_oficiais.py"},
    "snap_uy": {"nome": "SNAP, Ministerio de Ambiente (Uruguay)", "categoria": "areas_protegidas", "pais": "UY",
                "url": "https://www.ambiente.gub.uy/geoservicios/descargar-shape/c531?n=areas-protegidas-del-snap",
                "script": "scripts/areas_oficiais.py"},
    "siam_py": {"nome": "SIAM/MADES, áreas silvestres protegidas (Paraguay)", "categoria": "areas_protegidas", "pais": "PY",
                "url": "https://apps.mades.gov.py/siam/portal/indicadores/biodiversidad",
                "script": "scripts/areas_oficiais.py"},
    "sernap_bo": {"nome": "SERNAP, áreas protegidas nacionais (Bolivia), cópia da MapBiomas Bolivia", "categoria": "areas_protegidas",
                  "pais": "BO",
                  "url": "https://drive.google.com/uc?export=download&id=1vioHwxZu1rNhuhhNabrTUI4NtCm45U0v",
                  "script": "scripts/areas_oficiais.py"},
    # --- relevo ---
    "anadem": {"nome": "ANADEM v1 (ANA/UFRGS)", "categoria": "relevo", "pais": "",
               "url": "https://metadados.snirh.gov.br/files/anadem_v1_tiles/",
               "teste": "https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_23K.tif",
               "script": "scripts/relevo.py"},
    "copernicus": {"nome": "Copernicus DEM GLO-30", "categoria": "relevo", "pais": "",
                   "url": "https://copernicus-dem-30m.s3.amazonaws.com/",
                   "teste": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S23_00_W044_00_DEM/"
                            "Copernicus_DSM_COG_10_S23_00_W044_00_DEM.tif",
                   "script": "scripts/relevo.py"},
    "view1": {"nome": "Viewfinder Panoramas 1\"", "categoria": "relevo", "pais": "",
              "url": "http://viewfinderpanoramas.org/dem1/", "teste": "http://viewfinderpanoramas.org/dem3.html", "script": "pyhgtmap (tools/venv)"},
    "view3": {"nome": "Viewfinder Panoramas 3\"", "categoria": "relevo", "pais": "",
              "url": "http://viewfinderpanoramas.org/dem3/", "teste": "http://viewfinderpanoramas.org/dem3.html", "script": "pyhgtmap (tools/venv)"},
    "srtm1": {"nome": "NASA SRTM 1\" (Earthdata, com cadastro)", "categoria": "relevo", "pais": "",
              "url": "https://e4ftl01.cr.usgs.gov/MEASURES/SRTMGL1.003/", "script": "pyhgtmap (tools/venv)"},
    "srtm3": {"nome": "NASA SRTM 3\" (Earthdata, com cadastro)", "categoria": "relevo", "pais": "",
              "url": "https://e4ftl01.cr.usgs.gov/MEASURES/SRTMGL3.003/", "script": "pyhgtmap (tools/venv)"},
    # --- base de todos os pacotes ---
    "osm": {"nome": "OpenStreetMap (extrato da Geofabrik)", "categoria": "", "pais": "",
            "url": "https://download.geofabrik.de/", "teste": "https://download.geofabrik.de/index-v1.json",
            "script": "scripts/baixar_osm.sh"},
    "natural_earth": {"nome": "Natural Earth (contorno dos países)", "categoria": "", "pais": "",
                      "url": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
                             "ne_10m_admin_0_countries.geojson",
                      "script": "scripts/fronteira.py"},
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


def link_issue(r):
    """Issue já preenchida (modelo .github/ISSUE_TEMPLATE/fonte-quebrada.yml); só dados da fonte, nada do roteiro."""
    q = {"template": "fonte-quebrada.yml", "title": f"Fonte quebrada: {r['fonte']} ({r.get('pacote') or 'global'})",
         "labels": "fonte-quebrada", "pacote": r.get("pacote") or "global", "fonte": r["fonte"],
         "url": r.get("url", ""), "erro": r.get("erro", ""), "reserva": r.get("reserva", "")}
    return f"{REPO}/issues/new?" + urllib.parse.urlencode(q)


def relatorio(arq):
    falhas = ler(arq)
    print(f"fontes_com_falha: {len(falhas)}")
    if not falhas:
        return
    print("ATENÇÃO: o mapa foi gerado, mas estas fontes oficiais falharam e precisam de revisão:")
    for r in falhas:
        pac = r.get("pacote") or "global"
        script = FONTES.get(r["fonte"], {}).get("script", "")
        print(f"- {r['nome']} [{r['fonte']}, pacote {pac}]")
        print(f"    endereço: {r.get('url') or '?'}")
        print(f"    erro: {r.get('erro') or '?'}")
        print(f"    no lugar entrou: {r.get('reserva') or '?'}")
        if script:
            if "rasterio" in (r.get("erro") or ""):
                print("    onde corrigir: neste computador, rode scripts/setup.sh (instala o rasterio)")
            else:
                print(f"    onde corrigir: scripts/fontes.py (endereço) e {script}")
        print(f"    avisar: {link_issue(r)}")
    print("Se a falha se repetir, confira com: scripts/validar_pacote.py --rede "
          + " ".join(sorted({r.get('pacote') for r in falhas if r.get('pacote')})))
    print("Como propor a correção: CONTRIBUTING.md (seção 'Fonte quebrada ou mudou').")


def resumo_ficha(arq):
    """Uma linha curta para a ficha: o que falhou e o que entrou no lugar."""
    falhas = [r for r in ler(arq) if FONTES.get(r["fonte"], {}).get("categoria")]
    if not falhas:
        return ""
    partes = [f"{r['nome']} (usado: {r.get('reserva') or 'reserva'})" for r in falhas]
    txt = ("fontes oficiais indisponíveis" if len(falhas) > 1 else "fonte oficial indisponível") \
        + " nesta geração: " + "; ".join(partes) + "."
    if any(FONTES[r["fonte"]]["categoria"] == "saude" for r in falhas):
        txt += " Hospitais e telefones podem estar incompletos: na dúvida, ligue para os números acima."
    return txt


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 4 and a[0] == "registrar":
        if a[1] not in FONTES:
            sys.exit(f"fonte desconhecida: {a[1]}")
        registrar(a[1], a[3], a[2], se_novo="--se-novo" in a[4:])
    elif len(a) == 2 and a[0] == "relatorio":
        relatorio(a[1])
    else:
        sys.exit(__doc__)
