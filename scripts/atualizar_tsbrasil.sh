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
  log "no aparelho: $DESC_ATUAL (versão $V_ATUAL) em $ATUAL"
else
  V_ATUAL="?"; log "nenhum gmapsupp.img encontrado (conecte o aparelho ou passe o VOLUME)"
fi

if [ -z "$ARQ" ]; then
  read -r V_SITE D_SITE MB_SITE <<< "$(versao_site || true)"
  [ -n "${V_SITE:-}" ] || falha "não consegui ler a versão publicada em $TABELA"
  log "no site: versão $V_SITE de $D_SITE (${MB_SITE} MB, arquivo para cartão SD)"
  if [ "$V_ATUAL" != "?" ] && [ "$(printf '%s\n%s\n' "$V_ATUAL" "$V_SITE" | sort -V | tail -1)" = "$V_ATUAL" ]; then
    log "TS-Brasil já está atualizado"; exit 0
  fi
  log "há versão nova. Para baixar (o site pede para ler e aceitar a licença CC BY-NC-ND 2.5 BR):"
  log "  1) abra $TABELA"
  log "  2) em TS-Brasil, linha 'Para cópia direta na memória do GPS Garmin ou no cartão SD', clique no botão"
  log "  3) aceite a licença e baixe; depois rode: scripts/atualizar_tsbrasil.sh --arquivo ~/Downloads/<arquivo>"
  exit 0
fi
[ "$SO_VER" = 1 ] && exit 0

# --- troca a partir de um arquivo baixado pelo usuário ---
[ -f "$ARQ" ] || falha "arquivo não encontrado: $ARQ"
[ -n "$ATUAL" ] && [ -f "$ATUAL" ] || falha "aparelho não encontrado: conecte o 64s e monte o cartão"
TMPX="$WORK/tsbrasil"; rm -rf "${TMPX:?}"; mkdir -p "$TMPX"
case "$ARQ" in
  *.zip|*.ZIP)
    nome=$(unzip -Z1 "$ARQ" | grep -iE '(^|/)gmapsupp\.img$' | head -1)
    [ -n "$nome" ] || nome=$(unzip -Z1 "$ARQ" | grep -iE '\.img$' | head -1)
    [ -n "$nome" ] || falha "o zip não tem nenhum .img"
    unzip -q -j -o "$ARQ" "$nome" -d "$TMPX" || falha "não consegui extrair $nome"
    NOVO="$TMPX/$(basename "$nome")" ;;
  *.img|*.IMG) NOVO="$ARQ" ;;
  *) falha "esperado .zip ou .img: $ARQ" ;;
esac
# Sanidade: assinatura de IMG Garmin ("DSKIMG" no offset 0x10) e tamanho razoável
[ "$(dd if="$NOVO" bs=1 skip=16 count=6 2>/dev/null)" = "DSKIMG" ] || falha "$NOVO não parece um mapa Garmin (.img)"
read -r V_NOVO _ DESC_NOVO <<< "$(versao_img "$NOVO")"
SHA_NOVO=$(sha_de "$NOVO")
log "arquivo novo: $DESC_NOVO (versão $V_NOVO), $(tamanho_mb "$NOVO") MB, sha256 $SHA_NOVO"
case "$DESC_NOVO" in *[Bb]rasil*|*[Tt]racksource*) ;; *) log "AVISO: a descrição não cita TS-Brasil/Tracksource";; esac

livre=$(df -k "$VOL" | tail -1 | awk '{print $4}'); precisa=$(( $(wc -c < "$NOVO") / 1024 ))
[ "$livre" -gt $(( precisa - $(wc -c < "$ATUAL") / 1024 + 1024 )) ] || falha "espaço insuficiente no cartão"

# Backup só quando ainda não há, em qualquer pasta de backup, uma cópia com o mesmo SHA-256 do arquivo do
# cartão (conferido pelo backup.txt de cada pasta e pela existência do gmapsupp.img ao lado dele)
RAIZ_BK="${TSBRASIL_BACKUP:-$ROOT/backup/tsbrasil}"; SHA_ATUAL=$(sha_de "$ATUAL"); BK=""
while IFS= read -r txt; do
  if grep -qx "sha256: $SHA_ATUAL" "$txt" && [ -f "$(dirname "$txt")/gmapsupp.img" ]; then BK=$(dirname "$txt"); break; fi
done < <(find "$RAIZ_BK" -name backup.txt 2>/dev/null)
if [ -n "$BK" ]; then
  log "o TS-Brasil $V_ATUAL do cartão já tem backup idêntico em $BK; cópia pulada"
else
  BK="$RAIZ_BK/${V_ATUAL/\?/desconhecida}"; mkdir -p "$BK"
  [ -f "$BK/gmapsupp.img" ] && BK="$BK/$(date +%Y%m%d-%H%M%S)" && mkdir -p "$BK"
  log "backup do atual em $BK"
  cp "$ATUAL" "$BK/gmapsupp.img"
  [ "$(sha_de "$BK/gmapsupp.img")" = "$SHA_ATUAL" ] || falha "backup não confere (SHA-256); nada foi trocado"
  { echo "versao: $V_ATUAL"; echo "descricao: $DESC_ATUAL"; echo "sha256: $(sha_de "$BK/gmapsupp.img")"
    echo "copiado_de: $ATUAL"; echo "em: $(date '+%Y-%m-%d %H:%M')"; } > "$BK/backup.txt"
  chmod -R a-w "$BK"   # o script nunca apaga nem sobrescreve backups
fi

if [ "${TSBRASIL_SIM:-}" != 1 ]; then
  printf 'Substituir TS-Brasil %s por %s em %s? [s/N] ' "$V_ATUAL" "$V_NOVO" "$VOL" > /dev/tty
  read -r resp < /dev/tty || resp=""
  case "$resp" in s|S|sim|SIM) ;; *) log "nada foi trocado (backup mantido em $BK)"; exit 0;; esac
fi
cp -X "$NOVO" "$ATUAL.tmp" 2>/dev/null || cp "$NOVO" "$ATUAL.tmp"
[ "$(sha_de "$ATUAL.tmp")" = "$SHA_NOVO" ] || { rm -f "$ATUAL.tmp"; falha "cópia no cartão não confere (SHA-256); o TS-Brasil antigo continua lá"; }
mv "$ATUAL.tmp" "$ATUAL"; rm -f "$(dirname "$ATUAL")/._gmapsupp.img"; sync
[ "$(sha_de "$ATUAL")" = "$SHA_NOVO" ] || falha "SHA-256 no cartão não confere depois da troca; restaure de $BK"
log "TS-Brasil $V_NOVO instalado e conferido (sha256 $SHA_NOVO). Backup do $V_ATUAL em $BK"
log "Ejete o volume no Finder antes de desconectar o cabo. Depois reinicie o aparelho (desligar e ligar) e confira Configurar > Mapa > Informações do mapa."
