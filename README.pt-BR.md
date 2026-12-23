# tripmap-garmin

[English](README.md) · **Português** · Español: a ficha e as mensagens também saem em espanhol (veja "Idioma").

Mapas Garmin para o **GPSMAP 64s** gerados por **roteiro** (ex.: "trekking ao Morro do Açu"), com foco em
aventura outdoor e confiabilidade em situação de sobrevivência: pontos de suporte à vida, trilhas com
dificuldade, curvas de nível, portarias de parques e estacionamentos. Tudo roda no seu computador (macOS ou Linux).

## Idioma
As mensagens dos scripts, a ficha de emergência e os nomes que vão para o aparelho (PS/HOSP, AGUA/WATER...) saem
em português, inglês ou espanhol (`locales/pt-BR.yaml`, `locales/en.yaml`, `locales/es.yaml`):
- `TRIPMAP_LANG` em `home.local.env` ou `config.env` (`pt-BR`, `es` ou `en`), ou na linha de comando, só daquela
  vez: `bin/tripmap trip trips/... --lang es` (ou `TRIPMAP_LANG=es bin/tripmap trip trips/...`);
- vazio: o idioma do sistema (no macOS, Ajustes do Sistema > Geral > Idioma e Região; no Linux, `LANG`);
  outro idioma cai no inglês.

O idioma segue quem usa, não o país da trilha. A parte de emergência da página 1 da ficha (título, "se eu estiver
inconsciente, ligue para", portador e dados médicos) se repete no idioma do país (`idioma` em
`regions/<país>/region.yaml`), para quem socorre; sem pacote do país, a cópia sai em inglês. Nomes que vêm do OSM e
das bases oficiais ficam como estão. Para gerar de novo só a ficha em outro idioma:
`bin/tripmap sheet trips/DIR --lang en`.

Os nomes antigos em português continuam valendo, então roteiros e configurações feitos antes rodam sem mudar
nada: `roteiros/DIR/` com `roteiro.yaml` (campos `nome`, `pontos`, `trilha`...), saída em `saida/` (um roteiro
que já tem essa pasta continua gravando nela), `gpx-origem/`, `casa.local.env` (`CASA_LAT`/`CASA_LON`) e
`contatos.local.env` (`TITULAR_*`, `CONTATO1_*`...). Os scripts de `scripts/` mantêm nomes e opções; o
`bin/tripmap` é a entrada com nomes em inglês.

## Estrutura
```
config.env            configuração geral (versionada)
home.local.env        ponto de partida (HOME_LAT, HOME_LON), senhas e ajustes seus (local, fora do Git)
contacts.local.env    contatos de confiança e dados médicos (tipo sanguíneo...) da ficha (local, fora do Git)
*.local.env.example   modelos vazios dos dois arquivos acima: copie e preencha
bin/tripmap           o comando para tudo (bin/tripmap help)
scripts/              ferramentas (bash + Python)
style/base            regras "Brasil Vida" inseridas no estilo default do mkgmap
style/curvas          estilo da camada de curvas de nível
base/                 brasil-base_AAAA-MM.img: mapa leve do Brasil, reserva permanente no aparelho
trips/AAAA-MM-DD_nome-curto/
    trip.yaml  source-gpx/  output/{nome_mapa.img, nome_curvas.img, nome_rota.gpx, nome_ida_volta.gpx, nome_ficha.pdf}
```

## Uso
```
bin/tripmap setup                # instala Java, mkgmap, splitter e as bibliotecas Python (ver Sistemas)
bin/tripmap doctor               # confere este computador: o que falta e o comando que instala
bin/tripmap test                 # teste de fumaça, sem internet (tests/teste_rapido.sh)
bin/tripmap base                 # baixa o OSM do Brasil e gera base/brasil-base_AAAA-MM.img
bin/tripmap base --country pe    # base de outro país com pacote (regions/pe): base/pe-base_AAAA-MM.img
bin/tripmap trip trips/AAAA-MM-DD_nome-curto    # mapas, curvas, GPX e ficha de emergência de um roteiro
bin/tripmap access trips/AAAA-MM-DD_nome-curto  # até onde o carro chega, segundo o OSM, antes de gerar
bin/tripmap sheet trips/AAAA-MM-DD_nome-curto   # só a ficha de novo (poucos segundos)
bin/tripmap preview trips/AAAA-MM-DD_nome-curto # prévia no BaseCamp (Mac) ou no QMapShack
bin/tripmap install base         # copia para o 64s (USB, armazenamento em massa), confere SHA-256
bin/tripmap install base --country pe   # cada país tem a sua; instalar uma não tira a outra
bin/tripmap install trip trips/AAAA-MM-DD_nome-curto
bin/tripmap search "texto" LAT LON [RAIO_KM]    # lugares e trilhas pelo nome no OSM
```
O instalador só remove do aparelho arquivos que ele mesmo instalou (`Garmin/tripmap-garmin.manifest`; o antigo `roteiro-garmin.manifest` é renomeado na próxima instalação) e só
depois de conferir a cópia nova. Mapas de outras origens não são tocados.

### Onde o carro para
`car_stop: {name, lat, lon}` no `trip.yaml` diz onde o carro fica (`car_stop_end`, onde ele espera no fim de uma
travessia; `vehicle: 4x4`, se for o caso). A caminhada começa ali: o trecho a pé até a trilha é somado, e a parte de um
GPX gravada desde o carro é retirada. O trajeto de carro lê portões, proibições, vias particulares e trechos para 4x4 do
OpenStreetMap. Eles nunca fecham o caminho, porque o OSM é incompleto e às vezes erra: o carro dá a volta quando o desvio
é razoável e, se não for, passa por ali; nos dois casos o relatório diz por quê, e um obstáculo que fica no caminho vai
também para a ficha e o GPX. `bin/tripmap access` mostra o mesmo antes de gerar.

### Sistemas
macOS (Intel e Apple Silicon) e Linux; Windows não é suportado.

| | macOS | Linux |
|---|---|---|
| osmium, Python | o `setup` instala pelo Homebrew | o `setup` mostra o comando do `apt`, `dnf`, `pacman` ou `zypper` (nunca usa sudo) |
| Java 11+ | o do sistema; senão, Temurin 21 em `tools/` | igual |
| Aparelho | `/Volumes/GARMIN` | `/media/$USER`, `/run/media/$USER`, `/media` ou `/mnt` |
| Prévia | BaseCamp; sem ele, QMapShack | QMapShack |

As ferramentas baixadas têm versão e SHA-256 fixos em `scripts/tools.lock`. Testado em macOS Intel e no Ubuntu 24.04
(x64). **Ainda sem teste em máquina real:** Apple Silicon, Linux em ARM e outras distribuições; relatos são bem-vindos.
Aparelhos que conectam por MTP (GPSMAP 66/67, Fenix, eTrex Touch) são detectados, mas o instalador não os suporta.

### Mapa base transparente
O mapa base é uma camada transparente (prioridade de desenho 26, em `config.env`): fica por cima do TS-Brasil
(opaco, prioridade 25) sem esconder as ruas dele, e só acrescenta estradas, cidades e pontos de apoio. Para
conferir família, prioridade e transparência de qualquer .img: `scripts/info_img.py MAPA.img`.

### Nomes dos mapas no aparelho
Cada roteiro aparece em Configurar > Mapa > Informações do mapa com o próprio nome, por exemplo
"Serra Fina - Roteiro" e "Serra Fina - Curvas" (o base continua "Brasil Vida Base"). O nome vem do campo
opcional `map_name` do trip.yaml (até 20 caracteres, sem acento) ou do `short_name`; o sufixo segue o idioma
("Roteiro"/"Curvas" em português, "Trip"/"Contours" em inglês). Cada roteiro usa
famílias Garmin próprias (7000–9701, derivadas do `short_name`), as mesmas da prévia no BaseCamp.

### Regiões e pacotes regionais
O país onde o roteiro começa decide as fontes. `scripts/regiao.py` usa o índice da Geofabrik
(`data/osm/index-v1.json`, baixado por `scripts/indice_geofabrik.sh`) para achar o menor extrato que cobre a área
de busca e o caminho até a partida, ou vários extratos quando o roteiro cruza regiões ou fronteiras (juntos com
`osmium merge`). Coordenadas fora de qualquer extrato param a geração com uma mensagem clara.
- `regions/_global.yaml`: núcleo global (OSM, relevo global, emergência 112), usado onde não há pacote.
- `regions/<país>/region.yaml`: pacote regional com as fontes oficiais daquele país em ordem de preferência
  (ex.: `regions/br`: CNES, parques curados em `regions/br/dados/parques.yaml`, números 192/193/190/199).
- O relatório do roteiro mostra a região, o país e o pacote usados.
- Fonte oficial que falha (servidor fora, endereço ou formato mudou) não para a geração: entra o cache, a fonte
  seguinte ou o OSM, e o fim do relatório lista a fonte (país, pacote, endereço, erro, o que entrou no lugar) com
  um link para avisar no GitHub. A ficha mostra a falha em vermelho quando ela afeta saúde, áreas ou relevo.
- Endereços de todas as fontes: `scripts/fontes.py`. Formato do pacote: `regions/README.md`. Conferir um pacote:
  `bin/tripmap check [país] [--network]`. Correções de usuários: `CONTRIBUTING.md`.

### Relevo e curvas de nível
As curvas usam a primeira fonte de relevo disponível na ordem do pacote regional (`fontes.relevo`), ou a de
`DEM_FONTES` (ou `DEM_SOURCES`) em `config.env`/`home.local.env`, se definida:
- `anadem`: ANADEM v1 (ANA/UFRGS), 30 m, modelo do **terreno** (sem árvores), América do Sul. Padrão no Brasil.
- `copernicus`: Copernicus DEM GLO-30, 30 m, mundo (mede o topo da vegetação). Padrão fora do Brasil e reserva.
- `view1`/`view3`: Viewfinder Panoramas (90 m na América do Sul), sem cadastro. Última reserva.

`scripts/relevo.py` lê do servidor só os blocos de 1 grau que tocam a área, preenche vazios com a fonte
seguinte e guarda em `data/hgt/RELEVO_<fontes>/`. Sem rede ou sem `rasterio`, cai no Viewfinder pelo pyhgtmap
e avisa. O texto de crédito do relevo usado vai para o mapa de curvas e para a ficha.

### Hospitais, telefones e parques
- CNES: as respostas da API de Dados Abertos ficam em cache mensal em `data/cnes/AAAAMM/` (o mesmo mês não
  baixa de novo). A ida e volta usa os hospitais e pronto-socorros de todas as UFs do roteiro.
- O mesmo hospital no OSM e no CNES (até 150 m, ou nome parecido até 1,5 km) vira um só, com o telefone de
  qualquer das fontes (`scripts/saude.py`). Quem continua sem telefone e tem código CNES é consultado no
  endpoint individual da API (cache em `data/cnes/detalhe/`; `CNES_DETALHE=0` desliga).
- `regions/br/dados/parques.yaml` (versionado, só dados públicos, curadoria manual): contatos, regras e portarias de
  parques. Portaria dentro do polígono do roteiro entra no GPX como `PORT` e a ficha ganha a seção do parque,
  com a fonte, a data da verificação e a confiabilidade.
- Chile, Argentina, Peru e Uruguai: estabelecimentos de saúde oficiais (`scripts/saude_oficial.py`: DEIS/MINSAL em datos.gob.cl,
  REFES/SISA, IPRESS/SUSALUD e ASSE), em cache mensal em `data/saude/<fonte>/AAAAMM/`, somados aos do OSM. Áreas protegidas oficiais
  (`scripts/areas_oficiais.py`: SNASPE, IGN Argentina, SERNANP, SNAP do Uruguai, SIAM do Paraguai e SERNAP da Bolívia) aparecem no
  resumo da ficha quando o traçado passa por elas. Fonte fora do ar não para a geração: o roteiro segue só com o OSM e avisa.
- Sem hospital ou posto na área de busca, entram os mais próximos do extrato (até 250 km), de preferência da base
  oficial e do mesmo país do roteiro (contorno do Natural Earth, `scripts/fronteira.py`, cache em `data/fronteiras/`):
  o extrato de um país passa da fronteira, e o hospital mais perto em linha reta pode estar atrás de uma aduana.

### TS-Brasil (Tracksource), atualização opcional
```
bin/tripmap install tsbrasil                      # compara a versão do cartão com a do site
bin/tripmap install tsbrasil --file ~/Downloads/ARQUIVO.zip   # troca, depois de baixado
```
O TS-Brasil é de terceiros (licença CC BY-NC-ND 2.5 BR) e é copiado sem modificação. O site pede que a
pessoa aceite a licença antes de baixar, então o download é manual: em
https://www.tracksource.org.br/desenv/tabela_mapsets.php, linha "Para cópia direta na memória do GPS
Garmin ou no cartão SD". O script confere a assinatura do .img, faz backup do atual (só se ainda não houver cópia com o mesmo SHA-256) em
`backup/tsbrasil/<versão>/` com SHA-256 (nunca apagado), pede confirmação e confere o SHA-256 no cartão.

### Ruas sumidas no aparelho
Se as ruas do TS-Brasil não aparecem mesmo com só ele ativo em Informações do mapa: na tela do mapa,
MENU > Configurar mapa > MENU > Restaurar padrões (Restore Defaults) e **depois desligue e ligue o aparelho**
(sem reiniciar a mudança não tem efeito). Isso só volta as opções de exibição do mapa ao padrão; não apaga mapas,
trilhas nem waypoints. Para conferir os arquivos: `scripts/info_img.py MAPA.img`.

## Licença e fontes
- **Código, skills e estilos:** licença MIT (`LICENSE`). **Dados curados dos pacotes regionais (`regions/*/dados/`):** ODbL 1.0 (`regions/br/dados/LICENSE`).
  Ferramentas externas e suas licenças: `NOTICE`. Nenhum programa ou dado de terceiros é versionado.
- **OpenStreetMap** via Geofabrik (ODbL 1.0, "© OpenStreetMap contributors"). Cada `.img` gerado leva essa
  atribuição no copyright do mapa (visível no aparelho e no BaseCamp); os GPX a trazem em `metadata/copyright`
  e a ficha PDF no rodapé. As curvas de nível citam a fonte do relevo.
- **CNES/DataSUS**, **DEIS/MINSAL** (Chile), **REFES/SISA** (Argentina), **SNASPE/SMA** (Chile) e **IGN Argentina** (dados abertos), relevo **ANADEM v1** (ANA/UFRGS, América do Sul), **Copernicus DEM GLO-30** (© DLR e.V. 2010-2014 e © Airbus Defence and Space GmbH 2014-2018, fornecido no âmbito do COPERNICUS pela União Europeia e ESA) e **Viewfinder Panoramas**, nesta ordem de preferência conforme o pacote regional.
- **Não usados:** Google Maps e BirdsEye (os termos proíbem extrair os dados).
- **GPX de terceiros** (ex.: Wikiloc) são baixados manualmente pelo usuário, para uso pessoal, e nunca entram no Git.
- **Compartilhar mapas gerados:** os `.img`, GPX e fichas são "Produced Works" do OSM. Quem os distribuir deve
  manter a atribuição e assume as obrigações da ODbL (https://www.openstreetmap.org/copyright).

## Status
- Roteiros (trilha e carro), curvas, ida e volta, prévia, ficha e skills funcionam; pacotes de Brasil, Argentina,
  Chile, Peru, Uruguai, Paraguai e Bolívia testados; três idiomas (pt-BR, en, es). Repositório ainda privado.
