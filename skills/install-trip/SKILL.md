---
name: install-trip
description: Installs on the Garmin GPSMAP 64s (GARMIN SD card) the maps and GPX of a trip already generated, the base map or a new version of TS-Brasil, and solves display problems on the device. Use it only when the user asks in writing to install or replace maps on the Garmin, in any language (e.g. "install the Serra Fina maps", "instala o roteiro no Garmin", "instala el mapa base del Perú").
license: MIT
---

# Install on the Garmin

**Language:** always answer the user in the language they write in. The scripts' messages follow `TRIPMAP_LANG`
(or the system language; English by default).

The program is `${CLAUDE_PLUGIN_ROOT}/bin/tripmap`: wherever this skill says `bin/tripmap`, run that path, in quotes. `cd` first to the
folder that `"${CLAUDE_PLUGIN_ROOT}/bin/tripmap" folder` prints, where the user's `trips/`, `base/` and `backup/` are. Write to
the device only with the user's **written order** for that installation, with the Garmin connected (volumes
`/Volumes/GARMIN` and `/Volumes/GARMIN SD`). On Linux they are
under `/media/$USER/` or `/run/media/$USER/`: use that path instead of `/Volumes` below. Everything here runs outside
the sandbox (access to the device). "Garmin connected by USB, but no volume" means a model that uses MTP (not
supported: copy by hand) or a volume that is not mounted.

## Rules
- Never touch third-party files on the device: `gmapsupp.img` (TS-Brasil) only through `bin/tripmap install tsbrasil`,
  `BirdsEye/`, `gmapbmap.img` in the internal memory. The installer only removes what it installed itself
  (`Garmin/tripmap-garmin.manifest`; older versions wrote `roteiro-garmin.manifest`, which is renamed on the
  next install), and only after checking the new copy.
- Before installing, record the SHA-256 of the files that should not change; afterwards, check they did not.
- Do not read `home.local.env`/`casa.local.env` or `contacts.local.env`/`contatos.local.env`; do not publish
  GPX files or sheets.

## Trip or base map
First `bin/tripmap doctor`: it only reads, and its last lines say whether a Garmin is connected and where its volumes
are mounted. No Garmin: tell the user to connect it by USB and wait for the volumes; do not try to install.
```
bin/tripmap install trip trips/YYYY-MM-DD_short-name "/Volumes/GARMIN SD"   # an older roteiros/DIR works too
bin/tripmap install base "/Volumes/GARMIN SD"                 # latest Brazil base map in base/
bin/tripmap install base --country pe "/Volumes/GARMIN SD"    # another country; installing one keeps the others
```
Every file is checked by SHA-256. Then: `sync`, `diskutil eject` both volumes and tell the user to **turn the
device off and on** and enable the maps in Setup > Map > Map Information (the names are in `nome_no_aparelho`
of the trip's `relatorio.txt`, e.g. "<Name> - Roteiro"/"<Name> - Curvas" in Portuguese, "<Name> - Trip"/
"<Name> - Contours" in English, and the country's base map, e.g. "Brasil Vida Base").

## TS-Brasil (optional, Brazil only)
- `bin/tripmap install tsbrasil --check` compares the card's version with the one on the Tracksource site.
- The download is the user's: the site asks to accept the licence (CC BY-NC-ND 2.5 BR); do not accept it for
  them. Variant "Cartão SD".
- `bin/tripmap install tsbrasil --file ~/Downloads/gmapsupp_vYYMM.zip "/Volumes/GARMIN SD"`: checks the
  signature, makes a backup in `backup/tsbrasil/<version>/` only if there is no copy with the same SHA-256 yet,
  asks for confirmation (or `TSBRASIL_SIM=1` when the user already confirmed in writing), copies and checks.
  Takes ~7 min. To go back to a previous version: `--file backup/tsbrasil/<version>/gmapsupp.img`.

## Troubleshooting
- **Streets missing** even with only TS-Brasil enabled: on the map screen, MENU > Setup Map > MENU >
  Restore Defaults **and then turn the device off and on**: without restarting it has no effect. It does not
  delete maps, tracks or waypoints. Do this before replacing files on the card.
- Check family, draw priority and transparency of a map: `tools/venv/bin/python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/info_img.py" MAP.img` (read only). Opaque maps
  with the same priority hide each other; the base map must be transparent.
- **BaseCamp does not show the map or the GPX:** quit with Cmd+Q and reopen; the maps are in the map selector,
  the GPX in My Collection (File > Import).
- Volume does not appear: check the cable and the device's mass storage mode (`diskutil list external`).
