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
  case "$URL" in https://download.geofabrik.de/*.osm.pbf) ;; *) falha "$(msg sh.bad_url url="$URL")";; esac
  rel="${URL#https://download.geofabrik.de/}"; F="$D/${rel//\//_}"
  if [ -s "$F" ] && [ -n "$(find "$F" -mtime -"$OSM_MAX_DIAS")" ]; then
    log "$(msg sh.osm_fresh days="$OSM_MAX_DIAS" file="$rel")"
  else
    log "$(msg sh.downloading what="$URL")"
    if ! baixar_arquivo "$URL" "$F.tmp"; then   # o pedaço baixado fica em .tmp: a próxima vez continua dali
      [ -s "$F" ] || falha "$(msg sh.download_failed url="$URL")"
      log "$(msg warn)$(msg sh.osm_old_cache file="$rel" date="$(plat_epoch_fmt "$(plat_mtime "$F")" %Y-%m-%d)")"
      arquivos+=("$F"); continue
    fi
    curl -fsL --retry 3 -o "$F.md5" "$URL.md5" || falha "$(msg sh.no_md5 url="$URL")"
    [ "$(md5_de "$F.tmp")" = "$(cut -d' ' -f1 "$F.md5")" ] || { rm -f "$F.tmp"; falha "$(msg sh.bad_md5)"; }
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
  log "$(msg sh.merging n="${#arquivos[@]}")"
  osmium merge --overwrite -o "$C" "${arquivos[@]}"
fi
echo "$C"
