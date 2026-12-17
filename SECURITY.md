# Security policy / Política de segurança

## Reporting a vulnerability
Please do **not** open a public issue for security problems or for personal data found in this
repository. Use GitHub's private reporting instead: *Security > Report a vulnerability* on this
repository. You should get an answer within 7 days.

## Personal data rules
This project never stores personal data in Git. The following stay only on the user's machine and are
blocked by `.gitignore`, by the pre-commit hook (`.githooks/pre-commit`) and by CI:

- `*.local.env` (starting point, credentials, emergency contacts)
- `*.gpx` (tracks downloaded from services such as Wikiloc are for personal use only)
- generated maps (`*.img`, `*.gmap`), emergency sheets (`*_ficha.pdf`), `roteiros/*/saida/`, `backup/`

To enable the hook in a clone: `git config core.hooksPath .githooks`

---

## Como reportar uma falha
Não abra issue pública para falhas de segurança ou dados pessoais encontrados no repositório. Use o
relato privado do GitHub: *Security > Report a vulnerability*. Resposta em até 7 dias.
Dados pessoais nunca vão para o Git; veja a lista acima. Para ativar o hook: `git config core.hooksPath .githooks`
