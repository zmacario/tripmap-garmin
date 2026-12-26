# Changes

## 0.2.1 (2026-12-26)

- `setup` no longer needs Homebrew on a Mac: when osmium or a recent Python is missing, it downloads both (fixed versions,
  checked by SHA-256) into the tripmap folder. Tested on Macs with nothing installed, Intel and Apple Silicon.
- `bin/tripmap edit home` and `edit contacts` open your settings in the text editor, so nobody needs `cp` in a terminal.
- The README starts with installing in the Code tab of the Claude app, without a terminal.

## 0.2.0 (2026-12-25)

First numbered version.

- Maps, contour lines, GPX files and an emergency sheet for a hike or a road trip.
- Country packages for Brazil, Argentina, Chile, Peru, Uruguay, Paraguay and Bolivia.
- Drive there and back, with a check of how far the car gets according to OpenStreetMap.
- Messages and sheet in English, Portuguese and Spanish.
- Safety notice and a "Sources and dates" block on the sheet and in the report.
- macOS and Linux.
- Plugin for Claude Code, with the skills `create-trip` and `install-trip`. Installed as a plugin, it keeps trips, contacts and
  tools in `~/tripmap-garmin` (or `TRIPMAP_HOME`), so an update or an uninstall does not delete them.
