---
name: create-trip
description: Generates the Garmin maps (GPSMAP 64s) for a new trip from the user's description, a hike/trek/traverse or a road trip, with contour lines, life-support points, an emergency sheet (PDF) and GPX, and prepares the preview (BaseCamp or QMapShack). Use it when the user describes an outing, trail, traverse or trip and wants maps for the Garmin, in any language (e.g. "Serra Fina traverse", "travessia da Serra Fina", "trekking a la Laguna 69", "road trip to Pedra Dourada"). It does not install on the device (for that, install-trip).
license: MIT
---

# Generate a trip

**Language:** always answer the user in the language they write in. The scripts choose their own language
(messages, emergency sheet, names in the GPX) from `TRIPMAP_LANG` (in `home.local.env`: `pt-BR`,
`es` or `en`) or, if empty, from the system language (on macOS, System Settings > General > Language & Region);
anything else falls back to English. If the user wants the sheet in another language just this once, add `--lang xx`
(e.g. `bin/tripmap trip trips/DIR --lang pt-BR`); it wins over the settings files. The language follows the
user, not the country of the trip; the emergency block of the sheet is
repeated automatically in the language of the country (the `idioma` of `regions/<country>/region.yaml`) for
whoever comes to help.

**Program and working folder.** The program is `${CLAUDE_PLUGIN_ROOT}/bin/tripmap`: wherever this skill or a message of the
scripts says `bin/tripmap`, run that path, in quotes (`help` lists the commands). The user's files are in the working folder that
`"${CLAUDE_PLUGIN_ROOT}/bin/tripmap" folder` prints: `cd` to it first. `trips/`, `work/`, `tools/`, `base/`, `backup/` and the
`.local.env` files below are in it. For a plugin installed by Claude Code it is `~/tripmap-garmin` (or `TRIPMAP_HOME`, if set); in a
clone, the clone itself. **Never write in `${CLAUDE_PLUGIN_ROOT}` unless it is that same folder:** an update of the plugin
deletes what is there. `examples/`, `regions/`, `scripts/` and `locales/` are part of the program: read them in `${CLAUDE_PLUGIN_ROOT}`.
**First use:** if `bin/tripmap doctor` says something is missing, tell the user what `bin/tripmap setup` downloads (mkgmap and splitter, Java if there
is none, Python libraries; on a Mac without osmium or a recent Python, also those two, from conda-forge, with no Homebrew and no password; about 700 MB) and run it after they agree.
Python always as `tools/venv/bin/python3 -I`. `setup`, mkgmap/Java, `bin/tripmap open` and access to the
device (`/Volumes` on macOS, `/media` or `/run/media` on Linux) must run outside the sandbox.
It runs on macOS and Linux. `bin/tripmap doctor` also gives the install command of what is missing; on Linux, commands with `sudo` are for the user to run.
Older names still work, so do not rename a user's existing files: `roteiros/DIR/roteiro.yaml` with Portuguese
fields (`nome`, `pontos`, `trilha`...), output in `saida/`, `casa.local.env` and `contatos.local.env`. A trip
that already has `saida/` keeps writing there.

## Rules for every step
- **Personal data:** never read, print or quote `home.local.env` / `casa.local.env` (home coordinates) or
  `contacts.local.env` / `contatos.local.env` (contacts and medical data). The scripts read these files on their own. To check a layout, use fictitious
  contacts and home (files outside the working folder) or the outputs of `tests/`; never open pages 1–2 of a real
  sheet. To find out whether a home coordinate leaked, only count occurrences (`grep -cF`), without showing them.
- **Never publish** `*.gpx`, `*_ficha.pdf`, `*.local.env`, `trips/*/output/`, `roteiros/*/saida/`, `work/`,
  `backup/` (already in
  `.gitignore`). The sheet and the there-and-back GPX are written with `chmod 600`; do not change that.
- **Shelters** go only into the GPX and the sheet (curated in `regions/<country>/dados/parques.yaml`; OSM ones are
  marked "not verified"); never into the `.img` maps.
- **Sources:** only OpenStreetMap, the official sources of the country package (`regions/<country>/region.yaml`,
  addresses in `scripts/fontes.py`), the elevation sources and data curated in the repository. No Google, no
  BirdsEye imagery. A new download or accepting a website's licence: ask first.
- **Changes to the program** (scripts, country packages, languages) are made in a clone of the repository, following its
  `CONTRIBUTING.md`, never in the installed plugin. Push only when the user asks.

## 1. From the description to trip.yaml
1. Understand the trip: place, trailhead, destination/summit, out-and-back or traverse, days.
2. Find the coordinates in OpenStreetMap: `bin/tripmap search "text (regex, no accents)" LAT LON [RADIUS_KM]`. If the map
   data of the region is not on the computer yet, or is over 7 days old, `search` downloads it (50 MB to 1 GB): tell the user before the first one.
3. Write `trips/YYYY-MM-DD_short-name/trip.yaml` (day unknown: `trips/YYYY-MM_short-name`, or no date at all; do
   not invent a day) (templates: `examples/*/trip.yaml`). Fields (the
   Portuguese name in brackets also works):
   - `name` [nome], `short_name` [nome_curto] (used for the file names), optional `map_name` [nome_mapa]
     (≤ 20 ASCII characters; default: readable form of `short_name`), `type: trekking` or `type: car` [tipo:
     carro] (road trip), `states: [RJ, ...]` [ufs] (Brazilian states, for CNES), `margin_km` [margem_km] (detail
     band around the track), `search_km` [busca_km] (radius for hospitals, police, fuel).
   - `points:` [pontos] list of `{name, lat, lon}` in route order; comment the source (OSM node/way).
   - `trail:` [trilha] one of:
     - `names: [regex, ...]` [nomes] of OSM trails/route relations near the points, with `segment: [i, j]`
       [trecho] to use only the part between points i and j;
     - `network: true` [rede] + `segment: [i, j]` when the trails have no name: the track follows the OSM trail
       network through the points in order;
     - a source GPX (e.g. downloaded by the user from Wikiloc) in `trips/DIR/source-gpx/*.gpx` [gpx-origem]: it
       becomes the main track.
   - `route: out-and-back` [percurso: ida-e-volta] (back the same way: the drive back leaves from the trailhead),
     `route: traverse` [travessia] (ends somewhere else: the drive back leaves from the end of the trail) or
     `route: loop` [circuito]. Always write it for a hike: without it the script guesses from the distance
     between the ends of the track, and a one-way track to a summit or lake looks like a traverse.
   - `car_stop: {name, lat, lon}` [carro_ate]: where the car is left. Always write it for a hike, even when it is the
     trailhead itself. The walk starts there: if the car stops before the trail, the walk to it is added; if a GPX
     was recorded from the car, the driven part is taken out. In a traverse, `car_stop_end` [carro_fim]: where the
     car (or the ride) waits at the end.
   - `vehicle: 4x4` [veiculo], only if the user says so: rough and 4x4 stretches stop counting as obstacles.
   - optional `contours: {step: 10}` [curvas: {passo}] (contour step), `start:` [partida] (start; otherwise the
     drive starts from home). When the user sleeps near the trail (hotel, town), use that place as `start`.
4. **How far does the car get?** For a hike, run `bin/tripmap access trips/DIR` (a few minutes; it generates
   nothing). It lists what OSM shows on the way of the car (closed or private gates, roads closed to cars or for customers only, 4x4
   stretches, with coordinates), nearby car parks, and whether the GPX seems to have been recorded from the car. Tell the user
   what it found in one or two sentences and **ask, as its own question in the proposal, how far the car gets**, suggesting the most
   likely place (the trailhead, a car park, the point before the obstacle). OSM is incomplete and sometimes wrong: a
   gate on the map may be always open, and no gate on the map does not mean the way is free. So never move the car
   stop on your own because of OSM, and never hide what it shows; what the user knows about the road wins. With
   no readable start it checks from the nearest town, which is enough for this question; do not conclude that the user has no
   home set (the sandbox may hide the file): ask only whether they leave from home or from somewhere else. If `access` fails, ask anyway. If the user does not know, use the trailhead, leave
   `car_stop` out and say that the point is not confirmed. If the answer changes `car_stop` or `vehicle`, write it down; there is no need to
   run `access` again.
5. **Show the proposal to the user and wait for confirmation** before generating (points, segment, type, route
   out-and-back/traverse, start of the drive, where the car stops, radii). Also say in which language the sheet and the names on the
   device will come out (`bin/tripmap lang`); if that is not the language the user writes in, offer to generate
   in theirs (`bin/tripmap trip trips/DIR --lang pt-BR`, or `es`/`en`) and tell them how to fix it for good
   (`TRIPMAP_LANG` in `home.local.env`, which they edit themselves).
6. **Responsibility:** end the proposal with this notice, in the user's language (`sources.notice` in `locales/`): "For support
   only. You are responsible for your own safety: check the information before you leave, and carry a map, a compass and a way
   to call for help." Say it again when you deliver the trip. Never tell the user that a route, a water source or a
   crossing is safe: say what the data shows and how old it is.

## 2. Base map
`bin/tripmap trip` warns if the base map of the trip's country does not exist or is older than `BASE_MAX_DIAS`
(90) days. If it warns, tell the user and ask whether to generate it (`bin/tripmap base`, Brazil, ~40 min;
another country: `bin/tripmap base --country pe`). Do not generate it on your own: it is a separate, long job, so
ask it as its own question, and a plain "go ahead" to the trip is not a yes to the base map. Without it
the trip is still generated, but the device has no streets on the way to the area. The base map is transparent (draw priority 26) so it does not hide
TS-Brasil (opaque, 25).

## 3. Generate
```
bin/tripmap trip trips/YYYY-MM-DD_short-name
```
Run `trip`, `access`, `search` and `base` outside the sandbox **from the first try** (ask for the user's approval as usual): inside it, the
official sources (health, protected areas, borders) are blocked and the map comes out with fallbacks. If a source
failed with 403 or a proxy error, that was the sandbox, not the source: say so and offer to generate again outside
it; do not report the source as broken. If the user does not approve, give them the command to run themselves.
Run it in the background (it can take 2 to 30 min) and wait for it to finish before answering. Options: `--no-cnes`, `--no-contours`, `--no-drive`,
`--input FILE.osm.pbf`. Output in `trips/DIR/output/` (`saida/` in an older trip): `<name>_mapa.img`, `<name>_curvas.img`,
`<name>_rota.gpx`, `<name>_ida_volta.gpx`, `<name>_ficha.pdf` (emergency sheet), `relatorio.txt` (report). One track in `_ida_volta.gpx` is right when the way back is the
same road in reverse (only a traverse has a second track): do not report it as missing. Read
`relatorio.txt` (counts, warnings, names on the device and families) and report only numbers and warnings,
never coordinates of the start.

If the report or the sheet says there are no contacts (or no holder name), tell the user once and offer to open the file for them: `bin/tripmap edit contacts`
creates `contacts.local.env` from the empty template (never overwrites) and opens it in the text editor, where they fill it in themselves (name, blood
type, allergies, contacts), save and close. Same with `bin/tripmap edit home` for `home.local.env` when there is no start and no home. Never ask for
these data in the chat, never fill the file for them, and do not send them to a terminal to copy files. Run `edit` outside the sandbox.

To regenerate only the sheet (e.g. in another language), on a trip already generated:
`bin/tripmap sheet trips/DIR --lang en` (a few seconds).

**Warnings in the report** (`aviso:` lines) go to the user in plain words, above all: no drive route
(`drive there and back not generated`), a drive found only with a wide margin (check the route), an obstacle on the way of the car or a detour to avoid one
(say what, where and how far from the trail, and that it comes from OSM), a walk between the car and the trail that
is not counted, a GPX recorded at car speed, a trip treated as
a traverse (if they come back the same way, add `route: out-and-back` and generate again), nearest hospital far
away, no escape route. Do not work around a failed step with your own scripts: say what failed and offer to report it
in the repository. If the result looks wrong (track in pieces, hospitals only across the border...), explain it and
propose the change; change what the user confirmed (points, segment, radii, route) and generate again only after
they agree.

**Dates of the data:** the "Sources and dates" block of the report says how old each source is. On delivery, tell the
user the date of the OpenStreetMap data and anything old or with no date that matters for this trip (emergency numbers,
hospitals, park rules). Do not guess a date the block says is not stated.

**Failed sources:** if the report ends with `fontes_com_falha:` greater than 0, tell the user, prominently,
which source failed (name, package, address, error) and what was used instead (cache, next source, OSM): the
map was generated, but that part may be outdated or incomplete. Offer: (1) to test again with
`bin/tripmap check --network <package>`; (2) to open the issue with the link at the end of the report
(already filled in, with source data only); (3) if you find the new address on an official page, to prepare
the fix in `scripts/fontes.py` following `CONTRIBUTING.md`. Do not switch sources or accept a new site's terms
without asking.

## 4. Preview
Offer the preview and run it only after the user agrees: it adds maps to their BaseCamp or QMapShack.
- BaseCamp: `bin/tripmap preview trips/DIR` (installs "<Name> - Trip/Contours/Road", in the user's language, in
  `~/Library/Application Support/Garmin/Maps/`). If BaseCamp is open, ask the user to quit it with Cmd+Q (do not
  quit it by script) and reopen it; the maps appear in the map selector, and the GPX is imported in
  My Collection.
- QMapShack (Linux, or macOS without BaseCamp): the same command copies the maps to a folder and prints the steps;
  pass them on to the user. With neither program, it stops and prints how to install one: do not skip the preview.
- Sheet: open the PDF for the user (`bin/tripmap open FILE`); you may only inspect it from page 3 on, or a sheet generated with
  fictitious contacts.

Then, to take it to the device, use the install-trip skill.
