#!/usr/bin/env bash
# Fase 3: gera os mapas de um roteiro a partir de roteiros/DIR/roteiro.yaml.
# Saída em roteiros/DIR/saida/: <nome>_mapa.img, <nome>_curvas.img, <nome>_rota.gpx, <nome>_ficha.pdf, relatorio.txt
# A ficha usa os contatos de confiança de CONTATOS (padrão: contatos.local.env, fora do Git).
# Ida e volta de carro (<nome>_ida_volta.gpx) parte de CASA (padrão: casa.local.env, CASA_LAT/CASA_LON) ou do
# campo partida: do roteiro.yaml; as coordenadas da partida nunca vão para o console.
# Uso: scripts/gerar_roteiro.sh roteiros/AAAA-MM-DD_nome-curto [--entrada ARQ.osm.pbf] [--sem-cnes] [--sem-curvas]
#      [--sem-ida-volta]
source "$(dirname "$0")/lib.sh"
DIR="${1:-}"; shift || true
[ -f "$DIR/roteiro.yaml" ] || falha "não achei $DIR/roteiro.yaml"
DIR="$(cd "$DIR" && pwd)"
ENTRADA=""; SEM_CNES=0; SEM_CURVAS=0; SEM_IDA_VOLTA=0
while [ $# -gt 0 ]; do case "$1" in
  --entrada) ENTRADA="$2"; shift 2;; --sem-cnes) SEM_CNES=1; shift;; --sem-curvas) SEM_CURVAS=1; shift;;
  --sem-ida-volta) SEM_IDA_VOLTA=1; shift;;
  *) falha "opção desconhecida: $1";; esac; done
RT="$ROOT/scripts/roteiro.py"
# campo CHAVE[.SUBCHAVE] do roteiro.yaml (listas saem separadas por espaço)
campo() {
  "$PY" -I -c '
import sys, yaml
v = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
for k in sys.argv[2].split("."):
    v = v.get(k) if isinstance(v, dict) else None
print(" ".join(map(str, v)) if isinstance(v, list) else ("" if v is None else v))' "$DIR/roteiro.yaml" "$1"
}
NOME=$(campo nome_curto); UFS=$(campo ufs)
PASSO=$(campo curvas.passo); [ -n "$PASSO" ] || PASSO="$CURVAS_PASSO"
[ "$(campo curvas)" = "False" ] && SEM_CURVAS=1
W="$WORK/roteiros/$(basename "$DIR")"; rm -rf "${W:?}"; mkdir -p "$W" "$DIR/saida"
S="$DIR/saida"; rm -f "${S:?}"/*.img "${S:?}"/*.gpx "${S:?}"/*.txt
T0=$(date +%s)

# Região: país do roteiro, pacote regional (regions/<país>) e extrato(s) da Geofabrik que cobrem a área de busca
# e o caminho até a partida. A partida entra no cálculo, mas nunca é impressa.
CASA="${CASA:-$ROOT/casa.local.env}"
INDICE=$("$ROOT/scripts/indice_geofabrik.sh" | tail -1)
"$PY" -I "$ROOT/scripts/regiao.py" escolher "$DIR" "$INDICE" "$CASA" > "$W/regiao.txt" || falha "não consegui escolher a região do roteiro"
rv() { sed -n "s/^$1=//p" "$W/regiao.txt"; }
[ -n "$(rv regioes)" ] || falha "nenhum extrato da Geofabrik cobre os pontos do roteiro (coordenadas no mar ou trocadas lat/lon?)"
[ "$(rv pontos_fora)" = 0 ] || falha "$(rv pontos_fora) ponto(s) do roteiro ficam fora de qualquer extrato: confira as coordenadas"
[ "$(rv fora_km2)" -le 50 ] || log "AVISO: cerca de $(rv fora_km2) km² da área de busca ficam fora dos extratos (mar ou fronteira sem dados)"
PACOTE_ID=$(rv pacote)
log "região: $(rv nomes) | país: $(rv pais) | pacote regional: $PACOTE_ID"
[ "$PACOTE_ID" != nenhum ] || log "AVISO: não há pacote regional para $(rv pais): só OpenStreetMap e fontes globais, confira os dados com mais cuidado"
[ "$(rv paises)" = "$(rv pais)" ] || log "AVISO: o roteiro passa por mais de um país ($(rv paises)); as fontes oficiais vêm só do pacote de $(rv pais)"
"$PY" -I "$ROOT/scripts/regiao.py" env "$PACOTE_ID" > "$W/pacote.env"; source "$W/pacote.env"
# Fontes que falharem daqui em diante (cache antigo, fonte seguinte ou OSM no lugar) ficam anotadas aqui;
# o fim da geração e a ficha avisam qual fonte precisa de revisão (scripts/fontes.py)
export FONTES_FALHAS="$W/fontes_falhas.jsonl" FONTES_PACOTE="${PACOTE:-}"; : > "$FONTES_FALHAS"
falha_fonte() { "$PY" -I "$ROOT/scripts/fontes.py" registrar "$1" "$2" "${3:-falhou (detalhes no console)}" --se-novo || true; }
PAIS_NOME="${PAIS_NOME:-$(rv nomes | cut -d';' -f1)}"; PAIS_ABREV="${PAIS_ABREV:-$(rv pais)}"
printf 'PAIS_NOME=%q\nPAIS_ABREV=%q\n' "$PAIS_NOME" "$PAIS_ABREV" >> "$W/pacote.env"   # a prévia relê este arquivo
export PARQUES="${PARQUES:-$PARQUES_PACOTE}"
[ -n "$ENTRADA" ] || ENTRADA=$("$ROOT/scripts/baixar_osm.sh" $(rv urls) | tail -1)
# Idade do mapa base: só avisa; a atualização é sob demanda (scripts/gerar_base.sh)
BASE_DIAS=""; BASE_MES=""
if [ -n "${PACOTE:-}" ]; then
  aviso_base "$PACOTE"
  read -r BASE_DIAS BASE_MES <<<"$(idade_base "$PACOTE")" || true
fi
{ [ -n "${BASE_DIAS:-}" ] && printf 'base_idade_dias: %s\nbase_mes: %s\nbase_max_dias: %s\n' "$BASE_DIAS" "$BASE_MES" "$BASE_MAX_DIAS"; } > "$W/base.txt" || true

read -r X1 Y1 X2 Y2 <<<"$("$PY" -I "$RT" bbox "$DIR")"
log "região de busca: $X1,$Y1,$X2,$Y2"
osmium extract --overwrite -s smart -b "$X1,$Y1,$X2,$Y2" -o "$W/regiao.osm.pbf" "$ENTRADA"
osmium export --overwrite -f geojsonseq -a type,id -o "$W/feicoes.geojsonseq" "$W/regiao.osm.pbf" 2>/dev/null
# Trilhas que no OSM são relações de rota (ex.: travessias): pega as ways membros com geometria
osmium tags-filter --overwrite -o "$W/rotas.osm.pbf" "$W/regiao.osm.pbf" r/route=hiking,foot
osmium cat --overwrite -t relation -f opl -o "$W/rotas.opl" "$W/rotas.osm.pbf"
"$PY" -I "$RT" membros "$DIR" "$W/rotas.opl" > "$W/membros.txt"
MEMBROS=""
if [ -s "$W/membros.txt" ]; then
  osmium getid --overwrite -r -i "$W/membros.txt" -o "$W/membros.osm.pbf" "$W/regiao.osm.pbf"
  osmium export --overwrite -n -f geojsonseq --geometry-types=linestring -o "$W/membros.geojsonseq" "$W/membros.osm.pbf" 2>/dev/null
  MEMBROS="$W/membros.geojsonseq"
fi
"$PY" -I "$RT" poligono "$DIR" "$W" "$W/feicoes.geojsonseq" ${MEMBROS:+"$MEMBROS"}
osmium extract --overwrite -s smart -p "$W/poligono.geojson" -o "$W/area.osm.pbf" "$W/regiao.osm.pbf"
# Limites oficiais de áreas protegidas que a trilha atravessa (só o nome e a categoria vão para a ficha)
rm -f "$W/areas_oficiais.geojson"
ALVO="$W/tracado.geojson"; [ -s "$ALVO" ] || ALVO="$W/poligono.geojson"
TENTOU_AREAS=0
for FA in $FONTES_AREAS; do
  case "$FA" in snaspe_cl|ign_ar|anp_pe|snap_uy|siam_py|sernap_bo) ;; *) continue;; esac
  TENTOU_AREAS=1
  if "$PY" -I "$ROOT/scripts/areas_oficiais.py" "$FA" "$ALVO" "$W/areas_oficiais.geojson"; then break; fi
  log "AVISO: limites oficiais ($FA) indisponíveis"; rm -f "$W/areas_oficiais.geojson"
  falha_fonte "$FA" "nome da área pelo OpenStreetMap"
done
# Fonte oficial fora do ar e sem cache: o nome da área vem do OSM, marcado como tal na ficha
# (do extrato inteiro: recortado pelo retângulo, o limite de um parque grande fica incompleto e não vira polígono)
# Pacote sem fonte oficial nem parques curados (só osm): o nome da área também vem do OSM, sem aviso de falha
SO_OSM_AREAS=1
for FA in $FONTES_AREAS; do [ "$FA" = osm ] || SO_OSM_AREAS=0; done
if { [ "$TENTOU_AREAS" = 1 ] || [ "$SO_OSM_AREAS" = 1 ]; } && [ ! -s "$W/areas_oficiais.geojson" ] \
   && osmium tags-filter --overwrite -o "$W/areas_osm.osm.pbf" "$ENTRADA" \
        nwr/boundary=national_park,protected_area nwr/leisure=nature_reserve 2>/dev/null \
   && osmium export --overwrite -f geojsonseq -o "$W/areas_osm.geojsonseq" "$W/areas_osm.osm.pbf" 2>/dev/null; then
  AREAS_RESERVA="$TENTOU_AREAS" "$PY" -I "$ROOT/scripts/areas_oficiais.py" osm "$ALVO" "$W/areas_oficiais.geojson" "$W/areas_osm.geojsonseq" \
    || { log "AVISO: a ficha fica sem o nome da área protegida"; rm -f "$W/areas_oficiais.geojson"; }
  rm -f "$W/areas_osm.osm.pbf" "$W/areas_osm.geojsonseq"   # dezenas de MB, não servem depois
fi
N_NOS=$(osmium fileinfo -e -g data.count.nodes "$W/area.osm.pbf" 2>/dev/null || echo 0)
[ "${N_NOS:-0}" -gt 0 ] || falha "o extrato OSM não tem dados na área do roteiro: confira as coordenadas e a região"
partes=("$W/area.osm.pbf")

CNES_OSM=""; CNES_UFS=""
case " $FONTES_SAUDE " in *" cnes "*) TEM_CNES=1;; *) TEM_CNES=0;; esac
[ "$TEM_CNES" = 1 ] && [ -z "$UFS" ] && log "AVISO: roteiro sem 'ufs:'; o CNES não será consultado"
if [ "$USAR_CNES" = 1 ] && [ "$SEM_CNES" = 0 ] && [ "$TEM_CNES" = 1 ] && [ -n "$UFS" ]; then
  if "$PY" -I "$ROOT/scripts/fetch_cnes.py" "$W/cnes.osm" --ufs $UFS --bbox "$X1" "$Y1" "$X2" "$Y2" \
       --saida-ufs "$W/cnes_ufs.osm"; then
    CNES_OSM="$W/cnes.osm"; CNES_UFS="$W/cnes_ufs.osm"
    osmium sort --overwrite -o "$W/cnes.osm.pbf" "$W/cnes.osm"
    osmium extract --overwrite -s simple -p "$W/poligono.geojson" -o "$W/cnes_area.osm.pbf" "$W/cnes.osm.pbf"
    partes+=("$W/cnes_area.osm.pbf")
  else log "AVISO: CNES indisponível; seguindo só com OSM"; echo "aviso: CNES indisponível" >> "$W/poligono.txt"
       falha_fonte cnes "só OpenStreetMap"; fi
fi
[ -n "$CNES_OSM" ] && SAUDE_ROTULO="CNES/DataSUS" || SAUDE_ROTULO=""
# Bases oficiais de saúde de outros países (pacote regional): mesmo formato do CNES, fundidas com o OSM
for FS in $FONTES_SAUDE; do
  case "$FS" in deis_cl|refes_ar|ipress_pe|asse_uy) ;; *) continue;; esac
  [ "$SEM_CNES" = 0 ] || continue
  if saida_fs=$("$PY" -I "$ROOT/scripts/saude_oficial.py" "$FS" "$W/saude.osm" --bbox "$X1" "$Y1" "$X2" "$Y2" \
                 --saida-todos "$W/saude_todos.osm"); then
    CNES_OSM="$W/saude.osm"; CNES_UFS="$W/saude_todos.osm"
    SAUDE_ROTULO=$(printf '%s\n' "$saida_fs" | sed -n 's/^rotulo: //p')
    osmium sort --overwrite -o "$W/saude.osm.pbf" "$W/saude.osm"
    osmium extract --overwrite -s simple -p "$W/poligono.geojson" -o "$W/saude_area.osm.pbf" "$W/saude.osm.pbf"
    partes+=("$W/saude_area.osm.pbf")
    break
  else log "AVISO: base oficial de saúde ($FS) indisponível; seguindo só com OSM"; echo "aviso: $FS indisponível" >> "$W/poligono.txt"
       falha_fonte "$FS" "só OpenStreetMap"; fi
done
if [ -f "$DIR/pois_extras.osm" ]; then
  osmium sort --overwrite -o "$W/extras.osm.pbf" "$DIR/pois_extras.osm"; partes+=("$W/extras.osm.pbf")
fi
if [ ${#partes[@]} -gt 1 ]; then osmium merge --overwrite -o "$W/entrada.osm.pbf" "${partes[@]}"
else cp "${partes[0]}" "$W/entrada.osm.pbf"; fi

EST=$("$ROOT/scripts/montar_estilo.sh" | tail -1)
# Nome e famílias do roteiro no aparelho (ex.: "Serra Fina - Roteiro" e "Serra Fina - Curvas")
NOME_MAPA_R=$(nome_mapa_roteiro "$DIR"); F0=$(familia_roteiro "$DIR")
FAMILY_ID_ROTEIRO=$F0; FAMILY_ID_CURVAS=$(( F0 + 1 ))
# Mapa base do país (gerar_base.sh --pais): a ficha manda ativá-lo só se ele já foi gerado
BASE_ROTULO=""; BASE_IMG=""; [ -n "${PACOTE:-}" ] && BASE_IMG=$(base_mais_recente "$PACOTE")
if [ -n "$BASE_IMG" ]; then
  BASE_ROTULO=$(sed -n 's/^nome_no_aparelho: *//p' "${BASE_IMG%.img}.txt" 2>/dev/null | head -1)
  [ -n "$BASE_ROTULO" ] || BASE_ROTULO="$NOME_MAPA Base"
fi
printf 'roteiro_mapa: %s - Roteiro\ncurvas_mapa: %s - Curvas\nbase_mapa: %s\nfamilia_roteiro: %s\n' \
  "$NOME_MAPA_R" "$NOME_MAPA_R" "$BASE_ROTULO" "$F0" > "$W/mapas.txt"
ROTULO_MAPA="$NOME_MAPA_R - Roteiro" compilar "Roteiro" "$W/entrada.osm.pbf" "$FAMILY_ID_ROTEIRO" "$EST/base" "$S/${NOME}_mapa.img" \
  --route --index --drive-on="$MAO" --name-tag-list="$TAGS_NOME" \
  --poi-address --add-pois-to-areas --remove-short-arcs --reduce-point-density=4 --merge-lines \
  --generate-sea=multipolygon,extend-sea-sectors,close-gaps=6000

if [ "$SEM_CURVAS" = 0 ]; then
  [ -x "$PYHGTMAP" ] || falha "pyhgtmap não instalado: rode scripts/setup.sh"
  mkdir -p "$W/curvas" "$HGT_DIR"
  rm -f "$W"/curvas/c*.pbf
  cred=(); [ -n "${SRTM_USUARIO:-}" ] && cred=(--srtm-user="$SRTM_USUARIO" --srtm-password="$SRTM_SENHA")
  # Ordem das fontes: DEM_FONTES (config/casa.local.env) > pacote regional > Viewfinder.
  # ANADEM e Copernicus viram blocos .hgt de 1" (scripts/relevo.py); se faltar algum bloco, o pyhgtmap
  # baixa tudo das fontes que ele mesmo conhece (view1, view3, srtm1...).
  FONTES_DEM="${DEM_FONTES:-${FONTES_RELEVO:-view1,view3}}"
  FONTES_PYHGTMAP=$(printf '%s' "$FONTES_DEM" | tr ',' '\n' | grep -Ev '^(anadem|copernicus)$' | paste -sd, -)
  FONTES_PYHGTMAP="${FONTES_PYHGTMAP:-view1,view3}"
  log "curvas de nível a cada $PASSO m ($FONTES_DEM)"
  HGTS=(); : > "$W/relevo.txt"
  if "$PY" -I "$ROOT/scripts/relevo.py" preparar "$W/poligono.poly" "$HGT_DIR" "$FONTES_DEM" "$W/relevo.txt" \
       > "$W/curvas/relevo.log" 2>&1; then
    while IFS= read -r a; do HGTS+=("$a"); done < <(sed -n 's/^arquivo: //p' "$W/relevo.txt")
  else
    case ",$FONTES_DEM," in *,anadem,*|*,copernicus,*) sed 's/^/  /' "$W/curvas/relevo.log" >&2;; esac
    : > "$W/relevo.txt"
  fi
  if [ ${#HGTS[@]} -gt 0 ]; then
    COPYRIGHT_RELEVO=$(sed -n 's/^credito: //p' "$W/relevo.txt")
    log "relevo: $(sed -n 's/^fontes: //p' "$W/relevo.txt") (${#HGTS[@]} bloco(s))"
    ( cd "$W/curvas" && "$PYHGTMAP" --polygon="$W/poligono.poly" --step="$PASSO" --line-cat="$CURVAS_CATEGORIAS" \
        --pbf --max-nodes-per-tile=0 --simplifyContoursEpsilon=0.00001 --void-range-max=-500 \
        -o "$W/curvas/c" "${HGTS[@]}" ) \
        > "$W/curvas/pyhgtmap.log" 2>&1 || { tail -20 "$W/curvas/pyhgtmap.log"; falha "pyhgtmap falhou"; }
  else
    case ",$FONTES_DEM," in *,anadem,*|*,copernicus,*)
      log "AVISO: relevo de 30 m indisponível; usando $FONTES_PYHGTMAP"
      R30=$(printf '%s' "$FONTES_DEM" | tr ',' '\n' | grep -Em1 '^(anadem|copernicus)$')
      falha_fonte "$R30" "curvas do $FONTES_PYHGTMAP (90 m)" "$(grep -m1 -E 'rasterio|indisponível|respondeu' "$W/curvas/relevo.log" || echo 'relevo de 30 m indisponível')";;
    esac
    printf 'fontes: %s\ncredito: %s\n' "$FONTES_PYHGTMAP" "$COPYRIGHT_RELEVO" > "$W/relevo.txt"
    ( cd "$W/curvas" && "$PYHGTMAP" --polygon="$W/poligono.poly" --step="$PASSO" --line-cat="$CURVAS_CATEGORIAS" \
        --sources="$FONTES_PYHGTMAP" --hgtdir="$HGT_DIR" --pbf --max-nodes-per-tile=0 \
        --simplifyContoursEpsilon=0.00001 --void-range-max=-500 ${cred[@]+"${cred[@]}"} -o "$W/curvas/c" ) \
        > "$W/curvas/pyhgtmap.log" 2>&1 || { tail -20 "$W/curvas/pyhgtmap.log"; falha "pyhgtmap falhou"; }
  fi
  ls "$W"/curvas/c*.pbf >/dev/null 2>&1 || { tail -20 "$W/curvas/pyhgtmap.log"; falha "pyhgtmap não gerou curvas (relevo indisponível para a área?)"; }
  osmium merge --overwrite -o "$W/curvas.osm.pbf" "$W"/curvas/c*.pbf
  COPYRIGHT_MAPA="$COPYRIGHT_RELEVO" ROTULO_MAPA="$NOME_MAPA_R - Curvas" compilar "Curvas" "$W/curvas.osm.pbf" "$FAMILY_ID_CURVAS" "$EST/curvas" "$S/${NOME}_curvas.img" \
    --transparent --draw-priority=28
fi

"$PY" -I "$RT" saidas "$DIR" "$W" "$W/feicoes.geojsonseq" || log "AVISO: rotas de fuga não calculadas"
# Postos do extrato inteiro: o GPX e a ficha mostram os mais próximos mesmo fora da área de busca
POSTOS=""
if osmium tags-filter --overwrite -o "$W/postos.osm.pbf" "$ENTRADA" nwr/amenity=fuel 2>/dev/null \
   && osmium export --overwrite -f geojsonseq -o "$W/postos.geojsonseq" "$W/postos.osm.pbf" 2>/dev/null; then
  POSTOS="$W/postos.geojsonseq"
fi
# Hospitais do extrato inteiro e da base oficial do país: só entram quando a área de busca não tem nenhum
SAUDE_LONGE="${CNES_UFS}"
if osmium tags-filter --overwrite -o "$W/saude_extrato.osm.pbf" "$ENTRADA" nwr/amenity=hospital nwr/amenity=clinic 2>/dev/null \
   && osmium export --overwrite -f geojsonseq -o "$W/saude_extrato.geojsonseq" "$W/saude_extrato.osm.pbf" 2>/dev/null; then
  SAUDE_LONGE="$W/saude_extrato.geojsonseq${SAUDE_LONGE:+ $SAUDE_LONGE}"
fi
# Contorno do país do roteiro: postos e hospitais distantes ficam de preferência do mesmo lado da fronteira
PAIS_AREA=""
if [ -n "$(rv pais)" ] && "$PY" -I "$ROOT/scripts/fronteira.py" "$(rv pais)" "$W/pais.geojson"; then PAIS_AREA="$W/pais.geojson"
else log "AVISO: contorno do país indisponível; postos e hospitais distantes podem ficar do outro lado da fronteira"
     falha_fonte natural_earth "sem preferência pelo mesmo país"; fi
POSTOS="$POSTOS" SAUDE_LONGE="$SAUDE_LONGE" PAIS_AREA="$PAIS_AREA" "$PY" -I "$RT" gpx "$DIR" "$W" "$W/feicoes.geojsonseq" ${CNES_OSM:+"$CNES_OSM"}

# Ida e volta de carro (falha não derruba o roteiro; sem coordenadas de partida, só avisa)
if [ "$SEM_IDA_VOLTA" = 0 ]; then
  "$PY" -I "$ROOT/scripts/ida_volta.py" "$DIR" "$W" "$ENTRADA" "$CASA" ${CNES_UFS:+"$CNES_UFS"} \
    || log "AVISO: ida e volta não gerada"
fi

# Ficha de emergência em PDF (dados pessoais: o console só mostra contagens). Falha da ficha não derruba o roteiro.
CONTATOS="${CONTATOS:-$ROOT/contatos.local.env}"
[ -f "$CONTATOS" ] || log "AVISO: $CONTATOS não existe; a ficha sai sem contatos de confiança"
FICHA_SAUDE="$SAUDE_ROTULO"
EMERGENCIA="$EMERGENCIA" FICHA_SAUDE="$FICHA_SAUDE" MPLCONFIGDIR="$W/mpl" "$PY" -I "$ROOT/scripts/ficha.py" "$DIR" "$W" "$HGT_DIR" "$CONTATOS" \
  || log "AVISO: ficha de emergência não foi gerada"

{
  echo "roteiro: $(campo nome)"; echo "gerado: $(date '+%Y-%m-%d %H:%M')"
  echo "osm: $(osmium fileinfo -g header.option.osmosis_replication_timestamp "$ENTRADA" 2>/dev/null || echo '?')"
  grep -E '^(regioes|pais|paises|pacote|fora_km2)=' "$W/regiao.txt" | sed 's/=/: /'
  cat "$W/poligono.txt" "$W/pontos.txt"
  # ida e volta: só distância, tempo e contagens (as coordenadas da partida ficam de fora)
  [ -f "$W/ida_volta.txt" ] && cat "$W/ida_volta.txt"
  [ -s "$W/base.txt" ] && grep "^base_idade_dias" "$W/base.txt"
  [ -s "$W/relevo.txt" ] && grep -E '^(fontes|credito): ' "$W/relevo.txt" | sed 's/^/relevo_/'   # de onde vieram as curvas
  for f in "$S"/*.txt; do [ -e "$f" ] && { echo "---"; cat "$f"; }; done
  echo "---"; contar_pois "$W/entrada.osm.pbf"
  echo "tempo_s: $(( $(date +%s) - T0 ))"
  echo "---"; "$PY" -I "$ROOT/scripts/fontes.py" relatorio "$FONTES_FALHAS"
} > "$W/relatorio.txt"
rm -f "${S:?}"/*_mapa.txt "${S:?}"/*_curvas.txt
cp "$W/relatorio.txt" "$S/relatorio.txt"
cat "$S/relatorio.txt"
# Por último, em destaque: fonte oficial que falhou (o mapa saiu, mas com reserva no lugar)
if [ "$(sed -n 's/^fontes_com_falha: //p' "$S/relatorio.txt")" != 0 ]; then
  log "AVISO: $(sed -n 's/^fontes_com_falha: //p' "$S/relatorio.txt") fonte(s) oficial(is) falharam; o mapa foi gerado com reservas. Detalhes e link para avisar no fim do relatório acima."
fi
