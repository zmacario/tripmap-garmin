# How to contribute

Issues and pull requests are welcome in English, Portuguese or Spanish. The maintainer reviews everything before it goes in.

> **Português:** pode abrir issues e pull requests em português. O que mais ajuda é corrigir os pacotes de países: fontes
> oficiais, números de emergência e parques. Nunca publique dados pessoais.
>
> **Español:** puede abrir issues y pull requests en español. Lo que más ayuda es corregir los paquetes de países: fuentes
> oficiales, números de emergencia y parques. Nunca publique datos personales.

## Never publish personal data

Before you open an issue or a pull request, make sure it does not include:

- the coordinates of your home (`home.local.env`);
- your contacts and medical data (`contacts.local.env`);
- emergency sheets, GPX files (including the ones from Wikiloc) and generated maps;
- your own trips (`trips/`) and anything from `work/`.

In your clone, turn on the check that refuses most of these files before each commit:

```
git config core.hooksPath .githooks
```

It does not catch a `trip.yaml`, so look at what you are about to commit.

## Broken or moved source

Governments change addresses and file formats. This is where users help the most. When an official source fails, the map is
still built, and the report ends like this:

```
ATTENTION: the map was generated, but these official sources failed and need a review:
- DEIS/MINSAL (Chile) [deis_cl, package cl]
    address: https://datos.gob.cl/api/3/action/package_show
    error: HTTP Error 404: Not Found
    used instead: cache from 11/2026
    where to fix: scripts/fontes.py (address) and scripts/saude_oficial.py
    report: https://github.com/zmacario/tripmap-garmin/issues/new?template=broken-source.yml&...
```

1. Check whether it was only temporary: `bin/tripmap check --network cl`.
2. If it still fails, open the issue with the `report:` link. It is already filled in, with data about the source only.
3. If you know the new address, send the fix in a pull request.

## Fix or add a country package

1. Fork the repository and create a branch from `develop`. The `main` branch only receives tested versions.
2. Edit `regions/<country>/region.yaml`. The format is in [regions/README.md](regions/README.md). Addresses go in
   `scripts/fontes.py`, and nowhere else.
3. Update the date in the comment at the top of the package: when you checked the data, and on which official page.
4. Run the checks:
   ```
   bin/tripmap check cl               # format, no internet
   bin/tripmap check --network cl     # do the sources answer?
   tests/teste_privacidade.sh         # nothing personal in the files
   ```
5. Open the pull request against `develop`.

Emergency numbers need an official page as the source. People will call them.

### What a new official source needs

- **Terms** that allow downloading and using the data. Scraping a site that forbids it, such as Google Maps, is not accepted.
- **No sign-up**, if possible. Say so if it needs an account or a key.
- **Credit:** the text its licence asks for. It goes on the sheet and in the map.
- **Updates:** how often the agency publishes. Health data is cached for a month, and protected areas for 30 days or more.
- **A fallback:** `osm` is always last in the list.

A source in a new format also needs code to read it, for example in `scripts/saude_oficial.py`.

## Change the code

Set up your computer with `bin/tripmap setup`, and run the full test before you open a pull request:

```
bin/tripmap test
```

It takes one to five minutes, needs no internet, uses made-up data and builds real maps. GitHub runs it again on Linux for
each pull request.

- The scripts must work with bash 3.2, the version that macOS ships.
- Anything that depends on the operating system goes in `scripts/platform.sh`.
- Code, comments, file names in `scripts/` and package fields are in Portuguese, for historical reasons. New comments may
  be in English.
- `bin/tripmap`, the fields of `trip.yaml` and everything the user reads have English names.

If you test on another device or system, tell us how it went, even if everything worked.

Maintainer's commits: author and committer `zmacario <35939119+zmacario@users.noreply.github.com>`, with no mention of an
assistant (no Co-Authored-By, no "Generated with"). Check with `git log -1 --format='%an <%ae>%n%B'`.

## Improve or add a language

The messages are in `locales/`: `en.yaml`, `pt-BR.yaml` and `es.yaml`. The three files have the same keys and the same
`{fields}`, and `tests/teste_idiomas.py` checks that. Fixes to the wording are easy: edit the file and run
`tools/venv/bin/python3 -I tests/teste_idiomas.py`. For a new language, open an issue first, because `scripts/i18n.py` also
has to know about it.

If you change a guide in `docs/` or the README, change the Portuguese version too, or say in the pull request that it is
missing.

## Licences

Code is under MIT, and the curated data in `regions/*/dados/` is under ODbL 1.0. By contributing, you agree to publish your
work under these licences.

Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md).
