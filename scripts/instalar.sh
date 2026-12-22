#!/usr/bin/env bash
# Instala mapas no GPSMAP 64s (USB em modo armazenamento em massa) ou no microSD, no macOS ou no Linux.
#   scripts/instalar.sh base [--pais XX] [VOLUME]  -> mapa base mais recente do país (padrão br) de base/
#   scripts/instalar.sh trip DIR [VOLUME] -> mapas e GPX de DIR/output/ (ou DIR/saida/); "roteiro" também vale
#   scripts/instalar.sh tsbrasil [--arquivo ZIP] [VOLUME] -> atualiza o TS-Brasil (atualizar_tsbrasil.sh)
# Cada arquivo é conferido por SHA-256 depois da cópia. Só remove do aparelho arquivos que o próprio
# tripmap-garmin instalou (registrados em Garmin/tripmap-garmin.manifest; antes roteiro-garmin.manifest), e só depois da cópia nova conferida.
source "$(dirname "$0")/lib.sh"
tipo="${1:-}"; shift || true
[ "$tipo" = tsbrasil ] && exec "$(dirname "$0")/atualizar_tsbrasil.sh" "$@"
case "$tipo" in
  base) PAIS_B=br; [ "${1:-}" = --pais ] && { PAIS_B=$(printf '%s' "${2:-}" | tr 'A-Z' 'a-z'); shift 2; }
        arqs=("$(base_mais_recente "$PAIS_B")")
        # cada país tem a sua base no aparelho: a do Peru não tira a do Brasil (o manifesto separa por tipo)
        [ "$PAIS_B" = br ] || tipo="base-$PAIS_B" ;;
  roteiro|trip) tipo=roteiro; dir="${1:-}"; shift || true; S="$(trip_py output "$dir")"
           [ -d "$S" ] || falha "$(msg sh.no_output dir="$dir")"
           arqs=(); for f in "$S"/*.img "$S"/*.gpx; do [ -e "$f" ] && arqs+=("$f"); done ;;
  *) falha "$(msg sh.usage_install)";;
esac
[ -n "${arqs[0]:-}" ] && [ -e "${arqs[0]}" ] || falha "$(msg sh.nothing_to_install kind="$tipo")"

dest="${1:-}"
if [ -z "$dest" ]; then
  # Volumes montados com Garmin/ (macOS: /Volumes; Linux: /media/$USER, /run/media/$USER, /media, /mnt)
  achados=(); while IFS= read -r v; do [ -n "$v" ] && achados+=("$v"); done < <(plat_garmin_volumes)
  if [ ${#achados[@]} -eq 0 ]; then
    # Garmin no USB sem volume: modelo com MTP (66/67, Fenix...) ou volume ainda não montado
    plat_garmin_usb && falha "$(msg sh.device_usb_only)"
    falha "$(msg sh.no_device)"
  fi
  [ ${#achados[@]} -gt 1 ] && falha "$(msg sh.many_devices vols="${achados[*]}")"
  dest="${achados[0]}"
fi
G="$dest/Garmin"; [ -d "$G" ] || falha "$(msg sh.missing path="$G")"
M="$G/tripmap-garmin.manifest"
# nome antigo do manifesto (versões que se chamavam roteiro-garmin): passa a valer com o nome novo
[ -f "$G/roteiro-garmin.manifest" ] && [ ! -f "$M" ] && mv "$G/roteiro-garmin.manifest" "$M"
touch "$M"

precisa=$(du -ck "${arqs[@]}" | tail -1 | cut -f1); livre=$(plat_free_kb "$dest")
[ "$livre" -gt "$precisa" ] || falha "$(msg sh.no_space dest="$dest" need="$precisa" free="$livre")"

novos=()
for f in "${arqs[@]}"; do
  b=$(basename "$f")
  case "$b" in *.gpx) mkdir -p "$G/GPX"; alvo="$G/GPX/$b"; rel="GPX/$b";; *) alvo="$G/$b"; rel="$b";; esac
  plat_copy "$f" "$alvo.tmp"
  [ "$(sha_de "$f")" = "$(sha_de "$alvo.tmp")" ] || { rm -f "$alvo.tmp"; falha "$(msg sh.copy_mismatch file="$b")"; }
  mv "$alvo.tmp" "$alvo"; novos+=("$tipo $rel"); log "OK $rel"
done

# Remove só os arquivos antigos do mesmo tipo que nós mesmos instalamos
antigos=$(grep "^$tipo " "$M" || true)
printf '%s\n' "${novos[@]}" > "$M.novos"
while read -r t rel; do
  [ -n "$rel" ] || continue
  grep -qx "$t $rel" "$M.novos" && continue
  [ -f "$G/$rel" ] && { rm -f "$G/$rel"; log "$(msg sh.removed file="$rel")"; }
done <<< "$antigos"
{ grep -v "^$tipo " "$M" || true; cat "$M.novos"; } > "$M.tmp" && mv "$M.tmp" "$M"; rm -f "$M.novos"

# Remove só os arquivos ocultos "._" que o macOS possa ter criado para os NOSSOS arquivos (no Linux, nada)
rels=(tripmap-garmin.manifest roteiro-garmin.manifest); for n in "${novos[@]}"; do rels+=("${n#* }"); done
plat_device_cleanup "$G" "${rels[@]}"
sync
nomes="'$NOME_MAPA Base'"
if [ "${tipo%%-*}" = base ] && [ -f "${arqs[0]%.img}.txt" ]; then   # nome gravado ao lado da base (ex.: "Tripmap Base Peru")
  n_=$(sed -n 's/^nome_no_aparelho: *//p' "${arqs[0]%.img}.txt" | head -1 || true); [ -n "$n_" ] && nomes="'$n_'"
fi
if [ "$tipo" = roteiro ] && [ -f "$S/relatorio.txt" ]; then
  nomes=$(sed -n "s/^nome_no_aparelho: *//p" "$S/relatorio.txt" | sed "s/.*/'&'/" | paste -sd, - | sed 's/,/ e /g')
fi
log "$(msg sh.installed dest="$dest" maps="${nomes:-$(msg sh.the_trip_maps)}")"
log "$(msg "$(plat_eject_key)")"
