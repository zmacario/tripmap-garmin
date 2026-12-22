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
import urllib.request
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
REGIOES = RAIZ / "regions"
CHAVES = {"nome", "iso", "idioma", "mapa", "emergencia", "fontes", "parques", "terceiros"}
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
        return [f"YAML inválido: {e}"], []
    if not isinstance(p, dict):
        return ["o arquivo precisa ser um mapa de chaves (nome:, iso:, mapa:, ...)"], []
    for k in sorted(set(p) - CHAVES):
        erros.append(f"chave desconhecida '{k}' (aceitas: {', '.join(sorted(CHAVES))})")
    if not str(p.get("nome") or "").strip():
        erros.append("falta 'nome'")
    iso = str(p.get("iso") or "")
    if not global_:
        if not re.fullmatch(r"[A-Z]{2}", iso):
            erros.append("'iso' deve ser o código ISO 3166-1 de 2 letras maiúsculas (ex.: CL)")
        elif arq.parent.name != iso.lower():
            erros.append(f"a pasta deve se chamar regions/{iso.lower()}/ (iso: {iso})")
        if str(p.get("idioma") or "").split("-")[0].lower() not in ("pt", "es", "en"):
            avisos.append("'idioma' ausente ou sem catálogo em locales/ (pt-BR, es, en): a parte de emergência da ficha "
                          "se repete em inglês para quem socorre")
        if "Mantenedor:" not in texto:
            avisos.append("comentário de cabeçalho sem 'Mantenedor:' (quem cuida do pacote)")
        if not re.search(r"20\d\d-\d\d-\d\d", texto):
            avisos.append("nenhuma data de conferência (AAAA-MM-DD) nos comentários: diga quando os números e fontes foram conferidos")

    mapa = p.get("mapa") or {}
    if not isinstance(mapa, dict):
        erros.append("'mapa' deve ser um mapa de chaves")
        mapa = {}
    for k in sorted(set(mapa) - CHAVES_MAPA):
        erros.append(f"mapa: chave desconhecida '{k}'")
    if not global_:
        for k in sorted(CHAVES_MAPA - OPCIONAIS_MAPA - set(mapa)):
            erros.append(f"mapa: falta '{k}'")
        if mapa.get("pais_abrev") and not re.fullmatch(r"[A-Z]{3}", str(mapa["pais_abrev"])):
            erros.append("mapa.pais_abrev deve ter 3 letras maiúsculas (ISO 3166-1 alfa-3, ex.: CHL)")
    fb = mapa.get("familia_base")
    if fb is not None and not (isinstance(fb, int) and 6300 <= fb <= 6399):
        erros.append("mapa.familia_base: número de 6300 a 6399, diferente dos outros pacotes (família Garmin do mapa base)")
    if mapa.get("mao") not in (None, "right", "left"):
        erros.append("mapa.mao deve ser right ou left (mão de direção)")
    if "tags_nome" in mapa and not re.fullmatch(r"[a-z_:]+(,[a-z_:]+)*", str(mapa["tags_nome"])):
        erros.append("mapa.tags_nome: lista de tags do OSM separadas por vírgula, sem espaço (ex.: name,name:es,int_name)")

    em = p.get("emergencia")
    if not isinstance(em, dict) or not em:
        erros.append("falta 'emergencia' (rótulo: \"número\"): o pacote substitui a lista global inteira")
    else:
        for rot, num in em.items():
            if not isinstance(num, str):
                erros.append(f"emergencia: o número de '{rot}' deve vir entre aspas (\"{num}\"), senão o YAML pode estragá-lo")
            elif not NUMERO.match(num):
                erros.append(f"emergencia: '{rot}: {num}' não parece um número de telefone")
            if len(str(rot)) > 30 and not global_:
                avisos.append(f"emergencia: rótulo '{rot}' longo (a faixa vermelha da ficha tem pouco espaço)")
        if len(em) > 9:
            avisos.append(f"emergencia: {len(em)} números; a ficha mostra bem até 9")

    fo = p.get("fontes")
    if not isinstance(fo, dict):
        erros.append("falta 'fontes' (saude, areas_protegidas, relevo)")
        fo = {}
    for cat in sorted(set(fo) - set(fontes.CATEGORIAS)):
        erros.append(f"fontes: categoria desconhecida '{cat}' (aceitas: {', '.join(fontes.CATEGORIAS)})")
    for cat in fontes.CATEGORIAS:
        lista = fo.get(cat)
        if lista is None:
            if not global_:
                avisos.append(f"fontes.{cat} ausente: vale a do núcleo global")
            continue
        if not isinstance(lista, list) or not lista:
            erros.append(f"fontes.{cat} deve ser uma lista não vazia, em ordem de preferência")
            continue
        validos = fontes.ids_validos(cat, iso)
        for f in lista:
            if f not in validos:
                outro = fontes.FONTES.get(f)
                if outro and outro["categoria"] == cat:
                    erros.append(f"fontes.{cat}: '{f}' é de outro país ({outro['pais']})")
                else:
                    erros.append(f"fontes.{cat}: fonte desconhecida '{f}' (conhecidas: {', '.join(sorted(validos))}; "
                                 "fonte nova: cadastre em scripts/fontes.py)")
        if len(set(lista)) != len(lista):
            erros.append(f"fontes.{cat}: fonte repetida")
        if cat != "relevo" and lista[-1] != "osm":
            avisos.append(f"fontes.{cat}: sem 'osm' no fim, não há reserva se a fonte oficial falhar")
        if cat == "relevo" and not any(f.startswith("view") for f in lista):
            avisos.append("fontes.relevo: sem view1/view3 no fim, não há reserva sem cadastro se as outras falharem")

    if p.get("parques"):
        pq = arq.parent / str(p["parques"])
        if not pq.is_file():
            erros.append(f"parques: arquivo {p['parques']} não existe na pasta do pacote")
        else:
            erros += [f"parques: {e}" for e in validar_parques(pq)]
            if not (pq.parent / "LICENSE").is_file():
                avisos.append(f"parques: falta {pq.parent.name}/LICENSE (dados curados são ODbL 1.0)")
    return erros, avisos


def validar_parques(arq):
    try:
        d = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return [f"YAML inválido: {e}"]
    erros = []
    lista = d.get("parques")
    if not isinstance(lista, list):
        return ["o arquivo precisa ter a lista 'parques:'"]
    ids = set()
    for i, pq in enumerate(lista):
        q = pq.get("id") or f"#{i + 1}"
        for k in ("id", "nome", "verificado_em"):
            if not pq.get(k):
                erros.append(f"{q}: falta '{k}'")
        if pq.get("id") in ids:
            erros.append(f"{q}: id repetido")
        ids.add(pq.get("id"))
        if not pq.get("fontes"):
            erros.append(f"{q}: falta 'fontes' (links públicos de onde vieram os dados)")
        for pt in (pq.get("portarias") or []) + (pq.get("abrigos") or []):
            try:
                lat, lon = float(pt["lat"]), float(pt["lon"])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                erros.append(f"{q}: '{pt.get('nome', '?')}' sem lat/lon válidos")
    return erros


def testar_rede(ids):
    """Fontes que não responderam: [(id, motivo)]."""
    ruins = []
    for f in sorted(ids):
        c = fontes.FONTES.get(f, {})
        u = c.get("teste") or c.get("url")
        if c.get("local") or not u:
            continue
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "tripmap-garmin/0.2", "Range": "bytes=0-1023"})
            with urllib.request.urlopen(req, timeout=45) as r:
                corpo = r.read(2048)
            if b'"error"' in corpo[:300] and b"arcgis" in u.encode():
                raise RuntimeError("o ArcGIS respondeu com erro")
            print(f"  ok    {f}: {u}")
        except Exception as e:  # noqa: BLE001
            print(f"  FALHA {f}: {u} ({fontes.limpar(e)})")
            ruins.append((f, str(e)))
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
            print(f"{nome}: ERRO: {arq.relative_to(RAIZ)} não existe"); total_erros += 1; continue
        erros, avisos = validar(arq, glob)
        print(f"{nome}: {'ok' if not erros else f'{len(erros)} erro(s)'}" + (f", {len(avisos)} aviso(s)" if avisos else ""))
        for e in erros:
            print(f"  ERRO: {e}")
        for a in avisos:
            print(f"  aviso: {a}")
        total_erros += len(erros)
        p = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
        for lista in (p.get("fontes") or {}).values():
            usadas |= set(lista or [])
        fb = (p.get("mapa") or {}).get("familia_base")
        if fb is not None:
            familias.setdefault(fb, []).append(nome)
    for fb, quem in sorted(familias.items()):
        if len(quem) > 1:   # duas bases com a mesma família: o aparelho mostraria só uma
            print(f"ERRO: mapa.familia_base {fb} repetida em {', '.join(quem)}"); total_erros += 1
    if total_erros:
        return 1
    if rede:
        print("testando as fontes na rede:")
        if testar_rede(usadas | {"osm", "natural_earth"}):   # as duas entram em toda geração
            print("alguma fonte não respondeu: tente de novo mais tarde; se persistir, veja CONTRIBUTING.md")
            return 2
    return 0


if __name__ == "__main__":
    if "-h" in sys.argv or "--help" in sys.argv:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
