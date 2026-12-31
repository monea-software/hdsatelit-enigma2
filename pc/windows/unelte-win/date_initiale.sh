#!/bin/bash
# PUB2112A (23.12.2026): the first data of a new user in the package: empty favourites with their usual names, the satellite
# files, the starting settings. No channel list (lamedb), like on the receivers: until 23.12 there were 1,252 channels of 19.2E in it, dead ones
# for whoever has no dish there; the program makes the list at the first scan or import. Everything from the repository (date-initiale/), nothing from receptor/emulator/date: that is the
# folder of a running emulator, and until 23.12 it brought our test bouquet, a scan, an old programme guide and an IPTV address into the package.
# Windows: win/instalator/settings-sablon of the image tree; Linux: date-initiale/settings-linux (receptor/linux-desktop/fa_din_rootfs.sh)
#   date_initiale.sh <file with the starting settings> <folder with etc/ of the package>
set -e
A=$(cd "$(dirname "$0")" && pwd)/date-initiale; S=$1; R=$2
[ -f "$S" ] || { echo "OPRIT: fara setarile de pornire, $S"; exit 1; }
! grep -q '^config.osd.language=' "$S" || { echo 'OPRIT: limba nu se scrie aici: programul o ia pe cea a calculatorului'; exit 1; }
rm -rf "$R/etc/enigma2" "$R/etc/tuxbox"; mkdir -p "$R/etc/enigma2" "$R/etc/tuxbox"
cp "$A"/enigma2/* "$R/etc/enigma2/"; cp "$A"/tuxbox/* "$R/etc/tuxbox/"
cp "$S" "$R/etc/enigma2/settings"
[ ! -d "$R/usr/lib" ] || cp "$A/enigma.info" "$R/usr/lib/enigma.info"
! ls "$R"/etc/enigma2/lamedb* 2>/dev/null || { echo "OPRIT: o lista de canale in datele initiale"; exit 1; }
! grep -rIlE "https?(://|%3a//)" "$R/etc/enigma2" || { echo "OPRIT: o adresa in datele initiale"; exit 1; }
