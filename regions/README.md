# Pacotes regionais

Cada país tem um pacote em `regions/<iso>/` (código ISO 3166-1 de 2 letras, minúsculo). O país onde o roteiro
começa escolhe o pacote; sem pacote, vale o núcleo global (`regions/_global.yaml`). O plugin não distribui mapas:
o pacote só diz **de onde** baixar os dados oficiais daquele país, em que ordem, e quais números de emergência
vão na ficha.

## region.yaml
```yaml
# Pacote regional do Chile. Diretriz: fontes oficiais chilenas primeiro; OSM e fontes globais como reserva.
# Mantenedor: <login no GitHub>. Números conferidos em <página oficial> (AAAA-MM-DD).
nome: Chile                     # nome do país, como aparece para o usuário
iso: CL                         # ISO 3166-1 alfa-2, igual ao nome da pasta
idioma: es                      # idioma de quem socorre (pt-BR, es, en): a parte de emergência da ficha se repete nele
mapa:
  pais_nome: Chile              # gravado no .img
  pais_abrev: CHL               # ISO 3166-1 alfa-3
  mao: right                    # mão de direção: right ou left
  tags_nome: name,name:es,int_name   # tags do OSM para o nome, em ordem, sem espaço
emergencia:                     # rótulo: "número" (sempre entre aspas). Substitui a lista global inteira.
  SAMU: "131"
  Bomberos: "132"
fontes:                         # ids de scripts/fontes.py, em ordem de preferência
  saude: [deis_cl, osm]
  areas_protegidas: [snaspe_cl, osm]
  relevo: [anadem, copernicus, view1, view3]
parques: dados/parques.yaml     # opcional: parques curados à mão (licença ODbL 1.0 em dados/LICENSE)
```

Regras que o validador confere (`scripts/validar_pacote.py`):
- só as chaves acima; `iso` igual à pasta; `pais_abrev` com 3 letras; `mao` right/left;
- números entre aspas e com cara de telefone;
- cada fonte existe em `scripts/fontes.py` e é global ou do mesmo país;
- reserva no fim: `osm` em saúde e áreas protegidas, `view1`/`view3` no relevo (aviso, se faltar);
- `parques.yaml`, se houver: `id`, `nome`, `verificado_em`, `fontes` (links) e lat/lon válidos.

## Fontes disponíveis
| id | o quê | país |
|---|---|---|
| `cnes` | CNES/DataSUS, estabelecimentos de saúde | BR |
| `deis_cl` | DEIS/MINSAL, Base de Establecimientos de Salud | CL |
| `refes_ar` | REFES/SISA, estabelecimentos georreferenciados | AR |
| `ipress_pe` | IPRESS/SUSALUD (datosabiertos.gob.pe), categoria, horário e telefone; ~40% com coordenada | PE |
| `asse_uy` | ASSE, unidades asistenciales (catalogodatos.gub.uy), só a rede pública | UY |
| `curados` | `dados/parques.yaml` do próprio pacote | todos |
| `snaspe_cl` | SNASPE/CONAF na IDE da SMA | CL |
| `ign_ar` | IGN, área protegida (WFS) | AR |
| `anp_pe` | ANP do SERNANP, cópia de 2023 no ArcGIS Online do Banco Mundial (o WFS do SERNANP estava fora do ar) | PE |
| `snap_uy` | SNAP, Ministerio de Ambiente (shapefile nacional c531) | UY |
| `siam_py` | SIAM/MADES, áreas silvestres protegidas (página de cada área; país inteiro em cache por 180 dias) | PY |
| `sernap_bo` | SERNAP, áreas protegidas nacionais, cópia da MapBiomas Bolivia (CC BY 4.0, shapefile nacional) | BO |
| `anadem` | ANADEM v1, terreno sem vegetação, 30 m | América do Sul |
| `copernicus` | Copernicus DEM GLO-30 | mundo |
| `view1`, `view3` | Viewfinder Panoramas (pyhgtmap) | mundo |
| `osm` | OpenStreetMap (sempre a base do desenho) | mundo |

Uma fonte nova de outro país precisa de código para ler o formato dela (ex.: um conversor em
`scripts/saude_oficial.py`) e de uma entrada em `scripts/fontes.py`. Veja `CONTRIBUTING.md`.
