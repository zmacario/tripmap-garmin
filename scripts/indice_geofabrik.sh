#!/usr/bin/env bash
# Índice da Geofabrik com os polígonos de todos os extratos (para escolher a região de cada roteiro).
# Baixa de novo se tiver mais de 30 dias. INDICE_GEOFABRIK aponta para outro arquivo (os testes usam um fictício).
# Saída (última linha): caminho do index-v1.json
source "$(dirname "$0")/lib.sh"
if [ -n "${INDICE_GEOFABRIK:-}" ]; then [ -s "$INDICE_GEOFABRIK" ] || falha "INDICE_GEOFABRIK não existe: $INDICE_GEOFABRIK"; echo "$INDICE_GEOFABRIK"; exit 0; fi
D="$DATA/osm"; F="$D/index-v1.json"; mkdir -p "$D"
if [ -s "$F" ] && [ -n "$(find "$F" -mtime -30)" ]; then echo "$F"; exit 0; fi
log "baixando o índice de regiões da Geofabrik"
if curl -fsL --retry 3 -o "$F.tmp" https://download.geofabrik.de/index-v1.json && [ -s "$F.tmp" ]; then
  mv "$F.tmp" "$F"
else
  rm -f "$F.tmp"
  [ -s "$F" ] && { log "AVISO: sem internet; usando o índice antigo"; echo "$F"; exit 0; }
  falha "não consegui baixar o índice da Geofabrik (sem internet?)"
fi
echo "$F"
