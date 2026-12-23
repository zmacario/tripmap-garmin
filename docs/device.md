# On the device

[Português](pt-BR/device.md)

Tested on a GPSMAP 64s with a microSD card, connected to a Mac.

## Install

Connect the Garmin by USB in mass storage mode and run `bin/tripmap doctor`: the last lines say whether it was found. Then:

```
bin/tripmap install trip trips/DIR
bin/tripmap install base --country pe
```

If the device has more than one volume, such as the internal memory and the card, add the one you want at the end, e.g.
`"/Volumes/GARMIN SD"`.

- Every file is checked after the copy.
- Installing a trip replaces the previous trip. Each country's base map stays.
- The installer removes only files it installed itself, and only after checking the new ones. Other maps are not touched.

Eject the device, **turn it off and on**, and enable the maps in Setup > Map > Map Information.

**Models that use MTP** (GPSMAP 66/67, Fenix, eTrex Touch) do not appear as a drive. Copy the `.img` files to `Garmin/` and
the GPX files to `Garmin/GPX` by hand. This has not been tested.

## Which maps to enable

- **"<Name> - Trip"**: the detailed map of the area. In Portuguese, "Roteiro"; in Spanish, "Ruta".
- **"<Name> - Contours"**: the contour lines, which go on top. In Portuguese and Spanish, "Curvas".
- **The base map of the country**: main roads, towns and help points. It is transparent, so it does not hide a street map
  below it.

## Preview on the computer

`bin/tripmap preview trips/DIR` prepares the maps for BaseCamp (Mac) or QMapShack. If BaseCamp is open, quit it with Cmd+Q
first: it reads new maps only when it starts. The preview adds a "Road" map with the way there, which includes the roads
around your home.

## TS-Brasil (optional, Brazil only)

[TS-Brasil](https://www.tracksource.org.br/desenv/tabela_mapsets.php) is a free street map made by Tracksource. It belongs
to them (CC BY-NC-ND 2.5 BR) and is copied without changes. You accept the licence and download it from their site: the
row "Para cópia direta na memória do GPS Garmin ou no cartão SD".

```
bin/tripmap install tsbrasil                                 # compares your version with the one on the site
bin/tripmap install tsbrasil --file ~/Downloads/FILE.zip     # replaces it
```

The script keeps a copy of the current version in `backup/tsbrasil/` and asks before replacing it.

## Problems

**Streets are missing, even with only one street map enabled.** On the map screen: MENU > Setup Map > MENU > Restore
Defaults, and then **turn the device off and on**. Without restarting, nothing changes. This resets only the display
options, and does not delete maps, tracks or waypoints.

**One map hides another.** Two opaque maps with the same draw priority do that. Disable one of them. To see the priority
and transparency of a file: `tools/venv/bin/python3 -I scripts/info_img.py MAP.img`.

**The device is not found.** Check the cable and the mass storage mode. On Linux, the volume must be mounted under
`/media`, `/run/media` or `/mnt`.

**BaseCamp does not show the map.** Quit with Cmd+Q and open it again. The maps are in the map selector, and the GPX has to
be imported (File > Import).
