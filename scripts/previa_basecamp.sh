#!/usr/bin/env bash
# Prévia no BaseCamp (Mac) de um roteiro já gerado, antes de instalar no aparelho.
# Gera versões gmapi dos mapas do roteiro e instala em ~/Library/Application Support/Garmin/Maps/:
#   "<Nome> - Roteiro" e "<Nome> - Curvas" (os mesmos do aparelho) e
#   "<Nome> - Estrada" (vias de carro do corredor da ida e volta, para ver o trajeto IDA por cima).
# Reaproveita o que gerar_roteiro.sh deixou em work/roteiros/DIR; não baixa nada.
# Uso: scripts/previa_basecamp.sh roteiros/AAAA-MM-DD_nome-curto
source "$(dirname "$0")/lib.sh"
DIR="${1:-}"; [ -f "$DIR/roteiro.yaml" ] || falha "uso: previa_basecamp.sh roteiros/AAAA-MM-DD_nome-curto"
DIR="$(cd "$DIR" && pwd)"; W="$WORK/roteiros/$(basename "$DIR")"
[ -s "$W/entrada.osm.pbf" ] || falha "rode antes: scripts/gerar_roteiro.sh $DIR"
# Opções do pacote regional usadas na geração (país, mão de direção, tags de nome)
[ -f "$W/pacote.env" ] && source "$W/pacote.env"
MAO="${MAO:-right}"; TAGS_NOME="${TAGS_NOME:-name,name:pt,int_name}"
MAPS="$HOME/Library/Application Support/Garmin/Maps"; mkdir -p "$MAPS"
# Mesmas famílias e nomes do aparelho (lib.sh), mais a "Estrada" só da prévia
F0=$(familia_roteiro "$DIR")
FAMILY_ID_ROTEIRO=$F0; FAMILY_ID_CURVAS=$(( F0 + 1 )); FAMILY_ID_ESTRADA=$(( F0 + 2 ))
T0=$(date +%s)
NOME=$(nome_mapa_roteiro "$DIR")
EST=$("$ROOT/scripts/montar_estilo.sh" | tail -1)

gmapi() {  # gmapi "Nome exibido" entrada.osm.pbf family-id estilo [opções do mkgmap]
  local nome="$1" pbf="$2" fid="$3" est="$4"; shift 4
  local c="$WORK/previa/$fid"; rm -rf "${c:?}"; mkdir -p "$c/tiles" "$c/out"
  log "prévia: $nome"
  "$JAVA" -Xmx"$JAVA_MEM" -jar "$SPLITTER" --output-dir="$c/tiles" --max-nodes=800000 --mapid="${fid}0001" "$pbf" \
    > "$c/splitter.log" 2>&1 || { tail -20 "$c/splitter.log"; falha "splitter falhou ($nome)"; }
  "$JAVA" -Xmx"$JAVA_MEM" -jar "$MKGMAP" --style-file="$est" --family-id="$fid" --product-id=1 \
    --series-name="$nome" --family-name="$nome" --description="$nome $(date +%Y-%m-%d)" --copyright-message="${COPYRIGHT_MAPA:-$COPYRIGHT_OSM}" \
    --overview-mapname="f${fid}" --overview-mapnumber="${fid}0000" \
    --country-name="${PAIS_NOME:-Brasil}" --country-abbr="${PAIS_ABREV:-BRA}" --latin1 --gmapi --output-dir="$c/out" \
    "$@" -c "$c/tiles/template.args" > "$c/mkgmap.log" 2>&1 || { tail -20 "$c/mkgmap.log"; falha "mkgmap falhou ($nome)"; }
  [ -d "$c/out/$nome.gmap" ] || falha "mkgmap não gerou $nome.gmap"
  if pgrep -xq BaseCamp 2>/dev/null; then falha "feche o BaseCamp (Cmd+Q) antes: ele só lê mapas novos ao abrir"; fi
  rm -rf "${MAPS:?}/$nome.gmap"; cp -R "$c/out/$nome.gmap" "$MAPS/"
  # Prévia antiga do mesmo roteiro com o nome de antes ("Roteiro Nome.gmap"): mesma família, sairia duplicada
  local velho="${nome##* - } ${nome% - *}"; [ "$velho" != "$nome" ] && rm -rf "${MAPS:?}/$velho.gmap"
  log "OK $MAPS/$nome.gmap"
}

gmapi "$NOME - Roteiro" "$W/entrada.osm.pbf" "$FAMILY_ID_ROTEIRO" "$EST/base" \
  --route --index --drive-on="$MAO" --name-tag-list="$TAGS_NOME" \
  --poi-address --add-pois-to-areas --remove-short-arcs --reduce-point-density=4 --merge-lines
[ -s "$W/relevo.txt" ] && C=$(sed -n 's/^credito: //p' "$W/relevo.txt") && [ -n "$C" ] && COPYRIGHT_RELEVO="$C"
[ -s "$W/curvas.osm.pbf" ] && COPYRIGHT_MAPA="$COPYRIGHT_RELEVO" gmapi "$NOME - Curvas" "$W/curvas.osm.pbf" "$FAMILY_ID_CURVAS" "$EST/curvas" \
  --transparent --draw-priority=28
if [ -s "$W/ida_volta/area.osm.pbf" ]; then
  # Vias de carro e pontos de apoio do corredor da ida e volta (o que o GPX de ida e volta usa)
  osmium tags-filter --overwrite -o "$W/ida_volta/estrada.osm.pbf" "$W/ida_volta/area.osm.pbf" \
    w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link,tertiary,tertiary_link,unclassified,residential \
    w/route=ferry n/place=city,town,village,suburb w/waterway=river nwr/amenity=hospital,police,fire_station,fuel
  gmapi "$NOME - Estrada" "$W/ida_volta/estrada.osm.pbf" "$FAMILY_ID_ESTRADA" "$EST/base" \
    --route --index --drive-on="$MAO" --name-tag-list="$TAGS_NOME" --add-pois-to-areas --remove-short-arcs
else
  log "AVISO: sem corredor da ida e volta em $W/ida_volta; mapa 'Estrada' não gerado"
fi
log "prévia pronta em $(( $(date +%s) - T0 )) s"
G="$DIR/saida"
cat <<EOF
No BaseCamp:
  1. Abra o BaseCamp (os mapas novos só aparecem num BaseCamp aberto depois desta prévia).
  2. Na barra lateral, clique em "My Collection" (não no aparelho nem no cartão GARMIN SD).
  3. File > Import into "My Collection"... e escolha os GPX de $G:
     $(cd "$G" && ls -1 ./*.gpx 2>/dev/null | sed 's|^\./||' | tr '\n' ' ')
  4. Na barra de cima, escolha o mapa: "$NOME - Estrada" para a ida e volta,
     "$NOME - Roteiro" para a trilha; "$NOME - Curvas" fica por cima dos dois.
EOF
