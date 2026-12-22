#!/usr/bin/env bash
# Instala mapas no GPSMAP 64s (USB em modo armazenamento em massa) ou no microSD.
#   scripts/instalar.sh base [--pais XX] [VOLUME]  -> mapa base mais recente do país (padrão br) de base/
#   scripts/instalar.sh roteiro DIR_ROTEIRO [VOLUME] -> mapas e GPX de roteiros/DIR/saida/
#   scripts/instalar.sh tsbrasil [--arquivo ZIP] [VOLUME] -> atualiza o TS-Brasil (atualizar_tsbrasil.sh)
# Cada arquivo é conferido por SHA-256 depois da cópia. Só remove do aparelho arquivos que o próprio
# roteiro-garmin instalou (registrados em Garmin/roteiro-garmin.manifest), e só depois da cópia nova conferida.
source "$(dirname "$0")/lib.sh"
tipo="${1:-}"; shift || true
[ "$tipo" = tsbrasil ] && exec "$(dirname "$0")/atualizar_tsbrasil.sh" "$@"
case "$tipo" in
  base) PAIS_B=br; [ "${1:-}" = --pais ] && { PAIS_B=$(printf '%s' "${2:-}" | tr 'A-Z' 'a-z'); shift 2; }
        arqs=("$(base_mais_recente "$PAIS_B")")
        # cada país tem a sua base no aparelho: a do Peru não tira a do Brasil (o manifesto separa por tipo)
        [ "$PAIS_B" = br ] || tipo="base-$PAIS_B" ;;
  roteiro) dir="${1:-}"; shift || true; [ -d "$dir/saida" ] || falha "roteiro sem saida/: $dir"
           arqs=(); for f in "$dir"/saida/*.img "$dir"/saida/*.gpx; do [ -e "$f" ] && arqs+=("$f"); done ;;
  *) falha "uso: instalar.sh base|roteiro|tsbrasil [DIR_ROTEIRO] [VOLUME]";;
esac
[ -n "${arqs[0]:-}" ] && [ -e "${arqs[0]}" ] || falha "nada para instalar ($tipo)"

dest="${1:-}"
if [ -z "$dest" ]; then
  achados=(); for v in /Volumes/*; do [ -d "$v/Garmin" ] && achados+=("$v"); done
  [ ${#achados[@]} -eq 0 ] && falha "aparelho não encontrado: conecte o 64s por USB (armazenamento em massa)"
  [ ${#achados[@]} -gt 1 ] && falha "vários volumes com Garmin/ (${achados[*]}); passe um como último argumento"
  dest="${achados[0]}"
fi
G="$dest/Garmin"; [ -d "$G" ] || falha "$G não existe"
M="$G/roteiro-garmin.manifest"; touch "$M"

precisa=$(du -ck "${arqs[@]}" | tail -1 | cut -f1); livre=$(df -k "$dest" | tail -1 | awk '{print $4}')
[ "$livre" -gt "$precisa" ] || falha "espaço insuficiente em $dest (precisa ${precisa} KB, livre ${livre} KB)"

novos=()
for f in "${arqs[@]}"; do
  b=$(basename "$f")
  case "$b" in *.gpx) mkdir -p "$G/GPX"; alvo="$G/GPX/$b"; rel="GPX/$b";; *) alvo="$G/$b"; rel="$b";; esac
  cp -X "$f" "$alvo.tmp" 2>/dev/null || cp "$f" "$alvo.tmp"
  [ "$(sha_de "$f")" = "$(sha_de "$alvo.tmp")" ] || { rm -f "$alvo.tmp"; falha "cópia de $b não confere (SHA-256); nada foi trocado"; }
  mv "$alvo.tmp" "$alvo"; novos+=("$tipo $rel"); log "OK $rel"
done

# Remove só os arquivos antigos do mesmo tipo que nós mesmos instalamos
antigos=$(grep "^$tipo " "$M" || true)
printf '%s\n' "${novos[@]}" > "$M.novos"
while read -r t rel; do
  [ -n "$rel" ] || continue
  grep -qx "$t $rel" "$M.novos" && continue
  [ -f "$G/$rel" ] && { rm -f "$G/$rel"; log "removido do aparelho (versão anterior): $rel"; }
done <<< "$antigos"
{ grep -v "^$tipo " "$M" || true; cat "$M.novos"; } > "$M.tmp" && mv "$M.tmp" "$M"; rm -f "$M.novos"

# Remove só os arquivos ocultos "._" que o macOS possa ter criado para os NOSSOS arquivos
for n in "${novos[@]}"; do rel="${n#* }"; d=$(dirname "$G/$rel"); b=$(basename "$rel"); rm -f "$d/._$b"; done
rm -f "$G/._roteiro-garmin.manifest"
sync
nomes="'$NOME_MAPA Base'"
if [ "${tipo%%-*}" = base ] && [ -f "${arqs[0]%.img}.txt" ]; then   # nome gravado ao lado da base (ex.: "Tripmap Base Peru")
  n_=$(sed -n 's/^nome_no_aparelho: *//p' "${arqs[0]%.img}.txt" | head -1 || true); [ -n "$n_" ] && nomes="'$n_'"
fi
if [ "$tipo" = roteiro ] && [ -f "$dir/saida/relatorio.txt" ]; then
  nomes=$(sed -n "s/^nome_no_aparelho: *//p" "$dir/saida/relatorio.txt" | sed "s/.*/'&'/" | paste -sd, - | sed 's/,/ e /g')
fi
log "Instalado em $dest. No aparelho: Configurar > Mapa > Informações do mapa > ative ${nomes:-os mapas do roteiro}."
log "Ejete o volume no Finder antes de desconectar o cabo. Depois reinicie o aparelho (desligar e ligar) e confira Configurar > Mapa > Informações do mapa."
