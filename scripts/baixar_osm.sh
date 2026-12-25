#!/usr/bin/env bash
# Baixa extratos OpenStreetMap da Geofabrik (só se o local tiver mais de OSM_MAX_DIAS dias) e confere o MD5.
# Uso: scripts/baixar_osm.sh [URL_DO_PBF ...]
#   sem argumentos: o extrato do mapa base (OSM_URL_BASE em config.env)
#   com vários: baixa cada um e junta num só (osmium merge), para roteiros que cruzam regiões ou fronteiras
# Saída (última linha): caminho do .osm.pbf pronto para usar
# Com FONTES_USADAS e FONTES_FALHAS (gerar_roteiro.sh), anota a data de cada extrato e o uso de um arquivo antigo
source "$(dirname "$0")/lib.sh"
[ $# -gt 0 ] || set -- "$OSM_URL_BASE"
D="$DATA/osm"; mkdir -p "$D"
arquivos=()
data_osm() { osmium fileinfo -g header.option.osmosis_replication_timestamp "$1" 2>/dev/null || true; }
fontes() { "${PY:-python3}" -I "$ROOT/scripts/fontes.py" "$@" || true; }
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
      DIA_F=$(plat_epoch_fmt "$(plat_mtime "$F")" %Y-%m-%d)
      fontes registrar osm "$(msg sources.osm_file file="$rel" date="$DIA_F")" "$(msg sh.download_failed url="$URL")"
      fontes usar osm "$(data_osm "$F")" "$DIA_F" "${rel%-latest.osm.pbf}"
      arquivos+=("$F"); continue
    fi
    curl -fsL --retry 3 -o "$F.md5" "$URL.md5" || falha "$(msg sh.no_md5 url="$URL")"
    [ "$(md5_de "$F.tmp")" = "$(cut -d' ' -f1 "$F.md5")" ] || { rm -f "$F.tmp"; falha "$(msg sh.bad_md5)"; }
    mv "$F.tmp" "$F"
    log "OSM $rel: $(data_osm "$F")"
  fi
  fontes usar osm "$(data_osm "$F")" "$(plat_epoch_fmt "$(plat_mtime "$F")" %Y-%m-%d)" "${rel%-latest.osm.pbf}"
  arquivos+=("$F")
done
if [ ${#arquivos[@]} -eq 1 ]; then echo "${arquivos[0]}"; exit 0; fi
# Vários extratos: um arquivo combinado, refeito quando algum extrato mudar
chave=$(printf '%s\n' "${arquivos[@]}" | cksum | cut -d' ' -f1); C="$D/combinado_$chave.osm.pbf"
refazer=0; [ -s "$C" ] || refazer=1
for f in "${arquivos[@]}"; do [ "$f" -nt "$C" ] && refazer=1; done
# osmium merge não leva a data dos dados: grava a do extrato mais antigo (nenhuma, se algum não disser a sua)
DATA_C=""
for f in "${arquivos[@]}"; do
  d=$(data_osm "$f"); [ -n "$d" ] || { DATA_C=""; break; }
  if [ -z "$DATA_C" ] || [[ "$d" < "$DATA_C" ]]; then DATA_C="$d"; fi
done
[ "$refazer" = 1 ] || [ "$(data_osm "$C")" = "$DATA_C" ] || refazer=1   # combinado de uma versão antiga, sem a data
if [ "$refazer" = 1 ]; then
  log "$(msg sh.merging n="${#arquivos[@]}")"
  osmium merge --overwrite -o "$C" ${DATA_C:+"--output-header=osmosis_replication_timestamp=$DATA_C"} "${arquivos[@]}"
fi
echo "$C"
