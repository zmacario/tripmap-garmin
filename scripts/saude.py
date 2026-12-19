"""Hospitais e pronto-socorros: fusão OSM + CNES e telefones (usado por roteiro.py e ida_volta.py).

- mesmo_estab(a, b): o mesmo estabelecimento nas duas fontes (até 150 m, ou até 1,5 km com nome parecido)
- fundir(manter, outro): completa telefone, código CNES e 24h de um com os do outro
- completar_telefones(itens): para quem ainda está sem telefone e tem código CNES, consulta o endpoint
  individual da API de Dados Abertos (/cnes/estabelecimentos/{codigo}), com cache em data/cnes/detalhe/.
  Desligue com CNES_DETALHE=0 (o teste rápido roda sem internet).
"""
import json, math, os, re, unicodedata, urllib.request
from pathlib import Path

import fontes  # noqa: E402  (mesma pasta; quem importa este módulo já a pôs no path)

API = fontes.url("cnes") + "/"   # endereços em scripts/fontes.py
CACHE = Path(os.environ.get("CNES_CACHE", Path(__file__).resolve().parent.parent / "data" / "cnes")) / "detalhe"
GENERICAS = {"hospital", "municipal", "regional", "estadual", "de", "da", "do", "das", "dos", "e", "pronto", "socorro",
             "unidade", "upa", "24h", "ps", "santa", "casa", "caridade", "misericordia", "saude", "centro", "posto",
             "policlinica", "clinica", "atendimento", "pre", "hospitalar", "ltda", "sa", "s", "a", "fundacao",
             "associacao", "beneficente", "unid", "mista"}


def km_entre(lon1, lat1, lon2, lat2):
    kx = 111.32 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lon1 - lon2) * kx, (lat1 - lat2) * 110.57)


def palavras(nome):
    n = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\(.*?\)", " ", n)          # "(Hospital)", "(UPA)": rótulo do tipo, vindo do CNES
    return {w for w in re.findall(r"[a-z0-9]+", n) if w not in GENERICAS and len(w) > 2}


def parecido(n1, n2):
    a, b = palavras(n1), palavras(n2)
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


def mesmo_estab(a, b):
    """a e b: dicts com lon, lat, nome."""
    d = km_entre(a["lon"], a["lat"], b["lon"], b["lat"])
    return d <= 0.15 or (d <= 1.5 and parecido(a.get("nome"), b.get("nome")))


def fundir(manter, outro):
    """Completa 'manter' com o que só 'outro' tem. Devolve True se ganhou telefone."""
    ganhou = False
    if not manter.get("tel") and outro.get("tel"):
        manter["tel"] = outro["tel"]; manter["tel_fonte"] = outro.get("fonte", ""); ganhou = True
    for k in ("cnes", "h24"):
        if not manter.get(k) and outro.get(k):
            manter[k] = outro[k]
    return ganhou


def de_tags(t, lon, lat):
    """Item padronizado a partir das tags OSM (ou do .osm gerado do CNES)."""
    return {"nome": t.get("name") or "", "lon": lon, "lat": lat, "tel": t.get("phone") or t.get("contact:phone") or "",
            "cnes": t.get("ref:CNES") or "", "h24": t.get("opening_hours") == "24/7",
            "fonte": "CNES" if t.get("source") == "CNES/DataSUS" else "OSM"}


def detalhe(codigo, timeout=20):
    CACHE.mkdir(parents=True, exist_ok=True)
    arq = CACHE / f"{codigo}.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    req = urllib.request.Request(API + str(codigo), headers={"User-Agent": "tripmap-garmin/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        dados = json.load(r)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return dados


def completar_telefones(itens):
    """Itens sem telefone e com código CNES: consulta o endpoint individual. Devolve quantos ganharam."""
    if os.environ.get("CNES_DETALHE", "1") == "0":
        return 0
    n = 0
    for it in itens:
        if it.get("tel") or not it.get("cnes"):
            continue
        try:
            d = detalhe(it["cnes"])
        except Exception:
            continue
        tel = (d.get("numero_telefone_estabelecimento") or "").strip()
        if tel:
            it["tel"] = tel; it["tel_fonte"] = "CNES (consulta individual)"; n += 1
        if "24 HORAS" in (d.get("descricao_turno_atendimento") or ""):
            it["h24"] = True
    return n
