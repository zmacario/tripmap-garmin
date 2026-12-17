#!/usr/bin/env bash
# Baixa o extrato OpenStreetMap do Brasil (Geofabrik) se o atual tiver mais de OSM_MAX_DIAS dias,
# e confere o MD5 publicado. Saída: data/osm/brazil-latest.osm.pbf
source "$(dirname "$0")/lib.sh"
URL="https://download.geofabrik.de/south-america/brazil-latest.osm.pbf"
D="$DATA/osm"; F="$D/brazil-latest.osm.pbf"; mkdir -p "$D"
if [ -s "$F" ] && [ -n "$(find "$F" -mtime -"$OSM_MAX_DIAS")" ]; then
  log "OSM do Brasil já atualizado (menos de $OSM_MAX_DIAS dias)"; echo "$F"; exit 0
fi
log "baixando $URL (cerca de 2 GB)"
curl -fL --retry 3 -o "$F.tmp" "$URL"
curl -fsL --retry 3 -o "$F.md5" "$URL.md5"
[ "$(md5_de "$F.tmp")" = "$(cut -d' ' -f1 "$F.md5")" ] || { rm -f "$F.tmp"; falha "MD5 não confere; download corrompido"; }
mv "$F.tmp" "$F"
log "OSM do Brasil: $(osmium fileinfo -g header.option.osmosis_replication_timestamp "$F" 2>/dev/null || echo 'baixado')"
echo "$F"
