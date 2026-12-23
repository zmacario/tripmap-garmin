# tripmap-garmin

**English** · [Português](README.pt-BR.md) · Español: the sheet and the messages also come out in Spanish (see "Language").

Garmin maps for the **GPSMAP 64s**, generated **per trip** (e.g. "trek to Morro do Açu"), focused on outdoor
adventure and on being reliable in a survival situation: life-support points, trails with difficulty, contour
lines, park gates and parking. Everything runs on your own computer (macOS or Linux); no map is distributed.

## Language
Script messages, the emergency sheet and the names that go to the device (HOSP/PS, WATER/AGUA...) come out in
English, Portuguese or Spanish (`locales/en.yaml`, `locales/pt-BR.yaml`, `locales/es.yaml`):
- `TRIPMAP_LANG` in `home.local.env` or `config.env` (`en`, `pt-BR` or `es`), or on the command line, just that
  once: `bin/tripmap trip trips/... --lang es` (or `TRIPMAP_LANG=es bin/tripmap trip trips/...`);
- empty: the system language (on macOS, System Settings > General > Language & Region; on Linux, `LANG`); any
  other language falls back to English.

The language follows the user, not the country of the trail. The emergency part of page 1 of the sheet (title,
"if I am unconscious, call", holder and medical data) is repeated in the language of the country (`idioma` in
`regions/<country>/region.yaml`) for whoever comes to help; without a country package, the copy is in English.
Names that come from OSM and from official databases stay as they are. To regenerate only the sheet in another
language:
`bin/tripmap sheet trips/DIR --lang en`.

Older Portuguese names keep working, so trips and settings made before still run unchanged: `roteiros/DIR/`
with `roteiro.yaml` (fields `nome`, `pontos`, `trilha`...), output in `saida/` (a trip that already has it keeps
writing there), `gpx-origem/`, `casa.local.env` (`CASA_LAT`/`CASA_LON`) and `contatos.local.env` (`TITULAR_*`,
`CONTATO1_*`...). The scripts in `scripts/` keep their names and options; `bin/tripmap` is the English front.

## Layout
```
config.env            general settings (versioned)
home.local.env        starting point (HOME_LAT, HOME_LON), passwords and your own settings (local, outside Git)
contacts.local.env    emergency contacts and medical data (blood type...) for the sheet (local, outside Git)
*.local.env.example   empty templates of the two files above: copy and fill in
bin/tripmap           the command for everything (bin/tripmap help)
scripts/              tools (bash + Python)
locales/              messages in each language
regions/              country packages: official sources, emergency numbers, curated parks
style/base            rules added to mkgmap's default style
style/curvas          style of the contour layer
base/                 <country>-base_YYYY-MM.img: light country map, permanent fallback on the device
trips/YYYY-MM-DD_short-name/
    trip.yaml  source-gpx/  output/{name_mapa.img, name_curvas.img, name_rota.gpx, name_ida_volta.gpx, name_ficha.pdf}
```

## Usage
```
bin/tripmap setup                # installs Java, mkgmap, splitter and the Python libraries (see Systems)
bin/tripmap doctor               # checks this computer: what is missing and the command that installs it
bin/tripmap test                 # smoke test, no internet (tests/teste_rapido.sh)
bin/tripmap base                 # downloads the Brazil OSM extract and builds base/brasil-base_YYYY-MM.img
bin/tripmap base --country pe    # base map of another country with a package (regions/pe): base/pe-base_YYYY-MM.img
bin/tripmap trip trips/YYYY-MM-DD_short-name   # maps, contours, GPX and emergency sheet of a trip
bin/tripmap access trips/YYYY-MM-DD_short-name   # how far the car gets, per OSM, before generating
bin/tripmap sheet trips/YYYY-MM-DD_short-name  # only the emergency sheet again (a few seconds)
bin/tripmap preview trips/YYYY-MM-DD_short-name   # preview in BaseCamp (Mac) or QMapShack
bin/tripmap install base         # copies to the device (USB, mass storage), checks SHA-256
bin/tripmap install base --country pe   # each country has its own; installing one keeps the others
bin/tripmap install trip trips/YYYY-MM-DD_short-name
bin/tripmap search "text" LAT LON [RADIUS_KM]  # places and trails by name in OSM
```
The installer only removes from the device files it installed itself (`Garmin/tripmap-garmin.manifest`; the older `roteiro-garmin.manifest` is renamed on the next install), and
only after checking the new copy. Maps from other sources are never touched. With Claude Code, the
`create-trip` and `install-trip` skills (in `skills/`) do all of this from a conversation, in your language.

### Where the car stops
`car_stop: {name, lat, lon}` in `trip.yaml` says where the car is left (`car_stop_end`, where it waits at the end of a
traverse; `vehicle: 4x4`, if it is one). The walk starts there: the way on foot to the trail is added, and the part of a
GPX recorded from the car is taken out. The drive reads gates, access bans, private roads and 4x4 stretches from
OpenStreetMap. They never close the route, because OSM is incomplete and sometimes wrong: the drive goes around them when
the detour is reasonable, and otherwise goes through; in both cases the report says why, and an obstacle left on the route
also goes to the sheet and the GPX. `bin/tripmap access` shows the same before generating.

### Systems
macOS (Intel and Apple Silicon) and Linux; Windows is not supported.

| | macOS | Linux |
|---|---|---|
| osmium, Python | `setup` installs them with Homebrew | `setup` prints the `apt`, `dnf`, `pacman` or `zypper` command (it never uses sudo) |
| Java 11+ | the system's; otherwise Temurin 21 in `tools/` | same |
| Device | `/Volumes/GARMIN` | `/media/$USER`, `/run/media/$USER`, `/media` or `/mnt` |
| Preview | BaseCamp; without it, QMapShack | QMapShack |

Downloaded tools have fixed versions and SHA-256 in `scripts/tools.lock`. Tested on macOS Intel and on Ubuntu 24.04
(x64). **Not yet tested on a real machine:** Apple Silicon, Linux on ARM and other distributions; reports are welcome.
Devices that connect by MTP (GPSMAP 66/67, Fenix, eTrex Touch) are detected but not supported by the installer.

### Transparent base map
The base map is a transparent layer (draw priority 26, in `config.env`): it sits on top of TS-Brasil (opaque,
priority 25) without hiding its streets, and only adds roads, towns and help points. To check family, priority
and transparency of any .img: `scripts/info_img.py MAP.img`.

### Map names on the device
Each trip shows up in Setup > Map > Map Information with its own name, e.g. "Serra Fina - Roteiro" and
"Serra Fina - Curvas". The suffix follows the language ("Trip"/"Contours" in English, "Roteiro"/"Curvas" in Portuguese). The name
comes from the optional `map_name` field of trip.yaml (up to 20 characters,
no accents) or from `short_name`. Each trip uses its own Garmin families (7000–9701, derived from `short_name`),
the same as in the BaseCamp preview.

### Regions and country packages
The country where the trip starts decides the sources. `scripts/regiao.py` uses the Geofabrik index
(`data/osm/index-v1.json`, downloaded by `scripts/indice_geofabrik.sh`) to find the smallest extract that covers
the search area and the way from the start, or several extracts when the trip crosses regions or borders (merged
with `osmium merge`). Coordinates outside every extract stop the run with a clear message.
- `regions/_global.yaml`: global core (OSM, global elevation, emergency 112), used where there is no package.
- `regions/<country>/region.yaml`: country package with that country's official sources in order of preference
  (e.g. `regions/br`: CNES, curated parks in `regions/br/dados/parques.yaml`, numbers 192/193/190/199). Packages:
  Brazil, Argentina, Chile, Peru, Uruguay, Paraguay and Bolivia.
- The trip report shows the region, the country and the package used.
- An official source that fails (server down, address or format changed) does not stop the run: the cache, the
  next source or OSM is used, and the end of the report lists the source (country, package, address, error, what
  was used instead) with a link to report it on GitHub. The sheet shows the failure in red when it affects
  health, protected areas or elevation.
- Addresses of all sources: `scripts/fontes.py`. Package format: `regions/README.md`. Check a package:
  `bin/tripmap check [country] [--network]`. Fixes from users: `CONTRIBUTING.md`.

### Elevation and contour lines
Contours use the first elevation source available in the package order (`fontes.relevo`), or `DEM_FONTES` in
`config.env`/`home.local.env` (or `DEM_SOURCES`), if set:
- `anadem`: ANADEM v1 (ANA/UFRGS), 30 m, **terrain** model (no trees), South America. Default in South America.
- `copernicus`: Copernicus DEM GLO-30, 30 m, world (measures the top of the vegetation). Default elsewhere, and fallback.
- `view1`/`view3`: Viewfinder Panoramas (90 m in South America), no sign-up. Last fallback.

`scripts/relevo.py` reads from the server only the 1-degree tiles that touch the area, fills gaps with the next
source and caches them in `data/hgt/RELEVO_<sources>/`. Without network or without `rasterio`, it falls back to
Viewfinder through pyhgtmap and warns. The credit of the elevation used goes into the contour map and the sheet.

### Hospitals, phone numbers and parks
- CNES (Brazil): the Open Data API answers are cached monthly in `data/cnes/YYYYMM/`. The drive there and back
  uses the hospitals and emergency rooms of every state of the trip.
- The same hospital in OSM and in an official database (within 150 m, or a similar name within 1.5 km) becomes
  one, with the phone number from either source (`scripts/saude.py`).
- `regions/br/dados/parques.yaml` (versioned, public data only, curated by hand): contacts, rules and gates of
  parks. A gate inside the trip polygon goes into the GPX and the sheet gets the park section, with the source,
  the date of verification and the reliability.
- Chile, Argentina, Peru and Uruguay: official health facilities (`scripts/saude_oficial.py`: DEIS/MINSAL,
  REFES/SISA, IPRESS/SUSALUD and ASSE), cached monthly in `data/saude/<source>/YYYYMM/`, added to OSM. Official
  protected areas (`scripts/areas_oficiais.py`: SNASPE, IGN Argentina, SERNANP, SNAP Uruguay, SIAM Paraguay and
  SERNAP Bolivia) appear in the sheet summary when the track goes through them.
- With no hospital or health post in the search area, the nearest ones in the extract come in (up to 250 km),
  preferably from the official database and from the same country as the trip (Natural Earth outline,
  `scripts/fronteira.py`): a country's extract goes past the border, and the nearest hospital in a straight line
  may be behind a customs post.

### TS-Brasil (Tracksource), optional update
```
bin/tripmap install tsbrasil                      # compares the card's version with the website's
bin/tripmap install tsbrasil --file ~/Downloads/FILE.zip   # replaces it, after downloading
```
TS-Brasil belongs to third parties (CC BY-NC-ND 2.5 BR licence) and is copied unmodified. The site asks you to
accept the licence before downloading, so the download is manual:
https://www.tracksource.org.br/desenv/tabela_mapsets.php, row "Para cópia direta na memória do GPS Garmin ou no
cartão SD". The script checks the .img signature, backs up the current one (only if there is no copy with the
same SHA-256 yet) in `backup/tsbrasil/<version>/` (never deleted), asks for confirmation and checks the SHA-256
on the card.

### Streets missing on the device
If the TS-Brasil streets do not show even with only it enabled in Map Information: on the map screen,
MENU > Setup Map > MENU > Restore Defaults, and **then turn the device off and on** (without restarting the
change has no effect). This only resets the map display options; it does not delete maps, tracks or waypoints.
To check the files: `scripts/info_img.py MAP.img`.

## Licence and sources
- **Code, skills and styles:** MIT licence (`LICENSE`). **Curated data of the country packages
  (`regions/*/dados/`):** ODbL 1.0 (`regions/br/dados/LICENSE`). External tools and their licences: `NOTICE`. No
  third-party program or data is versioned.
- **OpenStreetMap** via Geofabrik (ODbL 1.0, "© OpenStreetMap contributors"). Every generated `.img` carries this
  attribution in the map copyright (visible on the device and in BaseCamp); the GPX files carry it in
  `metadata/copyright` and the PDF sheet in the footer. The contour lines credit the elevation source.
- **CNES/DataSUS**, **DEIS/MINSAL** (Chile), **REFES/SISA** (Argentina), **IPRESS/SUSALUD** (Peru), **ASSE**
  (Uruguay), **SNASPE/SMA** (Chile), **IGN Argentina**, **SERNANP** (Peru), **SNAP** (Uruguay), **SIAM/MADES**
  (Paraguay) and **SERNAP** (Bolivia) open data; elevation **ANADEM v1** (ANA/UFRGS, South America),
  **Copernicus DEM GLO-30** (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under
  COPERNICUS by the European Union and ESA) and **Viewfinder Panoramas**, in this order of preference according to
  the country package.
- **Not used:** Google Maps and BirdsEye (their terms forbid extracting the data).
- **Third-party GPX** (e.g. Wikiloc) are downloaded manually by the user, for personal use, and never go into Git.
- **Sharing generated maps:** the `.img`, GPX and sheets are OSM "Produced Works". Whoever distributes them must
  keep the attribution and takes on the ODbL obligations (https://www.openstreetmap.org/copyright).

## Status
Trips (hiking and road trips), contours, drive there and back, preview, emergency sheet and skills work; packages
for Brazil, Argentina, Chile, Peru, Uruguay, Paraguay and Bolivia tested; three languages (en, pt-BR, es). The
repository is still private.
