# De onde vêm os dados

[English](../sources.md)

Você baixa tudo das fontes originais quando gera um mapa. O projeto não hospeda nem distribui mapas.

## O país decide

O país onde o roteiro começa escolhe o **pacote do país** em `regions/`, que lista as fontes oficiais em ordem de
preferência. O OpenStreetMap é sempre a base do desenho, e a reserva para o resto. Um país sem pacote usa só
OpenStreetMap e relevo global, e a ficha mostra o 112 com o aviso de conferir o número local.

| País | Saúde | Áreas protegidas |
|---|---|---|
| Brasil | CNES/DataSUS | parques curados à mão (`regions/br/dados/parques.yaml`) |
| Argentina | REFES/SISA | IGN |
| Chile | DEIS/MINSAL | SNASPE |
| Peru | IPRESS/SUSALUD. Uns 40% das unidades têm coordenadas | SERNANP, de uma cópia de 2023 publicada pelo Banco Mundial |
| Uruguai | ASSE, só a rede pública | SNAP |
| Paraguai | só OpenStreetMap | SIAM/MADES. A primeira vez leva vários minutos |
| Bolívia | só OpenStreetMap | SERNAP, de uma cópia publicada pela MapBiomas Bolivia |

Paraguai e Bolívia estão sem fonte oficial de saúde porque nenhuma das que tentamos pôde ser baixada. A Bolívia não tem
número nacional de ambulância, então a ficha lista os serviços de três cidades.

Os parques curados do Brasil estão só no começo: um parque até agora, com base em fontes secundárias. A ficha mostra a
fonte e a data da última conferência.

Os dados do mapa vêm do menor extrato da Geofabrik que cobre o roteiro e o caminho desde a partida, ou de vários, quando o
roteiro cruza regiões ou fronteiras.

## Hospitais e telefones

- O mesmo hospital no OpenStreetMap e numa base oficial vira um só, com o telefone de qualquer das duas.
- Um posto de saúde não aparece como hospital. A ficha diz qual dos dois é.
- Sem nada na área de busca, a ficha lista os mais próximos, a até 250 km, de preferência no mesmo país: o hospital mais
  perto em linha reta pode estar do outro lado de uma fronteira.

## Relevo

As curvas de nível usam a primeira fonte que responder:

| Fonte | Resolução | Observações |
|---|---|---|
| `anadem` | 30 m | América do Sul. Mostra o terreno, sem as árvores. Primeira escolha nos sete países |
| `copernicus` | 30 m | Mundo. Mede o topo da vegetação. Primeira escolha nos outros |
| `view1`, `view3` | 90 m na América do Sul | Viewfinder Panoramas. Última reserva |

## Quando uma fonte falha

O mapa sai mesmo assim. O programa usa um download mais antigo, a fonte seguinte ou o OpenStreetMap, e avisa no fim:

- o relatório mostra a fonte, o erro, o que entrou no lugar e um link para avisar no GitHub, já preenchido só com dados da
  fonte;
- a ficha mostra a falha em vermelho quando ela afeta saúde, áreas protegidas ou relevo.

Tente de novo mais tarde com `bin/tripmap check --network pe` (o código do país). Se continuar falhando, use o link.

## De quando são os dados

O relatório e a última página da ficha têm um bloco "Fontes e datas". Para cada fonte, ele mostra:

- **a data dos dados**, quando a fonte informa: a do extrato do OpenStreetMap, a do registro mais novo do cadastro de saúde, a
  do arquivo no portal oficial. Quando não informa, o bloco diz "Data dos dados não informada";
- **a data do download**, porque algumas fontes ficam guardadas no seu computador e são reaproveitadas: o OpenStreetMap por 7
  dias, os cadastros de saúde até o fim do mês, as áreas protegidas por 30 dias (180 no Paraguai), e o relevo e o contorno
  dos países sem prazo;
- para os números de emergência e os parques cadastrados à mão, **a data em que alguém os conferiu**.

Quando o roteiro precisa de mais de um extrato do OpenStreetMap, a página 1 mostra a data do mais antigo.

## Créditos

- **OpenStreetMap:** © OpenStreetMap contributors, ODbL 1.0, pela Geofabrik.
- **Relevo:** ANADEM v1 (ANA/UFRGS); Copernicus DEM GLO-30, © DLR e.V. 2010-2014 e © Airbus Defence and Space GmbH
  2014-2018, fornecido no âmbito do COPERNICUS pela União Europeia e pela ESA; Viewfinder Panoramas; NASA SRTM.
- **Contorno dos países:** Natural Earth.
- **Fontes oficiais:** as da tabela acima.

O [NOTICE](../../NOTICE) tem a lista completa, com licenças e endereços. O código lê os endereços de `scripts/fontes.py`.
