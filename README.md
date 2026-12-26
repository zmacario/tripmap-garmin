![tripmap-garmin icon](docs/images/icon.png)

# tripmap-garmin

**A Claude Code plugin that makes Garmin maps, one trip at a time.** It also works from the command line, without Claude.

**English** · [Português](README.pt-BR.md)

It was made with this person in mind: someone with the **Claude app**, a **Mac** and a **Garmin GPSMAP 64**. You can install
and use it without opening a terminal. The test on a real device was on a GPSMAP 64s.

You describe a hike or a road trip, and your own computer builds:

- a detailed map of the area, with trails, water, health care, police, fuel, park gates and parking;
- a contour line map that goes on top of it;
- GPX files with the track, the useful points and the drive there and back;
- an emergency sheet (PDF) to print and carry.

It is a set of command-line scripts, plus a plugin that lets you do all of it by talking to Claude Code. It does not
distribute maps: each person downloads the data from the original sources, for their own use.

![Preview of the Morro do Açu example in BaseCamp: on the left the map with trails, peaks and springs, on the right the contour lines of the same area](docs/images/basecamp-morro-do-acu.png)

*Preview in Garmin BaseCamp of the [Morro do Açu example](examples/out-and-back_morro-do-acu/trip.yaml), in Brazil. On the
left, the trip map: brown dashes are trails, and the horizontal lines mark the national park. On the right, the contour
lines of the same area. BaseCamp shows one map at a time; on the device you see both together. Map data © OpenStreetMap
contributors; elevation ANADEM v1 (ANA/UFRGS) and Copernicus DEM GLO-30 (© DLR/Airbus, ESA).*

![Three pages of the emergency sheet for the Laguna 69 example, with made-up contact data](docs/images/sheet-laguna-69.png)

*Pages 1, 3 and 4 of the PDF sheet for the [Laguna 69 example](examples/out-and-back_laguna-69/trip.yaml), in Peru:
emergency page, trail map with profile, and tables of water, escape routes and fuel. The person and the contact are made
up. Map data © OpenStreetMap contributors.*

## Before you rely on it

**For support only. You are responsible for your own safety: check the information before you leave, and carry a map, a
compass and a way to call for help.**

- Most of the data comes from OpenStreetMap, which volunteers edit. It is incomplete and sometimes wrong. A spring may be
  dry, a gate may be locked, and a trail may no longer exist.
- The sheet lists hospitals, phone numbers, water and escape routes. Something missing from the sheet may still exist, and
  something on it may be closed. Check the emergency numbers and the nearest hospital yourself before you leave.
- Distances to help are in a straight line, unless the sheet says otherwise.
- The "Sources and dates" block, at the end of the sheet and in the report, says how old each piece of data is. When a source
  does not state a date, the block says so.
- Read the warnings at the end of each run. They say what was not found and which source failed.

## What works today

| | Tested | Not tested, or not supported |
|---|---|---|
| Device | GPSMAP 64s, installed from a Mac | Other models that mount as a USB drive may work. Models that use MTP (GPSMAP 66/67, Fenix, eTrex Touch) are detected, but you have to copy the files by hand |
| Computer | macOS on Intel and Ubuntu 24.04, by hand. macOS on Apple Silicon, a Mac with nothing installed (Intel and Apple Silicon) and Linux on ARM, by automatic tests only | Installing on a real Garmin from Linux, the preview on Apple Silicon, and other Linux distributions. Windows is not supported |
| Assistant | Claude Code | Codex and other assistants. The commands work without any assistant |
| Countries | Brazil, Argentina, Chile, Peru, Uruguay, Paraguay and Bolivia, with official sources and emergency numbers for each | Elsewhere it uses only OpenStreetMap and global elevation, and the sheet shows 112 with a note to check the local number |
| Travel | By car and on foot | Boat and plane legs are out of scope |
| Language | English, Portuguese and Spanish, for the messages and the sheet | |

Reports from other devices and systems are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Install

You need a Mac with macOS 12 or newer, or Linux. Keep at least 2 GB free for a trip, or 10 GB for the base map of a large
country. There are three ways, and you only need one.

### In the Claude app, without a terminal

You need the [Claude app for Mac](https://claude.com/download) and a paid plan, because the **Code** tab is part of it.

1. Open the app and click the **Code** tab.
2. Under the text box, choose **Local** (your computer) and a folder. A new, empty folder is fine.
3. Paste this request into the text box, press Enter and approve it when Claude asks:

   ```
   Install a plugin on this Mac by running this command in the terminal:
   "$CLAUDE_CODE_EXECPATH" plugin install tripmap-garmin --marketplace zmacario/tripmap-garmin
   ```

   If the first try fails because the *sandbox* (Claude's protection) does not let it save the plugin, Claude asks to try
   again outside it. This is expected: you can approve.
4. Start a new conversation in the Code tab, again in **Local**, and ask: *"Set up tripmap for its first use."*

If the Mac opens a window offering to install the "command line developer tools", accept, wait until it finishes and repeat
step 3. They are free and made by Apple, and Claude needs them to download plugins from GitHub.

**Do not use Claude's Customize > Plugins menu:** it is for the chat and Cowork, which refuse this plugin.

### In Claude Code in the terminal

```
claude plugin marketplace add zmacario/tripmap-garmin
claude plugin install tripmap-garmin@tripmap-garmin
```

### How to use it

Describe the trip, for example:

- *"I'm hiking to Laguna 69 from Huaraz, out and back. Make the maps for my Garmin."*
- *"Santa Cruz trek in Peru, four days, from Cashapampa to Vaquería. I need contour lines and the emergency sheet."*
- *"Road trip from Montevideo to Quebrada de los Cuervos. Install the maps on the Garmin when they are ready."*

The first time, Claude asks to run `setup`, which downloads the tools listed in
[What it runs and downloads](#what-it-runs-and-downloads). Then it finds the places, shows you a proposal and asks how far
the car gets. It builds the maps after you agree, and it installs them on the device only when you ask.

Your files (trips, contacts, tools and downloads) are in `~/tripmap-garmin`, outside the plugin, so updating or removing the
plugin does not touch them. To use another folder, set `TRIPMAP_HOME` to its path. To remove everything, uninstall the plugin
and delete that folder.

The plugin works in Claude Code on your own computer. It does not work in the Claude chat or in Cowork, because it builds
the maps on your computer and copies them to a device connected by USB.

### From the command line, without Claude

```
git clone https://github.com/zmacario/tripmap-garmin.git
cd tripmap-garmin
bin/tripmap setup      # Java, mkgmap, splitter and the Python libraries
bin/tripmap doctor     # says what is still missing and how to install it
```

On Linux, `setup` never uses `sudo`. It prints the command for your package manager, and you run it.

### Your own data

Where the drive starts and who to call in an emergency are in two files, only on your computer. In the conversation, ask
Claude: *"Open the file with my home so I can fill it in"* or *"Open the file with my contacts"*. It opens the file in the text
editor; fill it in, save and close. **Do not write these data in the conversation.** From the command line:

```
bin/tripmap edit home         # where the drive starts
bin/tripmap edit contacts     # emergency contacts and medical data for the sheet
```

Both files are optional. Without the first, give each trip its own `start`. Without the second, the sheet has no contacts.

## Your first trip, step by step

These are the commands, in a clone. This uses a ready-made example. The first run downloads the map data of Peru (about 260 MB).

```
cp -r examples/out-and-back_laguna-69 trips/
bin/tripmap access  trips/out-and-back_laguna-69     # how far the car gets, according to OpenStreetMap
bin/tripmap trip    trips/out-and-back_laguna-69     # builds everything (2 to 30 minutes)
bin/tripmap preview trips/out-and-back_laguna-69     # prepares the preview in BaseCamp or QMapShack
bin/tripmap install trip trips/out-and-back_laguna-69     # with the Garmin connected by USB
```

The files are in `trips/out-and-back_laguna-69/output/`. After installing, eject the device, **turn it off and on**, and
enable the maps in Setup > Map > Map Information.

The trip map covers only the area of the activity. For the streets on the way there, build the light base map of the
country once: `bin/tripmap base --country pe`, then `bin/tripmap install base --country pe`.

There are four [examples](examples): two hikes out and back (Brazil and Peru), a traverse of several days (Peru) and a road
trip (Uruguay).
`bin/tripmap help` lists every command.

## What it runs and downloads

Nothing runs in the background or when Claude starts: the plugin has two skills and one command (`tripmap`), with no hooks
and no servers. Everything below happens when you, or Claude with your permission, run a command.

- **`setup`** downloads [mkgmap and splitter](https://www.mkgmap.org.uk/), Java
  ([Eclipse Temurin](https://adoptium.net/), from GitHub) if your computer has none, and Python libraries from PyPI
  (pyhgtmap, PyYAML, shapely, gpxpy, matplotlib, scipy, pygeomag and rasterio). The first three are fixed versions, checked by
  SHA-256. On a Mac without osmium or without a recent Python, it also downloads both from
  [conda-forge](https://conda-forge.org/) (about 50 MB), again in fixed versions checked by SHA-256. It does not use Homebrew or
  ask for a password, and everything stays in the tripmap folder.
- **`trip`, `access`, `search` and `base`** download map data from Geofabrik (OpenStreetMap). `trip` and `base` also use the
  official health and protected-area sources of the country, and `trip` uses elevation (ANADEM, Copernicus on Amazon S3,
  Viewfinder Panoramas) and country outlines (Natural Earth, on GitHub). The full list is in
  [Where the data comes from](docs/sources.md) and the addresses in `scripts/fontes.py`.
- **`install`** writes to the Garmin, and removes from it only maps that it installed before. **`preview`** copies the maps
  to the folder of BaseCamp or QMapShack.
- **What is sent:** requests for those files. Some sources receive the rectangle around the trail, to answer with that area only.
  There is no account, no telemetry and no server of this project. If you choose NASA's elevation and give a user name
  and password in `home.local.env`, they are sent to NASA only.

## Your data and your privacy

Some files show where you live or hold medical data. Git ignores most of them, but be careful when you share or back up:

| Where | What it contains |
|---|---|
| `home.local.env` | the coordinates of your home |
| `contacts.local.env` | your name, blood type and other medical data, and your contacts' phone numbers |
| `<name>_ida_volta.gpx`, the drive there and back | the route from your door, and your home as a waypoint. **It also goes to the Garmin**: remember this if you lend, sell or lose the device |
| `<name>_ficha.pdf`, the sheet | your contacts and medical data. The map leaves out the 10 km around your home |
| `trips/` | where you are going and when. **Git does not ignore `trip.yaml`**, so do not commit your trips |
| `work/`, and the "Road" map in BaseCamp or QMapShack | the roads around your home |

The home coordinates are not sent to the map and data servers. Those servers do see your IP address, which regional files
you download and, for some sources, the area around the trail. If you use an assistant, whatever you write in the
conversation goes to the company that runs it. The skills tell Claude never to open the two `.local.env` files.

Please do not publish GPX files downloaded from services such as Wikiloc. They are for your personal use.

## Guides

- [The trip file](docs/trip-file.md): every field of `trip.yaml`, GPX tracks and where the car stops.
- [Settings and languages](docs/settings.md): options, folders and older Portuguese names.
- [Where the data comes from](docs/sources.md): country packages, elevation, hospitals and what happens when a source fails.
- [On the device](docs/device.md): installing, map names, TS-Brasil and missing streets.
- [Country packages](regions/README.md): how to fix or add a country.
- [Changes](CHANGELOG.md), [how to contribute](CONTRIBUTING.md) and [security](SECURITY.md).

## Licence and credits

- **Code, skills and styles:** MIT ([LICENSE](LICENSE)). **Curated data in `regions/*/dados/`:** ODbL 1.0. External tools
  and data sources, with their licences: [NOTICE](NOTICE).
- **Map data:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, ODbL 1.0, downloaded from
  Geofabrik. Every map, GPX and sheet carries this credit. The official sources of each country and the elevation models
  are credited in [Where the data comes from](docs/sources.md).
- **If you share a map you made,** keep the credits. You take on the obligations of the ODbL.
- Google Maps and BirdsEye are not used, because their terms forbid extracting the data.

This is an independent project, not affiliated with Garmin.
