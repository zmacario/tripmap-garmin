#!/usr/bin/env python3
"""Regiões e pacotes regionais: em que país está o roteiro, qual extrato da Geofabrik cobre tudo e quais
fontes oficiais daquele país usar (regions/<pais>/region.yaml).

Uso:
  regiao.py escolher DIR_ROTEIRO INDICE.json [CASA.env]  -> linhas chave=valor (regioes, urls, pais, pacote, ...)
  regiao.py ponto LAT LON INDICE.json                    -> mesma saída, para um ponto só (procurar.sh)
  regiao.py env PACOTE                                   -> atribuições de shell com as opções do pacote
  regiao.py pais ISO INDICE.json                         -> url= e bbox= do extrato do país inteiro (mapa base)

INDICE.json é o índice da Geofabrik (https://download.geofabrik.de/index-v1.json), com os polígonos de cada
extrato. Privacidade: a partida (casa) entra no cálculo da cobertura, mas nunca é impressa.
"""
import json
import math
import shlex
import sys
from pathlib import Path

import yaml
from shapely.geometry import Point, box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import trip  # noqa: E402
import i18n  # noqa: E402
T = i18n.t

RAIZ = Path(__file__).resolve().parent.parent
REGIOES = RAIZ / "regions"
KM_GRAU_LAT = 110.574


def ler_env(arq):
    return trip.ler_env(arq)


def ler_indice(arq):
    """Lista de extratos: id, pai, nome, url do .pbf, códigos ISO do país, geometria e área (graus²)."""
    dados = json.loads(Path(arq).read_text(encoding="utf-8"))
    regs = []
    for f in dados.get("features", []):
        p = f.get("properties", {}); g = f.get("geometry")
        if not g or not p.get("urls", {}).get("pbf"):
            continue
        geo = shape(g)
        if not geo.is_valid:
            geo = geo.buffer(0)
        regs.append({"id": p["id"], "pai": p.get("parent"), "nome": p.get("name", p["id"]),
                     "url": p["urls"]["pbf"], "iso": [c.upper() for c in p.get("iso3166-1:alpha2", [])],
                     "geo": geo, "area": geo.area})
    if not regs:
        sys.exit(T("cli.bad_index", file=arq))
    return regs


def caixa_km(pontos, km):
    """Caixa em volta dos pontos (lon, lat) com folga de km quilômetros."""
    lats = [y for _, y in pontos]; lons = [x for x, _ in pontos]
    dlat = km / KM_GRAU_LAT
    dlon = km / (111.32 * max(0.05, math.cos(math.radians(sum(lats) / len(lats)))))
    return box(min(lons) - dlon, min(lats) - dlat, max(lons) + dlon, max(lats) + dlat)


def menor_que_contem(regs, geo, continente=False):
    """Menor extrato que contém geo inteira. Continentes (sem pai) só se continente=True."""
    cands = [r for r in regs if (continente or r["pai"]) and r["geo"].covers(geo)]
    return min(cands, key=lambda r: r["area"]) if cands else None


def pais_de(regs, pt):
    """Código ISO do país (extrato com iso3166-1) que contém o ponto; o menor, se houver mais de um."""
    cands = [r for r in regs if r["iso"] and r["geo"].covers(pt)]
    return min(cands, key=lambda r: r["area"])["iso"][0] if cands else ""


def pacote_de(pais):
    p = pais.lower()
    return p if p and (REGIOES / p / "region.yaml").is_file() else ""


def varios(regs, alvo, amostras):
    """Um extrato por pedaço: o menor que contém cada amostra, sem repetir os que estão dentro de outro.
    Devolve (lista, km² da área-alvo que fica de fora)."""
    minx, miny, maxx, maxy = alvo.bounds
    px = (maxx - minx) / 8 or 1; py = (maxy - miny) / 8 or 1
    amostras = list(amostras) + [Point(minx + i * px, miny + j * py) for i in range(9) for j in range(9)]
    escolhidos = {}
    for pt in amostras:
        r = menor_que_contem(regs, pt)
        if r:
            escolhidos[r["id"]] = r
    lista = [r for r in escolhidos.values()
             if not any(o is not r and o["geo"].covers(r["geo"]) for o in escolhidos.values())]
    coberto = unary_union([r["geo"] for r in lista]) if lista else None
    fora = alvo if coberto is None else alvo.difference(coberto)
    return sorted(lista, key=lambda r: r["id"]), km2(fora, alvo.centroid.y)


def km2(geo, lat0):
    return geo.area * KM_GRAU_LAT * 111.32 * math.cos(math.radians(lat0))


MAX_EXTRATOS = 4


def escolher(regs, pontos, extras, busca_km):
    """Extratos que cobrem a área do roteiro (pontos + busca_km) e o caminho até a partida (extras), baixando o
    mínimo possível. Compara duas respostas e fica com a menor:
    1) o menor extrato que cobre tudo, abaixo do nível de continente (ex.: o Canadá inteiro);
    2) alguns extratos vizinhos, um por pedaço (ex.: Alberta + Colúmbia Britânica perto da divisa).
    A 2 vence se usar até MAX_EXTRATOS extratos, cobrir a área e somar menos da metade da 1.
    Devolve (lista de extratos, área não coberta em km² aproximados)."""
    alvo = caixa_km(pontos, busca_km)
    if extras:
        alvo = unary_union([alvo, caixa_km(pontos + extras, 5)])
    um = menor_que_contem(regs, alvo)
    lista, fora = varios(regs, alvo, [Point(x, y) for x, y in pontos + extras])
    if um is None:
        return lista, fora
    soma = sum(r["area"] for r in lista)
    if lista and len(lista) <= MAX_EXTRATOS and fora < 1 and soma < 0.5 * um["area"]:
        return lista, fora
    return [um], 0.0


def imprimir(lista, fora_km2, pais, n_fora_pontos):
    pacote = pacote_de(pais)
    print("regioes=" + ",".join(r["id"] for r in lista))
    print("urls=" + " ".join(r["url"] for r in lista))
    print("nomes=" + "; ".join(r["nome"] for r in lista))
    print(f"pais={pais}")
    print(f"pacote={pacote or 'nenhum'}")
    print(f"fora_km2={fora_km2:.0f}")
    print(f"pontos_fora={n_fora_pontos}")


def cmd_escolher(d, indice, casa_env=None):
    r = trip.ler(d)
    pontos = [(float(p["lon"]), float(p["lat"])) for p in r.get("pontos") or []]
    if not pontos:
        sys.exit(T("cli.no_points", file=trip.arquivo(d).name))
    extras = [(float(q["lon"]), float(q["lat"])) for q in trip.paradas(r)]
    if r.get("partida"):
        extras.append((float(r["partida"]["lon"]), float(r["partida"]["lat"])))
    else:
        env = ler_env(casa_env)
        if env.get("CASA_LAT") and env.get("CASA_LON"):
            extras.append((float(env["CASA_LON"]), float(env["CASA_LAT"])))
    regs = ler_indice(indice)
    lista, fora = escolher(regs, pontos, extras, float(r.get("busca_km", 30)))
    n_fora = sum(1 for x, y in pontos if not any(g["geo"].covers(Point(x, y)) for g in lista))
    paises = {pais_de(regs, Point(x, y)) for x, y in pontos} - {""}
    # país do roteiro = o do primeiro ponto (o início da atividade); outros países aparecem em "paises"
    pais = pais_de(regs, Point(*pontos[0]))
    imprimir(lista, fora, pais, n_fora)
    print("paises=" + ",".join(sorted(paises)))


def cmd_ponto(lat, lon, indice):
    regs = ler_indice(indice)
    pt = Point(float(lon), float(lat))
    lista, fora = escolher(regs, [(pt.x, pt.y)], [], 25)
    n_fora = 0 if any(r["geo"].covers(pt) for r in lista) else 1
    imprimir(lista, fora, pais_de(regs, pt), n_fora)


def cmd_pais(iso, indice):
    """Extrato do país inteiro (o maior com aquele código ISO, abaixo do continente), para o mapa base."""
    regs = [r for r in ler_indice(indice) if r["pai"] and iso.upper() in r["iso"]]
    if not regs:
        sys.exit(T("cli.no_extract_country", iso=iso.upper()))
    r = max(regs, key=lambda r: r["area"])
    print(f"url={r['url']}")
    print("bbox=" + " ".join(f"{v:.4f}" for v in r["geo"].bounds))


def ler_pacote(pacote):
    """Opções do pacote regional, sobre as do núcleo global (regions/_global.yaml)."""
    base = yaml.safe_load((REGIOES / "_global.yaml").read_text(encoding="utf-8"))
    if pacote and pacote != "nenhum":
        arq = REGIOES / pacote / "region.yaml"
        if not arq.is_file():
            sys.exit(T("cli.unknown_package", pkg=pacote))
        extra = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
        for k, v in extra.items():
            if k != "emergencia" and isinstance(v, dict) and isinstance(base.get(k), dict):   # números: o pacote substitui
                base[k] = {**base[k], **v}
            else:
                base[k] = v
    return base


def cmd_env(pacote):
    """Atribuições de shell (seguras para `source`) com o que os scripts usam do pacote."""
    p = ler_pacote(pacote)
    mapa = p.get("mapa", {})
    fontes = p.get("fontes", {})
    dir_pacote = REGIOES / pacote if pacote and pacote != "nenhum" else None
    em_fonte = p.get("emergencia_fonte") or {}
    vals = {
        "PACOTE": pacote if pacote and pacote != "nenhum" else "",
        "PACOTE_NOME": p.get("nome", ""),
        "LINGUA_LOCAL": p.get("idioma", ""),   # a ficha repete a parte de emergência nele (vazio: inglês)
        "PAIS_NOME": mapa.get("pais_nome", ""),
        "PAIS_ABREV": mapa.get("pais_abrev", ""),
        "MAO": mapa.get("mao", "right"),
        "TAGS_NOME": mapa.get("tags_nome", "name,int_name"),
        "EMERGENCIA": ";".join(f"{k}={v}" for k, v in (p.get("emergencia") or {}).items()),   # "Nome=número;..."
        "EMERGENCIA_FONTE": em_fonte.get("nome", ""),           # de onde vieram os números, para "Fontes e datas"
        "EMERGENCIA_DADOS": em_fonte.get("dados", ""),
        "EMERGENCIA_CONFERIDO": em_fonte.get("conferido", ""),
        "FONTES_SAUDE": " ".join(fontes.get("saude", [])),
        "FONTES_AREAS": " ".join(fontes.get("areas_protegidas", [])),
        "FONTES_RELEVO": ",".join(fontes.get("relevo", [])),
        "PARQUES_PACOTE": str(dir_pacote / p["parques"]) if dir_pacote and p.get("parques") else "",
        "FAMILIA_BASE": mapa.get("familia_base", ""),   # família Garmin do mapa base do país (gerar_base.sh)
    }
    for k, v in vals.items():
        print(f"{k}={shlex.quote(str(v))}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd, args = a[0], a[1:]
    {"escolher": cmd_escolher, "ponto": cmd_ponto, "env": cmd_env, "pais": cmd_pais}.get(cmd, lambda *_: sys.exit(__doc__))(*args)
