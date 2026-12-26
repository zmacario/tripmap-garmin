#!/usr/bin/env bash
# Plugin instalado pelo Claude Code: a pasta do programa é trocada a cada versão e apagada depois de uma atualização ou
# desinstalação. Roteiros, contatos, casa, programas e downloads têm de ficar fora dela (TRIPMAP_HOME ou ~/tripmap-garmin).
# Num clone, nada muda: tudo fica no clone. Sem internet.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/platform.sh"
T="$ROOT/work/teste-instalado"; rm -rf "${T:?}"; mkdir -p "$T/casa"
f() { echo "FALHA (plugin instalado): $*"; exit 1; }
export PY="${PY:-$ROOT/tools/venv/bin/python3}"; [ -x "$PY" ] || PY=python3
# Só o que muda de lugar interessa aqui: sem as variáveis que o teste rápido exporta
unset WORK TRIPMAP_DATA BASE_DIR CASA CONTATOS HGT_DIR TRIPMAP_HOME CLAUDE_CODE_PLUGIN_CACHE_DIR \
  CNES_CACHE SAUDE_CACHE AREAS_CACHE FRONTEIRAS_CACHE
export HOME="$T/casa" TRIPMAP_LANG=en
versao() {   # versao N -> cópia do programa como o Claude Code a deixa
  local d="$HOME/.claude/plugins/cache/loja/tripmap-garmin/$1"; mkdir -p "$d"
  cp -R "$ROOT/bin" "$ROOT/scripts" "$ROOT/locales" "$ROOT/regions" "$ROOT/config.env" "$ROOT"/*.local.env.example "$d/"; echo "$d"
}
variaveis() { bash -c 'source "$1/scripts/lib.sh"; printf "%s\n" "$USER_DIR" "$TOOLS" "$WORK" "$DATA" "$BASE_DIR" "$HGT_DIR" \
  "${CNES_CACHE:-}" "${SAUDE_CACHE:-}" "${AREAS_CACHE:-}" "${FRONTEIRAS_CACHE:-}"; trip_py local "$USER_DIR" contacts' _ "$1"; }

V1=$(versao 0.1.0); U="$HOME/tripmap-garmin"
antes=$(cd "$V1" && find . -name __pycache__ -prune -o -print | sort)
[ "$("$V1/bin/tripmap" folder)" = "$U" ] || f "pasta do usuário: $("$V1/bin/tripmap" folder)"
[ "$(plat_mode "$U")" = 700 ] || f "pasta do usuário aberta a outros"
printf 'TRIPMAP_LANG=es\n' > "$U/home.local.env"; echo 'HOLDER_NAME="Ficticio"' > "$U/contacts.local.env"
variaveis "$V1" > "$T/v1.txt"
[ "$(grep -c "^$U" "$T/v1.txt")" = 11 ] || { cat "$T/v1.txt"; f "algo do usuário fora de $U"; }
[ "$(TRIPMAP_LANG='' "$V1/bin/tripmap" lang)" = es ] || f "home.local.env da pasta do usuário não foi lido"
[ "$(cd "$V1" && find . -name __pycache__ -prune -o -print | sort)" = "$antes" ] || f "gravou na pasta do plugin"
if "$V1/bin/tripmap" test > /dev/null 2>&1; then f "tripmap test deveria pedir um clone"; fi
# edit: cria do modelo vazio, só para o dono, e nunca sobrescreve (o editor é de mentira)
mkdir -p "$T/ed"; for c in open xdg-open; do printf '#!/bin/sh\nexit 0\n' > "$T/ed/$c"; chmod +x "$T/ed/$c"; done
TRIPMAP_HOME="$T/nova" PATH="$T/ed:$PATH" "$V1/bin/tripmap" edit contacts > /dev/null || f "edit contacts"
cmp -s "$ROOT/contacts.local.env.example" "$T/nova/contacts.local.env" && [ "$(plat_mode "$T/nova/contacts.local.env")" = 600 ] || f "arquivo criado pelo edit"
PATH="$T/ed:$PATH" "$V1/bin/tripmap" edit contacts > /dev/null; grep -q Ficticio "$U/contacts.local.env" || f "edit sobrescreveu os contatos"
# Atualização: outra pasta de programa, os mesmos arquivos; e a versão antiga some
V2=$(versao 0.2.0); rm -rf "${V1:?}"
variaveis "$V2" > "$T/v2.txt"; cmp -s "$T/v1.txt" "$T/v2.txt" || f "a atualização mudou a pasta do usuário"
[ -s "$U/contacts.local.env" ] || f "contatos perdidos na atualização"
# Outra pasta, a pedido; plugin sincronizado pela conta; pasta de plugins em outro lugar
[ "$(TRIPMAP_HOME="$T/outra" "$V2/bin/tripmap" folder)" = "$T/outra" ] || f "TRIPMAP_HOME"
plat_installed "$HOME/.claude/plugins/synced/x/tripmap-garmin" || f "plugin sincronizado"
CLAUDE_CODE_PLUGIN_CACHE_DIR="$T/pl" plat_installed "$T/pl/cache/a/b/1" || f "CLAUDE_CODE_PLUGIN_CACHE_DIR"
# Num clone (também com TRIPMAP_HOME definido): o próprio clone
[ "$(TRIPMAP_HOME="$T/outra" "$ROOT/bin/tripmap" folder)" = "$ROOT" ] || f "clone deveria usar a própria pasta"
echo "teste_instalado: ok"
