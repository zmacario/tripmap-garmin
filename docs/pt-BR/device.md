# No aparelho

[English](../device.md)

Testado num GPSMAP 64s com cartão microSD, ligado a um Mac.

## Instalar

Ligue o Garmin por USB no modo de armazenamento em massa e rode `bin/tripmap doctor`: as últimas linhas dizem se ele foi
encontrado. Depois:

```
bin/tripmap install trip trips/DIR
bin/tripmap install base --country pe
```

Se o aparelho tem mais de um volume, como a memória interna e o cartão, ponha no fim o que você quer, ex.:
`"/Volumes/GARMIN SD"`.

- Cada arquivo é conferido depois da cópia.
- Instalar um roteiro substitui o anterior. O mapa base de cada país fica.
- O instalador só remove arquivos que ele mesmo instalou, e só depois de conferir os novos. Outros mapas não são tocados.

Ejete o aparelho, **desligue e ligue** e ative os mapas em Configurar > Mapa > Informações do mapa.

**Modelos que usam MTP** (GPSMAP 66/67, Fenix, eTrex Touch) não aparecem como unidade de disco. Copie os arquivos `.img`
para `Garmin/` e os GPX para `Garmin/GPX` à mão. Isso não foi testado.

## Quais mapas ativar

- **"<Nome> - Roteiro"**: o mapa detalhado da área. Em inglês, "Trip"; em espanhol, "Ruta".
- **"<Nome> - Curvas"**: as curvas de nível, que ficam por cima. Em inglês, "Contours".
- **O mapa base do país**: estradas principais, cidades e pontos de socorro. Ele é transparente, então não esconde um mapa
  de ruas que esteja embaixo.

## Prévia no computador

`bin/tripmap preview trips/DIR` prepara os mapas para o BaseCamp (Mac) ou o QMapShack. Se o BaseCamp estiver aberto, feche
antes com Cmd+Q: ele só lê mapas novos quando abre. A prévia acrescenta um mapa "Estrada" com o caminho até lá, que inclui
as ruas em volta da sua casa.

## TS-Brasil (opcional, só Brasil)

O [TS-Brasil](https://www.tracksource.org.br/desenv/tabela_mapsets.php) é um mapa de ruas gratuito feito pela Tracksource.
Ele pertence a eles (CC BY-NC-ND 2.5 BR) e é copiado sem mudanças. Você aceita a licença e baixa no site deles: linha "Para
cópia direta na memória do GPS Garmin ou no cartão SD".

```
bin/tripmap install tsbrasil                                    # compara a sua versão com a do site
bin/tripmap install tsbrasil --file ~/Downloads/ARQUIVO.zip     # troca
```

O programa guarda uma cópia da versão atual em `backup/tsbrasil/` e pergunta antes de trocar.

## Problemas

**As ruas não aparecem, mesmo com só um mapa de ruas ativo.** Na tela do mapa: MENU > Configurar mapa > MENU > Restaurar
padrões, e depois **desligue e ligue o aparelho**. Sem reiniciar, nada muda. Isso só volta as opções de exibição ao padrão,
e não apaga mapas, trilhas nem pontos.

**Um mapa esconde o outro.** Dois mapas opacos com a mesma prioridade de desenho fazem isso. Desative um deles. Para ver a
prioridade e a transparência de um arquivo: `tools/venv/bin/python3 -I scripts/info_img.py MAPA.img`.

**O aparelho não é encontrado.** Confira o cabo e o modo de armazenamento em massa. No Linux, o volume precisa estar
montado em `/media`, `/run/media` ou `/mnt`.

**O BaseCamp não mostra o mapa.** Feche com Cmd+Q e abra de novo. Os mapas ficam no seletor de mapas, e o GPX precisa ser
importado (File > Import).
