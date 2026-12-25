#!/usr/bin/env python3
"""Confere pacotes regionais (regions/<país>/region.yaml) antes de entrarem no repositório.

Uso:
  scripts/validar_pacote.py                 todos os pacotes (e o núcleo regions/_global.yaml)
  scripts/validar_pacote.py cl ar           só esses
  scripts/validar_pacote.py --rede [cl]     também testa se os serviços das fontes respondem agora

Sem --rede não usa a internet (é o que roda no GitHub a cada pull request). Erros param (saída 1);
avisos só informam. Com --rede, fonte que não responde dá saída 2.
Formato do pacote: regions/README.md. Endereços das fontes: scripts/fontes.py.
"""
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402
import i18n  # noqa: E402
import verificar_links  # noqa: E402
T = i18n.t

RAIZ = Path(__file__).resolve().parent.parent
REGIOES = RAIZ / "regions"
CHAVES = {"nome", "iso", "idioma", "mapa", "emergencia", "emergencia_fonte", "fontes", "parques", "terceiros"}
CHAVES_MAPA = {"pais_nome", "pais_abrev", "mao", "tags_nome", "familia_base"}
OPCIONAIS_MAPA = {"familia_base"}
NUMERO = re.compile(r"^\+?[0-9][0-9 -]{1,14}$")


def validar(arq, global_=False):
    """(erros, avisos) de um region.yaml."""
    erros, avisos = [], []
    texto = arq.read_text(encoding="utf-8")
    try:
        p = yaml.safe_load(texto)
    except yaml.YAMLError as e:
        return [T("cli.val.bad_yaml", e=e)], []
    if not isinstance(p, dict):
        return [T("cli.val.not_mapping")], []
    for k in sorted(set(p) - CHAVES):
        erros.append(T("cli.val.unknown_key", k=k, ok=", ".join(sorted(CHAVES))))
    if not str(p.get("nome") or "").strip():
        erros.append(T("cli.val.no_name"))
    iso = str(p.get("iso") or "")
    if not global_:
        if not re.fullmatch(r"[A-Z]{2}", iso):
            erros.append(T("cli.val.iso"))
        elif arq.parent.name != iso.lower():
            erros.append(T("cli.val.folder", dir=iso.lower(), iso=iso))
        if str(p.get("idioma") or "").split("-")[0].lower() not in ("pt", "es", "en"):
            avisos.append(T("cli.val.no_lang"))
        if "Mantenedor:" not in texto:
            avisos.append(T("cli.val.no_maintainer"))
        if not re.search(r"20\d\d-\d\d-\d\d", texto):
            avisos.append(T("cli.val.no_date"))

    mapa = p.get("mapa") or {}
    if not isinstance(mapa, dict):
        erros.append(T("cli.val.map_dict"))
        mapa = {}
    for k in sorted(set(mapa) - CHAVES_MAPA):
        erros.append(T("cli.val.map_unknown", k=k))
    if not global_:
        for k in sorted(CHAVES_MAPA - OPCIONAIS_MAPA - set(mapa)):
            erros.append(T("cli.val.map_missing", k=k))
        if mapa.get("pais_abrev") and not re.fullmatch(r"[A-Z]{3}", str(mapa["pais_abrev"])):
            erros.append(T("cli.val.abbr"))
    fb = mapa.get("familia_base")
    if fb is not None and not (isinstance(fb, int) and 6300 <= fb <= 6399):
        erros.append(T("cli.val.family"))
    if mapa.get("mao") not in (None, "right", "left"):
        erros.append(T("cli.val.side"))
    if "tags_nome" in mapa and not re.fullmatch(r"[a-z_:]+(,[a-z_:]+)*", str(mapa["tags_nome"])):
        erros.append(T("cli.val.tags"))

    em = p.get("emergencia")
    if not isinstance(em, dict) or not em:
        erros.append(T("cli.val.no_emergency"))
    else:
        for rot, num in em.items():
            if not isinstance(num, str):
                erros.append(T("cli.val.quote", label=rot, num=num))
            elif not NUMERO.match(num):
                erros.append(T("cli.val.not_phone", label=rot, num=num))
            if len(str(rot)) > 30 and not global_:
                avisos.append(T("cli.val.long_label", label=rot))
        if len(em) > 9:
            avisos.append(T("cli.val.many_numbers", n=len(em)))
    ef = p.get("emergencia_fonte")
    if ef is None:
        if not global_:
            avisos.append(T("cli.val.no_emergency_source"))
    elif (not isinstance(ef, dict) or set(ef) - {"nome", "dados", "conferido"} or not str(ef.get("nome") or "").strip()
          or not re.fullmatch(r"20\d\d-\d\d-\d\d", str(ef.get("conferido") or ""))
          or not re.fullmatch(r"(\d{4}(-\d\d(-\d\d)?)?)?", str(ef.get("dados") or ""))):
        erros.append(T("cli.val.emergency_source"))

    fo = p.get("fontes")
    if not isinstance(fo, dict):
        erros.append(T("cli.val.no_sources"))
        fo = {}
    for cat in sorted(set(fo) - set(fontes.CATEGORIAS)):
        erros.append(T("cli.val.unknown_cat", cat=cat, ok=", ".join(fontes.CATEGORIAS)))
    for cat in fontes.CATEGORIAS:
        lista = fo.get(cat)
        if lista is None:
            if not global_:
                avisos.append(T("cli.val.cat_global", cat=cat))
            continue
        if not isinstance(lista, list) or not lista:
            erros.append(T("cli.val.cat_list", cat=cat))
            continue
        validos = fontes.ids_validos(cat, iso)
        for f in lista:
            if f not in validos:
                outro = fontes.FONTES.get(f)
                if outro and outro["categoria"] == cat:
                    erros.append(T("cli.val.other_country", cat=cat, src=f, country=outro['pais']))
                else:
                    erros.append(T("cli.val.unknown_src", cat=cat, src=f, ok=", ".join(sorted(validos))))
        if len(set(lista)) != len(lista):
            erros.append(T("cli.val.repeated", cat=cat))
        if cat != "relevo" and lista[-1] != "osm":
            avisos.append(T("cli.val.no_osm", cat=cat))
        if cat == "relevo" and not any(f.startswith("view") for f in lista):
            avisos.append(T("cli.val.no_view"))

    if p.get("parques"):
        pq = arq.parent / str(p["parques"])
        if not pq.is_file():
            erros.append(T("cli.val.no_parks_file", file=p['parques']))
        else:
            erros += [T("cli.val.parks", e=e) for e in validar_parques(pq)]
            if not (pq.parent / "LICENSE").is_file():
                avisos.append(T("cli.val.no_license", dir=pq.parent.name))
    return erros, avisos


def validar_parques(arq):
    try:
        d = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return [T("cli.val.bad_yaml", e=e)]
    erros = []
    lista = d.get("parques")
    if not isinstance(lista, list):
        return [T("cli.val.parks_list")]
    ids = set()
    for i, pq in enumerate(lista):
        q = pq.get("id") or f"#{i + 1}"
        for k in ("id", "nome", "verificado_em"):
            if not pq.get(k):
                erros.append(T("cli.val.park_missing", q=q, k=k))
        if pq.get("id") in ids:
            erros.append(T("cli.val.park_dup", q=q))
        ids.add(pq.get("id"))
        if not pq.get("fontes"):
            erros.append(T("cli.val.park_sources", q=q))
        for pt in (pq.get("portarias") or []) + (pq.get("abrigos") or []):
            try:
                lat, lon = float(pt["lat"]), float(pt["lon"])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                erros.append(T("cli.val.park_coords", q=q, name=pt.get('nome', '?')))
    return erros


def testar_rede(ids):
    """Fontes que não responderam: [(id, motivo)]."""
    ruins = []
    for f in sorted(ids):
        c = fontes.FONTES.get(f, {})
        u = c.get("teste") or c.get("url")
        if c.get("local") or not u:
            continue
        estado, motivo = verificar_links.sondar(u, c.get("espera"))
        if estado == "ok":
            print(T("cli.val.net_ok", src=f, url=u))
        else:
            print(T("cli.val.net_fail", src=f, url=u, err=motivo))
            ruins.append((f, motivo))
    return ruins


def main(args):
    rede = "--rede" in args
    nomes = [a.lower() for a in args if not a.startswith("--")]
    if nomes:
        alvos = [(REGIOES / n / "region.yaml", False) for n in nomes]
    else:
        alvos = [(REGIOES / "_global.yaml", True)] + [(a, False) for a in sorted(REGIOES.glob("*/region.yaml"))]
    total_erros, usadas, familias = 0, set(), {}
    for arq, glob in alvos:
        nome = "_global" if glob else arq.parent.name
        if not arq.is_file():
            print(T("cli.val.missing_file", name=nome, file=arq.relative_to(RAIZ))); total_erros += 1; continue
        erros, avisos = validar(arq, glob)
        print(f"{nome}: " + (T("cli.val.ok") if not erros else T("cli.val.errors", n=len(erros))) + (T("cli.val.warnings", n=len(avisos)) if avisos else ""))
        for e in erros:
            print(T("cli.val.error", e=e))
        for a in avisos:
            print(T("cli.val.warning", a=a))
        total_erros += len(erros)
        p = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
        for lista in (p.get("fontes") or {}).values():
            usadas |= set(lista or [])
        fb = (p.get("mapa") or {}).get("familia_base")
        if fb is not None:
            familias.setdefault(fb, []).append(nome)
    for fb, quem in sorted(familias.items()):
        if len(quem) > 1:   # duas bases com a mesma família: o aparelho mostraria só uma
            print(T("cli.val.family_dup", fam=fb, who=", ".join(quem))); total_erros += 1
    if total_erros:
        return 1
    if rede:
        print(T("cli.val.testing"))
        if testar_rede(usadas | {"osm", "natural_earth"}):   # as duas entram em toda geração
            print(T("cli.val.net_bad"))
            return 2
    return 0


if __name__ == "__main__":
    if "-h" in sys.argv or "--help" in sys.argv:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
