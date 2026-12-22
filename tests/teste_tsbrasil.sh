#!/usr/bin/env bash
# Teste da atualização do TS-Brasil com gmapsupp falsos (sem internet, sem aparelho).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/platform.sh"
T="$ROOT/work/teste_ts"; rm -rf "${T:?}"; mkdir -p "$T/aparelho/Garmin" "$T/baixado"
export WORK="$T/work" TSBRASIL_BACKUP="$T/backup" TSBRASIL_SIM=1
PY="${PY:-$ROOT/tools/venv/bin/python3}"
falso() {  # falso ARQ "descrição" : cabeçalho de IMG Garmin com a descrição nos offsets 0x49/0x65
  "$PY" -I -c '
import sys
b = bytearray(64 * 1024); b[0x10:0x16] = b"DSKIMG"; d = sys.argv[2].encode("latin-1")
b[0x49:0x49 + min(20, len(d))] = d[:20]; b[0x65:0x65 + max(0, len(d) - 20)] = d[20:]
b[0x1000:0x1000 + len(sys.argv[3])] = sys.argv[3].encode()
open(sys.argv[1], "wb").write(bytes(b))' "$1" "$2" "$3"
}
falso "$T/aparelho/Garmin/gmapsupp.img" "TS-Brasil 26.04" "velho"
falso "$T/baixado/gmapsupp.img" "TS Brasil 2612" "novo"   # formato do cabeçalho do 26.12 real
( cd "$T/baixado" && zip -q ../ts2612.zip gmapsupp.img )
echo terceiro > "$T/aparelho/Garmin/outro.img"
sha_velho=$(plat_sha256 "$T/aparelho/Garmin/gmapsupp.img")
# Arquivo que não é mapa Garmin: recusa e não toca em nada
echo lixo > "$T/lixo.img"
"$ROOT/scripts/instalar.sh" tsbrasil --arquivo "$T/lixo.img" "$T/aparelho" 2>/dev/null && { echo "FALHA: aceitou arquivo que não é .img Garmin"; exit 1; }
[ "$(plat_sha256 "$T/aparelho/Garmin/gmapsupp.img")" = "$sha_velho" ] || { echo "FALHA: mexeu no TS-Brasil com arquivo inválido"; exit 1; }
# Troca pelo zip: backup do 26.04 conferido, novo no cartão idêntico ao do zip, terceiros intactos
"$ROOT/scripts/instalar.sh" tsbrasil --arquivo "$T/ts2612.zip" "$T/aparelho" 2> "$T/log.txt"
grep -q "versão 26.04" "$T/log.txt" && grep -q "TS-Brasil 26.12 instalado" "$T/log.txt" || { cat "$T/log.txt"; echo "FALHA: versões"; exit 1; }
[ "$(plat_sha256 "$T/backup/26.04/gmapsupp.img")" = "$sha_velho" ] || { echo "FALHA: backup"; exit 1; }
grep -q "^sha256: " "$T/backup/26.04/backup.txt"
cmp -s "$T/baixado/gmapsupp.img" "$T/aparelho/Garmin/gmapsupp.img" || { echo "FALHA: cópia nova"; exit 1; }
[ -f "$T/aparelho/Garmin/outro.img" ] && [ ! -e "$T/aparelho/Garmin/gmapsupp.img.tmp" ]
# Rodar de novo com o mesmo arquivo não apaga o backup anterior
"$ROOT/scripts/instalar.sh" tsbrasil --arquivo "$T/ts2612.zip" "$T/aparelho" 2>/dev/null
[ "$(plat_sha256 "$T/backup/26.04/gmapsupp.img")" = "$sha_velho" ] && [ -f "$T/backup/26.12/gmapsupp.img" ] || { echo "FALHA: backup apagado"; exit 1; }
# Ida e volta entre versões que já têm backup idêntico: nenhuma cópia nova em backup/
n_antes=$(find "$T/backup" -name gmapsupp.img | wc -l | tr -d ' ')
"$ROOT/scripts/instalar.sh" tsbrasil --arquivo "$T/backup/26.04/gmapsupp.img" "$T/aparelho" 2> "$T/log2.txt"
grep -q "cópia pulada" "$T/log2.txt" && [ "$(plat_sha256 "$T/aparelho/Garmin/gmapsupp.img")" = "$sha_velho" ] || { cat "$T/log2.txt"; echo "FALHA: volta à 26.04"; exit 1; }
"$ROOT/scripts/instalar.sh" tsbrasil --arquivo "$T/ts2612.zip" "$T/aparelho" 2> "$T/log3.txt"
grep -q "cópia pulada" "$T/log3.txt" || { cat "$T/log3.txt"; echo "FALHA: backup repetido"; exit 1; }
[ "$(find "$T/backup" -name gmapsupp.img | wc -l | tr -d ' ')" = "$n_antes" ] || { echo "FALHA: backup duplicado"; exit 1; }
chmod -R u+w "$T"
echo "TESTE TS-BRASIL OK"
