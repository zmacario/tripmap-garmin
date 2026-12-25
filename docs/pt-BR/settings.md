# Ajustes e idiomas

[English](../settings.md)

## Onde mudar as coisas

O `config.env` tem os ajustes gerais, cada um com um comentário. Não edite esse arquivo para as suas preferências. Ponha
no `home.local.env`, que vale mais que o `config.env` e fica fora do Git.

| Ajuste | O que faz |
|---|---|
| `HOME_LAT`, `HOME_LON` | de onde o carro sai, se o roteiro não tiver `start` |
| `TRIPMAP_LANG` | `en`, `pt-BR` ou `es` |
| `CONTOUR_STEP` | distância entre as curvas de nível, em metros |
| `DEM_SOURCES` | fontes de relevo, em ordem. Vazio usa a ordem do pacote do país |
| `OSM_MAX_DAYS` | idade a partir da qual os dados do mapa são baixados de novo |
| `BASE_MAX_DAYS` | idade a partir da qual você é avisado de que o mapa base está velho |
| `USE_CNES` | `0` desliga a base brasileira de saúde |
| `MAP_NAME`, `BASE_PRIORITY` | nome e prioridade de desenho do mapa base |

Duas variáveis do terminal também importam: `TRIPMAP_HOME` é a pasta dos seus arquivos quando
o plugin foi instalado pelo Claude Code (sem ela, `~/tripmap-garmin`; num clone, o próprio clone), e
`TRIPMAP_VIEWER` escolhe o programa da prévia (`basecamp` ou `qmapshack`).

## Idioma

As mensagens, a ficha e os nomes no aparelho saem em português, inglês ou espanhol. Vale o primeiro destes que estiver
definido:

1. `--lang xx` ou `TRIPMAP_LANG=xx` na linha de comando, só daquela vez;
2. `TRIPMAP_LANG` no `home.local.env` ou no `config.env`;
3. o idioma do sistema. Qualquer outro além dos três vira inglês.

O idioma segue você, não o país da trilha. A parte de emergência da ficha se repete no idioma do país, para quem vier
socorrer. Nomes do OpenStreetMap e das bases oficiais ficam como estão.

Para traduzir as mensagens para outro idioma, veja o [CONTRIBUTING.md](../../CONTRIBUTING.md) (em inglês).

## Pastas

Num clone, tudo fica nele. Se o plugin foi instalado pelo Claude Code, `trips/`, `base/`, `data/`, `tools/`, `work/`, `backup/` e os
seus `.local.env` ficam em `~/tripmap-garmin`, e o resto, no plugin. `bin/tripmap folder` mostra a pasta em uso.

```
bin/tripmap        o comando para tudo
trips/             seus roteiros
examples/          roteiros para copiar
base/              mapas base leves, um por país
regions/           pacotes de países
locales/           mensagens em cada idioma
scripts/, style/   as ferramentas e os estilos de mapa
skills/            instruções para o Claude Code
data/, tools/      dados e programas baixados (pode apagar: são baixados de novo)
work/              arquivos intermediários, inclusive as ruas em volta da sua casa
backup/            cópias do TS-Brasil tiradas do aparelho
```

## Nomes antigos em português

O projeto começou em português. Roteiros e ajustes com os nomes antigos continuam funcionando, então não é preciso
renomear nada:

- `roteiros/DIR/roteiro.yaml`, com campos como `nome`, `pontos` e `trilha`;
- saída em `saida/` e traçados em `gpx-origem/`;
- `casa.local.env` e `contatos.local.env`.

Os scripts, alguns arquivos de saída e os campos dos pacotes de países também mantêm os nomes em português. O
`bin/tripmap` é a entrada com nomes em inglês.
