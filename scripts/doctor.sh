#!/usr/bin/env bash
# Confere se este computador tem tudo para gerar, ver e instalar mapas, e diz o comando que instala o que falta.
# Uso: bin/tripmap doctor [--rede]   (--network: testa também os servidores dos downloads)
#      scripts/doctor.sh --quick     (antes de cada geração: só o indispensável, calado se estiver tudo certo)
# Não instala nem altera nada. Sai com 1 se faltar algo indispensável; avisos não contam.
if ! command -v python3 >/dev/null 2>&1; then   # sem Python nem as mensagens traduzidas funcionam
  source "$(dirname "$0")/platform.sh"
  echo "Python 3 not found / não encontrado / no encontrado: $(plat_install_hint python)" >&2; exit 1
fi
source "$(dirname "$0")/lib.sh"
QUICK=0; REDE=0
for a in "$@"; do case "$a" in --quick) QUICK=1;; --rede) REDE=1;; *) falha "$(msg sh.unknown_option opt="$a")";; esac; done
faltas=0
linha() { if [ "$QUICK" = 1 ]; then log "$*"; else printf '%s\n' "$*"; fi; }
ok()    { [ "$QUICK" = 1 ] || linha "  $(msg cli.doc_ok)  $1"; }
aviso() { linha "  $(msg cli.doc_warn)  $1"; }
falta() { faltas=$((faltas + 1)); linha "  $(msg cli.doc_missing)  $1"; [ -z "${2:-}" ] || linha "         -> $2"; }
nota()  { [ "$QUICK" = 1 ] || linha "      $1"; }

[ "$QUICK" = 1 ] || msg cli.doc_title sys="$(plat_describe)"
case "$(plat_arch)" in x64|aarch64) ;; *) aviso "$(msg cli.arch_unknown arch="$(plat_arch)")";; esac

# Java, mkgmap e splitter
if plat_java_ok "$JAVA"; then ok "Java $(plat_java_major "$JAVA") ($JAVA)"
else falta "$(msg cli.doc_java min="$TRIPMAP_JAVA_MIN")" "$(plat_install_hint java)"; fi
for j in "$MKGMAP" "$SPLITTER"; do
  if [ -s "$j" ]; then ok "$(basename "$j") ($(basename "$(dirname "$(readlink "$j" || echo "$j")")"))"
  else falta "$(basename "$j")" "bin/tripmap setup"; fi
done
# Programas do sistema
for k in osmium curl unzip; do
  if command -v "$k" >/dev/null 2>&1; then ok "$k"; else falta "$k" "$(plat_install_hint "$k")"; fi
done
# Python e bibliotecas
mods=$("$PY" -I -c '
import importlib.util as u
print(" ".join(m for m in ("yaml", "shapely", "gpxpy", "matplotlib", "scipy", "pygeomag", "rasterio") if u.find_spec(m) is None))') || mods=python3
[ -x "$PYHGTMAP" ] || mods="${mods:+$mods }pyhgtmap"
if [ -z "$mods" ]; then ok "Python $("$PY" -c 'import platform; print(platform.python_version())') + $(msg cli.doc_libs)"
else falta "$(msg cli.doc_no_libs list="$mods")" "bin/tripmap setup"; fi

# Disco: um roteiro pede ~2 GB livres (extrato regional e temporários); o mapa base de um país grande, ~10 GB
livre=$(( $(plat_free_kb "$WORK") / 1048576 ))
if [ "$livre" -lt 2 ]; then falta "$(msg cli.doc_disk_low gb="$livre" min=2)"
elif [ "$livre" -lt 10 ]; then aviso "$(msg cli.doc_disk_base gb="$livre" min=10)"
else ok "$(msg cli.doc_disk gb="$livre")"; fi
# Memória: o Java pode usar JAVA_MEM; precisa sobrar para o sistema
mem=$(plat_mem_mb); mem="${mem:-0}"
case "$JAVA_MEM" in *[gG]) jm=$(( ${JAVA_MEM%[gG]} * 1024 ));; *[mM]) jm=${JAVA_MEM%[mM]};; *) jm=0;; esac
if [ "$mem" -gt 0 ] && [ "$jm" -gt 0 ] && [ "$mem" -lt $(( jm + 1024 )) ]; then
  aviso "$(msg cli.doc_mem_low gb="$(( (mem + 512) / 1024 ))" java="$JAVA_MEM")"
else ok "$(msg cli.doc_mem gb="$(( (mem + 512) / 1024 ))" java="$JAVA_MEM")"; fi

if [ "$QUICK" = 0 ]; then
  # Programa da prévia e aparelho: não impedem de gerar mapas
  case "$(plat_viewer)" in
    basecamp) ok "$(msg cli.doc_viewer name=BaseCamp)";;
    qmapshack) ok "$(msg cli.doc_viewer name=QMapShack)";;
    *) aviso "$(msg cli.doc_no_viewer)"
       for k in basecamp qmapshack; do h=$(plat_install_hint "$k"); [ -z "$h" ] || linha "         -> $h"; done;;
  esac
  vols=$(plat_garmin_volumes)
  if [ -n "$vols" ]; then
    while IFS= read -r v; do ok "$(msg cli.doc_device vol="$v" mb="$(( $(plat_free_kb "$v") / 1024 ))")"; done <<< "$vols"
  elif plat_garmin_usb; then aviso "$(msg sh.device_usb_only)"
  else nota "$(msg cli.doc_no_device)"; fi
fi
if [ "$REDE" = 1 ]; then
  for u in https://download.geofabrik.de/index-v1.json https://www.mkgmap.org.uk/download/mkgmap.html https://pypi.org/simple/pyyaml/; do
    h="${u#https://}"; h="${h%%/*}"
    if curl -fsSIL -m 20 -o /dev/null "$u" 2>/dev/null; then ok "$h"; else aviso "$(msg cli.doc_no_net host="$h")"; fi
  done
fi
if [ "$faltas" -gt 0 ]; then linha "$(msg cli.doc_result_bad n="$faltas")"; exit 1; fi
[ "$QUICK" = 1 ] || msg cli.doc_result_ok
