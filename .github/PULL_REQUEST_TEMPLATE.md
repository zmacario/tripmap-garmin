<!-- Pode escrever em português. / Puede escribir en español. -->

## What changes
<!-- For a country package, name it and the source, e.g. regions/cl, deis_cl. Link the issue: "Fixes #12". -->

## Where the data comes from
<!-- For data only: link to the official page and the date you checked it (YYYY-MM-DD). For a new source, also its terms, sign-up or key, licence and credit. -->

## Checks
- [ ] Only public data. No personal data, GPX, sheets or generated maps (`tests/teste_privacidade.sh`)
- [ ] Country package: `bin/tripmap check <package>` has no errors
- [ ] Country package: `bin/tripmap check --network <package>` shows the source answering (or I explain why I could not test it)
- [ ] Country package: the new address is in `scripts/fontes.py`, and the date in the package comment is updated
- [ ] Scripts: `bin/tripmap test` passes
