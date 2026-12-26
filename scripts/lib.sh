#!/usr/bin/env bash
# Funções comuns do tripmap-garmin. Uso: source "$(dirname "$0")/lib.sh"
# Compatível com o bash 3.2 do macOS.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Tudo que depende do sistema (macOS ou Linux) fica em platform.sh
source "$ROOT/scripts/platform.sh"
# Arquivos do usuário: a própria pasta num clone; fora da pasta do plugin quando instalado pelo Claude Code (platform.sh)
USER_DIR="$(plat_user_dir "$ROOT")"; plat_user_prepare "$ROOT" "$USER_DIR"
BASE_DIR="${BASE_DIR:-$USER_DIR/base}"   # onde fica o mapa base (o teste rápido usa outra pasta)
# Idioma já escolhido no ambiente (TRIPMAP_LANG=es bin/tripmap ..., --lang, ou o script que chamou este) vale
# sobre o dos arquivos de configuração
_LANG_AMBIENTE="${TRIPMAP_LANG:-}"
source "$ROOT/config.env"
# Configurações locais (fora do Git): home.local.env, ou o nome antigo casa.local.env; o novo vence se houver os dois
[ -f "$USER_DIR/casa.local.env" ] && source "$USER_DIR/casa.local.env"
[ -f "$USER_DIR/home.local.env" ] && source "$USER_DIR/home.local.env"
[ -z "$_LANG_AMBIENTE" ] || TRIPMAP_LANG="$_LANG_AMBIENTE"
# Nomes em inglês das configurações (home.local.env ou ambiente) valem sobre os nomes internos
[ -n "${MAP_NAME:-}" ] && NOME_MAPA="$MAP_NAME"
[ -n "${BASE_PRIORITY:-}" ] && BASE_PRIORIDADE="$BASE_PRIORITY"
[ -n "${OSM_MAX_DAYS:-}" ] && OSM_MAX_DIAS="$OSM_MAX_DAYS"
[ -n "${USE_CNES:-}" ] && USAR_CNES="$USE_CNES"
[ -n "${CONTOUR_STEP:-}" ] && CURVAS_PASSO="$CONTOUR_STEP"
[ -n "${DEM_SOURCES:-}" ] && DEM_FONTES="$DEM_SOURCES"
[ -n "${BASE_MAX_DAYS:-}" ] && BASE_MAX_DIAS="$BASE_MAX_DAYS"
# trip_py: pasta do roteiro com nomes novos ou antigos (trip.yaml/roteiro.yaml, output/saida, ...): scripts/trip.py
trip_py() { "$PY" -I "$ROOT/scripts/trip.py" "$@"; }
TOOLS="$USER_DIR/tools"; WORK="${WORK:-$USER_DIR/work}"; DATA="${TRIPMAP_DATA:-$USER_DIR/data}"   # os testes usam WORK e TRIPMAP_DATA próprios
HGT_DIR="${HGT_DIR:-$DATA/hgt}"   # cache do relevo baixado pelo pyhgtmap
mkdir -p "$TOOLS" "$WORK" "$DATA"
MKGMAP="${MKGMAP_JAR:-$TOOLS/mkgmap.jar}"; SPLITTER="${SPLITTER_JAR:-$TOOLS/splitter.jar}"
PY="${PY:-$TOOLS/venv/bin/python3}"; [ -x "$PY" ] || PY="$(plat_python3 "$TOOLS")" || PY=false   # false: sem Python (só antes do setup)
# Mac sem osmium: o que o setup baixou, depois dos programas do próprio sistema
if [ -d "$TOOLS/macos/bin" ]; then export PATH="$PATH:$TOOLS/macos/bin"; fi
PYHGTMAP="${PYHGTMAP:-$TOOLS/venv/bin/pyhgtmap}"
# Idioma das mensagens, da ficha e dos nomes no GPX (scripts/i18n.py): TRIPMAP_LANG (config.env, home.local.env ou casa.local.env)
# ou o idioma do sistema; padrão inglês. Resolvido uma vez aqui e passado aos scripts filhos.
TRIPMAP_LANG="$(TRIPMAP_LANG="${TRIPMAP_LANG:-}" "$PY" -I "$ROOT/scripts/i18n.py" --lang 2>/dev/null || printf %s "${TRIPMAP_LANG:-}")"; export TRIPMAP_LANG
# msg CHAVE [campo=valor ...]: mensagem no idioma do usuário (locales/*.yaml); sem Python, a própria chave
msg() { "$PY" -I "$ROOT/scripts/i18n.py" "$@" 2>/dev/null || printf '%s\n' "$1"; }

# Java (11 ou mais novo): JAVA do ambiente; senão o do sistema; senão o JDK Temurin baixado pelo setup.sh em
# tools/ (macOS ou Linux); por último o openjdk do Homebrew (que não fica no PATH e não tem mais suporte em Mac Intel)
if [ -z "${JAVA:-}" ]; then
  if plat_java_ok java; then JAVA=java
  else
    JAVA="$(plat_tools_java "$TOOLS")"
    if [ -z "$JAVA" ] && command -v brew >/dev/null 2>&1 && [ -x "$(brew --prefix)/opt/openjdk/bin/java" ]; then
      JAVA="$(brew --prefix)/opt/openjdk/bin/java"
    fi
    [ -n "$JAVA" ] || JAVA=java
  fi
fi

# Windows e outros: para já, com mensagem clara (só macOS e Linux são suportados)
log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
falha() { log "$(msg error)$*"; exit 1; }

[ "$(plat_os)" != other ] || falha "$(msg cli.unsupported_os sys="$(plat_describe)")"

# baixar_arquivo URL DESTINO: retoma um download interrompido (DESTINO parcial de antes) e devolve erro se não der.
# O chamador confere a soma (SHA-256 ou MD5) antes de usar o arquivo.
baixar_arquivo() {
  local rc=0 tinha=0; [ -s "$2" ] && tinha=1
  curl -fL --retry 3 -C - -o "$2" "$1" || rc=$?
  # 22/33/36: o servidor recusou continuar do ponto em que estava; começa do zero, uma vez
  if [ "$tinha" = 1 ]; then case "$rc" in 22|33|36) rm -f "$2"; rc=0; curl -fL --retry 3 -o "$2" "$1" || rc=$?;; esac; fi
  return "$rc"
}

md5_de() { plat_md5 "$1"; }
sha_de() { plat_sha256 "$1"; }
tamanho_mb() { echo $(( $(wc -c < "$1") / 1048576 )); }

# Atribuição gravada em cada .img (exigência da ODbL do OpenStreetMap); as curvas usam COPYRIGHT_MAPA=$COPYRIGHT_RELEVO
COPYRIGHT_OSM="(c) OpenStreetMap contributors, ODbL 1.0 - openstreetmap.org/copyright"
COPYRIGHT_RELEVO="Relevo: Viewfinder Panoramas / NASA SRTM"
# Temporários do Java dentro de work/: no macOS ele ignora TMPDIR e usa /var/folders, que o sandbox do Claude Code
# não deixa gravar (o mkgmap parava com erro ao criar arquivo temporário)
JAVA_TMP="$WORK/tmp/java"; mkdir -p "$JAVA_TMP"
# compilar NOME ENTRADA.pbf FAMILY_ID ESTILO_DIR SAIDA.img [opções extras do mkgmap...]
# Divide (splitter), compila (mkgmap) e grava SAIDA.img + SAIDA.txt (relatório de peso).
# Nome exibido no aparelho: "$NOME_MAPA NOME", ou ROTULO_MAPA se definido (ex.: "Serra Fina - Roteiro").
compilar() {
  local nome="$1" pbf="$2" fid="$3" est="$4" saida="$5"; shift 5
  local rotulo="${ROTULO_MAPA:-$NOME_MAPA $nome}"
  local t="$WORK/compilar/$nome/tiles" o="$WORK/compilar/$nome/img"
  rm -rf "${t:?}" "${o:?}"; mkdir -p "$t" "$o"
  log "splitter: $nome"
  "$JAVA" -Djava.io.tmpdir="$JAVA_TMP" -Xmx"$JAVA_MEM" -jar "$SPLITTER" --output-dir="$t" --max-nodes=800000 \
    --mapid="${fid}0001" "$pbf" > "$t/splitter.log" 2>&1 || { tail -20 "$t/splitter.log"; falha "$(msg sh.tool_failed tool=splitter name="$nome")"; }
  log "mkgmap: $nome"
  "$JAVA" -Djava.io.tmpdir="$JAVA_TMP" -Xmx"$JAVA_MEM" -jar "$MKGMAP" --style-file="$est" --family-id="$fid" --product-id=1 \
    --series-name="$rotulo" --family-name="$rotulo" \
    --description="$rotulo $(date +%Y-%m-%d)" \
    --copyright-message="${COPYRIGHT_MAPA:-$COPYRIGHT_OSM}" \
    --country-name="${PAIS_NOME:-Brasil}" --country-abbr="${PAIS_ABREV:-BRA}" --latin1 --gmapsupp --output-dir="$o" \
    "$@" -c "$t/template.args" > "$o/mkgmap.log" 2>&1 || { tail -20 "$o/mkgmap.log"; falha "$(msg sh.tool_failed tool=mkgmap name="$nome")"; }
  grep -q "Number of MapFailedExceptions: 0" "$o/mkgmap.log" || { tail -20 "$o/mkgmap.log"; falha "$(msg sh.mkgmap_errors name="$nome")"; }
  mkdir -p "$(dirname "$saida")"
  cp "$o/gmapsupp.img" "$saida"
  local blocos; blocos=$(ls "$o" | grep -cE '^[0-9]{8}\.img$' || true)
  {
    echo "mapa: $(basename "$saida")"
    echo "nome_no_aparelho: $rotulo"
    echo "familia: $fid"
    echo "gerado: $(date '+%Y-%m-%d %H:%M')"
    echo "tamanho_mb: $(tamanho_mb "$saida")"
    echo "blocos: $blocos"
    echo "sha256: $(sha_de "$saida")"
  } > "${saida%.img}.txt"
  [ "$(wc -c < "$saida")" -lt 4000000000 ] || falha "$(msg sh.too_big file="$saida")"
  log "$(msg sh.map_ready file="$saida" mb="$(tamanho_mb "$saida")" n="$blocos")"
}

# Nome curto do roteiro para os mapas no aparelho: map_name/nome_mapa do trip.yaml, ou o nome_curto legível
# (morro-do-acu -> Morro do Acu); sem acento e com no máximo 20 caracteres.
nome_mapa_roteiro() { "$PY" -I "$ROOT/scripts/trip.py" map-name "$1"; }

# Famílias Garmin próprias de cada roteiro (7000-9701, a partir do nome_curto): roteiro, curvas e estrada (prévia).
# Assim o aparelho e o BaseCamp não confundem um roteiro com outro nem com versões antigas (6321/6322).
familia_roteiro() {
  local nc; nc=$("$PY" -I "$ROOT/scripts/trip.py" field "$1" nome_curto)
  echo $(( 7000 + ( $(printf '%s' "$nc" | cksum | cut -d' ' -f1) % 900 ) * 3 ))
}

# contar_pois ARQUIVO.pbf  -> acrescenta contagens de pontos de suporte à vida ao relatório (stdout)
contar_pois() {
  osmium tags-count "$1" amenity=hospital amenity=clinic amenity=police amenity=fire_station \
    amenity=fuel amenity=drinking_water natural=spring \
    tourism=camp_site amenity=parking natural=peak 2>/dev/null \
    | awk -F'\t' '{gsub(/"/,""); printf "pois_%s=%s: %s\n", $2, $3, $1}'
}

# Prefixo do arquivo do mapa base de um país (pacote): br -> brasil-base (nome de sempre), pe -> pe-base
prefixo_base() { case "${1:-br}" in br|"") echo brasil-base;; *) echo "$1-base";; esac; }
# Mapa base mais recente de um país em BASE_DIR (ou nada)
base_mais_recente() { { ls -1 "$BASE_DIR/$(prefixo_base "${1:-br}")"_*.img 2>/dev/null || true; } | sort | tail -1; }   # nada = sem base
# Idade do mapa base mais recente do país $1 (padrão br) em BASE_DIR. Imprime "dias mes" (mes = MM/AAAA) ou nada.
# Usa a data "gerado:" do .txt ao lado; sem ela, o mtime do .img.
idade_base() {
  local img; img=$(base_mais_recente "${1:-br}")
  [ -n "$img" ] || return 0
  local ts=""
  local g; g=$(sed -n 's/^gerado: //p' "${img%.img}.txt" 2>/dev/null | head -1)
  [ -n "$g" ] && ts=$(plat_date_to_epoch "$g")
  [ -n "$ts" ] || ts=$(plat_mtime "$img")
  echo "$(( ( $(date +%s) - ts ) / 86400 )) $(plat_epoch_fmt "$ts" %m/%Y)"
}
# Avisa (sem atualizar nada) se não há mapa base do país $1 ou se ele passou de BASE_MAX_DIAS
aviso_base() {
  local p="${1:-br}" i; i=$(idade_base "$p")
  local cmd="bin/tripmap base"; [ "$p" = br ] || cmd="bin/tripmap base --country $p"
  local ins="bin/tripmap install base"; [ "$p" = br ] || ins="bin/tripmap install base --country $p"
  local r=""; [ "$p" = br ] || r=" ($p)"
  if [ -z "$i" ]; then log "$(msg warn)$(msg sh.no_base r="$r" dir="$BASE_DIR" cmd="$cmd" ins="$ins")"
  elif [ "${i%% *}" -gt "$BASE_MAX_DIAS" ]; then
    log "$(msg warn)$(msg sh.old_base r="$r" days="${i%% *}" max="$BASE_MAX_DIAS" cmd="$cmd" ins="$ins")"
  fi
}
