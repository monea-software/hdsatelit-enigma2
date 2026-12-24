#!/bin/bash
# HD Satelit Linux: HDSatelit-<versiune>-x86_64.AppImage (+ .zsync) din ~/lnx1112a/${OUTD:-out}.
# AppImage = runtime tip 2 + imagine squashfs. Runtime-ul oficial (AppImage/type2-runtime) e in $APPIMAGE_RUNTIME
# (implicit ~/lnx1112a/appimage-unelte/runtime-x86_64; copiat din dosarul uneltelor). Nu se executa nimic descarcat:
# informatia de actualizare se scrie direct in sectiunea .upd_info a COPIEI runtime-ului (1024 de octeti), fara appimagetool.
# .zsync se face cu zsyncmake (din imaginea hdsatelit/lnx1112a:1). Folosire: bash fa_appimage.sh [versiune]
set -eu
D=$(cd "$(dirname "$0")" && pwd)
H=$HOME/lnx1112a; A=$H/${OUTD:-out}
RT=${APPIMAGE_RUNTIME:-$H/appimage-unelte/runtime-x86_64}
UPD=${UPD_INFO:-zsync|https://stb.hdsatelit.com/descarcari/hd-satelit-linux/HDSatelit-latest-x86_64.AppImage.zsync}
VER=${1:-$(sed -n 's/^imageversion=//p' "$A/opt/hdsatelit/usr/share/hdsatelit/seed/etc/image-version" "$A/opt/hdsatelit/rootfs/etc/image-version" 2>/dev/null | head -1)}
VER=${VER:-0.8.0}
mkdir -p "$H/appimage"; cd "$H/appimage"
cp "$D/pachet/AppRun" "$A/AppRun"; chmod +x "$A/AppRun"
cp "$D/pachet/hdsatelit.desktop" "$A/hdsatelit.desktop"
# pictograma 256x256 (patrata) din sigla HD Satelit
docker run --rm -u "$(id -u):$(id -g)" -v "$D/pachet:/p:ro" -v "$H/appimage:/o" hdsatelit/lnx1112a:1 convert /p/hdsatelit.png -resize 256x256 -background none -gravity center -extent 256x256 /o/hdsatelit-256.png
cp hdsatelit-256.png "$A/hdsatelit.png"; cp hdsatelit-256.png "$A/.DirIcon"
rm -f "HDSatelit-$VER.squashfs"
mksquashfs "$A" "HDSatelit-$VER.squashfs" -root-owned -noappend -comp zstd -Xcompression-level 6 -quiet
OUT=HDSatelit-$VER-x86_64.AppImage
if [ -f "$RT" ]; then
	cp "$RT" runtime.tmp
	OFF=$(readelf -S -W runtime.tmp | awk '$2==".upd_info"{print strtonum("0x"$5)}' 2>/dev/null || true)
	[ -n "$OFF" ] || OFF=$(readelf -S -W runtime.tmp | grep -F .upd_info | sed 's/.*PROGBITS *[0-9a-f]* *\([0-9a-f]*\) .*/\1/' | head -1 | xargs -I{} printf '%d' 0x{})
	printf '%s' "$UPD" | dd of=runtime.tmp bs=1 seek="$OFF" conv=notrunc status=none
	cat runtime.tmp "HDSatelit-$VER.squashfs" > "$OUT"; chmod +x "$OUT"; rm runtime.tmp
	cp "$OUT" "HDSatelit-latest-x86_64.AppImage"
	docker run --rm -u "$(id -u):$(id -g)" -v "$H/appimage:/o" -w /o hdsatelit/lnx1112a:1 zsyncmake -u "HDSatelit-latest-x86_64.AppImage" -o "HDSatelit-latest-x86_64.AppImage.zsync" "HDSatelit-latest-x86_64.AppImage"
	ls -la "$OUT" HDSatelit-latest-x86_64.AppImage.zsync
else
	echo "squashfs gata; lipseste runtime-ul ($RT)"; ls -la "HDSatelit-$VER.squashfs"
fi
