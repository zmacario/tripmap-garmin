#!/usr/bin/env bash
# Everything that depends on the operating system lives here (macOS Intel/Apple Silicon and Linux).
# The other scripts call these functions and do not need to know which system they run on.
# Sourced by scripts/lib.sh. Compatible with the bash 3.2 of macOS. Windows is not supported.
#
# Tests and unusual setups can override:
#   TRIPMAP_OS=macos|linux        pretend to be another system (only for tests of the messages)
#   TRIPMAP_DEVICE_ROOTS="a:b"    folders where mounted volumes are searched (default: the system's own)

# --- where the user's files live ------------------------------------------------------------------
# In a clone, everything stays in the clone. When Claude Code installs the plugin, the program is in a folder that Claude
# Code manages: each version gets a new one, and the old one is deleted some days after an update or an uninstall. So
# trips, contacts, home, downloads and tools go to a folder of the user: TRIPMAP_HOME, or ~/tripmap-garmin.
plat_installed() {       # plat_installed ROOT: is this copy inside the plugin folder of Claude Code?
  case "$1/" in */plugins/cache/*|*/plugins/synced/*|"${CLAUDE_CODE_PLUGIN_CACHE_DIR:-/nonexistent}"/*) return 0;; esac
  return 1
}
plat_user_dir() {        # plat_user_dir ROOT -> folder with the user's files
  if plat_installed "$1"; then echo "${TRIPMAP_HOME:-$HOME/tripmap-garmin}"; else echo "$1"; fi
}
plat_user_prepare() {    # plat_user_prepare ROOT USER_DIR: creates the folder (private) and points the Python caches at it
  [ "$1" != "$2" ] || return 0
  [ -d "$2" ] || { mkdir -p "$2" && chmod 700 "$2"; } || return 1
  mkdir -p "$2/trips" || return 1
  local d="${TRIPMAP_DATA:-$2/data}"
  export CNES_CACHE="${CNES_CACHE:-$d/cnes}" SAUDE_CACHE="${SAUDE_CACHE:-$d/saude}"
  export AREAS_CACHE="${AREAS_CACHE:-$d/areas}" FRONTEIRAS_CACHE="${FRONTEIRAS_CACHE:-$d/fronteiras}"
}

# --- system and processor ------------------------------------------------------------------------
plat_os() {
  if [ -n "${TRIPMAP_OS:-}" ]; then echo "$TRIPMAP_OS"; return; fi
  case "$(uname -s)" in Darwin) echo macos;; Linux) echo linux;; *) echo other;; esac
}
plat_arch() {   # x64 or aarch64 (the names Adoptium uses); anything else as uname says it
  case "$(uname -m)" in x86_64|amd64) echo x64;; arm64|aarch64) echo aarch64;; *) uname -m;; esac
}
# Linux family, for the install commands: debian (also Ubuntu, Mint), fedora (also RHEL), arch, suse or other
plat_distro() {
  [ "$(plat_os)" = linux ] || { echo none; return; }
  local id="" like=""
  if [ -r /etc/os-release ]; then
    id=$(sed -n 's/^ID=//p' /etc/os-release | tr -d '"' | head -1)
    like=$(sed -n 's/^ID_LIKE=//p' /etc/os-release | tr -d '"' | head -1)
  fi
  case " $id $like " in
    *" debian "*|*" ubuntu "*) echo debian;;
    *" fedora "*|*" rhel "*|*" centos "*) echo fedora;;
    *" arch "*) echo arch;;
    *" suse "*|*" opensuse "*) echo suse;;
    *) echo other;;
  esac
}
# A human description, for doctor and error reports: "macOS 15.2 (x64)" / "Linux Ubuntu 24.04 (aarch64)"
plat_describe() {
  case "$(plat_os)" in
    macos) printf 'macOS %s (%s)\n' "$(sw_vers -productVersion 2>/dev/null || echo ?)" "$(plat_arch)";;
    linux) printf 'Linux %s (%s)\n' "$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release 2>/dev/null | tr -d '"' | head -1)" "$(plat_arch)";;
    *) printf '%s (%s)\n' "$(uname -s)" "$(uname -m)";;
  esac
}

# Command that installs a missing tool on this system. Keys: osmium python venv unzip curl java qmapshack basecamp brew
plat_install_hint() {
  local k="$1" os d; os=$(plat_os); d=$(plat_distro)
  if [ "$os" = macos ]; then
    case "$k" in
      brew) echo "https://brew.sh";;
      osmium|python|venv) echo "bin/tripmap setup";;
      unzip|curl) echo "xcode-select --install";;
      java) echo "bin/tripmap setup";;
      qmapshack) echo "brew install --cask qmapshack";;
      basecamp) echo "https://www.garmin.com/software/basecamp/";;
    esac
    return
  fi
  local pkg="$k"
  case "$k" in
    osmium) pkg=osmium-tool;;
    python) pkg=python3;;
    venv) case "$d" in debian) pkg=python3-venv;; *) pkg=python3;; esac;;
    java) echo "bin/tripmap setup"; return;;
    basecamp|brew) return;;   # macOS only
  esac
  [ "$d" = arch ] && [ "$pkg" = python3 ] && pkg=python
  case "$d" in
    debian) echo "sudo apt install $pkg";;
    fedora) echo "sudo dnf install $pkg";;
    arch) echo "sudo pacman -S $pkg";;
    suse) echo "sudo zypper install $pkg";;
    *) echo "$pkg";;   # unknown distribution: just the name of the package
  esac
}

# A python3 that really runs, or nothing (status 1). Order: the one setup downloaded to tools/macos, then the system's.
# On a Mac without Apple's command line tools, /usr/bin/python3 exists but only opens a window that offers to install
# them, so it does not count.
plat_python3() {         # plat_python3 [TOOLS_DIR]
  local p
  if [ -n "${1:-}" ] && [ -x "$1/macos/bin/python3" ]; then echo "$1/macos/bin/python3"; return 0; fi
  p=$(command -v python3 2>/dev/null) || return 1
  if [ "$(plat_os)" = macos ] && [ "$p" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then return 1; fi
  echo "$p"
}

# --- files and dates (BSD on macOS, GNU on Linux) ------------------------------------------------
plat_sha256() {   # plat_sha256 FILE -> hex
  if command -v sha256sum >/dev/null 2>&1; then sha256sum < "$1" | cut -d' ' -f1
  else shasum -a 256 < "$1" | cut -d' ' -f1; fi
}
plat_md5() {
  if command -v md5sum >/dev/null 2>&1; then md5sum < "$1" | cut -d' ' -f1
  else md5 -q "$1"; fi
}
plat_mtime() {   # seconds since 1970; GNU first: on Linux "stat -f" means something else
  stat -c %Y "$1" 2>/dev/null || stat -f %m "$1"
}
plat_mode() {    # permissions in octal, e.g. 600
  stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"
}
plat_date_to_epoch() {   # plat_date_to_epoch "YYYY-MM-DD HH:MM" -> seconds, or nothing
  date -j -f "%Y-%m-%d %H:%M" "$1" +%s 2>/dev/null || date -d "$1" +%s 2>/dev/null || true
}
plat_epoch_fmt() {       # plat_epoch_fmt SECONDS FORMAT
  if [ "$(plat_os)" = macos ]; then date -r "$1" +"$2" 2>/dev/null || date -d "@$1" +"$2"; else date -d "@$1" +"$2"; fi
}
plat_free_kb() {         # free space (KB) of the file system that holds a folder; -P keeps one line per disk
  df -Pk "$1" | awk 'NR==2 {print $4}'
}
plat_mem_mb() {          # installed memory in MB (or nothing)
  case "$(plat_os)" in
    macos) echo $(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1048576 ));;
    linux) awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo 2>/dev/null;;
  esac
}
plat_copy() {            # copy without the macOS extended attributes (they become "._" files on the device)
  if [ "$(plat_os)" = macos ]; then cp -X "$1" "$2" 2>/dev/null || cp "$1" "$2"; else cp "$1" "$2"; fi
}
plat_open() {            # open a file or folder with the system's default app
  case "$(plat_os)" in
    macos) open "$1";;
    *) if command -v xdg-open >/dev/null 2>&1; then xdg-open "$1" >/dev/null 2>&1 &
       else return 1; fi;;
  esac
}
plat_edit() {            # open a text file in the system's text editor (TextEdit on macOS)
  if [ "$(plat_os)" = macos ]; then open -t "$1"; else plat_open "$1"; fi
}
plat_running() {         # plat_running NAME: is a program with this exact name running?
  pgrep -x "$1" >/dev/null 2>&1
}
plat_data_dir() {        # per-user folder for files that tripmap keeps outside the repository (previews)
  case "$(plat_os)" in
    macos) echo "$HOME/Library/Application Support/tripmap-garmin";;
    *) echo "${XDG_DATA_HOME:-$HOME/.local/share}/tripmap-garmin";;
  esac
}

# --- the GPS device ------------------------------------------------------------------------------
# Folders that hold mounted volumes: /Volumes on macOS; /media/$USER, /run/media/$USER, /media and /mnt on Linux
plat_device_roots() {
  if [ -n "${TRIPMAP_DEVICE_ROOTS:-}" ]; then printf '%s\n' "$TRIPMAP_DEVICE_ROOTS" | tr ':' '\n'; return; fi
  local u="${USER:-$(id -un 2>/dev/null)}"
  case "$(plat_os)" in
    macos) echo /Volumes;;
    linux) printf '%s\n' "/media/$u" "/run/media/$u" /media /mnt;;
  esac
}
# Mounted volumes with a Garmin/ folder, one per line (the GPS memory and its card are two volumes)
plat_garmin_volumes() {
  local r v
  plat_device_roots | while IFS= read -r r; do
    [ -d "$r" ] || continue
    for v in "$r"/*; do
      if [ -d "$v/Garmin" ]; then printf '%s\n' "$v"; fi
    done
  done | awk '!seen[$0]++'
}
# Is a Garmin connected by USB (vendor 091e), even if no volume is mounted? Newer models (GPSMAP 66/67,
# Fenix, eTrex Touch) use MTP: they show up here but never as a volume.
plat_garmin_usb() {
  local s   # captured first: with pipefail, "cmd | grep -q" can fail because grep leaves early
  case "$(plat_os)" in
    macos) s=$(ioreg -p IOUSB -l -w0 2>/dev/null || true)   # idVendor is decimal there: 0x091e = 2334
           grep -qE '"idVendor" = 2334$|"USB Vendor Name" = "Garmin' <<< "$s";;
    linux) grep -qix '091e' /sys/bus/usb/devices/*/idVendor 2>/dev/null;;
    *) return 1;;
  esac
}
# After copying files to the device: remove the "._NAME" files macOS may have written for OUR files only
plat_device_cleanup() {   # plat_device_cleanup GARMIN_DIR RELATIVE_PATH...
  [ "$(plat_os)" = macos ] || return 0
  local g="$1" rel; shift
  for rel in "$@"; do rm -f "$(dirname "$g/$rel")/._$(basename "$rel")"; done
}
# How to safely remove the device on this system (key of the message)
plat_eject_key() { case "$(plat_os)" in macos) echo sh.eject;; *) echo sh.eject_linux;; esac; }

# --- Java ----------------------------------------------------------------------------------------
TRIPMAP_JAVA_MIN=11   # mkgmap and splitter need Java 11 or newer
plat_java_major() {   # plat_java_major JAVA -> 21, 17, 11, 8 ... or nothing if it does not run
  local v; v=$("$1" -version 2>&1 | sed -n 's/.*version "\([^"]*\)".*/\1/p' | head -1 || true)
  [ -n "$v" ] || return 0
  case "$v" in 1.*) v=${v#1.};; esac
  echo "${v%%[.+-]*}"
}
plat_java_ok() { local m; m=$(plat_java_major "$1"); [ -n "$m" ] && [ "$m" -ge "$TRIPMAP_JAVA_MIN" ]; }
# java of a JDK unpacked in tools/ by setup (macOS: jdk*/Contents/Home/bin/java; Linux: jdk*/bin/java)
plat_tools_java() {
  local j last=""
  for j in "$1"/jdk*/Contents/Home/bin/java "$1"/jdk*/bin/java; do [ -x "$j" ] && last="$j"; done
  [ -n "$last" ] && echo "$last"
  return 0
}
plat_adoptium_os() { case "$(plat_os)" in macos) echo mac;; *) echo linux;; esac; }   # name used in the downloads

# --- preview -------------------------------------------------------------------------------------
# Which viewer shows the preview: basecamp (macOS), qmapshack (macOS or Linux) or none.
# TRIPMAP_VIEWER=basecamp|qmapshack forces one.
plat_basecamp_app() {
  local a
  for a in "/Applications/Garmin BaseCamp.app" "$HOME/Applications/Garmin BaseCamp.app" "/Applications/BaseCamp.app"; do
    [ -d "$a" ] && { echo "$a"; return 0; }
  done
  return 1
}
plat_qmapshack() {
  command -v qmapshack 2>/dev/null && return 0
  [ "$(plat_os)" = macos ] && [ -d /Applications/QMapShack.app ] && { echo /Applications/QMapShack.app; return 0; }
  return 1
}
plat_viewer() {
  if [ -n "${TRIPMAP_VIEWER:-}" ]; then echo "$TRIPMAP_VIEWER"; return; fi
  if [ "$(plat_os)" = macos ] && plat_basecamp_app >/dev/null; then echo basecamp
  elif plat_qmapshack >/dev/null; then echo qmapshack
  else echo none; fi
}
plat_basecamp_maps() { echo "$HOME/Library/Application Support/Garmin/Maps"; }
