---
name: instalar-roteiro
description: Instala no Garmin GPSMAP 64s (cartão GARMIN SD) os mapas e GPX de um roteiro já gerado, o mapa base ou uma versão nova do TS-Brasil, e resolve problemas de exibição no aparelho. Use só quando o usuário pedir por escrito para instalar ou trocar mapas no Garmin.
license: MIT
---

# Instalar no Garmin

Rode a partir do clone local do repositório (neste Mac, `~/Projects/garmin-mapas`). Escrever no aparelho só com **ordem escrita do usuário** para aquela instalação, com o Garmin conectado
(volumes `/Volumes/GARMIN` e `/Volumes/GARMIN SD`). Tudo aqui roda fora do sandbox (acesso a `/Volumes`).

## Regras
- Nunca toque em arquivos de terceiros no aparelho: `gmapsupp.img` (TS-Brasil) só pelo `atualizar_tsbrasil.sh`,
  `BirdsEye/`, `gmapbmap.img` da memória interna. O instalador só remove o que ele mesmo instalou
  (`Garmin/roteiro-garmin.manifest`), e só depois de conferir a cópia nova.
- Antes de instalar, registre o SHA-256 dos arquivos que não deveriam mudar; depois, confira que não mudaram.
- Não leia `casa.local.env` nem `contatos.local.env`; não publique GPX nem ficha.

## Roteiro ou base
```
scripts/instalar.sh roteiro roteiros/AAAA-MM-DD_nome-curto "/Volumes/GARMIN SD"
scripts/instalar.sh base "/Volumes/GARMIN SD"      # base mais recente de base/
```
Cada arquivo é conferido por SHA-256. Depois: `sync`, `diskutil eject` dos dois volumes e diga ao usuário para
**desligar e ligar o aparelho** e ativar os mapas em Configurar > Mapa > Informações do mapa (nomes
"<Nome> - Roteiro", "<Nome> - Curvas", "Brasil Vida Base").

## TS-Brasil (opcional)
- `scripts/atualizar_tsbrasil.sh --verificar` compara a versão do cartão com a do site da Tracksource.
- O download é do usuário: o site pede para aceitar a licença (CC BY-NC-ND 2.5 BR); não aceite por ele.
  Variante "Cartão SD".
- `scripts/instalar.sh tsbrasil --arquivo ~/Downloads/gmapsupp_vAAMM.zip "/Volumes/GARMIN SD"`: confere a
  assinatura, faz backup em `backup/tsbrasil/<versão>/` só se ainda não houver cópia com o mesmo SHA-256, pede
  confirmação (ou `TSBRASIL_SIM=1` quando o usuário já confirmou por escrito), copia e confere. Leva ~7 min.
  Para voltar a uma versão anterior: `--arquivo backup/tsbrasil/<versão>/gmapsupp.img`.

## Solução de problemas
- **Ruas sumidas** mesmo com só o TS-Brasil ativo: na tela do mapa, MENU > Configurar mapa > MENU >
  Restore Defaults (Restaurar padrões) **e depois desligar e ligar** — sem reiniciar não tem efeito. Não apaga
  mapas, trilhas nem waypoints. Faça isso antes de trocar arquivos no cartão.
- Conferir família, prioridade de desenho e transparência de um mapa: `scripts/info_img.py MAPA.img`
  (só leitura). Mapas opacos com a mesma prioridade se escondem; o base deve ser transparente.
- **BaseCamp não mostra o mapa ou o GPX:** fechar com Cmd+Q e reabrir; os mapas ficam no seletor de mapas, o GPX
  em My Collection (Arquivo > Importar).
- Volume não aparece: conferir o cabo e o modo armazenamento em massa do aparelho (`diskutil list external`).
