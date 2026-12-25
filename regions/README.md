# Country packages

Each country has a folder in `regions/`, named after its 2-letter ISO 3166-1 code in lower case. The country where the trip
starts chooses the package. Without a package, `regions/_global.yaml` applies.

A package holds no maps. It says **where** to download the official data of that country, in what order, and which emergency
numbers go on the sheet.

## region.yaml

The field names are in Portuguese and cannot be translated, because the scripts read them. The comments below explain each one.

```yaml
# Country package of Chile.
# Mantenedor: <GitHub login>. Numbers checked at <official page> (YYYY-MM-DD).
nome: Chile                     # name of the country, as the user sees it
iso: CL                         # ISO 3166-1 alpha-2, same as the folder name
idioma: es                      # language of whoever comes to help (pt-BR, es, en): the emergency part of the sheet repeats in it
mapa:                           # map
  pais_nome: Chile              # country name written in the .img
  pais_abrev: CHL               # ISO 3166-1 alpha-3
  mao: right                    # side of the road: right or left
  tags_nome: name,name:es,int_name   # OpenStreetMap tags for the name, in order, no spaces
  familia_base: 6332            # optional: Garmin family of the base map, 6300 to 6399, different in each country
emergencia:                     # emergency: label and "number", always in quotes. Replaces the whole global list
  SAMU: "131"
  Bomberos: "132"
emergencia_fonte:               # where the numbers come from, shown in the "Sources and dates" block
  nome: "CONAF (conaf.cl)"      # name of the source, as the user sees it
  dados: "2025-03"              # optional: date the source gives (YYYY, YYYY-MM or YYYY-MM-DD). Leave it out if it gives none
  conferido: "2026-12-18"       # day you checked it
fontes:                         # sources: ids of scripts/fontes.py, in order of preference
  saude: [deis_cl, osm]                         # health
  areas_protegidas: [snaspe_cl, osm]            # protected areas
  relevo: [anadem, copernicus, view1, view3]    # elevation
parques: dados/parques.yaml     # optional: parks curated by hand (ODbL 1.0, with dados/LICENSE)
```

Keep the word `Mantenedor:` (maintainer) and the date in the comment: the check looks for them.

`bin/tripmap check <country>` verifies that:

- there are only the fields above, `iso` matches the folder, and `pais_abrev` has 3 letters;
- the numbers are in quotes and look like phone numbers, and `emergencia_fonte` has a name and the date of the check;
- each source exists in `scripts/fontes.py` and is global or from the same country;
- there is a fallback at the end: `osm` for health and protected areas, `view1`/`view3` for elevation (only a warning);
- `parques.yaml`, if there is one, has `id`, `nome`, `verificado_em` (date of the check), `fontes` (links) and valid coordinates.

Without `familia_base` the country works, but `bin/tripmap base --country` cannot build its base map.

## Sources available

| id | What it is | Country |
|---|---|---|
| `cnes` | CNES/DataSUS, health facilities | BR |
| `deis_cl` | DEIS/MINSAL, health facilities | CL |
| `refes_ar` | REFES/SISA, health facilities with coordinates | AR |
| `ipress_pe` | IPRESS/SUSALUD, with category, opening hours and phone. About 40% have coordinates | PE |
| `asse_uy` | ASSE, health facilities of the public network only | UY |
| `curados` | the package's own `dados/parques.yaml` | any |
| `snaspe_cl` | SNASPE/CONAF, from the server of the environment authority (SMA) | CL |
| `ign_ar` | IGN, protected areas | AR |
| `anp_pe` | SERNANP, 2023 copy published by the World Bank (SERNANP's own server was down) | PE |
| `snap_uy` | SNAP, Ministry of Environment | UY |
| `siam_py` | SIAM/MADES. Reads one page per area, and keeps the whole country for 180 days | PY |
| `sernap_bo` | SERNAP, national areas, copy published by MapBiomas Bolivia (CC BY 4.0) | BO |
| `anadem` | ANADEM v1, ground without vegetation, 30 m | South America |
| `copernicus` | Copernicus DEM GLO-30 | world |
| `view1`, `view3` | Viewfinder Panoramas | world |
| `osm` | OpenStreetMap, always the base of the drawing | world |

A new source needs an entry in `scripts/fontes.py` and code that reads its format, for example in
`scripts/saude_oficial.py`. See [CONTRIBUTING.md](../CONTRIBUTING.md).
