# SPDX-License-Identifier: GPL-2.0-only
# put.sh SMALL FULL [--trial]: compiles the bridge, builds both packages and installs them one after the other (the television has no room for two whole ones), then starts it
set -e
: "${WORK:?the folder WORK of README.md, as an absolute path}"
cd "$WORK"
MSYS_NO_PATHCONV=1 wsl.exe -- bash "$(MSYS_NO_PATHCONV=1 wsl.exe -- wslpath "$WORK")/arm.sh"
py -3.12 ../receptor/webos-enigma2/package.py . --small $1 $3 | tail -1
py -3.12 ../receptor/webos-enigma2/package.py . $3 | tail -1
cd ../receptor/webos-enigma2/dev
T="py -3.12 tv.py"
$T close com.hdsatelit.e2; sleep 8
$T install "$WORK"/com.hdsatelit.e2_$1_all.ipk com.hdsatelit.e2 | tail -1
$T install "$WORK"/com.hdsatelit.e2_$2_all.ipk com.hdsatelit.e2 | tail -1
$T ssh 'ls -d /tmp/hds-e2-mute'
$T launch com.hdsatelit.e2
rm -f "$WORK"/com.hdsatelit.e2_$1_all.ipk
echo STARTED
