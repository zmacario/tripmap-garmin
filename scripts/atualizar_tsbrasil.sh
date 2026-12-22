#!/usr/bin/env bash
# Atualização OPCIONAL do TS-Brasil (Projeto Tracksource) no cartão do aparelho.
#   scripts/atualizar_tsbrasil.sh [--verificar] [--arquivo ZIP_OU_IMG] [VOLUME]
#
# O TS-Brasil não é gerado por este projeto: é um mapa de terceiros (licença Creative Commons
# BY-NC-ND 2.5 BR), copiado sem nenhuma modificação. O site pede que cada pessoa leia e aceite a
# licença antes de baixar, então este script NÃO baixa sozinho: ele compara a versão do cartão com a
# do site e, se houver nova, diz onde baixar ("Para cópia direta na memória do GPS ... cartão SD").
# Depois de baixado, rode com --arquivo para conferir, fazer backup do atual e trocar.
#
# Segurança: backup do gmapsupp.img atual em backup/tsbrasil/<versão>/ com SHA-256 (nunca apagado),
# confirmação interativa antes de gravar, cópia via .tmp conferida por SHA-256 antes de substituir.
source "$(dirname "$0")/lib.sh"
TABELA="https://www.tracksource.org.br/desenv/tabela_mapsets.php"
ARQ=""; SO_VER=0; VOL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --arquivo) ARQ="${2:-}"; shift 2 ;;
    --verificar) SO_VER=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) VOL="$1"; shift ;;
  esac
done

# Versão dentro de um gmapsupp.img (descrição do cabeçalho; ex.: "TS Brasil 2612" ou "TS-Brasil 26.04")
versao_img() {
  "$PY" -I -c '
import re, sys
with open(sys.argv[1], "rb") as f: cab = f.read(0x200); resto = f.read(32 << 20)
desc = (cab[0x49:0x5D] + cab[0x65:0x84]).split(b"\0")[0].decode("latin-1").strip()
m = re.search(r"(?<!\d)(\d\d)\.?(\d\d)(?!\d)", desc) or re.search(rb"T(?:S|racksource)[ -]?Brasil[^\0]{0,30}?(\d\d)\.(\d\d)", resto)
v = ".".join(x.decode() if isinstance(x, bytes) else x for x in m.groups()) if m else "?"
print(v, "|", desc or "?")' "$1"
}

# Versão publicada no site (linha "cópia direta ... cartão SD" da tabela de downloads)
versao_site() {
  local h; h=$(curl -fsSL -m 30 "$TABELA" 2>/dev/null | iconv -f latin1 -t utf-8 2>/dev/null) || return 1
  printf '%s' "$h" | "$PY" -I -c '
import re, sys
s = sys.stdin.read(); i = s.find("TS-Brasil - Tracksource Brasil"); j = s.find("pia direta na mem", i)
m = re.search(r"(\d\d\.\d\d)\s*<br>\s*<p>\s*(\d{4}-\d\d-\d\d)", s[j:j + 3000]) if i >= 0 and j >= 0 else None
t = re.search(r">\s*([\d.]+)\s*<", s[j + m.end():j + 4000]) if m else None
print(" ".join([m.group(1), m.group(2), t.group(1) if t else "?"]) if m else "")'
}

if [ -z "$VOL" ]; then
  for v in /Volumes/*; do [ -f "$v/Garmin/gmapsupp.img" ] && { VOL="$v"; break; }; done
fi
ATUAL="${VOL:+$VOL/Garmin/gmapsupp.img}"
if [ -n "$ATUAL" ] && [ -f "$ATUAL" ]; then
  read -r V_ATUAL _ DESC_ATUAL <<< "$(versao_img "$ATUAL")"
  log "$(msg cli.ts_on_device desc="$DESC_ATUAL" v="$V_ATUAL" file="$ATUAL")"
else
  V_ATUAL="?"; log "$(msg cli.ts_none)"
fi

if [ -z "$ARQ" ]; then
  read -r V_SITE D_SITE MB_SITE <<< "$(versao_site || true)"
  [ -n "${V_SITE:-}" ] || falha "$(msg cli.ts_no_version url="$TABELA")"
  log "$(msg cli.ts_site v="$V_SITE" date="$D_SITE" mb="$MB_SITE")"
  if [ "$V_ATUAL" != "?" ] && [ "$(printf '%s\n%s\n' "$V_ATUAL" "$V_SITE" | sort -V | tail -1)" = "$V_ATUAL" ]; then
    log "$(msg cli.ts_current)"; exit 0
  fi
  log "$(msg cli.ts_new1)"
  log "$(msg cli.ts_new2 url="$TABELA")"
  log "$(msg cli.ts_new3)"
  log "$(msg cli.ts_new4)"
  exit 0
fi
[ "$SO_VER" = 1 ] && exit 0

# --- troca a partir de um arquivo baixado pelo usuário ---
[ -f "$ARQ" ] || falha "$(msg cli.ts_no_file file="$ARQ")"
[ -n "$ATUAL" ] && [ -f "$ATUAL" ] || falha "$(msg cli.ts_no_device)"
TMPX="$WORK/tsbrasil"; rm -rf "${TMPX:?}"; mkdir -p "$TMPX"
case "$ARQ" in
  *.zip|*.ZIP)
    nome=$(unzip -Z1 "$ARQ" | grep -iE '(^|/)gmapsupp\.img$' | head -1)
    [ -n "$nome" ] || nome=$(unzip -Z1 "$ARQ" | grep -iE '\.img$' | head -1)
    [ -n "$nome" ] || falha "$(msg cli.ts_zip_empty)"
    unzip -q -j -o "$ARQ" "$nome" -d "$TMPX" || falha "$(msg cli.ts_unzip_failed name="$nome")"
    NOVO="$TMPX/$(basename "$nome")" ;;
  *.img|*.IMG) NOVO="$ARQ" ;;
  *) falha "$(msg cli.ts_bad_ext file="$ARQ")" ;;
esac
# Sanidade: assinatura de IMG Garmin ("DSKIMG" no offset 0x10) e tamanho razoável
[ "$(dd if="$NOVO" bs=1 skip=16 count=6 2>/dev/null)" = "DSKIMG" ] || falha "$(msg cli.ts_not_img file="$NOVO")"
read -r V_NOVO _ DESC_NOVO <<< "$(versao_img "$NOVO")"
SHA_NOVO=$(sha_de "$NOVO")
log "$(msg cli.ts_new_file desc="$DESC_NOVO" v="$V_NOVO" mb="$(tamanho_mb "$NOVO")" sha="$SHA_NOVO")"
case "$DESC_NOVO" in *[Bb]rasil*|*[Tt]racksource*) ;; *) log "$(msg warn)$(msg cli.ts_desc_odd)";; esac

livre=$(df -k "$VOL" | tail -1 | awk '{print $4}'); precisa=$(( $(wc -c < "$NOVO") / 1024 ))
[ "$livre" -gt $(( precisa - $(wc -c < "$ATUAL") / 1024 + 1024 )) ] || falha "$(msg cli.ts_no_space)"

# Backup só quando ainda não há, em qualquer pasta de backup, uma cópia com o mesmo SHA-256 do arquivo do
# cartão (conferido pelo backup.txt de cada pasta e pela existência do gmapsupp.img ao lado dele)
RAIZ_BK="${TSBRASIL_BACKUP:-$ROOT/backup/tsbrasil}"; SHA_ATUAL=$(sha_de "$ATUAL"); BK=""
while IFS= read -r txt; do
  if grep -qx "sha256: $SHA_ATUAL" "$txt" && [ -f "$(dirname "$txt")/gmapsupp.img" ]; then BK=$(dirname "$txt"); break; fi
done < <(find "$RAIZ_BK" -name backup.txt 2>/dev/null)
if [ -n "$BK" ]; then
  log "$(msg cli.ts_backup_skip v="$V_ATUAL" dir="$BK")"
else
  BK="$RAIZ_BK/${V_ATUAL/\?/desconhecida}"; mkdir -p "$BK"
  [ -f "$BK/gmapsupp.img" ] && BK="$BK/$(date +%Y%m%d-%H%M%S)" && mkdir -p "$BK"
  log "$(msg cli.ts_backup dir="$BK")"
  cp "$ATUAL" "$BK/gmapsupp.img"
  [ "$(sha_de "$BK/gmapsupp.img")" = "$SHA_ATUAL" ] || falha "$(msg cli.ts_backup_bad)"
  { echo "versao: $V_ATUAL"; echo "descricao: $DESC_ATUAL"; echo "sha256: $(sha_de "$BK/gmapsupp.img")"
    echo "copiado_de: $ATUAL"; echo "em: $(date '+%Y-%m-%d %H:%M')"; } > "$BK/backup.txt"
  chmod -R a-w "$BK"   # o script nunca apaga nem sobrescreve backups
fi

if [ "${TSBRASIL_SIM:-}" != 1 ]; then
  printf '%s' "$(msg cli.ts_ask old="$V_ATUAL" new="$V_NOVO" vol="$VOL")" > /dev/tty
  read -r resp < /dev/tty || resp=""
  case "$resp" in s|S|sim|SIM|y|Y|yes|YES|si|SI|sí|SÍ) ;; *) log "$(msg cli.ts_kept dir="$BK")"; exit 0;; esac
fi
cp -X "$NOVO" "$ATUAL.tmp" 2>/dev/null || cp "$NOVO" "$ATUAL.tmp"
[ "$(sha_de "$ATUAL.tmp")" = "$SHA_NOVO" ] || { rm -f "$ATUAL.tmp"; falha "$(msg cli.ts_copy_bad)"; }
mv "$ATUAL.tmp" "$ATUAL"; rm -f "$(dirname "$ATUAL")/._gmapsupp.img"; sync
[ "$(sha_de "$ATUAL")" = "$SHA_NOVO" ] || falha "$(msg cli.ts_after_bad dir="$BK")"
log "$(msg cli.ts_done v="$V_NOVO" sha="$SHA_NOVO" old="$V_ATUAL" dir="$BK")"
log "$(msg cli.ts_eject)"
