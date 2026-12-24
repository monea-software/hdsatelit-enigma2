#!/bin/bash
# LNX1112A: asambleaza pachetul HD Satelit Linux de birou din rezultatul `make install` (stage) al lui enigma2.
# Folosire (WSL): bash construieste_linux.sh [dosar-stage]   (implicit ~/lnx1112a/stage); iesire ~/lnx1112a/out/opt/hdsatelit
# Compileaza intai hdspath.so (si dvbfals.so daca exista) in container, apoi ruleaza asambleaza.sh.
set -eu
L=$(cd "$(dirname "$0")/.." && pwd)
H=$HOME/lnx1112a
STAGE=${1:-$H/stage}
IMG=hdsatelit/lnx1112a:1
mkdir -p "$H/shim" "$H/out"
U="-u $(id -u):$(id -g)"
docker run --rm $U -v "$H/shim:/w" -v "$L/linux-desktop:/s:ro" $IMG gcc-14 -std=gnu17 -O2 -Wall -shared -fPIC /s/hdspath.c -o /w/hdspath.so -ldl
cp "$L/tuner-retea/pc/dvbfals/iesire/x86_64/dvbfals.so" "$H/shim/dvbfals.so"
docker run --rm $U -v "$STAGE:/stage:ro" -v "$L/emulator:/emu:ro" -v "$L/skin/src:/skin:ro" -v "$L/linux-desktop/pachet:/pach:ro" -v "$H/shim:/shim:ro" \
	-v "$H/out:/out" -v "$L/linux-desktop/asambleaza.sh:/asambleaza.sh:ro" $IMG bash /asambleaza.sh
bash "$L/linux-desktop/instaleaza_pluginuri.sh" "$H/out/opt/hdsatelit" "${HDS_IMAGINE:-}"
# HSE1312A: HD Satelit Editor (AppImage-ul din CI-ul hdsatelit-editor, prin HDS_EDITOR_APPIMAGE)
bash "$L/linux-desktop/adauga_editor.sh" "$H/out/opt/hdsatelit"
