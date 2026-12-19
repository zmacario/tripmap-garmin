## O que muda
<!-- Pacote(s) e fonte(s) afetados, ex.: regions/cl, deis_cl. Ligue a issue: "Corrige #12". -->

## De onde veio
<!-- Link da página oficial e data em que conferiu (AAAA-MM-DD). Fonte nova: termos de acesso, cadastro/chave, licença e atribuição. -->

## Conferências
- [ ] `scripts/validar_pacote.py <pacote>` sem erros
- [ ] `scripts/validar_pacote.py --rede <pacote>` com a fonte respondendo (ou explique por que não deu para testar)
- [ ] Endereço novo em `scripts/fontes.py` (não espalhado pelos scripts)
- [ ] Comentário do pacote com a data de conferência atualizada
- [ ] Só dados públicos; nenhum dado pessoal, GPX, ficha ou mapa gerado (`tests/teste_privacidade.sh`)
- [ ] Se mexeu em scripts: `tests/teste_rapido.sh` passa
