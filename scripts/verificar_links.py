#!/usr/bin/env python3
"""Confere se os endereços de que o tripmap-garmin depende ainda funcionam (roda toda semana no GitHub).

Testa as fontes oficiais dos pacotes (scripts/fontes.py), o arquivo de dados que os portais CKAN apontam hoje, os
extratos da Geofabrik de cada país e os programas que o setup baixa (scripts/tools.lock). Lê só o começo de cada
arquivo. Cada endereço termina num destes estados:
  ok        respondeu com o conteúdo esperado
  quebrado  404/410, domínio que não existe mais ou outra coisa no lugar do arquivo: precisa de correção
  fora      sem resposta, erro do servidor ou certificado inválido: pode ser passageiro
  recusou   o site respondeu, mas recusa acesso automático (403, captcha...): não prova que o endereço quebrou

Uso:
  verificar_links.py [--tentativas 3] [--espera 60]   testa tudo; a última linha é "RESULTADO: {json}"
  verificar_links.py comparar ATUAL [ANTERIOR]        diz o que merece aviso, a partir das saídas de duas semanas
      (um log do GitHub serve). "quebrado" avisa já; "fora" e "recusou" só se repetirem na semana anterior, e
      nunca para as fontes com "so_local" em fontes.py (as que não atendem os servidores do GitHub).
Sai com 0 mesmo se houver endereço ruim (o resultado está no texto); outro código é defeito do próprio teste.
"""
import argparse
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "tripmap-garmin/0.2"}
LER = 300_000             # o bastante para achar o texto esperado numa página; de um arquivo grande só vem o começo
RECUSAS = {401, 403, 405, 406, 407, 418, 429, 451}
BARREIRA = re.compile(rb"cf-chl|challenge-platform|Just a moment|_Incapsula_|captcha|Request Rejected", re.I)
INICIO = {"zip": (b"PK\x03\x04",), "tif": (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"), "gz": (b"\x1f\x8b",)}


def tem(corpo, espera):
    if not espera:
        return True
    if espera in INICIO:
        return corpo.startswith(INICIO[espera])
    if espera == "json":
        # serviços (ArcGIS, CKAN) devolvem erro com código 200
        return corpo.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] in (b"{", b"[") and not re.match(rb'\s*\{\s*"error"', corpo) \
            and not re.search(rb'"success"\s*:\s*false', corpo[:3000])
    return espera.encode() in corpo


def sondar(url, espera=None, timeout=45):
    """(estado, motivo) de um endereço, numa tentativa."""
    try:
        pedido = urllib.request.Request(url, headers={**UA, "Range": f"bytes=0-{LER - 1}"})
        with urllib.request.urlopen(pedido, timeout=timeout) as r:
            corpo = r.read(LER)
    except urllib.error.HTTPError as e:
        try:
            corpo = e.read(20_000)
        except Exception:  # noqa: BLE001
            corpo = b""
        motivo = f"HTTP {e.code}"
        if e.code in (404, 410):
            return "quebrado", motivo
        if e.code in RECUSAS or e.headers.get("cf-mitigated") or BARREIRA.search(corpo):
            return "recusou", motivo
        return "fora", motivo
    except Exception as e:  # noqa: BLE001
        causa = getattr(e, "reason", e)
        if isinstance(causa, socket.gaierror) and causa.errno == socket.EAI_NONAME:
            return "quebrado", "o domínio não existe"
        return "fora", fontes.limpar(causa)
    if tem(corpo, espera):
        return "ok", ""
    if BARREIRA.search(corpo[:20_000]):
        return "recusou", "página de verificação contra robôs"
    return "quebrado", f"respondeu, mas sem o conteúdo esperado ({espera})"


# --- o que testar --------------------------------------------------------------------------------
def pacotes_por_fonte():
    """{fonte: [países]} pelo que está escrito nos region.yaml (só a lista de fontes, sem precisar de pyyaml)."""
    usos = {}
    for arq in sorted((RAIZ / "regions").glob("*/region.yaml")):
        palavras = set(re.findall(r"\w+", re.sub(r"#.*", "", arq.read_text(encoding="utf-8"))))
        for f in palavras & set(fontes.FONTES):
            usos.setdefault(f, []).append(arq.parent.name)
    return usos


def itens_fontes():
    usos = pacotes_por_fonte()
    for f, c in fontes.FONTES.items():
        u = c.get("teste") or c.get("url")
        if not c.get("local") and u and "com cadastro" not in c["nome"]:   # sem login não há o que testar
            paises = [c["pais"].lower()] if c["pais"] else usos.get(f, [])
            yield {"id": f, "nome": c["nome"], "paises": paises, "url": u, "espera": c.get("espera"), "onde": "scripts/fontes.py"}


def itens_ferramentas():
    v = dict(re.findall(r"^(\w+)=(\S+)$", (RAIZ / "scripts" / "tools.lock").read_text(encoding="utf-8"), re.M))
    base = {"paises": [], "onde": "scripts/tools.lock"}
    for n in ("mkgmap", "splitter"):
        yield {**base, "id": n, "nome": n, "espera": "zip",
               "url": f"https://www.mkgmap.org.uk/download/{n}-{v[n.upper() + '_V']}.zip"}
    t = v["TEMURIN_V"]
    for so in ("mac", "linux"):
        for arq in ("x64", "aarch64"):
            yield {**base, "id": f"temurin_{so}_{arq}", "nome": f"Java Temurin ({so} {arq})", "espera": "gz",
                   "url": f"https://github.com/adoptium/temurin21-binaries/releases/download/jdk-{t.replace('+', '%2B')}/"
                          f"OpenJDK21U-jdk_{arq}_{so}_hotspot_{t.replace('+', '_')}.tar.gz"}


def itens_descobertos(item):
    """Endereços que só se conhecem depois de a fonte ITEM responder: CSV do portal CKAN, extratos dos países."""
    import saude_oficial
    f = item["id"]
    if f in saude_oficial.FONTES and "ckan" in saude_oficial.FONTES[f]:
        yield {**item, "id": f + "_dados", "nome": item["nome"] + ", arquivo de dados", "espera": None,
               "url": saude_oficial.url_do_csv(f), "onde": "scripts/saude_oficial.py"}
    if f == "osm":
        with urllib.request.urlopen(urllib.request.Request(item["url"], headers=UA), timeout=120) as r:
            props = [x["properties"] for x in json.load(r)["features"]]
        for arq in sorted((RAIZ / "regions").glob("*/region.yaml")):
            iso = arq.parent.name
            achou = [p for p in props if iso.upper() in (p.get("iso3166-1:alpha2") or [])]
            pais = min(achou, key=lambda p: len(p["iso3166-1:alpha2"]), default=None)
            url = (pais or {}).get("urls", {}).get("pbf", "")
            yield {**item, "id": f"osm_{iso}", "nome": f"OpenStreetMap, extrato {iso.upper()}", "paises": [iso],
                   "espera": "OSMHeader", "url": url or f"https://download.geofabrik.de/?sem-extrato-{iso}"}


def testar(itens, tentativas, espera):
    """Testa em paralelo; os que falharam são testados de novo depois de ESPERA segundos."""
    for n in range(tentativas):
        faltam = [i for i in itens if i.get("estado") != "ok"]
        if not faltam:
            break
        if n:
            time.sleep(espera)
        with ThreadPoolExecutor(8) as ex:
            for i, (estado, motivo) in zip(faltam, ex.map(lambda i: sondar(i["url"], i["espera"]), faltam)):
                i.update(estado=estado, motivo=motivo)
    return itens


def verificar(tentativas, espera):
    itens = testar(list(itens_fontes()) + list(itens_ferramentas()), tentativas, espera)
    novos = []
    for i in [x for x in itens if x["estado"] == "ok"]:
        for n in range(tentativas):
            try:
                novos += list(itens_descobertos(i)); break
            except Exception as e:  # noqa: BLE001
                if n == tentativas - 1:
                    novos.append({**i, "id": i["id"] + "_dados", "estado": "quebrado", "pronto": True,
                                  "motivo": "não foi possível ler a lista: " + fontes.limpar(e)})
                else:
                    time.sleep(espera)
    testar([i for i in novos if not i.get("pronto")], tentativas, espera)
    return itens + novos


# --- resultado -----------------------------------------------------------------------------------
def so_local(id_):
    return bool(fontes.FONTES.get(re.sub(r"_dados$", "", id_), {}).get("so_local"))


def mostrar(itens):
    ordem = {"quebrado": 0, "fora": 1, "recusou": 2, "ok": 3}
    linhas = ["| Estado | Endereço | Países | Motivo |", "|---|---|---|---|"]
    for i in sorted(itens, key=lambda i: (ordem[i["estado"]], i["id"])):
        print(f"  {i['estado']:<9} {i['id']}: {i['url']}" + (f" ({i['motivo']})" if i["motivo"] else ""))
        linhas.append(f"| {i['estado']} | [{i['nome']}]({i['url']}) | {' '.join(i['paises'])} | {i['motivo']} |")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    res = {"data": time.strftime("%Y-%m-%d", time.gmtime()),
           "itens": {i["id"]: {k: i[k] for k in ("estado", "motivo", "nome", "paises", "url", "onde")} for i in itens}}
    print("RESULTADO: " + json.dumps(res, ensure_ascii=False))


def ler_resultado(arq):
    m = re.findall(r"RESULTADO: (\{.*\})\s*$", Path(arq).read_text(encoding="utf-8", errors="replace"), re.M)
    if not m:
        sys.exit(f"sem a linha RESULTADO em {arq}: o teste não terminou")
    return json.loads(m[-1])


def avisos(atual, anterior=None):
    """Itens que merecem aviso agora."""
    antes = (anterior or {}).get("itens", {})
    out = []
    for id_, i in atual["itens"].items():
        repetiu = antes.get(id_, {}).get("estado", "ok") != "ok"
        if i["estado"] == "quebrado" or (i["estado"] != "ok" and repetiu and not so_local(id_)):
            out.append({"id": id_, **i})
    return out


def comparar(atual, anterior):
    a = ler_resultado(atual)
    av = avisos(a, ler_resultado(anterior) if anterior else None)
    print(f"data: {a['data']}\nenderecos: {len(a['itens'])}\navisos: {len(av)}")
    for i in av:
        print(f"- {i['nome']} [{i['id']}] {i['estado']}: {i['motivo']}\n    países: {' '.join(i['paises']) or 'todos'}"
              f"\n    endereço: {i['url']}\n    onde corrigir: {i['onde']}")
    ids = {i["id"] for i in av}
    outros = [f"{k} ({i['estado']}, {i['motivo']})" for k, i in a["itens"].items() if i["estado"] != "ok" and k not in ids]
    if outros:
        print("sem aviso por enquanto: " + "; ".join(outros))


if __name__ == "__main__":
    if sys.argv[1:2] == ["comparar"] and len(sys.argv) in (3, 4):
        comparar(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    else:
        ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        ap.add_argument("--tentativas", type=int, default=3)
        ap.add_argument("--espera", type=int, default=60)
        a = ap.parse_args()
        mostrar(verificar(a.tentativas, a.espera))
