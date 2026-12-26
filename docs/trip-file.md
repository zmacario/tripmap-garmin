# The trip file

[Português](pt-BR/trip-file.md)

Each trip is a folder in `trips/` with a `trip.yaml`. The usual name is `trips/YYYY-MM-DD_short-name`. If you do not know
the day, leave it out. With Claude Code you do not need to write this file: you describe the trip and check the proposal.

The [examples](../examples) are complete files to copy from.

## Fields

| Field | What it is |
|---|---|
| `name` | the title on the sheet |
| `short_name` | used for the file names, e.g. `laguna-69` |
| `map_name` | optional: the name on the device, up to 20 characters without accents. By default it comes from `short_name` |
| `type` | `trekking` or `car` (a road trip) |
| `route` | `out-and-back`, `traverse` (ends somewhere else) or `loop`. Always set it for a hike. Without it, the script guesses, and a one-way track to a summit looks like a traverse |
| `points` | list of `{name, lat, lon}`, in order |
| `trail` | how to get the track: see below |
| `start` | `{name, lat, lon}` where the drive starts. Without it, the drive starts at your home |
| `car_stop` | `{name, lat, lon}` where the car is left |
| `car_stop_end` | in a traverse, where the car or the ride waits at the end |
| `vehicle` | `4x4`, if it is one. Rough stretches then stop counting as obstacles |
| `margin_km` | how far the detailed map goes around the track |
| `search_km` | how far to look for hospitals, police and fuel |
| `contours` | `{step: 20}`, the distance between contour lines in metres |
| `states` | Brazil only: list of states, e.g. `[RJ, MG]`, for the national health database |

To find coordinates, search by name in the OpenStreetMap data: `bin/tripmap search "laguna 69" -9.0 -77.6 30` looks within
30 km of that point.

## Where the track comes from

Choose one:

- **A GPX file.** Put it in `trips/DIR/source-gpx/`. It becomes the main track. Files from Wikiloc and similar services
  are for your personal use: do not publish them.
- **The trail network of OpenStreetMap.** The track follows the trails through your points, in order:
  ```yaml
  trail:
    network: true
    segment: [0, 2]     # from point 0 to point 2
  ```
- **The name of a trail in OpenStreetMap.** Each name is a search pattern, without accents. `segment` keeps only the part
  between two points:
  ```yaml
  trail:
    names: ["santa cruz"]
    segment: [0, 1]
  ```

## Where the car stops

Set `car_stop` for every hike, even when it is the trailhead. The walk starts there:

- if the car stops before the trail, the walk to the trail is added;
- if a GPX was recorded from the car, the driven part is taken out.

`bin/tripmap access trips/DIR` shows what OpenStreetMap knows about the way: closed or private gates, roads closed to cars,
rough stretches and nearby car parks. It takes a few minutes and builds nothing.

An obstacle never cancels the route, because the map may be wrong. The drive goes around it if the detour is reasonable,
and otherwise goes through it. The report explains why. An obstacle that stays on the way also appears on the sheet and in
the GPX. If you know the road, trust what you know.

## Options of `bin/tripmap trip`

| Option | What it does |
|---|---|
| `--no-contours` | no contour map |
| `--no-drive` | no drive there and back |
| `--no-cnes` | no official health database: OpenStreetMap only |
| `--input FILE.osm.pbf` | uses this OpenStreetMap file instead of downloading one |
| `--lang xx` | `en`, `pt-BR` or `es`, just this once |

## What comes out

| File in `output/` | What it is |
|---|---|
| `<name>_mapa.img` | the map |
| `<name>_curvas.img` | the contour lines |
| `<name>_rota.gpx` | the track and the useful points |
| `<name>_ida_volta.gpx` | the drive there and back. When you come back the same way, it has one track, to follow in reverse; in a traverse, the way back is a second track. If you leave from home, it contains your home |
| `<name>_ficha.pdf` | the emergency sheet, with your contacts and medical data |
| `relatorio.txt` | the report: counts, warnings and failed sources |

To make only the sheet again, for example after changing a contact: `bin/tripmap sheet trips/DIR`.
