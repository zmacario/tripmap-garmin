#!/usr/bin/env bash
# Data dos dados do OSM (scripts/baixar_osm.sh), sem internet: extratos juntados guardam a data do mais antigo, e um
# arquivo antigo usado porque o download falhou fica registrado para o relatório e a ficha.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$ROOT/work/teste-osm-datas"; rm -rf "${T:?}"; mkdir -p "$T/data/osm" "$T/bin"
export WORK="$T/work" TRIPMAP_DATA="$T/data" TRIPMAP_LANG=pt-BR
export FONTES_USADAS="$T/usadas.jsonl" FONTES_FALHAS="$T/falhas.jsonl"
printf '#!/bin/sh\nexit 7\n' > "$T/bin/curl"; chmod +x "$T/bin/curl"; export PATH="$T/bin:$PATH"   # servidor fora
PY="$ROOT/tools/venv/bin/python3"; [ -x "$PY" ] || PY=python3
data() { osmium fileinfo -g header.option.osmosis_replication_timestamp "$1"; }
extrato() { osmium cat --overwrite -o "$T/data/osm/$1-latest.osm.pbf" ${2:+"--output-header=osmosis_replication_timestamp=$2"} "$ROOT/tests/amostra.osm"; }
U=https://download.geofabrik.de
extrato a_um 2026-12-20T21:00:00Z; extrato a_dois 2026-12-18T21:00:00Z
C=$("$ROOT/scripts/baixar_osm.sh" $U/a/um-latest.osm.pbf $U/a/dois-latest.osm.pbf 2>/dev/null | tail -1)
[ "$(data "$C")" = 2026-12-18T21:00:00Z ] || { echo "FALHA: extratos juntados sem a data do mais antigo ($(data "$C"))"; exit 1; }
[ ! -s "$FONTES_FALHAS" ] || { echo "FALHA: extrato recente registrado como falha"; exit 1; }
# Combinado de uma versão antiga, sem a data: é refeito
osmium cat --overwrite -o "$T/sem.osm.pbf" "$ROOT/tests/amostra.osm"; cp "$T/sem.osm.pbf" "$C"
"$ROOT/scripts/baixar_osm.sh" $U/a/um-latest.osm.pbf $U/a/dois-latest.osm.pbf > /dev/null 2>&1
[ "$(data "$C")" = 2026-12-18T21:00:00Z ] || { echo "FALHA: combinado antigo continuou sem data"; exit 1; }
# Um extrato sem data: o combinado também fica sem (não finge a data do outro)
extrato a_tres ""
C=$("$ROOT/scripts/baixar_osm.sh" $U/a/um-latest.osm.pbf $U/a/tres-latest.osm.pbf 2>/dev/null | tail -1)
[ -z "$(data "$C")" ] || { echo "FALHA: combinado com data inventada"; exit 1; }
# Arquivo vencido e servidor fora: usa o antigo, registra a falha e a data do download
: > "$FONTES_USADAS"; touch -t 202601021200 "$T/data/osm/a_um-latest.osm.pbf"
"$ROOT/scripts/baixar_osm.sh" $U/a/um-latest.osm.pbf > /dev/null 2>&1
rel=$("$PY" -I "$ROOT/scripts/fontes.py" relatorio "$FONTES_FALHAS"; "$PY" -I "$ROOT/scripts/fontes.py" datas "$FONTES_USADAS")
for s in "fontes_com_falha: 1" "a/um-latest.osm.pbf baixado em 2026-01-02" "Mapa: OpenStreetMap (a/um). Dados até 20/12/2026, baixado em 02/01/2026."; do
  grep -qF "$s" <<< "$rel" || { echo "FALHA: relatório sem '$s'"; echo "$rel"; exit 1; }
done
echo "teste_osm_datas ok"
