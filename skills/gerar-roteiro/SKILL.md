---
name: gerar-roteiro
description: Generates the Garmin maps (GPSMAP 64s) for a new trip from the user's description, a hike/trek/traverse or a road trip, with contour lines, life-support points, an emergency sheet (PDF) and GPX, and prepares the BaseCamp preview. Use it when the user describes an outing, trail, traverse or trip and wants maps for the Garmin, in any language (e.g. "Serra Fina traverse", "travessia da Serra Fina", "trekking a la Laguna 69", "road trip to Pedra Dourada"). It does not install on the device (for that, instalar-roteiro).
license: MIT
---

# Generate a trip

**Language:** always answer the user in the language they write in. The scripts choose their own language
(messages, emergency sheet, names in the GPX) from `TRIPMAP_LANG` (in `config.env` or `casa.local.env`: `pt-BR`,
`es` or `en`) or, if empty, from the system language (on macOS, System Settings > General > Language & Region);
anything else falls back to English. If the user wants the sheet in another language just this once, run with
`TRIPMAP_LANG=xx`. The language follows the user, not the country of the trip; the emergency block of the sheet is
repeated automatically in the language of the country (the `idioma` of `regions/<country>/region.yaml`) for
whoever comes to help.

Repository: the local clone of github.com/zmacario/tripmap-garmin (`TRIPMAP_HOME` if set; otherwise ask the user
where the clone is). Run everything from it (scripts in `scripts/`, trips in `roteiros/`). Python always as
`tools/venv/bin/python3 -I`. mkgmap/Java, `open` and access to `/Volumes` must run outside the sandbox.
Field names in `roteiro.yaml`, folder names and script names are still in Portuguese (`roteiros/`, `saida/`,
`nome`, `pontos`, `trilha`...): use them as written here.

## Rules for every step
- **Personal data:** never read, print or quote `casa.local.env` (CASA_LAT/CASA_LON) or `contatos.local.env`
  (contacts and medical data). The scripts read these files on their own. To check a layout, use fictitious
  contacts and home (files outside the repository) or the outputs of `tests/`; never open pages 1–2 of a real
  sheet. To find out whether a home coordinate leaked, only count occurrences (`grep -cF`), without showing them.
- **Never publish** `*.gpx`, `*_ficha.pdf`, `*.local.env`, `roteiros/*/saida/`, `work/`, `backup/` (already in
  `.gitignore`). The sheet and the there-and-back GPX are written with `chmod 600`; do not change that.
- **Shelters** go only into the GPX and the sheet (curated in `regions/<country>/dados/parques.yaml`; OSM ones are
  marked "not verified"); never into the `.img` maps.
- **Sources:** only OpenStreetMap, the official sources of the country package (`regions/<country>/region.yaml`,
  addresses in `scripts/fontes.py`), the elevation sources and data curated in the repository. No Google, no
  BirdsEye imagery. A new download or accepting a website's licence: ask first.
- **Git:** never mention the assistant in commits (no Co-Authored-By, no "Generated with"); author and committer
  as the user configured (the maintainer uses `zmacario <35939119+zmacario@users.noreply.github.com>`). Check
  with `git log -1 --format='%an <%ae>%n%B'`. Push only when the user asks.

## 1. From the description to roteiro.yaml
1. Understand the trip: place, trailhead, destination/summit, out-and-back or traverse, days.
2. Find the coordinates in the local OSM, without internet:
   `scripts/procurar.sh "text (regex, no accents)" LAT LON [RADIUS_KM]`.
3. Write `roteiros/YYYY-MM-DD_short-name/roteiro.yaml` (template: the existing trips). Fields:
   - `nome` (name), `nome_curto` (short name, used for the file names), optional `nome_mapa` (≤ 20 ASCII
     characters; default: readable form of `nome_curto`), `tipo: trekking` or `tipo: carro` (road trip),
     `ufs: [RJ, ...]` (Brazilian states, for CNES), `margem_km` (detail band around the track), `busca_km`
     (radius for hospitals, police, fuel).
   - `pontos:` list of `{nome, lat, lon}` in route order; comment the source (OSM node/way).
   - `trilha:` one of:
     - `nomes: [regex, ...]` of OSM trails/route relations near the points, with `trecho: [i, j]` to use only the
       part between points i and j;
     - `rede: true` + `trecho: [i, j]` when the trails have no name: the track follows the OSM trail network
       through the points in order;
     - a source GPX (e.g. downloaded by the user from Wikiloc) in `roteiros/DIR/gpx-origem/*.gpx`: it becomes the
       main track.
   - optional `curvas: {passo: 10}` (contour step), `partida:` (start; otherwise the drive starts from home).
4. **Show the proposal to the user and wait for confirmation** before generating (points, segment, type, radii).

## 2. Base map
`gerar_roteiro.sh` warns if the base map of the trip's country does not exist or is older than `BASE_MAX_DIAS`
(90) days. If it warns, tell the user and ask whether to generate it (`scripts/gerar_base.sh`, Brazil, ~40 min;
another country: `scripts/gerar_base.sh --pais pe`). Do not generate it on your own. Without the base map, the
device has no streets on the way to the area. The base map is transparent (draw priority 26) so it does not hide
TS-Brasil (opaque, 25); `tests/teste_rapido.sh` requires this.

## 3. Generate
```
tests/teste_rapido.sh                    # first, if you changed scripts
scripts/gerar_roteiro.sh roteiros/YYYY-MM-DD_short-name
```
Run it in the background (it can take 2 to 30 min). Options: `--sem-cnes`, `--sem-curvas`, `--sem-ida-volta`,
`--entrada FILE.osm.pbf`. Output in `roteiros/DIR/saida/`: `<name>_mapa.img`, `<name>_curvas.img`,
`<name>_rota.gpx`, `<name>_ida_volta.gpx`, `<name>_ficha.pdf` (emergency sheet), `relatorio.txt` (report). Read
`relatorio.txt` (counts, warnings, names on the device and families) and report only numbers and warnings,
never coordinates of the start.

To regenerate only the sheet (e.g. in another language), on a trip already generated:
`TRIPMAP_LANG=en tools/venv/bin/python3 -I scripts/ficha.py roteiros/DIR work/roteiros/DIR data/hgt contatos.local.env`.

**Failed sources:** if the report ends with `fontes_com_falha:` greater than 0, tell the user, prominently,
which source failed (name, package, address, error) and what was used instead (cache, next source, OSM): the
map was generated, but that part may be outdated or incomplete. Offer: (1) to test again with
`scripts/validar_pacote.py --rede <package>`; (2) to open the issue with the link at the end of the report
(already filled in, with source data only); (3) if you find the new address on an official page, to prepare
the fix in `scripts/fontes.py` following `CONTRIBUTING.md`. Do not switch sources or accept a new site's terms
without asking.

## 4. Preview
- BaseCamp: `scripts/previa_basecamp.sh roteiros/DIR` (installs "<Name> - Roteiro/Curvas/Estrada" in
  `~/Library/Application Support/Garmin/Maps/`). If BaseCamp is open, ask the user to quit it with Cmd+Q (do not
  quit it by script) and reopen it; the maps appear in the map selector, and the GPX is imported in
  My Collection.
- Sheet: open the PDF for the user (`open`); you may only inspect it from page 3 on, or a sheet generated with
  fictitious contacts.

Then, to take it to the device, use the instalar-roteiro skill.
