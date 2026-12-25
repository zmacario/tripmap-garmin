#!/usr/bin/env python3
"""Contorno de um país (Natural Earth 1:10m, domínio público), para preferir apoio do mesmo país do roteiro.

Uso: fronteira.py ISO2 SAIDA.geojson [--cache DIR]
O extrato da Geofabrik de um país passa da fronteira (ex.: o do Chile tem Río Turbio, na Argentina). Este contorno
diz o que fica de cada lado. O arquivo mundial (~13 MB) fica em cache (DIR, padrão FRONTEIRAS_CACHE ou data/fronteiras/)
e não expira.
Sai com erro se não houver rede nem cache: o roteiro segue sem a preferência e avisa.
"""
import argparse, json, os, sys, urllib.request
from pathlib import Path

from shapely.geometry import mapping, shape

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402
import i18n  # noqa: E402
T = i18n.t

URL = fontes.url("natural_earth")   # endereços em scripts/fontes.py
RAIZ = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iso2"); ap.add_argument("saida")
    ap.add_argument("--cache", default=os.environ.get("FRONTEIRAS_CACHE") or str(RAIZ / "data" / "fronteiras"))
    a = ap.parse_args()
    cache = Path(a.cache); cache.mkdir(parents=True, exist_ok=True)
    arq = cache / "ne_10m_admin_0_countries.geojson"
    if not arq.exists():
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "tripmap-garmin/0.2"})
            with urllib.request.urlopen(req, timeout=120) as r:
                dados = r.read()
            json.loads(dados)                      # só grava se for JSON válido
        except Exception as e:
            fontes.registrar("natural_earth", e, T("sources.no_same_country"))
            raise
        tmp = arq.with_suffix(".tmp"); tmp.write_bytes(dados); tmp.replace(arq)
    iso = a.iso2.upper()
    for f in json.loads(arq.read_text(encoding="utf-8"))["features"]:
        p = f["properties"]
        if iso in (p.get("ISO_A2_EH"), p.get("ISO_A2")):
            g = shape(f["geometry"]).buffer(0.02)      # ~2 km: a linha de costa da escala 1:10m é aproximada
            Path(a.saida).write_text(json.dumps({"type": "Feature", "properties": {"iso": iso, "fonte": "Natural Earth"},
                                                 "geometry": mapping(g)}), encoding="utf-8")
            fontes.usar("natural_earth", baixado=fontes.dia(arq.stat().st_mtime))
            print(T("cli.border", name=p.get('NAME', iso)), file=sys.stderr)
            return
    sys.exit(T("cli.border_missing", iso=iso))


if __name__ == "__main__":
    main()
