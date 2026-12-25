# Where the data comes from

[Português](pt-BR/sources.md)

You download everything from the original sources when you build a map. The project does not host or distribute maps.

## The country decides

The country where the trip starts chooses the **country package** in `regions/`, which lists official sources in order of
preference. OpenStreetMap is always the base of the drawing, and the fallback for the rest. A country without a package
uses only OpenStreetMap and global elevation, and the sheet shows 112 with a note to check the local number.

| Country | Health | Protected areas |
|---|---|---|
| Brazil | CNES/DataSUS | parks curated by hand (`regions/br/dados/parques.yaml`) |
| Argentina | REFES/SISA | IGN |
| Chile | DEIS/MINSAL | SNASPE |
| Peru | IPRESS/SUSALUD. About 40% of the facilities have coordinates | SERNANP, from a 2023 copy published by the World Bank |
| Uruguay | ASSE, public network only | SNAP |
| Paraguay | OpenStreetMap only | SIAM/MADES. The first run takes several minutes |
| Bolivia | OpenStreetMap only | SERNAP, from a copy published by MapBiomas Bolivia |

Paraguay and Bolivia have no official health source here because none of those tried could be downloaded. Bolivia has no
national ambulance number, so its sheet lists the services of three cities.

The curated parks of Brazil are only at the beginning: one park so far, based on secondary sources. The sheet shows the
source and the date of the last check.

The map data comes from the smallest Geofabrik extract that covers the trip and the way from the start, or from several,
when the trip crosses regions or borders.

## Hospitals and phone numbers

- The same hospital in OpenStreetMap and in an official database becomes one entry, with the phone number from either.
- A health post is not presented as a hospital. The sheet says which one it is.
- With nothing in the search area, the sheet lists the nearest ones up to 250 km away, preferably in the same country: the
  closest hospital in a straight line may be across a border.

## Elevation

The contour lines use the first source that answers:

| Source | Resolution | Notes |
|---|---|---|
| `anadem` | 30 m | South America. Shows the ground, without the trees. First choice in the seven countries |
| `copernicus` | 30 m | World. Measures the top of the vegetation. First choice elsewhere |
| `view1`, `view3` | 90 m in South America | Viewfinder Panoramas. Last fallback |

## When a source fails

The map is still built. The script uses an older download, the next source or OpenStreetMap, and tells you at the end:

- the report lists the source, the error, what was used instead, and a link to report it on GitHub, already filled in with
  data about the source only;
- the sheet shows the failure in red when it affects health, protected areas or elevation.

Try again later with `bin/tripmap check --network pe` (the code of the country). If it keeps failing, use the link.

## How old is the data

The report and the last page of the sheet have a "Sources and dates" block. For each source it shows:

- **the date of the data**, when the source gives one: the date of the OpenStreetMap extract, the newest record of the health
  register, the date of the file on the official portal. Otherwise the block says "Data date not stated by the source";
- **the date of the download**, because some sources are kept on your computer and used again: OpenStreetMap for 7 days, the
  health registers until the end of the month, protected areas for 30 days (180 in Paraguay), and elevation and country outlines
  with no time limit;
- for the emergency numbers and the hand-made parks, **the date someone checked them**.

When a trip needs more than one OpenStreetMap extract, page 1 shows the date of the oldest one.

## Credits

- **OpenStreetMap:** © OpenStreetMap contributors, ODbL 1.0, through Geofabrik.
- **Elevation:** ANADEM v1 (ANA/UFRGS); Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
  2014-2018, provided under COPERNICUS by the European Union and ESA; Viewfinder Panoramas; NASA SRTM.
- **Country outlines:** Natural Earth.
- **Official sources:** the ones in the table above.

[NOTICE](../NOTICE) has the full list, with licences and addresses. The code reads the addresses from `scripts/fontes.py`.
