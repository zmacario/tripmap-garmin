---
name: gerar-roteiro
description: Gera os mapas Garmin (GPSMAP 64s) de um roteiro novo a partir da descrição do usuário — trilha/trekking ou viagem de carro — com curvas de nível, pontos de suporte à vida, ficha PDF e GPX, e prepara a prévia no BaseCamp. Use quando o usuário descrever um passeio, trilha, travessia ou viagem e quiser mapas para o Garmin. Não instala no aparelho (para isso, instalar-roteiro).
license: MIT
---

# Gerar um roteiro

Repositório: o clone local de github.com/zmacario/tripmap-garmin (neste Mac, `~/Projects/garmin-mapas`); rode tudo a partir dele (scripts em `scripts/`, roteiros em `roteiros/`). Python sempre como
`tools/venv/bin/python3 -I`. mkgmap/Java, `open` e o acesso a `/Volumes` precisam rodar fora do sandbox.

## Regras que valem em todos os passos
- **Dados pessoais:** nunca leia, imprima nem cite `casa.local.env` (CASA_LAT/CASA_LON) nem
  `contatos.local.env` (contatos e dados médicos). Os scripts leem esses arquivos sozinhos. Para conferir layout,
  use contatos e casa fictícios (arquivos fora do repositório) ou as saídas de `tests/`; nunca abra as páginas 1–2
  de uma ficha real. Para saber se uma coordenada da casa vazou, só conte ocorrências (`grep -cF`), sem mostrar.
- **Nunca publicar** `*.gpx`, `*_ficha.pdf`, `*.local.env`, `roteiros/*/saida/`, `work/`, `backup/` (já estão no
  `.gitignore`). A ficha e o GPX de ida e volta saem com `chmod 600`; não mude isso.
- **Abrigos** entram só no GPX e na ficha (curados em `regions/br/dados/parques.yaml`, os do OSM marcados "não verificado");
  nunca nos `.img`.
- **Fontes:** só OpenStreetMap, CNES/DATASUS, SRTM e dados curados no repositório. Nada de Google, nada de imagens
  BirdsEye. Download novo ou aceite de licença de site: pergunte antes.
- **Git:** autor e committer `zmacario <35939119+zmacario@users.noreply.github.com>`; sem Co-Authored-By, sem
  "Generated with", sem citar assistente nas mensagens. Confira com `git log -1 --format='%an <%ae>%n%B'`.
  Push só com ordem do usuário.

## 1. Da descrição ao roteiro.yaml
1. Entenda o roteiro: lugar, ponto de partida da trilha, destino/cume, ida e volta ou travessia, dias.
2. Ache as coordenadas no OSM local, sem internet:
   `scripts/procurar.sh "texto (regex, sem acento)" LAT LON [RAIO_KM]`.
3. Escreva `roteiros/AAAA-MM-DD_nome-curto/roteiro.yaml` (modelo: os roteiros existentes). Campos:
   - `nome`, `nome_curto` (vira nome dos arquivos), opcional `nome_mapa` (≤ 20 caracteres ASCII; padrão: nome
     legível do `nome_curto`), `tipo: trekking` ou `tipo: carro`, `ufs: [RJ, ...]` (para o CNES),
     `margem_km` (faixa de detalhe em volta do traçado), `busca_km` (raio de hospitais, polícia, postos).
   - `pontos:` lista `{nome, lat, lon}` na ordem do percurso; comente a fonte (nó/way do OSM).
   - `trilha:` uma das formas:
     - `nomes: [regex, ...]` de trilhas/relações de rota do OSM perto dos pontos, com `trecho: [i, j]` para usar só
       a parte entre os pontos i e j;
     - `rede: true` + `trecho: [i, j]` quando as trilhas não têm nome: o traçado sai da rede de trilhas do OSM
       passando pelos pontos na ordem;
     - GPX de origem (ex.: Wikiloc baixado pelo usuário) em `roteiros/DIR/gpx-origem/*.gpx`: vira o traçado
       principal.
   - opcional `curvas: {passo: 10}`, `partida:` (senão a ida e volta parte da casa).
4. **Mostre a proposta ao usuário e espere a confirmação** antes de gerar (pontos, trecho, tipo, raios).

## 2. Mapa base
`gerar_roteiro.sh` avisa se o base do país do roteiro não existe ou tem mais de `BASE_MAX_DIAS` (90) dias. Se
avisar, conte ao usuário e pergunte se quer gerar (`scripts/gerar_base.sh`, Brasil, ~40 min; outro país:
`scripts/gerar_base.sh --pais pe`) — não gere sozinho. Sem a base, o aparelho fica sem ruas no caminho até a área.
O base é transparente (prioridade 26) para não esconder o TS-Brasil (opaco, 25); `tests/teste_rapido.sh` exige isso.

## 3. Gerar
```
tests/teste_rapido.sh                    # antes, se mexeu em scripts
scripts/gerar_roteiro.sh roteiros/AAAA-MM-DD_nome-curto
```
Rode em segundo plano (pode levar de 2 a 30 min). Opções: `--sem-cnes`, `--sem-curvas`, `--sem-ida-volta`,
`--entrada ARQ.osm.pbf`. Saída em `roteiros/DIR/saida/`: `<nome>_mapa.img`, `<nome>_curvas.img`, `<nome>_rota.gpx`,
`<nome>_ida_volta.gpx`, `<nome>_ficha.pdf`, `relatorio.txt`. Leia o `relatorio.txt` (contagens, avisos, nomes no
aparelho e famílias) e relate só números e avisos — nunca coordenadas da partida.

**Fontes com falha:** se o relatório terminar com `fontes_com_falha:` maior que 0, diga ao usuário, em destaque,
qual fonte falhou (nome, pacote, endereço, erro) e o que entrou no lugar (cache, fonte seguinte, OSM): o mapa
saiu, mas aquela parte pode estar desatualizada ou incompleta. Ofereça: (1) testar de novo com
`scripts/validar_pacote.py --rede <pacote>`; (2) abrir a issue pelo link `avisar:` do relatório (já preenchida, só
com dados da fonte); (3) se achar o endereço novo numa página oficial, preparar a correção em `scripts/fontes.py`
seguindo o `CONTRIBUTING.md`. Não troque de fonte nem aceite termos de um site novo sem perguntar.

## 4. Prévia
- BaseCamp: `scripts/previa_basecamp.sh roteiros/DIR` (instala "<Nome> - Roteiro/Curvas/Estrada" em
  `~/Library/Application Support/Garmin/Maps/`). Se o BaseCamp estiver aberto, peça ao usuário para fechar com
  Cmd+Q (não feche por script) e reabrir; os mapas aparecem no seletor de mapas, e o GPX se importa em
  My Collection.
- Ficha: abra o PDF para o usuário (`open`); você só pode inspecionar a partir da página 3, ou uma ficha gerada
  com contatos fictícios.

Depois, para levar ao aparelho, use a skill instalar-roteiro.
