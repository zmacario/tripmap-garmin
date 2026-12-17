#!/usr/bin/env bash
# Baixa extratos OpenStreetMap da Geofabrik (só se o local tiver mais de OSM_MAX_DIAS dias) e confere o MD5.
# Uso: scripts/baixar_osm.sh [URL_DO_PBF ...]
#   sem argumentos: o extrato do mapa base (OSM_URL_BASE em config.env)
#   com vários: baixa cada um e junta num só (osmium merge), para roteiros que cruzam regiões ou fronteiras
# Saída (última linha): caminho do .osm.pbf pronto para usar
source "$(dirname "$0")/lib.sh"
[ $# -gt 0 ] || set -- "$OSM_URL_BASE"
D="$DATA/osm"; mkdir -p "$D"
arquivos=()
for URL in "$@"; do
  case "$URL" in https://download.geofabrik.de/*.osm.pbf) ;; *) falha "URL de extrato inesperada: $URL";; esac
  rel="${URL#https://download.geofabrik.de/}"; F="$D/${rel//\//_}"
  if [ -s "$F" ] && [ -n "$(find "$F" -mtime -"$OSM_MAX_DIAS")" ]; then
    log "OSM já atualizado (menos de $OSM_MAX_DIAS dias): $rel"
  else
    log "baixando $URL"
    curl -fL --retry 3 -o "$F.tmp" "$URL" || { rm -f "$F.tmp"; falha "download falhou: $URL (sem internet?)"; }
    curl -fsL --retry 3 -o "$F.md5" "$URL.md5" || falha "não consegui baixar o MD5 de $URL"
    [ "$(md5_de "$F.tmp")" = "$(cut -d' ' -f1 "$F.md5")" ] || { rm -f "$F.tmp"; falha "MD5 não confere; download corrompido"; }
    mv "$F.tmp" "$F"
    log "OSM $rel: $(osmium fileinfo -g header.option.osmosis_replication_timestamp "$F" 2>/dev/null || echo 'baixado')"
  fi
  arquivos+=("$F")
done
if [ ${#arquivos[@]} -eq 1 ]; then echo "${arquivos[0]}"; exit 0; fi
# Vários extratos: um arquivo combinado, refeito quando algum extrato mudar
chave=$(printf '%s\n' "${arquivos[@]}" | cksum | cut -d' ' -f1); C="$D/combinado_$chave.osm.pbf"
refazer=0; [ -s "$C" ] || refazer=1
for f in "${arquivos[@]}"; do [ "$f" -nt "$C" ] && refazer=1; done
if [ "$refazer" = 1 ]; then
  log "juntando ${#arquivos[@]} extratos"
  osmium merge --overwrite -o "$C" "${arquivos[@]}"
fi
echo "$C"
