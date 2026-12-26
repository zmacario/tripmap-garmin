![Ícone do tripmap-garmin](docs/images/icon.png)

# tripmap-garmin

**Plugin para o Claude Code que faz mapas para o Garmin, um roteiro de cada vez.** Também funciona pela linha de comando, sem o
Claude.

[English](README.md) · **Português**

Foi feito pensando em quem tem o **app do Claude**, um **Mac** e um **Garmin GPSMAP 64**: dá para instalar e usar sem abrir o
terminal. O teste num aparelho de verdade foi num GPSMAP 64s.

Você descreve uma trilha ou uma viagem de carro, e o seu próprio computador monta:

- um mapa detalhado da área, com trilhas, água, saúde, polícia, combustível, portarias de parques e estacionamentos;
- um mapa de curvas de nível, que fica por cima dele;
- arquivos GPX com o traçado, os pontos úteis e a ida e volta de carro;
- uma ficha de emergência (PDF) para imprimir e levar.

É um conjunto de programas de linha de comando, mais um plugin que permite fazer tudo conversando com o Claude Code. O
projeto não distribui mapas: cada pessoa baixa os dados das fontes originais, para uso próprio.

![Prévia do exemplo Morro do Açu no BaseCamp: à esquerda o mapa com trilhas, cumes e nascentes, à direita as curvas de nível da mesma área](docs/images/basecamp-morro-do-acu.png)

*Prévia no Garmin BaseCamp do [exemplo Morro do Açu](examples/out-and-back_morro-do-acu/trip.yaml), da portaria do Bonfim
aos Castelos do Açu. À esquerda, o mapa do roteiro: o tracejado marrom são as trilhas, e as linhas horizontais marcam o
parque nacional. À direita, as curvas de nível da mesma área. O BaseCamp mostra um mapa por vez, e no aparelho os dois
aparecem juntos. Dados do mapa © OpenStreetMap contributors; relevo ANADEM v1 (ANA/UFRGS) e Copernicus DEM GLO-30 (© DLR/Airbus,
ESA).*

![Três páginas da ficha de emergência do exemplo Morro do Açu, com contato inventado](docs/images/ficha-morro-do-acu.png)

*Páginas 1 a 3 da ficha em PDF do mesmo exemplo, saindo do centro de Petrópolis: emergência, mapa da trilha com o perfil, e
tabelas de água, fuga e combustível. A pessoa e o contato são inventados. Dados do mapa © OpenStreetMap contributors.*

## Antes de confiar no mapa

**Material de apoio. Você é o responsável pela sua segurança: confira as informações antes de sair e leve carta, bússola e
um meio de pedir socorro.**

- A maior parte dos dados vem do OpenStreetMap, que é editado por voluntários. Ele é incompleto e às vezes erra. Uma
  nascente pode estar seca, um portão pode estar trancado e uma trilha pode não existir mais.
- A ficha lista hospitais, telefones, água e rotas de fuga. O que falta nela pode existir, e o que está nela pode estar
  fechado. Confira você mesmo os números de emergência e o hospital mais próximo antes de sair.
- As distâncias até o socorro são em linha reta, a não ser que a ficha diga outra coisa.
- O bloco "Fontes e datas", no fim da ficha e no relatório, diz de quando é cada dado. Quando a fonte não informa a data, o
  bloco diz isso.
- Leia os avisos no fim de cada geração. Eles dizem o que não foi encontrado e qual fonte falhou.

## O que funciona hoje

| | Testado | Não testado ou não suportado |
|---|---|---|
| Aparelho | GPSMAP 64s, instalado a partir de um Mac | Outros modelos que aparecem como pendrive podem funcionar. Os que usam MTP (GPSMAP 66/67, Fenix, eTrex Touch) são detectados, mas é preciso copiar os arquivos à mão |
| Computador | macOS em Intel e Ubuntu 24.04, à mão. macOS em Apple Silicon, Mac sem nada instalado (Intel e Apple Silicon) e Linux em ARM, só por testes automáticos | Instalar num Garmin de verdade pelo Linux, a prévia no Apple Silicon e outras distribuições Linux. Windows não é suportado |
| Assistente | Claude Code | Codex e outros assistentes. Os comandos funcionam sem assistente nenhum |
| Países | Brasil, Argentina, Chile, Peru, Uruguai, Paraguai e Bolívia, com fontes oficiais e números de emergência de cada um | Nos outros, só OpenStreetMap e relevo global, e a ficha mostra o 112 com o aviso de conferir o número local |
| Trajeto | De carro e a pé | Trechos de barco e avião ficam fora |
| Idioma | Português, inglês e espanhol, nas mensagens e na ficha | |

Relatos de outros aparelhos e sistemas são bem-vindos: veja o [CONTRIBUTING.md](CONTRIBUTING.md) (em inglês, mas você pode
escrever em português).

## Instalar

É preciso um Mac com macOS 12 ou mais novo, ou Linux. Deixe pelo menos 2 GB livres para um roteiro, ou 10 GB para o mapa
base de um país grande. Há três jeitos, e você só precisa de um.

### No app do Claude, sem terminal

É preciso o [app do Claude para o Mac](https://claude.com/download) e um plano pago, porque a aba **Code** faz parte dele.

1. Abra o app e clique na aba **Code**.
2. Embaixo da caixa de texto, escolha **Local** (o seu computador) e uma pasta. Pode ser uma pasta nova e vazia.
3. Cole este pedido na caixa de texto, aperte Enter e autorize quando o Claude pedir:

   ```
   Instale neste Mac um plugin, rodando este comando no terminal:
   "$CLAUDE_CODE_EXECPATH" plugin install tripmap-garmin --marketplace zmacario/tripmap-garmin
   ```

   Se a primeira tentativa falhar porque o *sandbox* (a proteção do Claude) não deixa gravar o plugin, o Claude pede para
   repetir fora dele. É o esperado: pode autorizar.
4. Comece uma conversa nova na aba Code, também em **Local**, e peça: *"Prepare o tripmap para o primeiro uso."*

Se o Mac abrir uma janela oferecendo instalar as "ferramentas de linha de comando para desenvolvedores", aceite, espere
terminar e repita o passo 3. São da Apple e gratuitas, e o Claude precisa delas para baixar plugins do GitHub.

**Não use o menu Personalizar > Plugins** do Claude: ele serve ao chat e ao Cowork, que recusam este plugin.

### No Claude Code do terminal

```
claude plugin marketplace add zmacario/tripmap-garmin
claude plugin install tripmap-garmin@tripmap-garmin
```

### Como usar

Descreva o roteiro, por exemplo:

- *"Vou subir o Morro do Açu saindo de Petrópolis, ida e volta. Faz os mapas para o meu Garmin."*
- *"Travessia Santa Cruz, no Peru, quatro dias, de Cashapampa a Vaquería. Quero curvas de nível e a ficha de emergência."*
- *"Viagem de carro de Montevidéu até a Quebrada de los Cuervos. Instala os mapas no Garmin quando ficarem prontos."*

Na primeira vez, o Claude pede para rodar o `setup`, que baixa os programas listados em
[O que ele roda e baixa](#o-que-ele-roda-e-baixa). Depois ele acha os lugares, mostra uma proposta e pergunta até onde o
carro chega. Ele gera os mapas depois que você concorda, e só instala no aparelho quando você pede.

Os seus arquivos (roteiros, contatos, programas e downloads) ficam em `~/tripmap-garmin`, fora do plugin, e por isso atualizar
ou remover o plugin não mexe neles. Para usar outra pasta, ponha o caminho dela em `TRIPMAP_HOME`. Para remover tudo,
desinstale o plugin e apague essa pasta.

O plugin funciona no Claude Code, no seu computador. Não funciona no chat do Claude nem no Cowork, porque ele gera os mapas
no seu computador e os copia para um aparelho ligado por USB.

### Pela linha de comando, sem o Claude

```
git clone https://github.com/zmacario/tripmap-garmin.git
cd tripmap-garmin
bin/tripmap setup      # Java, mkgmap, splitter e as bibliotecas Python
bin/tripmap doctor     # diz o que ainda falta e como instalar
```

No Linux, o `setup` nunca usa `sudo`. Ele mostra o comando do seu gerenciador de pacotes, e você roda.

### Os seus dados

De onde o carro sai e quem avisar numa emergência ficam em dois arquivos, só no seu computador. Na conversa, peça ao Claude:
*"Abra o arquivo da minha casa para eu preencher"* ou *"Abra o arquivo dos meus contatos"*. Ele abre o arquivo no editor de
texto; preencha, salve e feche. **Não escreva esses dados na conversa.** Pela linha de comando:

```
bin/tripmap edit home         # de onde o carro sai
bin/tripmap edit contacts     # contatos de emergência e dados médicos da ficha
```

Os dois arquivos são opcionais. Sem o primeiro, dê a cada roteiro o seu próprio `start`. Sem o segundo, a ficha sai sem
contatos.

## O primeiro roteiro, passo a passo

Estes são os comandos, num clone. Este usa um exemplo pronto. A primeira vez baixa os dados da região Sudeste (uns 870 MB).

```
cp -r examples/out-and-back_morro-do-acu trips/
bin/tripmap access  trips/out-and-back_morro-do-acu     # até onde o carro chega, segundo o OpenStreetMap
bin/tripmap trip    trips/out-and-back_morro-do-acu     # gera tudo (de 2 a 30 minutos)
bin/tripmap preview trips/out-and-back_morro-do-acu     # prepara a prévia no BaseCamp ou no QMapShack
bin/tripmap install trip trips/out-and-back_morro-do-acu     # com o Garmin ligado por USB
```

Os arquivos ficam em `trips/out-and-back_morro-do-acu/output/`. Depois de instalar, ejete o aparelho, **desligue e ligue** e
ative os mapas em Configurar > Mapa > Informações do mapa.

O mapa do roteiro cobre só a área da atividade. Para ter as ruas do caminho, gere uma vez o mapa base leve do país:
`bin/tripmap base`, depois `bin/tripmap install base`. O do Brasil leva uns 40 minutos. Para outro país, acrescente o código,
ex.: `bin/tripmap base --country pe`.

Há quatro [exemplos](examples): duas trilhas de ida e volta (Brasil e Peru), uma travessia de vários dias (Peru) e uma
viagem de carro (Uruguai).
`bin/tripmap help` lista todos os comandos.

## O que ele roda e baixa

Nada roda em segundo plano nem quando o Claude abre: o plugin tem duas skills e um comando (`tripmap`), sem hooks e sem
servidores. Tudo abaixo acontece quando você, ou o Claude com a sua permissão, roda um comando.

- **`setup`** baixa o [mkgmap e o splitter](https://www.mkgmap.org.uk/), o Java
  ([Eclipse Temurin](https://adoptium.net/), do GitHub) se o computador não tiver, e bibliotecas Python do PyPI
  (pyhgtmap, PyYAML, shapely, gpxpy, matplotlib, scipy, pygeomag e rasterio). Os três primeiros têm versão fixa, conferida
  por SHA-256. Num Mac sem osmium ou sem um Python recente, baixa
  também os dois do [conda-forge](https://conda-forge.org/) (uns 50 MB), igualmente com versão fixa e SHA-256. Não usa o
  Homebrew nem pede senha, e tudo fica na pasta do tripmap.
- **`trip`, `access`, `search` e `base`** baixam dados do mapa da Geofabrik (OpenStreetMap). `trip` e `base` usam também as
  fontes oficiais de saúde e de áreas protegidas do país, e `trip` usa relevo (ANADEM, Copernicus na Amazon S3, Viewfinder
  Panoramas) e contorno dos países (Natural Earth, no GitHub). A lista completa está em
  [De onde vêm os dados](docs/pt-BR/sources.md), e os endereços, em `scripts/fontes.py`.
- **`install`** grava no Garmin, e só remove dele mapas que ele mesmo instalou antes. **`preview`** copia os mapas para a
  pasta do BaseCamp ou do QMapShack.
- **O que é enviado:** pedidos desses arquivos. Algumas fontes recebem o retângulo em volta da trilha, para responder só com
  aquela área. Não há conta, telemetria nem servidor deste projeto. Se você escolher o relevo da NASA e puser usuário e
  senha no `home.local.env`, eles vão só para a NASA.

## Seus dados e sua privacidade

Alguns arquivos mostram onde você mora ou têm dados médicos. O Git ignora a maioria, mas tenha cuidado ao compartilhar ou
fazer backup:

| Onde | O que tem |
|---|---|
| `home.local.env` | as coordenadas da sua casa |
| `contacts.local.env` | seu nome, tipo sanguíneo e outros dados médicos, e o telefone dos seus contatos |
| `<nome>_ida_volta.gpx`, a ida e volta | o caminho desde a sua porta, e a sua casa como ponto marcado. **Ele também vai para o Garmin**: lembre disso se emprestar, vender ou perder o aparelho |
| `<nome>_ficha.pdf`, a ficha | seus contatos e dados médicos. O mapa omite os 10 km em volta da sua casa |
| `trips/` | para onde você vai e quando. **O Git não ignora o `trip.yaml`**, então não envie os seus roteiros |
| `work/`, e o mapa "Estrada" no BaseCamp ou no QMapShack | as ruas em volta da sua casa |

As coordenadas da casa não são enviadas aos servidores de mapas e dados. Esses servidores veem o seu endereço IP, quais
arquivos regionais você baixa e, em algumas fontes, a área em volta da trilha. Se você usa um assistente, o que escreve na
conversa vai para a empresa que o opera. As instruções do plugin mandam o Claude nunca abrir os dois arquivos `.local.env`.

Não publique arquivos GPX baixados de serviços como o Wikiloc. Eles são para o seu uso pessoal.

## Guias

- [O arquivo do roteiro](docs/pt-BR/trip-file.md): todos os campos do `trip.yaml`, traçados GPX e onde o carro para.
- [Ajustes e idiomas](docs/pt-BR/settings.md): opções, pastas e os nomes antigos em português.
- [De onde vêm os dados](docs/pt-BR/sources.md): pacotes de países, relevo, hospitais e o que acontece quando uma fonte falha.
- [No aparelho](docs/pt-BR/device.md): instalação, nomes dos mapas, TS-Brasil e ruas sumidas.
- Em inglês: [pacotes de países](regions/README.md), [mudanças](CHANGELOG.md), [como contribuir](CONTRIBUTING.md) e
  [segurança](SECURITY.md).

## Licença e créditos

- **Código, skills e estilos:** MIT ([LICENSE](LICENSE)). **Dados curados em `regions/*/dados/`:** ODbL 1.0. Ferramentas
  externas e fontes de dados, com as licenças: [NOTICE](NOTICE).
- **Dados do mapa:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, ODbL 1.0, baixados da
  Geofabrik. Todo mapa, GPX e ficha leva esse crédito. As fontes oficiais de cada país e os modelos de relevo estão em
  [De onde vêm os dados](docs/pt-BR/sources.md).
- **Se você compartilhar um mapa que gerou,** mantenha os créditos. Você assume as obrigações da ODbL.
- Google Maps e BirdsEye não são usados, porque os termos deles proíbem extrair os dados.

Este é um projeto independente, sem ligação com a Garmin.
