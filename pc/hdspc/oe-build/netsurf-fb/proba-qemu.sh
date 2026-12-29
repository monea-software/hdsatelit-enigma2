#!/bin/bash
# proba-qemu.sh: porneste navigatorul mic construit de fa-netsurf.sh sub qemu-user (binfmt din WSL), in radacina
# adevarata a imaginii (containerele hdsatelit/mips-solose:..., cu bibliotecile ei), FARA ecran (HDS_NSF_FB=nimic):
# incarca o pagina, iese singur dupa HDS_NSF_LINISTE ms fara desen si scrie captura panzei (PPM, apoi PNG) si randul
# HDS-NSF MEMORIE. NSF0512A, 05.12.2026.
# ATENTIE: sub qemu-user VmHWM/VmRSS sunt ale procesului qemu (emulatorul + codul tradus), NU memoria de pe receptor;
# cifrele bune de aici sunt heap-folosit/heap-arena (mallinfo2 din glibc-ul tintei) si faptul ca pagina se incarca.
# Folosire (din WSL): bash proba-qemu.sh <mips32el> <eticheta> <adresa> [liniste_ms] [optiuni NetSurf --nume=valoare...]
# (optiunile NetSurf trebuie sa fie primele pe linia de comanda: nsoption_commandline se opreste la primul argument fara --)
set -euo pipefail
ARH="$1"; ET="$2"; URL="$3"; LIN="${4:-6000}"; shift 4 || shift $#
W="${W:-$HOME/nsf0512a}"
case "$ARH" in
  mips32el) IMG=hdsatelit/mips-solose:sistem-079usb ;;
  sh4) IMG="" ;;
  *) echo "arhitectura fara radacina de proba: $ARH"; exit 2 ;;
esac
mkdir -p "$W/probe"
if [ "$ARH" = sh4 ]; then
  # sh4 (S8120): nu avem o radacina a imaginii; ruleaza in containerul de unelte, cu incarcatorul musl si bibliotecile din
  # sysroot-ul compilatorului (~/nsf0512a/tc-sh4), fonturile imaginii (~/nsf0512a/fonturi, copiate din radacina MIPS) si
  # CPU-ul ST40-300 (QEMU_CPU=sh7751r: atomicele gUSA, ca pe receptor)
  SRS="$W/tc-sh4/sh4-linux-musl"
  timeout 600 docker run --rm --name "nsf0512a-proba-sh4-$$" -e QEMU_CPU=sh7751r     -v "$W/iesire-sh4/usr":/opt/ns:ro -v "$W/probe":/out -v "$SRS":/sr:ro -v "$SRS/lib/ld-musl-sh.so.1":/lib/ld-musl-sh.so.1:ro     -v "$W/iesire-sh4/usr/share/netsurf":/usr/share/netsurf:ro -v "$W/fonturi":/usr/share/fonts:ro     -e HOME=/tmp -e HDS_NSF_FB=nimic -e HDS_NSF_CAPTURA="/out/$ARH-$ET.ppm" -e HDS_NSF_LINISTE="$LIN"     -e LD_LIBRARY_PATH=/sr/usr/lib:/sr/lib --entrypoint /bin/sh hdsatelit/spk0512a-unelte:1 -c '
      t0=$(date +%s); /opt/ns/bin/netsurf-fb "$@" > /out/'"$ARH-$ET"'.out 2> /out/'"$ARH-$ET"'.err
      echo "cod $? in $(( $(date +%s) - t0 )) s"' sh "$@" -f linux -w 1280 -h 720 "$URL"
else
timeout 600 docker run --rm --name "nsf0512a-proba-$ARH-$$" \
  -v "$W/iesire-$ARH/usr":/opt/ns:ro -v "$W/probe":/out -v "$W/probe/lib-$ARH":/opt/lib:ro \
  -e HOME=/tmp -e HDS_NSF_FB=nimic -e HDS_NSF_CAPTURA="/out/$ARH-$ET.ppm" -e HDS_NSF_LINISTE="$LIN" \
  -e LD_LIBRARY_PATH=/opt/lib --entrypoint /bin/sh "$IMG" -c '
    mkdir -p /usr/share/netsurf; for f in /opt/ns/share/netsurf/*; do ln -sf "$f" /usr/share/netsurf/; done
    t0=$(date +%s); /opt/ns/bin/netsurf-fb "$@" > /out/'"$ARH-$ET"'.out 2> /out/'"$ARH-$ET"'.err
    echo "cod $? in $(( $(date +%s) - t0 )) s"' sh "$@" -f linux -w 1280 -h 720 "$URL"
fi
grep "^HDS-NSF" "$W/probe/$ARH-$ET.out" || true
python3 - "$W/probe/$ARH-$ET.ppm" <<'PY' 2>/dev/null || true
import sys, zlib, struct
p = sys.argv[1]
d = open(p, 'rb').read()
parts = d.split(b'\n', 3)
w, h = map(int, parts[1].split()); pix = parts[3]
raw = b''.join(b'\x00' + pix[y*w*3:(y+1)*w*3] for y in range(h))
def ch(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
png = b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b'')
open(p[:-4] + '.png', 'wb').write(png)
print('png', p[:-4] + '.png')
PY
