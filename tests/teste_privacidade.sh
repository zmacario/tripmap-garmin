#!/usr/bin/env bash
# Recusa arquivos que nunca podem ir para o Git (os modelos *.example podem, com os campos vazios) (dados pessoais, GPX de terceiros, mapas gerados, arquivos grandes).
# Uso: tests/teste_privacidade.sh            (todos os arquivos versionados)
#      tests/teste_privacidade.sh --staged   (só o que está no índice; usado pelo pre-commit)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [[ "${1:-}" == "--staged" ]]; then
  lista=$(git diff --cached --name-only --diff-filter=ACMR)
else
  lista=$(git ls-files)
fi
falhas=0
while IFS= read -r f; do
  [[ -z "$f" ]] && continue
  case "$f" in
    *.local.env|*.env.local|contatos*|*.gpx|*.GPX|*.img|*.gmap|*.pdf|*.zip|*.pbf|backup/*|*/saida/*|*/output/*|*/gpx-origem/*|*/source-gpx/*|contacts*.env|home*.env)
      echo "BLOQUEADO (tipo proibido): $f"; falhas=$((falhas+1)); continue;;
  esac
  if [[ -f "$f" ]]; then
    tam=$(wc -c < "$f")
    if (( tam > 1048576 )); then echo "BLOQUEADO (acima de 1 MB): $f"; falhas=$((falhas+1)); fi
    if grep -qE '^[[:space:]]*(CASA_LAT|CASA_LON|CASA_CEP|TITULAR_[A-Z_]+|CONTATO[0-9]_[A-Z_]+|HOME_LAT|HOME_LON|HOLDER_[A-Z_]+|CONTACT[0-9]_[A-Z_]+|SRTM_SENHA)=("[^"]|'"'"'[^'"'"']|[^[:space:]"'"'"'])' "$f" \
       && [[ "$f" != tests/* ]]; then
      echo "BLOQUEADO (variável pessoal com valor): $f"; falhas=$((falhas+1))
    fi
  fi
done <<< "$lista"
if (( falhas > 0 )); then echo "teste_privacidade: $falhas problema(s)"; exit 1; fi
echo "teste_privacidade: ok"
