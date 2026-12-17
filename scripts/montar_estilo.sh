#!/usr/bin/env bash
# Monta work/estilos/base = estilo "default" do próprio mkgmap + regras Brasil Vida.
# Assim as regras do default (endereços, acessos, roteamento) continuam valendo e as nossas têm prioridade.
source "$(dirname "$0")/lib.sh"
D="$WORK/estilos"; rm -rf "${D:?}"; mkdir -p "$D/tmp"
( cd "$D/tmp" && unzip -q -o "$MKGMAP" 'styles/default/*' )
mv "$D/tmp/styles/default" "$D/base"; rm -rf "${D:?}/tmp"
cp "$ROOT/style/base/info" "$ROOT/style/base/version" "$D/base/"
grep -q "^include 'inc/name';" "$D/base/points" || { echo "estilo default mudou: não achei include 'inc/name'" >&2; exit 1; }
awk -v pre="$ROOT/style/base/points.pre" '{print} /^include .inc\/name.;/{while((getline l < pre)>0) print l}' \
  "$D/base/points" > "$D/base/points.new" && mv "$D/base/points.new" "$D/base/points"
cat "$ROOT/style/base/lines.pre" "$D/base/lines" > "$D/base/lines.new" && mv "$D/base/lines.new" "$D/base/lines"
# Trilhas visíveis com menos zoom (default: 23)
sed -i.bak -E 's/^(highway=path \[0x16 road_class=0 road_speed=0) resolution 23\]/\1 resolution 21]/;
               s/^(highway=footway .*\[0x16 road_class=0 road_speed=0) resolution 23/\1 resolution 22/;
               s/^(highway=track \[0x0a road_class=0 road_speed=1) resolution 22\]/\1 resolution 20]/' "$D/base/lines"
rm -f "$D/base/lines.bak"
cp -r "$ROOT/style/curvas" "$D/curvas"
echo "$D"
