#!/bin/bash
# LNX1112A: ruleaza IN containerul hdsatelit/lnx1112a:1. Intrari montate: /stage (make install), /emu (receptor/emulator),
# /pach (linux-desktop/pachet), /shim (hdspath.so, dvbfals.so), /out (iesirea: /out/opt/hdsatelit).
set -eu
A=/out/opt/hdsatelit
rm -rf "$A"; mkdir -p "$A/usr/lib/hds/lib" "$A/usr/share/hdsatelit/seed/etc" "$A/bin"
cp -a /stage/usr/. "$A/usr/"
rm -rf "$A/usr/include" "$A/usr/lib/"*.a "$A/usr/lib/"*.la "$A/usr/lib/pkgconfig"
cp -a /skin/usr/. "$A/usr/"
cp -a /stage/etc/image-version "$A/usr/share/hdsatelit/seed/etc/" 2>/dev/null || true
cp -a /emu/date/etc-enigma2 "$A/usr/share/hdsatelit/seed/etc/enigma2"
cp -a /emu/date/tuxbox/. "$A/usr/share/hdsatelit/seed/etc/tuxbox/" 2>/dev/null || { mkdir -p "$A/usr/share/hdsatelit/seed/etc/tuxbox"; cp -a /emu/date/tuxbox/. "$A/usr/share/hdsatelit/seed/etc/tuxbox/"; }
S=$A/usr/share/hdsatelit/seed/etc/enigma2/settings
sed -i "/^config.skin.primary_skin=/d" $S; echo "config.skin.primary_skin=HDSatelit/skin.xml" >> $S
# python: biblioteca standard + pachete
mkdir -p "$A/usr/lib/python3.13"
cp -a /usr/lib/python3.13/. "$A/usr/lib/python3.13/"
rm -rf "$A/usr/lib/python3.13/test" "$A/usr/lib/python3.13/idlelib" "$A/usr/lib/python3.13/ensurepip" "$A/usr/lib/python3.13/lib2to3" 2>/dev/null
mkdir -p "$A/usr/lib/python3.13/dist-packages"
cp -a /usr/local/lib/python3.13/dist-packages/. "$A/usr/lib/python3.13/dist-packages/"
cp -an /usr/lib/python3/dist-packages/. "$A/usr/lib/python3.13/dist-packages/" 2>/dev/null || true
find "$A/usr/lib/python3.13" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$A/usr/lib/python3.13/dist-packages" -name tests -type d -prune -exec rm -rf {} + 2>/dev/null || true
# gstreamer
G=/usr/lib/x86_64-linux-gnu/gstreamer-1.0
mkdir -p "$A/usr/lib/hds/gst"
cp -a $G/*.so "$A/usr/lib/hds/gst/"
for x in fluidsynth vulkan jack cacasink aasink cdparanoia libvisual shout2 1394 dv opengl oss4 ossaudio goom monoscope sdi decklink dvb wpe va nvcodec openh264 svtav1 x265 aom; do rm -f "$A"/usr/lib/hds/gst/libgst$x*.so; done
cp /usr/lib/x86_64-linux-gnu/gstreamer1.0/gstreamer-1.0/gst-plugin-scanner "$A/usr/lib/hds/gst-plugin-scanner"
# biblioteci: tot ce cer enigma2, modulele python native si pluginurile gst, fara cele ale sistemului de baza
cp /shim/*.so "$A/usr/lib/hds/" 2>/dev/null || true
rm -f /tmp/sistem-libs.txt
SKIP='^(linux-vdso|ld-linux|libc\.so|libm\.so|libdl|libpthread|librt|libutil|libresolv|libnsl|libX11|libxcb|libXau|libwayland|libGL|libEGL|libdrm|libpulse|libxkbcommon|libdbus|libsystemd|libudev|libgbm|libvulkan|libffi|libSM|libICE|libXau|libXdmcp|libjack|libpipewire)'
coleaza() { for f in "$@"; do ldd "$f" 2>/dev/null; done | awk '/=>/ && $3 ~ /^\// {print $1" "$3}' | sort -u | while read n p; do echo "$n" | grep -Eq "$SKIP" && { echo "$p" >> /tmp/sistem-libs.txt; continue; }; [ -e "$A/usr/lib/hds/lib/$n" ] || cp -L "$p" "$A/usr/lib/hds/lib/$n"; done; }
export LD_LIBRARY_PATH="$A/usr/lib/hds/lib:/usr/local/lib"
coleaza "$A/usr/bin/enigma2" "$A/usr/lib/hds/gst-plugin-scanner" "$A"/usr/lib/hds/gst/*.so "$A"/usr/lib/hds/*.so
coleaza $(find "$A/usr/lib/python3.13" "$A/usr/lib/enigma2" -name '*.so*' -type f)
cp -L /usr/bin/gst-inspect-1.0 /usr/bin/gst-launch-1.0 "$A/usr/bin/"; coleaza "$A/usr/bin/gst-inspect-1.0" "$A/usr/bin/gst-launch-1.0"
coleaza "$A"/usr/lib/hds/lib/*.so*   # a doua trecere: dependentele bibliotecilor adunate
cp -L /usr/lib/x86_64-linux-gnu/libstdc++.so.6 /usr/lib/x86_64-linux-gnu/libgcc_s.so.1 "$A/usr/lib/hds/lib/"
cp -L /usr/lib/x86_64-linux-gnu/libzstd.so.1 "$A/usr/lib/hds/lib/"
mkdir -p "$A/usr/bin"; cp -L /usr/bin/python3.13 "$A/usr/bin/python3.13"; ln -sf python3.13 "$A/usr/bin/python3"; ln -sf python3.13 "$A/usr/bin/python"
cp -L /usr/bin/gst-inspect-1.0 /usr/bin/gst-launch-1.0 "$A/usr/bin/" 2>/dev/null || true
cp -a /pach/hdsatelit "$A/bin/hdsatelit"; chmod +x "$A/bin/hdsatelit"
cp -a /pach/hdsatelit.desktop "$A/hdsatelit.desktop"
echo "ok: $(du -sh $A | cut -f1)"
# pachetele distributiei de care are nevoie programul (bibliotecile lasate pe seama gazdei) -> Depends-ul .deb
mkdir -p "$A/usr/share/hdsatelit"
# NEEDED din toate fisierele ELF din pachet, minus ce e in pachet si minus glibc/libgcc/libstdc++ -> pachetul distributiei
find "$A" -type f \( -name '*.so*' -o -path '*/usr/bin/*' \) -exec readelf -d {} + 2>/dev/null | sed -n 's/.*NEEDED.*\[\(.*\)\]/\1/p' | sort -u > /tmp/needed.txt
for n in $(cat /tmp/needed.txt); do
	[ -e "$A/usr/lib/hds/lib/$n" ] && continue
	echo "$n" | grep -Eq '^(libc\.so|libm\.so|libdl|libpthread|librt|libutil|libresolv|libnsl|ld-linux|libgcc_s|libstdc\+\+|libpython)' && continue
	[ -e "$A/usr/lib/hds/$n" ] && continue
	p=$(dpkg -S "*/$n" 2>/dev/null | head -1 | cut -d: -f1)
	[ -n "$p" ] || case "$n" in libwayland-egl.so.1) p=libwayland-egl1;; *) echo "SONAME fara pachet cunoscut: $n" >&2;; esac
	[ -n "$p" ] && echo "$p"
done | sort -u > "$A/usr/share/hdsatelit/deps.txt"
echo "dependente de sistem: $(wc -l < $A/usr/share/hdsatelit/deps.txt)"
# licentele bibliotecilor din pachet (copyright-ul pachetelor Ubuntu din care vin) si ale lui enigma2
L=$A/licente; mkdir -p "$L"
for f in "$A"/usr/lib/hds/lib/* "$A"/usr/bin/python3.13 "$A"/usr/bin/gst-*; do
	b=$(basename "$f"); p=$(dpkg -S "/usr/lib/x86_64-linux-gnu/$b" 2>/dev/null | head -1 | cut -d: -f1); [ -n "$p" ] || p=$(dpkg -S "$(readlink -f /usr/bin/$b)" 2>/dev/null | head -1 | cut -d: -f1)
	echo "$p"
done | sort -u | grep -v '^$' > "$L/pachete.txt"
for p in $(cat "$L/pachete.txt") gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav; do
	[ -f /usr/share/doc/$p/copyright ] && cp /usr/share/doc/$p/copyright "$L/copyright-$p.txt"
done
cp /stage/../build/COPYING "$L/enigma2-COPYING-GPLv2.txt" 2>/dev/null || true

echo "licente: $(ls $L | wc -l) fisiere"
