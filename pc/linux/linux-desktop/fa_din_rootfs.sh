#!/bin/bash
# HD Satelit Linux din rootfs-ul HD Satelit OS (hdspc): pachetul poarta rootfs-ul imaginii (glibc, Python, opkg, biblioteci,
# enigma2) si il porneste cu ld-linux-ul lui + hdspath.so; pluginurile din feedul hdspc merg neschimbate.
# Folosire (WSL): bash fa_din_rootfs.sh <rootfs.tar[.gz|.xz|.zst|.bz2] | dosar-rootfs> [versiune]
#   rootfs-ul vine din bitbake hdspc: tmp/deploy/images/hdspc/*.tar.* sau tmp/work/hdspc-*/<imagine>/*/rootfs
#   (unealta pe care o rulezi dupa seria A8; pana atunci: o radacina de proba).
# Face: ~/lnx1112a/out-rfs/opt/hdsatelit/{rootfs,bin,usr/lib/hds/hdspath.so}, apoi .deb (fa_deb.sh) si AppImage (fa_appimage.sh)
# cu OUT=out-rfs. Verifica ca glibc-ul rootfs-ului are simbolurile cerute de hdspath.so.
set -eu
SRC=${1:?rootfs (tar sau dosar)}; VER=${2:-}
D=$(cd "$(dirname "$0")" && pwd); H=$HOME/lnx1112a; O=$H/out-rfs; A=$O/opt/hdsatelit
rm -rf "$O"; mkdir -p "$A/rootfs" "$A/bin" "$A/usr/lib/hds"
if [ -d "$SRC" ]; then cp -a "$SRC/." "$A/rootfs/"; else tar -xf "$SRC" -C "$A/rootfs" --numeric-owner; fi
R=$A/rootfs
LD=$(ls "$R"/lib64/ld-linux-x86-64.so.2 "$R"/lib/ld-linux-x86-64.so.2 2>/dev/null | head -1)
[ -n "$LD" ] || { echo "rootfs fara ld-linux x86-64: nu e imagine x64"; exit 1; }
[ -x "$R/usr/bin/enigma2" ] || { echo "rootfs fara /usr/bin/enigma2"; exit 1; }
docker run --rm -u "$(id -u):$(id -g)" -v "$A/usr/lib/hds:/o" -v "$D/hdspath.c:/hdspath.c:ro" \
    hdsatelit/lnx1112a:1 gcc-14 -std=gnu17 -O2 -shared -fPIC /hdspath.c -o /o/hdspath.so -ldl
# versiunile de simboluri glibc cerute de hdspath.so trebuie sa existe in libc-ul rootfs-ului
NEED=$(objdump -T "$A/usr/lib/hds/hdspath.so" | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -1)
LIBC=$(ls "$R"/lib/x86_64-linux-gnu/libc.so.6 "$R"/lib64/libc.so.6 "$R"/lib/libc.so.6 2>/dev/null | head -1)
HAVE=$(strings "$LIBC" | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -1)
echo "hdspath.so cere $NEED, libc-ul rootfs-ului are pana la $HAVE"
[ "$(printf '%s\n%s\n' "$NEED" "$HAVE" | sort -V | tail -1)" = "$HAVE" ] || { echo "glibc-ul rootfs-ului e prea vechi pentru hdspath.so: recompileaza-l cu gcc-ul imaginii"; exit 1; }
# PCL2412A 24.12.2026: the picture and sound outputs of the receivers (gstreamer1.0-plugin-dvbmediasink) are in the image because hdsatelit-base asks for them; a
# computer has no such board, and while they are there the player picks them: no network channel and no film was played
rm -f "$R"/usr/lib/gstreamer-1.0/libgstdvbvideosink.so "$R"/usr/lib/gstreamer-1.0/libgstdvbaudiosink.so
# PCL2412A 24.12.2026: the web browser of the image draws on the framebuffer of a receiver, which a window on a desktop does not have: here it opened and "stopped by
# itself". Without its program the menu hides it (SystemInfo["HdsNavigator"]), as on Windows and on the receivers without a browser; 96 MB less, before compression
rm -rf "$R"/usr/bin/hds-navigator "$R"/usr/lib/libWPEWebKit-2.0.so* "$R"/usr/lib/wpe-webkit-2.0 "$R"/usr/libexec/wpe-webkit-2.0
cp "$D/pachet/hdsatelit" "$A/bin/hdsatelit"; chmod +x "$A/bin/hdsatelit"; cp "$D/pachet/hdsatelit.desktop" "$A/hdsatelit.desktop"
bash "$D/instaleaza_pluginuri.sh" "$A" "${HDS_IMAGINE:-}"
mkdir -p "$A/usr/share/hdsatelit/seed"
if [ -d "$R/usr/share/hdsatelit/seed" ]; then
    cp -a "$R/usr/share/hdsatelit/seed/." "$A/usr/share/hdsatelit/seed/"
else
    cp -a "$H/out/opt/hdsatelit/usr/share/hdsatelit/seed/." "$A/usr/share/hdsatelit/seed/" 2>/dev/null || true
fi
# PUB2112A 23.12.2026: the first data of a new user, the same clean files as on Windows; the seed above came from the folder of a running emulator
bash "$D/../../unelte/win/date_initiale.sh" "$D/../../unelte/win/date-initiale/settings-linux" "$A/usr/share/hdsatelit/seed"
# PCL2412A 24.12.2026: the version of the program is the one of the root filesystem it is made from; the seed had the one of an emulator from 11.12 ("What's new in 0.8.0")
{ grep -v '^model=' "$R/etc/image-version"; echo 'model=HD Satelit Linux'; } > "$A/usr/share/hdsatelit/seed/etc/image-version"
grep -q "^imageversion=${VER:-.}" "$A/usr/share/hdsatelit/seed/etc/image-version" || { echo "OPRIT: imaginea nu e versiunea ${VER:-?}"; exit 1; }
[ -n "$VER" ] || VER=$(sed -n 's/^imageversion=//p' "$R/etc/image-version" 2>/dev/null)
echo "rootfs-ul pus in $A/rootfs, versiune ${VER:-necunoscuta}; urmeaza: OUT=$O bash fa_deb.sh / fa_appimage.sh"
