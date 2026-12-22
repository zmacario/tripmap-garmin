#!/usr/bin/env bash
# Fase 2: gera o mapa base leve de um país (reserva para sobrevivência e ruas no caminho até a área do roteiro):
# base/brasil-base_AAAA-MM.img (Brasil, padrão) ou base/<país>-base_AAAA-MM.img (ex.: pe-base_2026-12.img).
# Contém só: rodovias até "tertiary", balsas, cidades/vilas, litoral, rios principais, limites de
# país/estado e pontos de emergência (hospital, pronto-socorro, polícia, bombeiros, combustível), com a base
# oficial de saúde do pacote do país quando houver (CNES no Brasil; IPRESS, ASSE, DEIS, REFES...: só hospitais e urgências).
# Uso: scripts/gerar_base.sh [--pais XX] [--entrada ARQ.osm.pbf] [--sem-cnes]
source "$(dirname "$0")/lib.sh"
ENTRADA=""; SEM_CNES=0; PAIS_B=br
while [ $# -gt 0 ]; do case "$1" in
  --entrada) ENTRADA="$2"; shift 2;; --sem-cnes) SEM_CNES=1; shift;; --pais) PAIS_B=$(printf '%s' "$2" | tr 'A-Z' 'a-z'); shift 2;;
  *) falha "opção desconhecida: $1";; esac; done
[ -f "$ROOT/regions/$PAIS_B/region.yaml" ] || falha "não há pacote regional '$PAIS_B' (regions/$PAIS_B/region.yaml)"
mkdir -p "$WORK"; "$PY" -I "$ROOT/scripts/regiao.py" env "$PAIS_B" > "$WORK/base_pacote.env" || falha "pacote $PAIS_B inválido"
source "$WORK/base_pacote.env"
FID="${FAMILIA_BASE:-$FAMILY_ID_BASE}"; [ "$PAIS_B" = br ] && FID="$FAMILY_ID_BASE"
[ -n "$FAMILIA_BASE" ] || [ "$PAIS_B" = br ] || falha "regions/$PAIS_B/region.yaml sem mapa.familia_base (família Garmin do mapa base)"
CAIXA=""
if [ -z "$ENTRADA" ]; then
  if [ "$PAIS_B" = br ]; then ENTRADA=$("$ROOT/scripts/baixar_osm.sh" | tail -1)
  else
    INDICE=$("$ROOT/scripts/indice_geofabrik.sh" | tail -1)
    info=$("$PY" -I "$ROOT/scripts/regiao.py" pais "$PAIS_B" "$INDICE") || falha "não achei o extrato da Geofabrik do país $PAIS_B"
    URL=$(printf '%s\n' "$info" | sed -n 's/^url=//p'); CAIXA=$(printf '%s\n' "$info" | sed -n 's/^bbox=//p')
    ENTRADA=$("$ROOT/scripts/baixar_osm.sh" "$URL" | tail -1)
  fi
fi
W="$WORK/base/$PAIS_B"; mkdir -p "$W" "$BASE_DIR"
# BASE_SUFIXO: gera outra versão no mesmo mês sem sobrescrever a anterior (ex.: BASE_SUFIXO=b -> _2026-12b.img,
# que o instalador pega por ser a mais recente na ordem alfabética)
MES=$(date +%Y-%m); SAIDA="$BASE_DIR/$(prefixo_base "$PAIS_B")_$MES${BASE_SUFIXO:-}.img"
[ -e "$SAIDA" ] && [ -n "${BASE_SUFIXO:-}" ] && falha "$SAIDA já existe; escolha outro BASE_SUFIXO"
log "mapa base: ${PACOTE_NOME:-$PAIS_B} (família $FID) -> $(basename "$SAIDA")"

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

if [ "$PAIS_B" = br ] && [ "$USAR_CNES" = 1 ] && [ "$SEM_CNES" = 0 ]; then
  C="$DATA/cnes/base.osm"; mkdir -p "$DATA/cnes"
  if [ ! -s "$C" ] || [ -z "$(find "$C" -mtime -30)" ]; then
    log "baixando unidades de emergência do CNES (pode levar alguns minutos)"
    if "$PY" -I "$ROOT/scripts/fetch_cnes.py" "$C.tmp" --ufs RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF \
         --tipos $CNES_TIPOS_BASE; then mv "$C.tmp" "$C"; else log "AVISO: CNES indisponível; o mapa sai só com o OSM"; fi
  fi
  if [ -s "$C" ]; then osmium sort --overwrite -o "$W/cnes.osm.pbf" "$C"; partes+=("$W/cnes.osm.pbf"); fi
fi
# Fora do Brasil: base oficial de saúde do pacote (a primeira que responder), só hospitais e urgências
if [ "$PAIS_B" != br ] && [ "$SEM_CNES" = 0 ] && [ -n "$CAIXA" ]; then
  for FS in $FONTES_SAUDE; do
    case "$FS" in deis_cl|refes_ar|ipress_pe|asse_uy) ;; *) continue;; esac
    if "$PY" -I "$ROOT/scripts/saude_oficial.py" "$FS" "$W/saude.osm" --bbox $CAIXA > /dev/null; then
      osmium sort --overwrite -o "$W/saude_ord.osm.pbf" "$W/saude.osm"
      osmium tags-filter --overwrite -o "$W/saude.osm.pbf" "$W/saude_ord.osm.pbf" n/amenity=hospital n/emergency=yes
      partes+=("$W/saude.osm.pbf"); break
    else log "AVISO: base oficial de saúde ($FS) indisponível; o mapa base sai só com o OSM"; fi
  done
fi
if [ ${#partes[@]} -gt 1 ]; then osmium merge --overwrite -o "$W/entrada.osm.pbf" "${partes[@]}"
else cp "${partes[0]}" "$W/entrada.osm.pbf"; fi

EST=$("$ROOT/scripts/montar_estilo.sh" | tail -1)
# Camada TRANSPARENTE por cima de outros mapas do cartão (ex.: TS-Brasil, opaco, prioridade 25): sem fundo e
# sem mar gerado, para não esconder as ruas do mapa de baixo; só acrescenta estradas, cidades e pontos de apoio.
ROTULO_BASE="$NOME_MAPA Base"; [ "$PAIS_B" = br ] || ROTULO_BASE="Tripmap Base ${PAIS_NOME:-$PAIS_B}"
ROTULO_MAPA="$ROTULO_BASE" compilar Base "$W/entrada.osm.pbf" "$FID" "$EST/base" "$SAIDA" \
  --route --index --drive-on="${MAO:-right}" --name-tag-list="${TAGS_NOME:-name,name:pt,int_name}" \
  --add-pois-to-areas --remove-short-arcs --reduce-point-density=6 --merge-lines \
  --transparent --draw-priority="$BASE_PRIORIDADE"
contar_pois "$W/entrada.osm.pbf" >> "${SAIDA%.img}.txt"
cat "${SAIDA%.img}.txt"
