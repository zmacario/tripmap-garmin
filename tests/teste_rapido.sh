#!/usr/bin/env bash
# Teste de fumaça, sem internet: monta o estilo, gera um mapa base e um roteiro (com curvas de nível
# de um relevo sintético) a partir de uma amostra, e confere a instalação num "aparelho" falso. Uso: tests/teste_rapido.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/platform.sh"
T="$ROOT/work/teste"; rm -rf "${T:?}"; mkdir -p "$T/aparelho/Garmin"
# Pasta de trabalho própria: nunca sobrescreve work/base, work/estilos nem work/roteiros reais
export WORK="$T/work"
# Nunca a casa nem os contatos reais (casa.local.env, contatos.local.env): cada geração abaixo passa os fictícios
export CASA="$T/sem-casa.env" CONTATOS="$T/sem-contatos.env"
# O teste usa pasta própria e nunca toca no mapa base real em base/
export BASE_DIR="$T/base"
# Índice fictício da Geofabrik: a escolha da região roda de verdade, sem internet
export INDICE_GEOFABRIK="$ROOT/tests/indice-teste.json"
# As conferências abaixo procuram textos em português; a ficha em inglês e em espanhol é conferida no fim
export TRIPMAP_LANG=pt-BR
antes=$(cd "$ROOT/base" && cksum brasil-base_*.img 2>/dev/null || true)
export PATH="$PATH:$ROOT/tools/macos/bin"   # Mac sem osmium próprio
osmium sort --overwrite -o "$T/amostra.osm.pbf" "$ROOT/tests/amostra.osm"
PY="${PY:-$ROOT/tools/venv/bin/python3}"; [ -x "$PY" ] || PY=python3
"$PY" "$ROOT/tests/teste_pontos.py"
"$PY" -I "$ROOT/tests/teste_saude.py"
"$PY" -I "$ROOT/tests/teste_regiao.py"
"$PY" -I "$ROOT/tests/teste_relevo.py" > /dev/null
"$PY" -I "$ROOT/tests/teste_rede.py"
"$PY" -I "$ROOT/tests/teste_acesso.py"
"$PY" -I "$ROOT/tests/teste_saidas.py"
"$PY" -I "$ROOT/tests/teste_saude_oficial.py"
"$PY" -I "$ROOT/tests/teste_areas.py"
"$PY" -I "$ROOT/tests/teste_saude_longe.py"
"$PY" -I "$ROOT/tests/teste_fronteira.py"
"$PY" -I "$ROOT/tests/teste_fontes.py"
"$PY" -I "$ROOT/tests/teste_links.py"
"$PY" -I "$ROOT/tests/teste_idiomas.py"
"$PY" -I "$ROOT/tests/teste_ficha.py"
"$ROOT/tests/teste_plataforma.sh"
"$ROOT/tests/teste_instalado.sh"
"$ROOT/tests/teste_osm_datas.sh"
# --lang em qualquer posição vale só nesta execução, acima do idioma das configurações
[ "$("$ROOT/bin/tripmap" --lang es lang)" = es ] && [ "$("$ROOT/bin/tripmap" lang --lang=en)" = en ] \
  || { echo "FALHA: bin/tripmap --lang"; exit 1; }
"$ROOT/tests/teste_privacidade.sh"
"$ROOT/scripts/gerar_base.sh" --entrada "$T/amostra.osm.pbf" --sem-cnes
img=$(ls -1 "$BASE_DIR"/brasil-base_*.img | tail -1)
test -s "$img"
grep -q "^blocos: [1-9]" "${img%.img}.txt"
# Base transparente (não esconde o TS-Brasil do cartão) e acima dele na pilha (prioridade 26 > 25)
"$PY" -I "$ROOT/scripts/info_img.py" --json "$img" | "$PY" -I -c '
import json, sys
r = json.load(sys.stdin)[0]
assert r["transparencia"] and set(r["transparencia"]) == {"transparente"}, ("base opaco", r)
assert set(r["prioridade"]) == {"26"}, ("prioridade do base", r)' || { echo "FALHA: mapa base não é transparente"; exit 1; }
# A rua residencial não deve entrar no mapa base; a estrada principal sim
osmium tags-count "$WORK/base/br/entrada.osm.pbf" highway=residential | grep -q . && { echo "FALHA: rua residencial na base"; exit 1; }
osmium tags-count "$WORK/base/br/entrada.osm.pbf" highway=primary | grep -q . || { echo "FALHA: estrada principal ausente"; exit 1; }
# Regras Brasil Vida inseridas no estilo
grep -q "Brasil Vida" "$WORK/estilos/base/points"
grep -q "resolution 21]" "$WORK/estilos/base/lines"
# Instalação: duas vezes seguidas, a segunda substitui a primeira sem deixar sobra
# e sem mexer em arquivos de terceiros (mapas e "._" que já estavam no aparelho)
echo terceiro > "$T/aparelho/Garmin/mapa_de_terceiro.img"
echo terceiro > "$T/aparelho/Garmin/._mapa_de_terceiro.img"
# manifesto com o nome antigo (versões roteiro-garmin): o instalador passa a usá-lo com o nome novo
printf '%s\n' "base brasil-base_2000-01.img" > "$T/aparelho/Garmin/roteiro-garmin.manifest"
"$ROOT/scripts/instalar.sh" base "$T/aparelho"
"$ROOT/scripts/instalar.sh" base "$T/aparelho"
[ "$(ls "$T/aparelho/Garmin"/brasil-base_*.img | wc -l | tr -d ' ')" = 1 ] || { echo "FALHA: sobra de mapas no aparelho"; exit 1; }
for f in mapa_de_terceiro.img ._mapa_de_terceiro.img; do
  [ -f "$T/aparelho/Garmin/$f" ] || { echo "FALHA: instalador mexeu em arquivo de terceiro"; exit 1; }
done
grep -q "^base brasil-base_" "$T/aparelho/Garmin/tripmap-garmin.manifest"
[ ! -e "$T/aparelho/Garmin/roteiro-garmin.manifest" ] || { echo "FALHA: manifesto antigo não foi renomeado"; exit 1; }
# Idade do mapa base: base nova não avisa; base com mtime antigo (sem data no .txt) avisa
( source "$ROOT/scripts/lib.sh"; aviso_base ) 2>&1 | grep -q "AVISO: mapa base" && { echo "FALHA: aviso de base com base nova"; exit 1; }
mkdir -p "$T/base_velha"; echo x > "$T/base_velha/brasil-base_2020-01.img"; touch -t 202001010000 "$T/base_velha/brasil-base_2020-01.img"
( BASE_DIR="$T/base_velha"; source "$ROOT/scripts/lib.sh"; aviso_base ) 2>&1 | grep -q "AVISO: mapa base com [0-9]* dias (limite 90)" \
  || { echo "FALHA: sem aviso de mapa base antigo"; exit 1; }
# ---- Roteiro (fase 3): traçado do OSM, polígono, mapa, curvas sintéticas, GPX e instalação ----
# Nomes antigos (roteiros/, roteiro.yaml, saida/ já existente, como num roteiro gerado antes da troca de nomes)
R="$T/roteiros/2026-01-01_morro-teste"; mkdir -p "$R/saida"; cp "$ROOT/tests/roteiro-teste/roteiro.yaml" "$R/"
mkdir -p "$T/hgt/VIEW3"; "$PY" "$ROOT/tests/gerar_hgt_sintetico.py" "$T/hgt/VIEW3/S23W044.hgt" -23 -44
# Contatos fictícios: o teste nunca lê o contatos.local.env real
printf '%s\n' 'TITULAR_NOME="Titular Ficticio Teste"' 'CONTATO1_NOME="Contato Ficticio Teste"' \
  'CONTATO1_RELACAO="teste"' 'CONTATO1_TELEFONE="+55 00 00000-0000"' > "$T/contatos.env"
# Casa fictícia para a ida e volta: o teste nunca lê o casa.local.env real
printf '%s\n' 'CASA_LAT=-22.44891' 'CASA_LON=-42.99487' > "$T/casa.env"
# Sem internet: nada de consulta individual ao CNES; parque fictício no lugar de regions/br/dados/parques.yaml
export CNES_DETALHE=0 PARQUES="$ROOT/tests/parques-teste.yaml"
# Contorno fictício do Brasil (no formato do Natural Earth): fronteira.py não vai à rede
mkdir -p "$T/fronteiras"
printf '%s\n' '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"ISO_A2":"BR","ISO_A2_EH":"BR","NAME":"Brasil teste"},"geometry":{"type":"Polygon","coordinates":[[[-74,-34],[-34,-34],[-34,6],[-74,6],[-74,-34]]]}}]}' \
  > "$T/fronteiras/ne_10m_admin_0_countries.geojson"
export FRONTEIRAS_CACHE="$T/fronteiras"
CASA="$T/casa.env" CONTATOS="$T/contatos.env" HGT_DIR="$T/hgt" DEM_FONTES=view3 "$ROOT/scripts/gerar_roteiro.sh" "$R" --entrada "$T/amostra.osm.pbf" --sem-cnes 2>&1 | tee "$T/roteiro.log"
[ "${PIPESTATUS[0]}" = 0 ] || { echo "FALHA: gerar_roteiro.sh"; exit 1; }
# Busca: acha a relação de rota e não repete áreas
ENTRADA="$T/amostra.osm.pbf" "$ROOT/scripts/procurar.sh" "teste" -22.47 -43.03 10 > "$T/procura.txt"
grep -q "relation/30" "$T/procura.txt" || { echo "FALHA: busca não lista a relação de rota"; exit 1; }
for f in morro-teste_mapa.img morro-teste_curvas.img morro-teste_rota.gpx relatorio.txt; do
  [ -s "$R/saida/$f" ] || { echo "FALHA: roteiro sem $f"; exit 1; }
done
grep -q "tracado_origem: osm" "$R/saida/relatorio.txt" || { echo "FALHA: traçado não veio da trilha do OSM"; exit 1; }
# O relatório sempre diz quantas fontes falharam (o teste não usa fontes oficiais de saúde nem de áreas)
grep -q "^fontes_com_falha: [0-9]" "$R/saida/relatorio.txt" || { echo "FALHA: relatório sem a contagem de fontes com falha"; exit 1; }
# Aviso de responsabilidade e bloco "Fontes e datas"; a amostra não tem data, e isso tem de estar escrito
for s in "Você é o responsável pela sua segurança" "Fontes e datas:" "osm: Data dos dados não informada" \
         "Mapa: OpenStreetMap (amostra.osm.pbf). Data dos dados não informada, baixado em" \
         "Números de emergência: Anatel" "Relevo: Viewfinder Panoramas 3" "Contorno dos países: Natural Earth" \
         "Áreas protegidas: Parque Estadual Fictício de Teste"; do
  grep -qF "$s" "$R/saida/relatorio.txt" || { echo "FALHA: relatório sem '$s'"; exit 1; }
done
grep -q "^relevo_fontes: view3" "$R/saida/relatorio.txt" || { echo "FALHA: relatório sem as fontes do relevo"; exit 1; }
grep -q "^fontes_com_falha: 0$" "$R/saida/relatorio.txt" || { echo "FALHA: o teste registrou fonte com falha (foi à rede?)"; grep -A6 "^ATENÇÃO" "$R/saida/relatorio.txt"; exit 1; }
for p in "AGUA Nascente Teste" "PORT Portaria Teste" "ESTAC Estacionamento Teste" "PS Pronto Socorro Teste" "CUME Morro Teste"; do
  grep -q "<name>$p</name>" "$R/saida/morro-teste_rota.gpx" || { echo "FALHA: GPX sem '$p'"; exit 1; }
done
# Parque cadastrado: portaria dentro da área entra como PORT (com horário); a de fora não
grep -q "OpenStreetMap contributors" "$R/saida/morro-teste_rota.gpx" || { echo "FALHA: GPX sem atribuição do OSM"; exit 1; }
grep -q "<name>PORT Portaria Ficticia Teste</name>" "$R/saida/morro-teste_rota.gpx" || { echo "FALHA: portaria do parques.yaml fora do GPX"; exit 1; }
grep -q "horário: 8h-16h" "$R/saida/morro-teste_rota.gpx" || { echo "FALHA: portaria sem horário"; exit 1; }
grep -q "Portaria Longe" "$R/saida/morro-teste_rota.gpx" && { echo "FALHA: portaria de fora da área no GPX"; exit 1; }
grep -q '"Parque Estadual Fictício de Teste"' "$WORK/trips/2026-01-01_morro-teste/parques.json" || { echo "FALHA: parques.json"; exit 1; }
grep -q "nenhum ponto de 'portaria'" "$T/roteiro.log" && { echo "FALHA: aviso de portaria com parque cadastrado"; exit 1; }
# Abrigos: curado entra; o do OSM no mesmo lugar sai; outro do OSM entra "não verificado"; pousada nunca
G_="$R/saida/morro-teste_rota.gpx"
grep -q "<name>ABRIGO Abrigo Curado Teste</name>" "$G_" || { echo "FALHA: abrigo curado fora do GPX"; exit 1; }
grep -q "<name>ABRIGO Abrigo Teste</name>" "$G_" && { echo "FALHA: abrigo do OSM duplicando o curado"; exit 1; }
grep -A2 "<name>ABRIGO Refugio Teste</name>" "$G_" | grep -q "não verificado" || { echo "FALHA: abrigo do OSM sem 'não verificado'"; exit 1; }
grep -qi "Pousada" "$G_" && { echo "FALHA: pousada entrou como abrigo"; exit 1; }
grep -q "pontos_abrigo_curados: 1" "$WORK/trips/2026-01-01_morro-teste/pontos.txt" || { echo "FALHA: contagem de curados"; exit 1; }
grep -q "relação 30" "$T/roteiro.log" || { echo "FALHA: relação de rota não usada no traçado"; exit 1; }
grep -q "<trkpt" "$R/saida/morro-teste_rota.gpx" || { echo "FALHA: GPX sem trilha"; exit 1; }
# Ficha de emergência: PDF válido, só para o dono, e sem dados pessoais no log
F="$R/saida/morro-teste_ficha.pdf"
[ "$(head -c 4 "$F" 2>/dev/null)" = "%PDF" ] || { echo "FALHA: ficha PDF ausente ou inválida"; exit 1; }
[ "$(plat_mode "$F")" = 600 ] || { echo "FALHA: ficha sem chmod 600"; exit 1; }
grep -q "Ficticio" "$T/roteiro.log" && { echo "FALHA: dado de contato apareceu no log"; exit 1; }
# Declinação magnética (WMM2025) na área da amostra, no RJ: entre −26° e −20°
"$PY" -I -c "import sys; sys.path.insert(0, sys.argv[1]); from ficha import declinacao; d = declinacao(-22.47, -43.03)
assert d and -26 < d[0] < -20 and d[2] == 'WMM-2025', d" "$ROOT/scripts" || { echo "FALHA: declinação magnética fora do esperado"; exit 1; }
grep -q "1 contato com telefone" "$T/roteiro.log" || { echo "FALHA: ficha não leu os contatos fictícios"; exit 1; }
# Ida e volta: trajeto pelas vias sintéticas, CASA, posto da estrada; coordenadas da casa fora do log
IV="$R/saida/morro-teste_ida_volta.gpx"
[ -s "$IV" ] || { echo "FALHA: sem GPX de ida e volta"; exit 1; }
grep -q "<trkpt" "$IV" || { echo "FALHA: ida e volta sem trajeto"; exit 1; }
grep -q "<name>CASA</name>" "$IV" || { echo "FALHA: ida e volta sem waypoint CASA"; exit 1; }
grep -q "<name>POSTO Posto Teste</name>" "$IV" || { echo "FALHA: ida e volta sem o posto da estrada"; exit 1; }
grep -q "ÚLTIMO POSTO antes do fim do asfalto" "$IV" || { echo "FALHA: ida e volta sem o último posto antes da terra"; exit 1; }
grep -q "^base_idade_dias: 0" "$R/saida/relatorio.txt" || { echo "FALHA: relatório sem a idade do mapa base"; exit 1; }
grep -q "^ida_volta_km: " "$R/saida/relatorio.txt" || { echo "FALHA: relatório sem a ida e volta"; exit 1; }
# A ficha manda ativar no aparelho os mesmos nomes que estão nos .img (no idioma do usuário)
nomes_img=$(sed -n 's/^nome_no_aparelho: //p' "$R/saida/relatorio.txt" | sort | tr '\n' ';')
nomes_ficha=$(sed -nE 's/^(roteiro|curvas)_mapa: //p' "$WORK/trips/$(basename "$R")/mapas.txt" | sort | tr '\n' ';')
[ -n "$nomes_img" ] && [ "$nomes_img" = "$nomes_ficha" ] || { echo "FALHA: ficha com nomes do aparelho diferentes dos mapas ($nomes_ficha / $nomes_img)"; exit 1; }
grep -qE "44891|99487" "$T/roteiro.log" "$R/saida/relatorio.txt" && { echo "FALHA: coordenadas da casa no log"; exit 1; }
"$ROOT/scripts/instalar.sh" roteiro "$R" "$T/aparelho"
[ -f "$T/aparelho/Garmin/GPX/morro-teste_ida_volta.gpx" ] || { echo "FALHA: instalação sem a ida e volta"; exit 1; }
[ -f "$T/aparelho/Garmin/morro-teste_curvas.img" ] && [ -f "$T/aparelho/Garmin/GPX/morro-teste_rota.gpx" ] || { echo "FALHA: instalação do roteiro"; exit 1; }
# Roteiro sem trilha (viagem de carro): área em volta do destino, GPX sem trilha, ida e volta até o destino, ficha
# Nomes novos: trips/, trip.yaml com campos em inglês, output/, HOME_LAT/HOME_LON e HOLDER_*/CONTACT1_*
RC="$T/trips/2026-01-03_vila-teste"; mkdir -p "$RC"; cp "$ROOT/tests/trip-car/trip.yaml" "$RC/"
printf '%s\n' 'HOME_LAT=-22.44891' 'HOME_LON=-42.99487' > "$T/home.env"
printf '%s\n' 'HOLDER_NAME="Titular Ficticio Teste"' 'CONTACT1_NAME="Contato Ficticio Teste"' \
  'CONTACT1_RELATION="teste"' 'CONTACT1_PHONE="+55 00 00000-0000"' > "$T/contacts.env"
CASA="$T/home.env" CONTATOS="$T/contacts.env" HGT_DIR="$T/hgt" DEM_FONTES=view3 "$ROOT/scripts/gerar_roteiro.sh" "$RC" --entrada "$T/amostra.osm.pbf" --sem-cnes > "$T/carro.log" 2>&1 \
  || { tail -20 "$T/carro.log"; echo "FALHA: roteiro de carro"; exit 1; }
grep -q "tracado_origem: sem-trilha" "$RC/output/relatorio.txt" || { echo "FALHA: roteiro de carro com traçado"; exit 1; }
grep -q "<trk>" "$RC/output/vila-teste_rota.gpx" && { echo "FALHA: GPX do roteiro de carro com trilha"; exit 1; }
grep -q "<name>DESTINO Vila Teste</name>" "$RC/output/vila-teste_ida_volta.gpx" || { echo "FALHA: ida e volta sem o DESTINO"; exit 1; }
[ "$(head -c 4 "$RC/output/vila-teste_ficha.pdf")" = "%PDF" ] || { echo "FALHA: ficha do roteiro de carro"; exit 1; }
grep -qE "Ficticio|44891|99487" "$T/carro.log" && { echo "FALHA: dado pessoal no log do roteiro de carro"; exit 1; }
grep -q "1 contato com telefone" "$T/carro.log" || { echo "FALHA: ficha não leu CONTACT1_* (nomes em inglês)"; exit 1; }
grep -q "^ida_volta_km: " "$RC/output/relatorio.txt" || { echo "FALHA: ida e volta sem HOME_LAT/HOME_LON"; exit 1; }
[ ! -e "$RC/saida" ] || { echo "FALHA: roteiro novo gravou em saida/"; exit 1; }
# Nomes e famílias por roteiro no aparelho
grep -q "nome_no_aparelho: Morro Teste - Roteiro" "$R/saida/relatorio.txt" || { echo "FALHA: nome do roteiro no mapa"; exit 1; }
grep -q "nome_no_aparelho: Morro Teste - Curvas" "$R/saida/relatorio.txt" || { echo "FALHA: nome das curvas no mapa"; exit 1; }
grep -qE "familia: (6321|6322)$" "$R/saida/relatorio.txt" && { echo "FALHA: roteiro com a família antiga"; exit 1; }
# Travessia (fim longe do início), traçada pela rede de trilhas: ida até o início, volta do fim, rotas de fuga
RT_="$T/roteiros/2026-01-04_travessia-teste"; mkdir -p "$RT_"; cp "$ROOT/tests/roteiro-travessia/roteiro.yaml" "$RT_/"
CASA="$T/casa.env" CONTATOS="$T/contatos.env" HGT_DIR="$T/hgt" DEM_FONTES=view3 "$ROOT/scripts/gerar_roteiro.sh" "$RT_" --entrada "$T/amostra.osm.pbf" --sem-cnes > "$T/travessia.log" 2>&1 \
  || { tail -20 "$T/travessia.log"; echo "FALHA: travessia"; exit 1; }
grep -q "tracado_origem: osm-rede" "$RT_/output/relatorio.txt" || { echo "FALHA: travessia sem traçado pela rede"; exit 1; }
IVT="$RT_/output/travessia-teste_ida_volta.gpx"
[ "$(grep -c "<trk>" "$IVT")" = 2 ] || { echo "FALHA: travessia sem ida e volta separadas"; exit 1; }
grep -q "<name>VOLTA Fim Teste &gt; Casa</name>" "$IVT" || { echo "FALHA: travessia sem a VOLTA do fim"; exit 1; }
grep -q "<name>FIM Fim Teste</name>" "$IVT" || { echo "FALHA: travessia sem o FIM"; exit 1; }
grep -q "volta_km:" "$RT_/output/relatorio.txt" || { echo "FALHA: relatório sem a volta"; exit 1; }
grep -q "<name>SAIDA km" "$RT_/output/travessia-teste_rota.gpx" || { echo "FALHA: travessia sem rota de fuga"; exit 1; }
[ "$(head -c 4 "$RT_/output/travessia-teste_ficha.pdf")" = "%PDF" ] || { echo "FALHA: ficha da travessia"; exit 1; }
grep -qE "Ficticio|44891|99487" "$T/travessia.log" && { echo "FALHA: dado pessoal no log da travessia"; exit 1; }
# bin/tripmap access: só responde até onde o carro chega; não apaga o que já foi gerado nem mostra a casa
CASA="$T/casa.env" "$ROOT/bin/tripmap" access "$RT_" --input "$T/amostra.osm.pbf" > "$T/acesso.log" 2>&1 \
  || { tail -20 "$T/acesso.log"; echo "FALHA: tripmap access"; exit 1; }
grep -q "De carro até Portaria Teste" "$T/acesso.log" && grep -q "Volta de carro a partir de Fim Teste" "$T/acesso.log" \
  && grep -q "car_stop" "$T/acesso.log" || { cat "$T/acesso.log"; echo "FALHA: resposta do tripmap access"; exit 1; }
[ -s "$RT_/output/travessia-teste_mapa.img" ] || { echo "FALHA: tripmap access apagou o roteiro gerado"; exit 1; }
grep -qE "44891|99487" "$T/acesso.log" && { echo "FALHA: coordenadas da casa no tripmap access"; exit 1; }
# Região e pacote regional no relatório; roteiro com pontos no mar para com mensagem clara
grep -q "^regioes: brazil/sudeste" "$R/saida/relatorio.txt" && grep -q "^pacote: br" "$R/saida/relatorio.txt" \
  || { echo "FALHA: relatório sem região/pacote"; exit 1; }
RM="$T/roteiros/2026-01-05_mar"; mkdir -p "$RM"
printf '%s\n' 'nome: Mar' 'nome_curto: mar' 'tipo: trekking' 'pontos:' '  - {nome: Alto mar, lat: -30.0, lon: -20.0}' > "$RM/roteiro.yaml"
if "$ROOT/scripts/gerar_roteiro.sh" "$RM" --entrada "$T/amostra.osm.pbf" --sem-cnes --sem-curvas --sem-ida-volta > "$T/mar.log" 2>&1; then
  echo "FALHA: roteiro no mar deveria falhar"; exit 1; fi
grep -q "nenhum extrato da Geofabrik cobre" "$T/mar.log" || { echo "FALHA: mensagem do roteiro no mar"; cat "$T/mar.log"; exit 1; }
# Outro roteiro substitui o anterior no aparelho; o mapa base fica
R2="$T/roteiros/2026-01-02_outro"; mkdir -p "$R2/saida"; cp "$R/saida/morro-teste_mapa.img" "$R2/saida/outro_mapa.img"
"$ROOT/scripts/instalar.sh" roteiro "$R2" "$T/aparelho"
[ ! -e "$T/aparelho/Garmin/morro-teste_mapa.img" ] && [ ! -e "$T/aparelho/Garmin/GPX/morro-teste_rota.gpx" ] && [ ! -e "$T/aparelho/Garmin/GPX/morro-teste_ida_volta.gpx" ] || { echo "FALHA: roteiro anterior ficou no aparelho"; exit 1; }
ls "$T/aparelho/Garmin"/brasil-base_*.img >/dev/null || { echo "FALHA: mapa base sumiu"; exit 1; }
[ -f "$T/aparelho/Garmin/mapa_de_terceiro.img" ] || { echo "FALHA: arquivo de terceiro sumiu"; exit 1; }

depois=$(cd "$ROOT/base" && cksum brasil-base_*.img 2>/dev/null || true)
[ "$antes" = "$depois" ] || { echo "FALHA: o teste alterou o mapa base real em base/"; exit 1; }
"$ROOT/tests/teste_tsbrasil.sh"
# Ficha nos outros idiomas, gerada de novo sozinha sobre o roteiro já pronto (sem as variáveis da geração):
# sai inteira e repete a parte de emergência no idioma do pacote (br: português)
for L_ in en es; do
  TRIPMAP_LANG=$L_ MPLCONFIGDIR="$T/mpl" "$PY" -I "$ROOT/scripts/ficha.py" "$R" "$WORK/trips/2026-01-01_morro-teste" "$T/hgt" "$T/contatos.env" \
    > "$T/ficha_$L_.log" 2>&1 || { cat "$T/ficha_$L_.log"; echo "FALHA: ficha em $L_"; exit 1; }
  [ "$(head -c 4 "$F")" = "%PDF" ] || { echo "FALHA: ficha em $L_ inválida"; exit 1; }
done
grep -q "1 contact with a phone number" "$T/ficha_en.log" || { echo "FALHA: mensagem da ficha em inglês"; cat "$T/ficha_en.log"; exit 1; }
grep -q "1 contacto con teléfono" "$T/ficha_es.log" || { echo "FALHA: mensagem da ficha em espanhol"; cat "$T/ficha_es.log"; exit 1; }
echo "TESTE OK"
