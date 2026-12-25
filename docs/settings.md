# Settings and languages

[Português](pt-BR/settings.md)

## Where to change things

`config.env` has the general settings, each with a comment. Do not edit it for your own preferences. Put them in
`home.local.env`, which wins over `config.env` and stays out of Git.

| Setting | What it does |
|---|---|
| `HOME_LAT`, `HOME_LON` | where the drive starts, if the trip has no `start` |
| `TRIPMAP_LANG` | `en`, `pt-BR` or `es` |
| `CONTOUR_STEP` | distance between contour lines, in metres |
| `DEM_SOURCES` | elevation sources, in order. Empty uses the order of the country package |
| `OSM_MAX_DAYS` | age at which map data is downloaded again |
| `BASE_MAX_DAYS` | age at which you are warned that the base map is old |
| `USE_CNES` | `0` turns off the Brazilian health database |
| `MAP_NAME`, `BASE_PRIORITY` | name and draw priority of the base map |

Two variables of the shell also matter: `TRIPMAP_HOME` is the folder of your files when
Claude Code installed the plugin (`~/tripmap-garmin` if not set; in a clone, the clone itself), and
`TRIPMAP_VIEWER` chooses the preview program (`basecamp` or `qmapshack`).

## Language

The messages, the sheet and the names on the device come out in English, Portuguese or Spanish. The first of these that is
set decides:

1. `--lang xx` or `TRIPMAP_LANG=xx` on the command line, just for that run;
2. `TRIPMAP_LANG` in `home.local.env` or `config.env`;
3. the language of the system. Anything other than the three falls back to English.

The language follows you, not the country of the trail. The emergency part of the sheet is repeated in the language of the
country, for whoever comes to help. Names from OpenStreetMap and official databases stay as they are.

To translate the messages into another language, see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Folders

In a clone, everything is in it. If Claude Code installed the plugin, `trips/`, `base/`, `data/`, `tools/`, `work/`, `backup/` and
your `.local.env` files are in `~/tripmap-garmin`, and the rest is in the plugin. `bin/tripmap folder` prints the folder in use.

```
bin/tripmap        the command for everything
trips/             your trips
examples/          trips to copy from
base/              light base maps, one per country
regions/           country packages
locales/           messages in each language
scripts/, style/   the tools and the map styles
skills/            instructions for Claude Code
data/, tools/      downloaded data and programs (safe to delete: they are downloaded again)
work/              intermediate files, including roads around your home
backup/            copies of TS-Brasil taken from the device
```

## Older Portuguese names

The project started in Portuguese. Trips and settings with the older names still work, so you do not need to rename
anything:

- `roteiros/DIR/roteiro.yaml`, with fields such as `nome`, `pontos` and `trilha`;
- output in `saida/` and tracks in `gpx-origem/`;
- `casa.local.env` and `contatos.local.env`.

The scripts, some output files and the fields of the country packages also keep their Portuguese names. `bin/tripmap` is
the English way in.
