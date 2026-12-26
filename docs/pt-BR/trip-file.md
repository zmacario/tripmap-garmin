# O arquivo do roteiro

[English](../trip-file.md)

Cada roteiro é uma pasta em `trips/` com um `trip.yaml`. O nome de costume é `trips/AAAA-MM-DD_nome-curto`. Se você não
sabe o dia, deixe de fora. Com o Claude Code não é preciso escrever este arquivo: você descreve o roteiro e confere a
proposta.

Os [exemplos](../../examples) são arquivos completos para copiar.

## Campos

| Campo | O que é |
|---|---|
| `name` | o título na ficha |
| `short_name` | usado no nome dos arquivos, ex.: `laguna-69` |
| `map_name` | opcional: o nome no aparelho, até 20 caracteres sem acento. O padrão sai do `short_name` |
| `type` | `trekking` ou `car` (viagem de carro) |
| `route` | `out-and-back` (ida e volta), `traverse` (travessia: termina em outro lugar) ou `loop` (circuito). Escreva sempre numa trilha. Sem ele, o programa adivinha, e um traçado só de ida até um cume parece travessia |
| `points` | lista de `{name, lat, lon}`, em ordem |
| `trail` | de onde vem o traçado: veja abaixo |
| `start` | `{name, lat, lon}` de onde o carro sai. Sem ele, o carro sai da sua casa |
| `car_stop` | `{name, lat, lon}` de onde o carro fica |
| `car_stop_end` | numa travessia, onde o carro ou a carona espera no fim |
| `vehicle` | `4x4`, se for. Trechos ruins deixam de contar como obstáculo |
| `margin_km` | até onde o mapa detalhado vai em volta do traçado |
| `search_km` | até onde procurar hospitais, polícia e combustível |
| `contours` | `{step: 20}`, a distância entre as curvas de nível, em metros |
| `states` | só no Brasil: lista de estados, ex.: `[RJ, MG]`, para a base nacional de saúde |

Para achar coordenadas, procure pelo nome nos dados do OpenStreetMap: `bin/tripmap search "laguna 69" -9.0 -77.6 30`
procura a até 30 km daquele ponto.

## De onde vem o traçado

Escolha um:

- **Um arquivo GPX.** Ponha em `trips/DIR/source-gpx/`. Ele vira o traçado principal. Arquivos do Wikiloc e de serviços
  parecidos são para uso pessoal: não publique.
- **A rede de trilhas do OpenStreetMap.** O traçado segue as trilhas pelos seus pontos, em ordem:
  ```yaml
  trail:
    network: true
    segment: [0, 2]     # do ponto 0 ao ponto 2
  ```
- **O nome de uma trilha no OpenStreetMap.** Cada nome é um padrão de busca, sem acentos. O `segment` guarda só a parte
  entre dois pontos:
  ```yaml
  trail:
    names: ["santa cruz"]
    segment: [0, 1]
  ```

## Onde o carro para

Escreva `car_stop` em toda trilha, mesmo quando é o próprio início dela. A caminhada começa ali:

- se o carro para antes da trilha, o trecho a pé até ela é somado;
- se o GPX foi gravado desde o carro, a parte dirigida é retirada.

`bin/tripmap access trips/DIR` mostra o que o OpenStreetMap sabe do caminho: portões fechados ou particulares, vias
proibidas para carro, trechos ruins e estacionamentos próximos. Leva alguns minutos e não gera nada.

Um obstáculo nunca cancela o caminho, porque o mapa pode estar errado. O carro dá a volta se o desvio for razoável e, se
não for, passa por ali. O relatório explica por quê. Um obstáculo que fica no caminho também aparece na ficha e no GPX. Se
você conhece a estrada, confie no que sabe.

## Opções do `bin/tripmap trip`

| Opção | O que faz |
|---|---|
| `--no-contours` | sem mapa de curvas de nível |
| `--no-drive` | sem ida e volta de carro |
| `--no-cnes` | sem a base oficial de saúde: só OpenStreetMap |
| `--input ARQUIVO.osm.pbf` | usa este arquivo do OpenStreetMap em vez de baixar |
| `--lang xx` | `en`, `pt-BR` ou `es`, só desta vez |

## O que sai

| Arquivo em `output/` | O que é |
|---|---|
| `<nome>_mapa.img` | o mapa |
| `<nome>_curvas.img` | as curvas de nível |
| `<nome>_rota.gpx` | o traçado e os pontos úteis |
| `<nome>_ida_volta.gpx` | a ida e volta de carro. Quando a volta é pelo mesmo caminho, há um só traçado, para seguir ao contrário; numa travessia, a volta é um segundo traçado. Se você sai de casa, ele contém a sua casa |
| `<nome>_ficha.pdf` | a ficha de emergência, com seus contatos e dados médicos |
| `relatorio.txt` | o relatório: contagens, avisos e fontes que falharam |

Para refazer só a ficha, por exemplo depois de mudar um contato: `bin/tripmap sheet trips/DIR`.
