#!/usr/bin/env bash
# Fase 2: gera o mapa base leve do Brasil (reserva para sobrevivência), base/brasil-base_AAAA-MM.img.
# Contém só: rodovias até "tertiary", balsas, cidades/vilas, litoral, rios principais, limites de
# país/estado e pontos de emergência (hospital, pronto-socorro, polícia, bombeiros, combustível).
# Uso: scripts/gerar_base.sh [--entrada ARQ.osm.pbf] [--sem-cnes]
source "$(dirname "$0")/lib.sh"
ENTRADA=""; SEM_CNES=0
while [ $# -gt 0 ]; do case "$1" in
  --entrada) ENTRADA="$2"; shift 2;; --sem-cnes) SEM_CNES=1; shift;; *) falha "opção desconhecida: $1";; esac; done
[ -n "$ENTRADA" ] || ENTRADA=$("$ROOT/scripts/baixar_osm.sh" | tail -1)
W="$WORK/base"; mkdir -p "$W" "$BASE_DIR"
# BASE_SUFIXO: gera outra versão no mesmo mês sem sobrescrever a anterior (ex.: BASE_SUFIXO=b -> _2026-12b.img,
# que o instalador pega por ser a mais recente na ordem alfabética)
MES=$(date +%Y-%m); SAIDA="$BASE_DIR/brasil-base_$MES${BASE_SUFIXO:-}.img"
[ -e "$SAIDA" ] && [ -n "${BASE_SUFIXO:-}" ] && falha "$SAIDA já existe; escolha outro BASE_SUFIXO"

log "filtrando o essencial do OSM"
osmium tags-filter --overwrite -o "$W/filtrado.osm.pbf" "$ENTRADA" \
  w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link,tertiary,tertiary_link \
  w/route=ferry n/place=city,town,village w/natural=coastline w/waterway=river \
  r/boundary=administrative \
  nwr/amenity=hospital,police,fire_station,fuel nwr/emergency=ambulance_station
# Só limites de país e estado (os municipais pesam muito)
osmium tags-filter --overwrite -i -o "$W/filtrado2.osm.pbf" "$W/filtrado.osm.pbf" \
  r/admin_level=5,6,7,8,9,10,11 w/admin_level=5,6,7,8,9,10,11
partes=("$W/filtrado2.osm.pbf")

if [ "$USAR_CNES" = 1 ] && [ "$SEM_CNES" = 0 ]; then
  C="$DATA/cnes/base.osm"; mkdir -p "$DATA/cnes"
  if [ ! -s "$C" ] || [ -z "$(find "$C" -mtime -30)" ]; then
    log "baixando unidades de emergência do CNES (pode levar alguns minutos)"
    if "$PY" -I "$ROOT/scripts/fetch_cnes.py" "$C.tmp" --ufs RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF \
         --tipos $CNES_TIPOS_BASE; then mv "$C.tmp" "$C"; else log "AVISO: CNES indisponível; o mapa sai só com o OSM"; fi
  fi
  if [ -s "$C" ]; then osmium sort --overwrite -o "$W/cnes.osm.pbf" "$C"; partes+=("$W/cnes.osm.pbf"); fi
fi
if [ ${#partes[@]} -gt 1 ]; then osmium merge --overwrite -o "$W/entrada.osm.pbf" "${partes[@]}"
else cp "${partes[0]}" "$W/entrada.osm.pbf"; fi

EST=$("$ROOT/scripts/montar_estilo.sh" | tail -1)
# Camada TRANSPARENTE por cima de outros mapas do cartão (ex.: TS-Brasil, opaco, prioridade 25): sem fundo e
# sem mar gerado, para não esconder as ruas do mapa de baixo; só acrescenta estradas, cidades e pontos de apoio.
compilar Base "$W/entrada.osm.pbf" "$FAMILY_ID_BASE" "$EST/base" "$SAIDA" \
  --route --index --drive-on=right --name-tag-list=name,name:pt,int_name \
  --add-pois-to-areas --remove-short-arcs --reduce-point-density=6 --merge-lines \
  --transparent --draw-priority="$BASE_PRIORIDADE"
contar_pois "$W/entrada.osm.pbf" >> "${SAIDA%.img}.txt"
cat "${SAIDA%.img}.txt"
