#!/bin/bash
# Include acelasi manager IPK si aceleasi setari Extensii/Surse ca produsul Windows.
# Folosire: instaleaza_pluginuri.sh /cale/opt/hdsatelit [arbore-imagine]
set -eu
D=$(cd "$(dirname "$0")" && pwd)
A=${1:?directorul aplicatiei}; IMAGE=${2:-}
R=$A; [ ! -d "$A/rootfs" ] || R=$A/rootfs
P=$R/usr/lib/enigma2/python/Components
if [ -n "$IMAGE" ]; then
    mkdir -p "$P"
    for n in HdsOpkgWindows.py HdsPachete.py HdsExtensiiLucru.py Ipkg.py; do
        cp "$IMAGE/lib/python/Components/$n" "$P/$n"
    done
fi
grep -q '^LINUX = ' "$P/HdsOpkgWindows.py" || {
    echo 'Lipseste managerul comun Linux: construieste din sursa reunita sau pune HDS_IMAGINE.' >&2; exit 1;
}
mkdir -p "$A/bin" "$A/usr/share/hdsatelit"
cp "$D/pachet/hds-opkg" "$A/bin/hds-opkg"
cp "$D/pachet/pregateste-pluginuri.py" "$A/usr/share/hdsatelit/pregateste-pluginuri.py"
chmod +x "$A/bin/hds-opkg"
