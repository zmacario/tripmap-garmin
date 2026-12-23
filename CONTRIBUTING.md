# Como contribuir

> **Español:** las correcciones de paquetes regionales (fuentes oficiales, números de emergencia, parques) son
> bienvenidas. Abra un *issue* con la plantilla "Fonte quebrada ou mudou" o "Correção ou novo pacote regional",
> o un *pull request* siguiendo la lista de abajo. Todo pasa por revisión antes de entrar. Nunca publique datos personales.
>
> **English:** fixes to regional packages (official sources, emergency numbers, parks) are welcome. Open an issue
> with the "Fonte quebrada ou mudou" or "Correção ou novo pacote regional" template, or a pull request following
> the checklist below. Everything is reviewed before it is merged. Never publish personal data.

O tripmap-garmin não distribui mapas. Cada pessoa gera os seus no próprio computador, baixando os dados das
fontes oficiais de cada país (pacotes em `regions/<país>/`). Quando um governo muda um endereço ou o formato de
um arquivo, o pacote daquele país precisa de correção. É aí que a ajuda de quem usa vale mais.

## Fonte quebrada ou mudou
Quando uma fonte oficial falha, a geração **não para**: usa o cache, a fonte seguinte da lista ou o
OpenStreetMap, termina o mapa e avisa no fim do relatório (e na ficha, em vermelho, quando afeta hospitais ou
áreas protegidas), por exemplo:
```
ATENÇÃO: o mapa foi gerado, mas estas fontes oficiais falharam e precisam de revisão:
- DEIS/MINSAL (Chile) [deis_cl, pacote cl]
    endereço: https://datos.gob.cl/api/3/action/package_show?id=...
    erro: HTTP Error 404: Not Found
    no lugar entrou: cache de 11/2026
    onde corrigir: scripts/fontes.py (endereço) e scripts/saude_oficial.py
    avisar: https://github.com/zmacario/tripmap-garmin/issues/new?template=fonte-quebrada.yml&...
```
1. Confira se não foi instabilidade: `scripts/validar_pacote.py --rede cl` (testa as fontes do pacote agora).
2. Se continuar, abra a issue pelo link `avisar:` (os campos já vêm preenchidos, só com dados da fonte).
3. Sabe o endereço novo? Mande a correção num pull request (abaixo). Os endereços ficam todos em
   `scripts/fontes.py`; os scripts que baixam os dados leem dali.

## Corrigir ou criar um pacote (pull request)
1. Faça um fork e uma branch a partir de `develop` (a `main` só recebe versões testadas).
2. Edite `regions/<país>/region.yaml` (formato em `regions/README.md`) e, se for o caso, `scripts/fontes.py`.
   Atualize no comentário do pacote a data em que conferiu os dados.
3. Rode:
   ```
   tools/venv/bin/python3 -I scripts/validar_pacote.py <país>          # formato, sem internet
   tools/venv/bin/python3 -I scripts/validar_pacote.py --rede <país>   # as fontes respondem?
   tests/teste_privacidade.sh                                           # nada pessoal no commit
   tests/teste_rapido.sh                                                # se mexeu em scripts
   ```
4. Abra o pull request para `develop`. O modelo traz a lista de conferências; o GitHub roda o teste completo e o
   mantenedor revisa antes de aceitar.

### O que uma fonte oficial nova precisa ter
- **Termos de acesso** que permitam baixar e usar os dados (nada de raspar sites que proíbem, como Google Maps).
- **Cadastro ou chave**: diga se precisa; fontes sem cadastro são preferidas (a pessoa que gera o mapa não deve
  precisar de conta para o básico).
- **Atribuição**: o texto de crédito exigido pela licença (vai para a ficha e para o mapa).
- **Atualização**: com que frequência o órgão publica; o cache do plugin é mensal para saúde e de 30 dias para
  áreas protegidas.
- Sempre com o `osm` no fim da lista, como reserva.

## Nunca publique
Coordenadas da sua casa (`casa.local.env`), contatos e dados médicos (`contatos.local.env`), fichas PDF, GPX
(inclusive os do Wikiloc), mapas `.img` ou a pasta `roteiros/*/saida/`. O `.gitignore` e o
`tests/teste_privacidade.sh` (ative com `git config core.hooksPath .githooks`) recusam esses arquivos.

## Licenças
Código: MIT. Dados curados em `regions/*/dados/`: ODbL 1.0. Ao contribuir, você concorda em publicar sob essas licenças.
