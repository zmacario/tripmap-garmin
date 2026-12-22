#!/usr/bin/env bash
# Procura lugares e trilhas pelo nome no OSM, perto de um ponto. Serve para montar o roteiro.yaml.
# Uso: scripts/procurar.sh "texto (regex, sem acento)" LAT LON [RAIO_KM=25]
# Saída: lat, lon, tipo, nome, tipo/id do OSM
source "$(dirname "$0")/lib.sh"
TXT="$1"; LAT="$2"; LON="$3"; RAIO="${4:-25}"
# Sem ENTRADA: o extrato da Geofabrik que cobre o ponto (qualquer país), baixado se preciso
if [ -z "${ENTRADA:-}" ]; then
  INDICE=$("$ROOT/scripts/indice_geofabrik.sh" | tail -1)
  REG=$("$PY" -I "$ROOT/scripts/regiao.py" ponto "$LAT" "$LON" "$INDICE")
  URLS=$(printf '%s\n' "$REG" | sed -n 's/^urls=//p')
  [ -n "$URLS" ] || falha "$(msg sh.no_extract_at lat="$LAT" lon="$LON")"
  log "$(msg sh.region_short names="$(printf '%s\n' "$REG" | sed -n 's/^nomes=//p')" country="$(printf '%s\n' "$REG" | sed -n 's/^pais=//p')")"
  ENTRADA=$("$ROOT/scripts/baixar_osm.sh" $URLS | tail -1)
fi
W="$WORK/procurar"; mkdir -p "$W"
read -r X1 Y1 X2 Y2 <<<"$("$PY" -I -c '
import math, sys
la, lo, r = map(float, sys.argv[1:])
d = r / 110.54; e = r / (111.32 * math.cos(math.radians(la)))
print(lo - e, la - d, lo + e, la + d)' "$LAT" "$LON" "$RAIO")"
chave="$X1,$Y1,$X2,$Y2"
if [ "$(cat "$W/chave" 2>/dev/null)" != "$chave" ]; then
  osmium extract --overwrite -s smart -b "$chave" -o "$W/regiao.osm.pbf" "$ENTRADA"
  osmium export --overwrite -f geojsonseq -a type,id -o "$W/feicoes.geojsonseq" "$W/regiao.osm.pbf" 2>/dev/null
  osmium tags-filter --overwrite -o "$W/rotas.osm.pbf" "$W/regiao.osm.pbf" r/route=hiking,foot
  osmium cat --overwrite -t relation -f opl -o "$W/rotas.opl" "$W/rotas.osm.pbf"
  echo "$chave" > "$W/chave"
fi
"$PY" -I "$ROOT/scripts/roteiro.py" procurar "$TXT" "$W/feicoes.geojsonseq" "$W/rotas.opl"
