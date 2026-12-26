#!/usr/bin/env bash
# Camada do sistema (scripts/platform.sh), tripmap doctor e downloads: funções iguais no macOS e no Linux,
# aparelho em volumes falsos, comandos de instalação de cada sistema. Sem internet.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/platform.sh"
export TRIPMAP_LANG=pt-BR
T="$ROOT/work/teste-plataforma"; rm -rf "${T:?}"; mkdir -p "$T"
f() { echo "FALHA (plataforma): $*"; exit 1; }
igual() { [ "$1" = "$2" ] || f "$3: '$1', esperado '$2'"; }

# Arquivos e datas (BSD ou GNU, o resultado é o mesmo)
printf 'abc' > "$T/a b.txt"; chmod 600 "$T/a b.txt"
igual "$(plat_sha256 "$T/a b.txt")" ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad sha256
igual "$(plat_md5 "$T/a b.txt")" 900150983cd24fb0d6963f7d28e17f72 md5
igual "$(plat_mode "$T/a b.txt")" 600 permissão
e=$(plat_date_to_epoch "2026-03-04 05:06"); igual "$(plat_epoch_fmt "$e" '%Y-%m-%d %H:%M')" "2026-03-04 05:06" data
TZ=UTC touch -t 202001020304 "$T/a b.txt"; igual "$(plat_mtime "$T/a b.txt")" 1577934240 mtime
[ "$(plat_free_kb "$T")" -gt 0 ] && [ "$(plat_mem_mb)" -gt 0 ] || f "disco ou memória"
plat_copy "$T/a b.txt" "$T/c d.txt"; cmp "$T/a b.txt" "$T/c d.txt" || f cópia
case "$(plat_os)-$(plat_arch)" in macos-x64|macos-aarch64|linux-x64|linux-aarch64) ;; *) f "sistema $(plat_os)-$(plat_arch)";; esac

# Processador: os nomes do uname de cada sistema viram os da Adoptium, e há SHA-256 fixado para cada combinação
for par in "Darwin x86_64 mac_x64" "Darwin arm64 mac_aarch64" "Linux x86_64 linux_x64" "Linux aarch64 linux_aarch64"; do
  read -r s m chave <<< "$par"
  uname() { if [ "$1" = -s ]; then echo "$s"; else echo "$m"; fi; }   # sem case dentro de $( ): o bash 3.2 não lê
  r="$(plat_adoptium_os)_$(plat_arch)"; unset -f uname
  igual "$r" "$chave" "uname $s $m"
  grep -qE "^TEMURIN_SHA256_$chave=[0-9a-f]{64}$" "$ROOT/scripts/tools.lock" || f "tools.lock sem Temurin $chave"
done

# Java: número da versão nos formatos antigo e novo; o de tools/ é achado no formato dos dois sistemas
falso_java() { mkdir -p "$(dirname "$1")"; printf '#!/bin/sh\necho "Picked up JAVA_TOOL_OPTIONS: x" >&2\necho '\''openjdk version "%s" 2026-01-01'\'' >&2\n' "$2" > "$1"; chmod +x "$1"; }
for par in "1.8.0_402 8" "11.0.22 11" "21 21" "21.0.13.1 21" "22-ea 22"; do
  falso_java "$T/j/java" "${par% *}"; igual "$(plat_java_major "$T/j/java")" "${par#* }" "versão do Java ${par% *}"
done
falso_java "$T/j/java" 1.8.0_402; plat_java_ok "$T/j/java" && f "Java 8 aceito"
plat_java_ok "$T/nao-existe" && f "Java inexistente aceito"
falso_java "$T/tl/jdk-21/bin/java" 21; igual "$(plat_tools_java "$T/tl")" "$T/tl/jdk-21/bin/java" "JDK do Linux"
falso_java "$T/tm/jdk-21/Contents/Home/bin/java" 21; igual "$(plat_tools_java "$T/tm")" "$T/tm/jdk-21/Contents/Home/bin/java" "JDK do macOS"
igual "$(plat_tools_java "$T/vazio")" "" "tools sem JDK"

# Aparelho: dois volumes (memória e cartão, com espaço no nome); pastas comuns ficam de fora
V="$T/media"; mkdir -p "$V/GARMIN/Garmin" "$V/GARMIN SD/Garmin" "$V/PENDRIVE"
igual "$(TRIPMAP_DEVICE_ROOTS="$T/nada:$V:$V" plat_garmin_volumes | tr '\n' '|')" "$V/GARMIN|$V/GARMIN SD|" volumes
igual "$(TRIPMAP_DEVICE_ROOTS="$V/PENDRIVE" plat_garmin_volumes)" "" "volume que não é Garmin"
igual "$(TRIPMAP_OS=macos plat_device_roots)" /Volumes "raiz do macOS"
igual "$(TRIPMAP_OS=linux USER=ana plat_device_roots | tr '\n' ' ')" "/media/ana /run/media/ana /media /mnt " "raízes do Linux"
# Instalador: acha o volume sozinho; com dois, pede para escolher; sem nenhum, diz que não achou
D="$T/trips/2026-01-01_x"; mkdir -p "$D/output"; printf 'name: X\nshort_name: x\n' > "$D/trip.yaml"; echo mapa > "$D/output/x_mapa.img"
inst() { "$ROOT/scripts/instalar.sh" trip "$D" 2>&1; }
r=$(TRIPMAP_DEVICE_ROOTS="$V" inst) && f "instalou com dois volumes"; case "$r" in *"GARMIN SD"*) ;; *) f "dois volumes: $r";; esac
r=$(TRIPMAP_DEVICE_ROOTS="$T/nada" inst) && f "instalou sem aparelho"; case "$r" in *aparelho*|*"Garmin ligado"*) ;; *) f "sem aparelho: $r";; esac
rmdir "$V/GARMIN/Garmin"; TRIPMAP_DEVICE_ROOTS="$V" inst > /dev/null || f "instalação no volume achado"
cmp "$D/output/x_mapa.img" "$V/GARMIN SD/Garmin/x_mapa.img" || f "mapa não chegou ao volume achado"
# Limpeza "._": só no macOS e só dos nossos arquivos
touch "$V/GARMIN SD/Garmin/._x_mapa.img" "$V/GARMIN SD/Garmin/._outro.img"
TRIPMAP_OS=linux plat_device_cleanup "$V/GARMIN SD/Garmin" x_mapa.img; [ -e "$V/GARMIN SD/Garmin/._x_mapa.img" ] || f "limpeza no Linux"
TRIPMAP_OS=macos plat_device_cleanup "$V/GARMIN SD/Garmin" x_mapa.img
[ ! -e "$V/GARMIN SD/Garmin/._x_mapa.img" ] && [ -e "$V/GARMIN SD/Garmin/._outro.img" ] || f "limpeza no macOS"

# Comando de instalação por sistema
igual "$(TRIPMAP_OS=macos plat_install_hint osmium)" "bin/tripmap setup" "dica do macOS"
# Mac sem as ferramentas da Apple: o /usr/bin/python3 dele não conta; o baixado pelo setup, sim
igual "$(command() { echo /usr/bin/python3; }; xcode-select() { return 2; }; TRIPMAP_OS=macos plat_python3 "$T/tl")" "" "python3 de fachada"
igual "$(command() { echo /usr/bin/python3; }; xcode-select() { return 0; }; TRIPMAP_OS=macos plat_python3)" /usr/bin/python3 "python3 da Apple"
mkdir -p "$T/tm/macos/bin"; cp "$T/j/java" "$T/tm/macos/bin/python3"
igual "$(plat_python3 "$T/tm")" "$T/tm/macos/bin/python3" "Python baixado pelo setup"
grep -hv "^#" "$ROOT"/scripts/macos-*.lock | grep -vE "^(@EXPLICIT|https://conda\.anaconda\.org/conda-forge/(osx-64|osx-arm64|noarch)/[^#]+#sha256:[0-9a-f]{64})$" && f "linha sem SHA-256 em macos-*.lock"
for par in "debian sudo apt install osmium-tool" "fedora sudo dnf install osmium-tool" "arch sudo pacman -S osmium-tool"; do
  igual "$(plat_distro() { echo "${par%% *}"; }; TRIPMAP_OS=linux; plat_install_hint osmium)" "${par#* }" "dica do Linux"
done

# doctor: aponta o que falta com o comando e sai com 1; --quick calado quando está tudo certo
"$ROOT/scripts/doctor.sh" --quick > "$T/q.txt" 2>&1 || { cat "$T/q.txt"; f "doctor --quick acusou falta"; }
grep -qE "FALTA|OK " "$T/q.txt" && { cat "$T/q.txt"; f "doctor --quick falou sem precisar"; }
r=$(MKGMAP_JAR="$T/nao.jar" JAVA="$T/j/java" "$ROOT/scripts/doctor.sh") && f "doctor não acusou a falta do mkgmap"
grep -q "FALTA.*nao.jar" <<< "$r" && grep -q "FALTA.*Java 11" <<< "$r" && grep -q -- "-> bin/tripmap setup" <<< "$r" || { echo "$r"; f "texto do doctor"; }
r=$(TRIPMAP_OS=other "$ROOT/scripts/doctor.sh" 2>&1) && f "sistema não suportado aceito"
grep -q "não é suportado" <<< "$r" || f "mensagem de sistema não suportado: $r"

# Download interrompido: continua de onde parou; parcial inútil recomeça; sem rede devolve erro (servidor local)
head -c 300000 /dev/zero | tr '\0' 'x' > "$T/grande"; head -c 1000 "$T/grande" > "$T/p1"; cp "$T/grande" "$T/p2"
"${PY:-python3}" -I "$ROOT/tests/servidor_range.py" "$T" > "$T/porta" & srv=$!; trap 'kill $srv 2>/dev/null || true' EXIT
for _ in $(seq 100); do [ -s "$T/porta" ] && break; sleep 0.3; done   # no macOS o servidor pode demorar a abrir
[ -s "$T/porta" ] || f "o servidor local não abriu"
( source "$ROOT/scripts/lib.sh"; export NO_PROXY=127.0.0.1 no_proxy=127.0.0.1; U="http://127.0.0.1:$(cat "$T/porta")"
  for p in p1 p2 p3; do baixar_arquivo "$U/grande" "$T/$p" 2>"$T/curl.txt" && cmp "$T/grande" "$T/$p" || { cat "$T/curl.txt"; exit 1; }; done
  if baixar_arquivo "$U/nao-ha" "$T/p4" 2>/dev/null; then exit 1; fi ) || f "download com retomada"
grep -q "bytes=1000-" "$T/pedidos" || f "não retomou o download do ponto em que parou"

# Fora de platform.sh, nenhum script usa comando que só existe ou só funciona assim em um dos sistemas
if grep -nE '/Volumes|\bshasum\b|sha256sum|md5sum|\bmd5 -q|\bstat -[cf]|\bdate -[jr] |cp -X|sed -i |pgrep|xdg-open|readlink -f' \
     "$ROOT"/scripts/*.sh "$ROOT/bin/tripmap" | grep -v '/platform\.sh:' | grep -vE ':[0-9]+: *#'; then f "comando do sistema fora de platform.sh"; fi
rm -rf "${T:?}"
echo "plataforma ok: $(plat_describe)"
