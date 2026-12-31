#!/bin/bash
# Proba a modului rootfs pe o radacina de PROBA (nu imaginea hdspc): glibc-ul containerului + pachetul de azi asezat ca rootfs
# (usr/lib/x86_64-linux-gnu cu bibliotecile). Dovedeste ld-linux propriu + hdspath.so; NU dovedeste imaginea hdspc.
set -eu
H=$HOME/lnx1112a; P=$H/proxyroot; B=$H/out/opt/hdsatelit
rm -rf "$P"; mkdir -p "$P/lib64" "$P/lib/x86_64-linux-gnu" "$P/usr/lib/x86_64-linux-gnu"
docker run --rm -u "$(id -u):$(id -g)" -v "$H:/h" hdsatelit/lnx1112a:1 bash -c '
P=/h/proxyroot; cp -L /lib64/ld-linux-x86-64.so.2 $P/lib64/
for l in libc libm libdl libpthread librt libutil libresolv libnsl; do cp -L /lib/x86_64-linux-gnu/$l.so.* $P/lib/x86_64-linux-gnu/ 2>/dev/null || true; done
cp -a /lib/x86_64-linux-gnu/gconv $P/lib/x86_64-linux-gnu/ 2>/dev/null || true'
cp -a "$B/usr/bin" "$B/usr/lib" "$B/usr/share" "$P/usr/"
cp -a "$B/usr/lib/hds/lib/." "$P/usr/lib/x86_64-linux-gnu/"
mkdir -p "$P/usr/lib/gstreamer-1.0"; cp -a "$B/usr/lib/hds/gst/." "$P/usr/lib/gstreamer-1.0/"
mkdir -p "$P/usr/libexec/gstreamer-1.0"; cp "$B/usr/lib/hds/gst-plugin-scanner" "$P/usr/libexec/gstreamer-1.0/"
cp "$B/usr/share/hdsatelit/seed/etc/image-version" "$P/usr/share/hdsatelit/seed/etc/" 2>/dev/null || true
bash "$(dirname "$0")/fa_din_rootfs.sh" "$P" 0.8.0
