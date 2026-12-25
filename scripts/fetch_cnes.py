#!/usr/bin/env python3
"""Baixa estabelecimentos de saúde do CNES (API de Dados Abertos do Ministério da Saúde)
e grava um .osm com POIs para o mapa.

Uso: fetch_cnes.py SAIDA.osm --ufs SP RJ [--tipos 5 7 73] [--bbox minlon minlat maxlon maxlat]
                   [--saida-ufs TODOS.osm]
Dados públicos do SUS/CNES. Só usa coordenadas já presentes na base.
As respostas da API ficam em cache mensal (data/cnes/AAAAMM/UF_tipo.json): o mesmo mês não baixa de novo.
--saida-ufs grava também todos os hospitais e pronto-socorros das UFs, sem recorte (para a ida e volta).
"""
import argparse, json, os, sys, time, urllib.request, urllib.parse
from pathlib import Path
from xml.sax.saxutils import quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402
import i18n  # noqa: E402
T = i18n.t

API = fontes.url("cnes")   # endereços em scripts/fontes.py
UF = {"RO":11,"AC":12,"AM":13,"RR":14,"PA":15,"AP":16,"TO":17,"MA":21,"PI":22,"CE":23,"RN":24,"PB":25,"PE":26,"AL":27,"SE":28,"BA":29,
      "MG":31,"ES":32,"RJ":33,"SP":35,"PR":41,"SC":42,"RS":43,"MS":50,"MT":51,"GO":52,"DF":53}
# tipo de unidade CNES -> (tags OSM, rótulo)
TIPOS = {
    5:  ({"amenity": "hospital", "emergency": "yes"}, "Hospital"),
    7:  ({"amenity": "hospital"}, "Hospital"),
    15: ({"amenity": "hospital", "emergency": "yes"}, "Unid. Mista"),
    20: ({"amenity": "hospital", "emergency": "yes"}, "Pronto Socorro"),
    21: ({"amenity": "hospital", "emergency": "yes"}, "Pronto Socorro"),
    73: ({"amenity": "clinic", "emergency": "yes", "healthcare": "centre"}, "UPA"),
    4:  ({"amenity": "clinic"}, "Policlinica"),
    2:  ({"amenity": "clinic"}, "UBS"),
    1:  ({"amenity": "clinic"}, "Posto Saude"),
    36: ({"amenity": "clinic"}, "Clinica"),
}
LIMIT = 20               # máximo por página da API
CACHE = Path(os.environ.get("CNES_CACHE", Path(__file__).resolve().parent.parent / "data" / "cnes"))
EMERG = {5, 7, 15, 20, 21, 73}   # tipos que entram na ida e volta (hospital e pronto-socorro)
ID_INICIAL = 50_000_000_000  # acima dos IDs reais do OSM, para não colidir

def get(params, tries=5):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "tripmap-garmin/0.2"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r).get("estabelecimentos", [])
        except Exception as e:  # rede instável: tenta de novo com espera crescente
            ultimo = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"falha ao consultar {url}: {ultimo}")

def baixar(cod, tipo):
    """Todas as linhas de uma UF e tipo, do cache do mês ou da API."""
    arq = arquivo(cod, tipo)
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8")), True
    linhas, off = [], 0
    while True:
        rows = get({"codigo_uf": cod, "codigo_tipo_unidade": tipo, "limit": LIMIT, "offset": off})
        linhas += rows
        if len(rows) < LIMIT:
            break
        off += LIMIT
        time.sleep(0.1)
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(linhas, ensure_ascii=False), encoding="utf-8"); tmp.replace(arq)
    return linhas, False


def arquivo(cod, tipo):
    return CACHE / time.strftime("%Y%m") / f"{cod}_{tipo}.json"


def no_osm(f, nid, r, tags, rot):
    lat = float(r["latitude_estabelecimento_decimo_grau"]); lon = float(r["longitude_estabelecimento_decimo_grau"])
    nome = (r.get("nome_fantasia") or r.get("nome_razao_social") or "").strip().title()
    t = dict(tags); t["name"] = f"{nome} ({rot})"
    t["ref:CNES"] = str(r.get("codigo_cnes")); t["source"] = "CNES/DataSUS"
    if r.get("numero_telefone_estabelecimento"):
        t["phone"] = str(r["numero_telefone_estabelecimento"]).strip()
    if "24 HORAS" in (r.get("descricao_turno_atendimento") or ""):
        t["opening_hours"] = "24/7"
    f.write(f"<node id='{nid}' version='1' lat='{lat:.7f}' lon='{lon:.7f}'>")
    f.write("".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in t.items()))
    f.write("</node>\n")


def coords(r):
    try:
        lat = float(r["latitude_estabelecimento_decimo_grau"]); lon = float(r["longitude_estabelecimento_decimo_grau"])
    except (TypeError, ValueError, KeyError):
        return None
    return (lat, lon) if -34 < lat < 6 and -75 < lon < -33 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("saida")
    ap.add_argument("--ufs", nargs="+", required=True)
    ap.add_argument("--tipos", nargs="+", type=int, default=sorted(TIPOS))
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("MINLON", "MINLAT", "MAXLON", "MAXLAT"))
    ap.add_argument("--saida-ufs")
    a = ap.parse_args()
    nid, n, n_uf = ID_INICIAL, 0, 0
    dados, baixados = "", []   # data do cadastro mais novo e do download mais antigo
    cab = "<?xml version='1.0' encoding='UTF-8'?>\n<osm version='0.6' generator='tripmap-garmin fetch_cnes'>\n"
    f = open(a.saida, "w", encoding="utf-8"); f.write(cab)
    fu = open(a.saida_ufs, "w", encoding="utf-8") if a.saida_ufs else None
    if fu:
        fu.write(cab)
    for uf in a.ufs:
        cod = UF.get(uf.upper(), uf)
        for tipo in a.tipos:
            tags, rot = TIPOS[tipo]
            rows, do_cache = baixar(cod, tipo)
            dados = max([dados] + [str(r.get("data_atualizacao") or "")[:10] for r in rows])
            baixados.append(arquivo(cod, tipo).stat().st_mtime)
            for r in rows:
                c = coords(r)
                if not c:
                    continue
                lat, lon = c
                if fu and tipo in EMERG:
                    no_osm(fu, nid, r, tags, rot); nid += 1; n_uf += 1
                if a.bbox and not (a.bbox[0] <= lon <= a.bbox[2] and a.bbox[1] <= lat <= a.bbox[3]):
                    continue
                no_osm(f, nid, r, tags, rot); nid += 1; n += 1
            print(T("cli.cnes_type", uf=uf, kind=tipo, n=len(rows), origin=T("cli.cached") if do_cache else "API"), file=sys.stderr)
    for arq in (f, fu):
        if arq:
            arq.write("</osm>\n"); arq.close()
    if baixados:
        fontes.usar("cnes", dados, fontes.dia(min(baixados)))
    print(T("cli.cnes_done", n=n, file=a.saida) + (T("cli.cnes_states", n=n_uf, file=a.saida_ufs) if fu else ""),
          file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # API fora do ar ou resposta em outro formato: o roteiro segue com o OSM
        fontes.registrar("cnes", e, T("sources.only_osm"))
        raise
