#!/usr/bin/env python3
"""A trip folder and the local settings, in English or in the older Portuguese names.

New names (written by the skills and the docs)      Older names (still read)
  trips/<dir>/trip.yaml                               roteiros/<dir>/roteiro.yaml
  <dir>/output/                                       <dir>/saida/
  <dir>/source-gpx/                                   <dir>/gpx-origem/
  home.local.env (HOME_LAT, HOME_LON)                 casa.local.env (CASA_LAT, CASA_LON)
  contacts.local.env (HOLDER_*, CONTACT1_*...)        contatos.local.env (TITULAR_*, CONTATO1_*...)
English keys of trip.yaml are mapped to the internal (Portuguese) ones, so a trip can use either.

CLI (for the shell scripts):
  trip.py file DIR           -> path of trip.yaml or roteiro.yaml (exit 1 if none)
  trip.py field DIR KEY[.SUB] -> value of a field (lists separated by spaces), English or Portuguese key
  trip.py output DIR         -> output folder (output/, or saida/ for a trip generated before)
  trip.py map-name DIR       -> name of the maps on the device (map_name, or readable short_name)
  trip.py local ROOT KIND    -> settings file (KIND = home or contacts): the new name, or the old one if only it exists
"""
import re
import sys
import unicodedata
from pathlib import Path

ARQUIVOS = ("trip.yaml", "roteiro.yaml")
SAIDAS = ("output", "saida")
GPX_ORIGEM = ("source-gpx", "gpx-origem")
LOCAIS = {"home": ("home.local.env", "casa.local.env"), "contacts": ("contacts.local.env", "contatos.local.env")}

# English key -> internal key, by section ("" = top level)
CHAVES = {
    "": {"name": "nome", "short_name": "nome_curto", "map_name": "nome_mapa", "type": "tipo", "states": "ufs",
         "margin_km": "margem_km", "search_km": "busca_km", "points": "pontos", "trail": "trilha",
         "contours": "curvas", "start": "partida", "route": "percurso",
         "car_stop": "carro_ate", "car_stop_end": "carro_fim", "vehicle": "veiculo"},
    "pontos": {"name": "nome"},
    "partida": {"name": "nome"},
    "carro_ate": {"name": "nome"},
    "carro_fim": {"name": "nome"},
    "trilha": {"names": "nomes", "segment": "trecho", "network": "rede", "osm_relations": "osm_relacoes"},
    "curvas": {"step": "passo"},
}
# route / percurso: out-and-back (back the same way), traverse (ends elsewhere), loop (ends at the start)
PERCURSOS = {"out-and-back": "ida-e-volta", "out_and_back": "ida-e-volta", "ida-y-vuelta": "ida-e-volta",
             "ida e volta": "ida-e-volta", "traverse": "travessia", "travesia": "travessia", "loop": "circuito",
             "circuit": "circuito"}
TIPOS = {"car": "carro", "road": "carro", "road_trip": "carro", "hiking": "trekking", "hike": "trekking"}
# car_stop / carro_ate: where the car is left; car_stop_end / carro_fim: where it waits at the end of a traverse
VEICULOS = {"4wd": "4x4", "awd": "4x4", "suv 4x4": "4x4"}
# English variables of the local settings -> internal ones
VARS = {"HOME_LAT": "CASA_LAT", "HOME_LON": "CASA_LON", "HOLDER_NAME": "TITULAR_NOME",
        "HOLDER_BLOOD_TYPE": "TITULAR_TIPO_SANGUINEO", "HOLDER_ALLERGIES": "TITULAR_ALERGIAS",
        "HOLDER_CONDITIONS": "TITULAR_CONDICOES", "HOLDER_MEDICATION": "TITULAR_MEDICAMENTOS",
        "HOLDER_INSURANCE": "TITULAR_PLANO_SAUDE"}
for _i in range(1, 10):
    VARS.update({f"CONTACT{_i}_NAME": f"CONTATO{_i}_NOME", f"CONTACT{_i}_RELATION": f"CONTATO{_i}_RELACAO",
                 f"CONTACT{_i}_PHONE": f"CONTATO{_i}_TELEFONE"})


def arquivo(d):
    """trip.yaml (new) or roteiro.yaml (older trips); trip.yaml if neither exists."""
    d = Path(d)
    for n in ARQUIVOS:
        if (d / n).is_file():
            return d / n
    return d / ARQUIVOS[0]


def existe(d):
    return arquivo(d).is_file()


def _pasta(d, nomes):
    d = Path(d)
    for n in nomes:
        if (d / n).is_dir():
            return d / n
    return d / nomes[0]


def saida(d):
    """Output folder: output/, or saida/ when only it exists (a trip generated before the rename)."""
    return _pasta(d, SAIDAS)


def gpx_origem(d):
    return _pasta(d, GPX_ORIGEM)


def _normalizar(v, secao=""):
    if isinstance(v, list):
        return [_normalizar(x, secao) for x in v]
    if not isinstance(v, dict):
        return v
    mapa = CHAVES.get(secao, {})
    out = {}
    for k, x in v.items():
        k2 = mapa.get(k, k)
        out[k2] = _normalizar(x, k2 if secao == "" else secao + "." + k2)
    return out


def normalizar(r):
    """English keys -> internal keys (in place of a copy); 'type: car' -> 'carro'."""
    r = _normalizar(r or {})
    if isinstance(r.get("tipo"), str):
        r["tipo"] = TIPOS.get(r["tipo"].strip().lower(), r["tipo"])
    if isinstance(r.get("percurso"), str):
        p = r["percurso"].strip().lower()
        r["percurso"] = PERCURSOS.get(p, p)
    if r.get("veiculo") is not None:
        v = str(r["veiculo"]).strip().lower()
        r["veiculo"] = VEICULOS.get(v, v)
    return r


PARADAS = ("carro_ate", "carro_fim")


def parada_valida(q):
    return isinstance(q, dict) and all(isinstance(q.get(k), (int, float)) for k in ("lat", "lon"))


def paradas(r):
    """The car stops given in the trip (car_stop, car_stop_end), as points. Badly written ones: see roteiro.ler_roteiro."""
    return [r[c] for c in PARADAS if parada_valida(r.get(c))]


def ler(d):
    import yaml
    return normalizar(yaml.safe_load(arquivo(d).read_text(encoding="utf-8")))


def nome_mapa(r):
    n = r.get("nome_mapa") or " ".join(w if i and w in ("do", "da", "de", "dos", "das", "e", "del", "la", "las", "los",
                                                         "el", "y")
                                       else w.capitalize() for i, w in enumerate(str(r["nome_curto"]).split("-")))
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode()
    return n[:20].strip()


def ler_env(arq):
    """KEY=value lines (shell style, empty values ignored); English variable names also fill the internal ones."""
    env = {}
    if arq and Path(arq).is_file():
        for linha in Path(arq).read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r'\s*(?:export\s+)?([A-Z0-9_]+)\s*=\s*["\']?([^"\'#]*?)["\']?\s*(#.*)?$', linha)
            if m and m.group(2).strip():
                env[m.group(1)] = m.group(2).strip()
    for en, pt in VARS.items():
        if env.get(en) and not env.get(pt):
            env[pt] = env[en]
    return env


def local(root, tipo):
    novo, antigo = LOCAIS[tipo]
    root = Path(root)
    return root / antigo if (root / antigo).is_file() and not (root / novo).is_file() else root / novo


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd, d = argv[0], argv[1]
    if cmd == "file":
        a = arquivo(d)
        if not a.is_file():
            sys.exit(1)
        print(a)
    elif cmd == "field":
        r = ler(d)
        v = r
        for i, k in enumerate(argv[2].split(".")):
            if not isinstance(v, dict):
                v = None
                break
            secao = "" if i == 0 else argv[2].split(".")[0]
            secao = CHAVES[""].get(secao, secao)
            k = CHAVES.get(secao if i else "", {}).get(k, k)
            v = v.get(k)
        print(" ".join(map(str, v)) if isinstance(v, list) else ("" if v is None else v))
    elif cmd == "output":
        print(saida(d))
    elif cmd == "map-name":
        print(nome_mapa(ler(d)))
    elif cmd == "local":
        print(local(d, argv[2]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
