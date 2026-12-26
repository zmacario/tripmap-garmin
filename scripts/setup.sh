#!/usr/bin/env bash
# Instala as dependências (macOS Intel ou Apple Silicon, ou Linux) e baixa mkgmap, splitter, o Java (se faltar)
# e as bibliotecas Python. Pode rodar quantas vezes quiser: só instala o que falta.
# Cada download é conferido com o SHA-256 fixado em scripts/tools.lock.
# macOS: se faltar o osmium ou um Python 3.10+, baixa os dois do conda-forge para tools/macos (sem Homebrew e sem senha).
# Linux: não usa sudo; diz o comando do gerenciador de pacotes.
source "$(dirname "$0")/lib.sh"
if [ "$PY" = false ] && [ "$(plat_os)" != macos ]; then   # sem Python nem as mensagens traduzidas funcionam
  echo "Python 3 not found / não encontrado / no encontrado: $(plat_install_hint python)" >&2; exit 1
fi
source "$ROOT/scripts/tools.lock"
OS=$(plat_os); ARQ=$(plat_arch)
case "$ARQ" in x64|aarch64) ;; *) falha "$(msg cli.arch_unknown arch="$ARQ")";; esac
[ "$PY" = false ] || log "$(msg cli.setup_on sys="$(plat_describe)")"

# baixar URL ARQUIVO SHA256: download com retomada, conferido antes de ser usado
baixar() {
  log "$(msg cli.downloading name="$(basename "$2")")"
  baixar_arquivo "$1" "$2.part" || falha "$(msg sh.download_failed url="$1")"
  [ "$(sha_de "$2.part")" = "$3" ] || { rm -f "$2.part"; falha "$(msg cli.sha_bad file="$(basename "$2")")"; }
  mv "$2.part" "$2"; log "$(msg cli.sha_ok file="$(basename "$2")" sha="$3")"
}

# 1. Ferramentas do sistema: osmium, Python 3 com venv, unzip e curl
# Mac: osmium e Python em tools/macos, nas versões exatas de scripts/macos-*.lock; o micromamba só os desempacota
ferramentas_macos() {
  local sub=osx-64 t="$TOOLS/macos.tmp" mm; [ "$ARQ" = x64 ] || sub=osx-arm64
  eval "mm=\$MICROMAMBA_SHA256_$ARQ"
  if [ "$PY" = false ]; then log "Downloading Python and osmium / Baixando o Python e o osmium / Descargando Python y osmium (50 MB)"
  else log "$(msg cli.macos_tools)"; fi
  rm -rf "${t:?}" "$TOOLS/macos"; mkdir -p "$t"
  baixar_arquivo "https://conda.anaconda.org/conda-forge/$sub/micromamba-$MICROMAMBA_V.tar.bz2" "$t/mm.tar.bz2" \
    && [ "$(sha_de "$t/mm.tar.bz2")" = "$mm" ] && tar -xjf "$t/mm.tar.bz2" -C "$t" bin/micromamba \
    && MAMBA_ROOT_PREFIX="$t/raiz" "$t/bin/micromamba" create -y -q --no-rc -p "$TOOLS/macos" \
         --file "$ROOT/scripts/macos-$ARQ.lock" >&2 \
    && "$TOOLS/macos/bin/osmium" --version > /dev/null && "$TOOLS/macos/bin/python3" -c 'import venv, ensurepip, ssl' \
    || { rm -rf "${t:?}" "$TOOLS/macos"
         if [ "$PY" = false ]; then log "Download failed; try again / O download falhou; tente de novo / La descarga falló; intente de nuevo"; exit 1; fi
         falha "$(msg cli.macos_tools_failed)"; }
  rm -rf "${t:?}"
}
if [ "$OS" = macos ] && [ ! -x "$TOOLS/macos/bin/osmium" ]; then
  if ! command -v osmium >/dev/null 2>&1 || { [ ! -x "$TOOLS/venv/bin/python3" ] \
       && ! "$PY" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; }; then
    ferramentas_macos
    exec "$0" "$@"   # recomeça já com o Python e o osmium baixados (e as mensagens no idioma da pessoa)
  fi
fi
faltam=()
command -v osmium >/dev/null 2>&1 || faltam+=(osmium)
[ -x "$TOOLS/venv/bin/python3" ] || "$PY" -c 'import venv, ensurepip' >/dev/null 2>&1 || faltam+=(venv)
command -v unzip >/dev/null 2>&1 || faltam+=(unzip)
command -v curl >/dev/null 2>&1 || faltam+=(curl)
if [ ${#faltam[@]} -gt 0 ]; then   # um comando por linha
  cmds=""; for k in "${faltam[@]}"; do cmds="$cmds
  $(plat_install_hint "$k")"; done
  falha "$(msg cli.install_first list="${faltam[*]}" cmds="$cmds")"
fi

# 2. Java 11+: o do sistema serve; senão o JDK Temurin fixado em tools.lock, em tools/ (sem senha de administrador).
# Um JDK que já está em tools/ (como o do Mac Intel, instalado antes) continua sendo usado.
if ! plat_java_ok "$JAVA"; then
  AOS=$(plat_adoptium_os)
  eval "SHA_JDK=\${TEMURIN_SHA256_${AOS}_${ARQ}:-}"
  [ -n "$SHA_JDK" ] || falha "$(msg cli.no_pinned what="Temurin $AOS $ARQ")"
  NOME="OpenJDK21U-jdk_${ARQ}_${AOS}_hotspot_$(printf '%s' "$TEMURIN_V" | tr '+' '_').tar.gz"
  URL="https://github.com/adoptium/temurin21-binaries/releases/download/jdk-$(printf '%s' "$TEMURIN_V" | sed 's/+/%2B/')/$NOME"
  baixar "$URL" "$TOOLS/$NOME" "$SHA_JDK"
  rm -rf "$TOOLS"/jdk*/
  tar -xzf "$TOOLS/$NOME" -C "$TOOLS" && rm "$TOOLS/$NOME"
  JAVA="$(plat_tools_java "$TOOLS")"
  [ -n "$JAVA" ] && plat_java_ok "$JAVA" || falha "$(msg cli.jdk_broken)"
fi

# 3. mkgmap e splitter (https://www.mkgmap.org.uk/download/), versões e SHA-256 de tools.lock
cd "$TOOLS"
if [ ! -d "mkgmap-$MKGMAP_V" ]; then
  baixar "https://www.mkgmap.org.uk/download/mkgmap-$MKGMAP_V.zip" "$TOOLS/mkgmap-$MKGMAP_V.zip" "$MKGMAP_SHA256"
  unzip -q "mkgmap-$MKGMAP_V.zip" && rm "mkgmap-$MKGMAP_V.zip"
fi
if [ ! -d "splitter-$SPLITTER_V" ]; then
  baixar "https://www.mkgmap.org.uk/download/splitter-$SPLITTER_V.zip" "$TOOLS/splitter-$SPLITTER_V.zip" "$SPLITTER_SHA256"
  unzip -q "splitter-$SPLITTER_V.zip" && rm "splitter-$SPLITTER_V.zip"
fi
ln -sfn "mkgmap-$MKGMAP_V/mkgmap.jar" mkgmap.jar
ln -sfn "splitter-$SPLITTER_V/splitter.jar" splitter.jar

# 4. Python isolado: pyhgtmap (curvas), pyyaml (roteiro.yaml), shapely (polígonos), gpxpy (GPX),
# matplotlib e scipy (ficha e ida e volta), pygeomag (declinação magnética pelo WMM2025, offline),
# rasterio (lê ANADEM e Copernicus por partes, direto do servidor). Há pacotes prontos para x64 e arm64.
if [ ! -x "$TOOLS/venv/bin/python3" ]; then "$PY" -m venv "$TOOLS/venv"; fi
"$TOOLS/venv/bin/pip" install -q --upgrade pip
"$TOOLS/venv/bin/pip" install -q --prefer-binary pyhgtmap pyyaml shapely gpxpy matplotlib scipy "pygeomag>=1.1" rasterio
# Plugin instalado pelo Claude Code: os modelos dos dados pessoais vão para a pasta do usuário, vazios
if [ "$USER_DIR" != "$ROOT" ]; then
  cp "$ROOT/home.local.env.example" "$ROOT/contacts.local.env.example" "$USER_DIR/"
  log "$(msg cli.user_dir dir="$USER_DIR")"
fi
log "OK: $("$JAVA" -version 2>&1 | grep -i version | head -1); $(osmium --version | head -1); mkgmap $MKGMAP_V; splitter $SPLITTER_V"
log "$(msg cli.setup_next)"
