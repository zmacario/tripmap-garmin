# Security policy

## Report a problem

Do **not** open a public issue for a security problem or for personal data you found in this repository. On the GitHub page
of the repository, use *Security > Report a vulnerability*. You should get an answer within 7 days.

If you published your own data by accident, report it the same way. Deleting the file in a new commit is not enough, because
it stays in the history.

## Personal data

These files stay on your computer and must never go into Git:

- `*.local.env`: your home, contacts, medical data and passwords;
- `*.gpx`: the drive there and back starts at your door, and tracks from Wikiloc are for personal use only;
- generated maps (`*.img`, `*.gmap`) and emergency sheets (`*_ficha.pdf`);
- `trips/`, `work/` and `backup/`.

`.gitignore`, the pre-commit hook and the automatic tests refuse most of them. **They do not refuse a `trip.yaml`**, which
says where you are going and may say where you start.

To turn on the hook in your clone: `git config core.hooksPath .githooks`

---

## Português

Não abra uma issue pública para falhas de segurança nem para dados pessoais encontrados neste repositório. Na página do
repositório no GitHub, use *Security > Report a vulnerability*. A resposta vem em até 7 dias. A lista acima diz quais arquivos
nunca devem ir para o Git.

## Español

No abra un issue público para problemas de seguridad ni para datos personales encontrados en este repositorio. En la página
del repositorio en GitHub, use *Security > Report a vulnerability*. La respuesta llega en un máximo de 7 días. La lista de
arriba dice qué archivos nunca deben ir a Git.
