#!/usr/bin/env bash
# Prévia de um roteiro já gerado, antes de instalar no aparelho: no BaseCamp (macOS) ou no QMapShack (Linux, ou
# macOS sem BaseCamp). TRIPMAP_VIEWER=basecamp|qmapshack escolhe um. Sem nenhum dos dois, diz como instalar e para.
# QMapShack: copia os mesmos .img do aparelho, mais o "Estrada", para uma pasta só dele (plat_data_dir).
# BaseCamp: gera versões gmapi dos mapas do roteiro e instala em ~/Library/Application Support/Garmin/Maps/:
#   "<Nome> - Roteiro" e "<Nome> - Curvas" (os mesmos do aparelho) e
#   "<Nome> - Estrada" (vias de carro do corredor da ida e volta, para ver o trajeto IDA por cima).
# Reaproveita o que gerar_roteiro.sh deixou em work/trips/DIR (ou work/roteiros/DIR); não baixa nada.
# Uso: bin/tripmap preview trips/AAAA-MM-DD_nome-curto (ou scripts/previa_basecamp.sh DIR)
source "$(dirname "$0")/lib.sh"
DIR="${1:-}"; [ -n "$DIR" ] && trip_py file "$DIR" > /dev/null 2>&1 || falha "$(msg sh.usage_preview)"
DIR="$(cd "$DIR" && pwd)"; W="$WORK/trips/$(basename "$DIR")"
[ -d "$W" ] || W="$WORK/roteiros/$(basename "$DIR")"   # gerado antes da troca de nomes
[ -s "$W/entrada.osm.pbf" ] || falha "$(msg sh.run_first dir="$DIR")"
# Opções do pacote regional usadas na geração (país, mão de direção, tags de nome)
[ -f "$W/pacote.env" ] && source "$W/pacote.env"
MAO="${MAO:-right}"; TAGS_NOME="${TAGS_NOME:-name,name:pt,int_name}"
VISOR=$(plat_viewer); G="$(trip_py output "$DIR")"
case "$VISOR" in
  basecamp) MAPS="$(plat_basecamp_maps)";;
  qmapshack) MAPS="$(plat_data_dir)/qmapshack";;
  *) dica=""; for k in basecamp qmapshack; do h=$(plat_install_hint "$k"); [ -z "$h" ] || dica="$dica
  $h"; done
     falha "$(msg sh.no_viewer cmds="$dica" sheet="$(ls "$G"/*_ficha.pdf 2>/dev/null | head -1 || true)")";;
esac
mkdir -p "$MAPS"
# Mesmas famílias e nomes do aparelho (lib.sh), mais a "Estrada" só da prévia
F0=$(familia_roteiro "$DIR")
FAMILY_ID_ROTEIRO=$F0; FAMILY_ID_CURVAS=$(( F0 + 1 )); FAMILY_ID_ESTRADA=$(( F0 + 2 ))
T0=$(date +%s)
NOME=$(nome_mapa_roteiro "$DIR")
EST=$("$ROOT/scripts/montar_estilo.sh" | tail -1)

gmapi() {  # gmapi "Nome exibido" entrada.osm.pbf family-id estilo [opções do mkgmap]
  local nome="$1" pbf="$2" fid="$3" est="$4"; shift 4
  local c="$WORK/previa/$fid"; rm -rf "${c:?}"; mkdir -p "$c/tiles" "$c/out"
  log "$(msg sh.preview name="$nome")"
  "$JAVA" -Djava.io.tmpdir="$JAVA_TMP" -Xmx"$JAVA_MEM" -jar "$SPLITTER" --output-dir="$c/tiles" --max-nodes=800000 --mapid="${fid}0001" "$pbf" \
    > "$c/splitter.log" 2>&1 || { tail -20 "$c/splitter.log"; falha "$(msg sh.tool_failed tool=splitter name="$nome")"; }
  "$JAVA" -Djava.io.tmpdir="$JAVA_TMP" -Xmx"$JAVA_MEM" -jar "$MKGMAP" --style-file="$est" --family-id="$fid" --product-id=1 \
    --series-name="$nome" --family-name="$nome" --description="$nome $(date +%Y-%m-%d)" --copyright-message="${COPYRIGHT_MAPA:-$COPYRIGHT_OSM}" \
    --overview-mapname="f${fid}" --overview-mapnumber="${fid}0000" \
    --country-name="${PAIS_NOME:-Brasil}" --country-abbr="${PAIS_ABREV:-BRA}" --latin1 --gmapi --output-dir="$c/out" \
    "$@" -c "$c/tiles/template.args" > "$c/mkgmap.log" 2>&1 || { tail -20 "$c/mkgmap.log"; falha "$(msg sh.tool_failed tool=mkgmap name="$nome")"; }
  [ -d "$c/out/$nome.gmap" ] || falha "$(msg sh.no_gmap name="$nome")"
  if plat_running BaseCamp; then falha "$(msg sh.close_basecamp)"; fi
  rm -rf "${MAPS:?}/$nome.gmap"; cp -R "$c/out/$nome.gmap" "$MAPS/"
  # Prévia antiga do mesmo roteiro com o nome de antes ("Roteiro Nome.gmap"): mesma família, sairia duplicada
  local velho="${nome##* - } ${nome% - *}"; [ "$velho" != "$nome" ] && rm -rf "${MAPS:?}/$velho.gmap"
  log "OK $MAPS/$nome.gmap"
}

if [ "$VISOR" = basecamp ]; then
gmapi "$NOME - $(msg cli.label_trip)" "$W/entrada.osm.pbf" "$FAMILY_ID_ROTEIRO" "$EST/base" \
  --route --index --drive-on="$MAO" --name-tag-list="$TAGS_NOME" \
  --poi-address --add-pois-to-areas --remove-short-arcs --reduce-point-density=4 --merge-lines
[ -s "$W/relevo.txt" ] && C=$(sed -n 's/^credito: //p' "$W/relevo.txt") && [ -n "$C" ] && COPYRIGHT_RELEVO="$C"
[ -s "$W/curvas.osm.pbf" ] && COPYRIGHT_MAPA="$COPYRIGHT_RELEVO" gmapi "$NOME - $(msg cli.label_contours)" "$W/curvas.osm.pbf" "$FAMILY_ID_CURVAS" "$EST/curvas" \
  --transparent --draw-priority=28
else
  CURTO="$(trip_py field "$DIR" nome_curto)"
  [ -s "$G/${CURTO}_mapa.img" ] || falha "$(msg sh.run_first dir="$DIR")"
  rm -f "${MAPS:?}/${CURTO}"_{mapa,curvas,estrada}.img
  cp "$G/${CURTO}_mapa.img" "$MAPS/"
  if [ -s "$G/${CURTO}_curvas.img" ]; then cp "$G/${CURTO}_curvas.img" "$MAPS/"; fi
fi
if [ -s "$W/ida_volta/area.osm.pbf" ]; then
  # Vias de carro e pontos de apoio do corredor da ida e volta (o que o GPX de ida e volta usa)
  osmium tags-filter --overwrite -o "$W/ida_volta/estrada.osm.pbf" "$W/ida_volta/area.osm.pbf" \
    w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link,tertiary,tertiary_link,unclassified,residential \
    w/route=ferry n/place=city,town,village,suburb w/waterway=river nwr/amenity=hospital,police,fire_station,fuel
  opc=(--route --index --drive-on="$MAO" --name-tag-list="$TAGS_NOME" --add-pois-to-areas --remove-short-arcs)
  if [ "$VISOR" = basecamp ]; then
    gmapi "$NOME - $(msg cli.label_road)" "$W/ida_volta/estrada.osm.pbf" "$FAMILY_ID_ESTRADA" "$EST/base" "${opc[@]}"
  else
    ROTULO_MAPA="$NOME - $(msg cli.label_road)" compilar "Estrada" "$W/ida_volta/estrada.osm.pbf" "$FAMILY_ID_ESTRADA" "$EST/base" \
      "$W/ida_volta/estrada.img" "${opc[@]}"
    cp "$W/ida_volta/estrada.img" "$MAPS/${CURTO}_estrada.img"
  fi
else
  log "$(msg warn)$(msg sh.no_corridor dir="$W/ida_volta")"
fi
log "$(msg sh.preview_ready s="$(( $(date +%s) - T0 ))")"
msg "cli.$VISOR" maps="$MAPS" short="${CURTO:-}" dir="$G" files="$(cd "$G" && ls -1 ./*.gpx 2>/dev/null | sed 's|^\./||' | tr '\n' ' ')" \
  road="$NOME - $(msg cli.label_road)" trip="$NOME - $(msg cli.label_trip)" contours="$NOME - $(msg cli.label_contours)"
