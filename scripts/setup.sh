#!/usr/bin/env bash
# Instala as dependências no Mac (Homebrew) e baixa mkgmap, splitter e as bibliotecas Python.
# Pode rodar quantas vezes quiser: só instala o que falta.
source "$(dirname "$0")/lib.sh"
command -v brew >/dev/null || falha "instale o Homebrew: https://brew.sh"
# Java: o Homebrew não compila mais o openjdk em Mac Intel; sem Java no sistema,
# baixa o JDK Temurin 21 da Adoptium para tools/ (sem senha de administrador),
# conferindo o SHA-256 publicado pela própria Adoptium.
if ! "$JAVA" -version >/dev/null 2>&1; then
  case "$(uname -m)" in x86_64) ARQ=x64;; arm64) ARQ=aarch64;; *) falha "arquitetura $(uname -m) não prevista";; esac
  API="https://api.adoptium.net/v3/assets/latest/21/hotspot?os=mac&architecture=$ARQ&image_type=jdk"
  INFO="$(curl -fsSL "$API")" || falha "não consegui consultar a Adoptium"
  read -r URL SHA NOME <<<"$(printf '%s' "$INFO" | python3 -c 'import json,sys; p=json.load(sys.stdin)[0]["binary"]["package"]; print(p["link"], p["checksum"], p["name"])')"
  log "baixando $NOME"
  curl -fL -o "$TOOLS/$NOME" "$URL"
  [ "$(sha_de "$TOOLS/$NOME")" = "$SHA" ] || { rm -f "$TOOLS/$NOME"; falha "SHA-256 do JDK não confere"; }
  log "SHA-256 do JDK conferido: $SHA"
  rm -rf "$TOOLS"/jdk*/
  tar -xzf "$TOOLS/$NOME" -C "$TOOLS" && rm "$TOOLS/$NOME"
  JAVA="$(ls -d "$TOOLS"/jdk*/Contents/Home/bin/java | tail -1)"
  "$JAVA" -version >/dev/null 2>&1 || falha "o JDK baixado não executa"
fi
command -v osmium >/dev/null || brew install osmium-tool
command -v python3 >/dev/null || brew install python
# Versões vigentes em dez/2026 (https://www.mkgmap.org.uk/download/)
MKGMAP_V="${MKGMAP_V:-r4924}"; SPLITTER_V="${SPLITTER_V:-r654}"
cd "$TOOLS"
[ -d "mkgmap-$MKGMAP_V" ]   || { curl -fL -o mk.zip "https://www.mkgmap.org.uk/download/mkgmap-$MKGMAP_V.zip" && unzip -q mk.zip && rm mk.zip; }
[ -d "splitter-$SPLITTER_V" ] || { curl -fL -o sp.zip "https://www.mkgmap.org.uk/download/splitter-$SPLITTER_V.zip" && unzip -q sp.zip && rm sp.zip; }
ln -sfn "mkgmap-$MKGMAP_V/mkgmap.jar" mkgmap.jar
ln -sfn "splitter-$SPLITTER_V/splitter.jar" splitter.jar
# Python isolado: pyhgtmap (curvas), pyyaml (roteiro.yaml), shapely (polígonos), gpxpy (GPX),
# matplotlib e scipy (ficha e ida e volta), pygeomag (declinação magnética pelo WMM2025, offline),
# rasterio (lê ANADEM e Copernicus por partes, direto do servidor)
if [ ! -x "$TOOLS/venv/bin/python3" ]; then python3 -m venv "$TOOLS/venv"; fi
"$TOOLS/venv/bin/pip" install -q --upgrade pip
"$TOOLS/venv/bin/pip" install -q pyhgtmap pyyaml shapely gpxpy matplotlib scipy "pygeomag>=1.1" rasterio
log "OK: $("$JAVA" -version 2>&1 | head -1); $(osmium --version | head -1); mkgmap $MKGMAP_V; splitter $SPLITTER_V"
