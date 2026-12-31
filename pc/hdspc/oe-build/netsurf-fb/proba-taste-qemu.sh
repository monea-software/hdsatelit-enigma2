#!/bin/bash
# proba-taste-qemu.sh: tastele telecomenzii trimise navigatorului mic pe intrarea standard, exact ca de la enigma2
# („tasta <cod> <1|0|2>”), sub qemu-mipsel in radacina imaginii, fara ecran; la sfarsit „iesire” si captura panzei.
# NSF0512A, 05.12.2026: proba pentru OK pe o legatura, ROSU inapoi (si iesirea de pe prima pagina), bara de adresa cu
# cautarea (VERDE, litere, Enter), sageata tinuta (repetari, eliberare) si derularea la marginea de jos.
# Folosire (din WSL): bash proba-taste-qemu.sh <clic|inapoi-iesire|cautare|tinut>   ->  ~/nsf0512a/probe/taste-<fel>.png
set -uo pipefail
FEL="$1"; W="${W:-$HOME/nsf0512a}"; AICI="$(cd "$(dirname "$0")" && pwd)"
t() { echo "tasta $1 $2"; }
apasa() { t "$1" 1; sleep 0.15; t "$1" 0; sleep 0.25; }            # o apasare scurta (sageata: un pas de 8 puncte)
tine() { local cod=$1 ms=$2 n; t "$cod" 1; n=$((ms / 100)); while [ "$n" -gt 0 ]; do sleep 0.1; t "$cod" 2; n=$((n - 1)); done; t "$cod" 0; }
colt() { t 105 1; t 103 1; for i in $(seq 1 30); do sleep 0.1; t 105 2; t 103 2; done; t 105 0; t 103 0; sleep 0.5; }  # sageata in coltul de sus
taste() {
  sleep 16                                    # incarcarea paginii sub qemu
  case "$FEL" in
    clic)                                     # legatura „ENIGMA 2” de sub meniu: x 93-160, y 74-88 in panza 1280x720
      colt; for i in $(seq 1 16); do apasa 106; done; for i in $(seq 1 10); do apasa 108; done
      sleep 0.5; apasa 352; sleep 14 ;;
    inapoi-iesire)                            # clic ca mai sus, ROSU = inapoi pe pagina dintai, ROSU din nou = iesire
      colt; for i in $(seq 1 16); do apasa 106; done; for i in $(seq 1 10); do apasa 108; done
      apasa 352; sleep 14; apasa 398; sleep 10; apasa 398; sleep 8 ;;
    cautare)                                  # VERDE, „wiki tv” de la tastatura, Enter: cautarea DuckDuckGo
      apasa 399; sleep 1
      for c in 17 23 37 23 57 20 47; do apasa $c; done; apasa 28; sleep 18 ;;
    tinut)                                    # sageata jos tinuta 6 s: sageata coboara, la margine pagina se deruleaza
      tine 108 6000; sleep 4 ;;
  esac
  echo iesire; sleep 5
}
URL="${URL:-https://stb.hdsatelit.com/}"
taste | timeout 300 docker run -i --rm --name "nsf0512a-taste-$$" \
  -v "$W/iesire-mips32el/usr":/opt/ns:ro -v "$W/probe":/out -v "$W/probe/lib-mips32el":/opt/lib:ro \
  -e HOME=/tmp -e HDS_NSF_FB=nimic -e HDS_NSF_CAPTURA="/out/taste-$FEL.ppm" -e LD_LIBRARY_PATH=/opt/lib \
  --entrypoint /bin/sh hdsatelit/mips-solose:sistem-079usb -c '
    mkdir -p /usr/share/netsurf; for f in /opt/ns/share/netsurf/*; do ln -sf "$f" /usr/share/netsurf/; done
    t0=$(date +%s); /opt/ns/bin/netsurf-fb -f linux -w 1280 -h 720 "$0" > /out/taste-'"$FEL"'.out 2> /out/taste-'"$FEL"'.err
    echo "cod $? dupa $(( $(date +%s) - t0 )) s"' "$URL"
grep "^HDS-NSF" "$W/probe/taste-$FEL.out" | grep -v MEMORIE
python3 - "$W/probe/taste-$FEL.ppm" <<'PY' 2>/dev/null || true
import sys, zlib, struct
p = sys.argv[1]; d = open(p, 'rb').read(); parts = d.split(b'\n', 3)
w, h = map(int, parts[1].split()); pix = parts[3]
raw = b''.join(b'\x00' + pix[y*w*3:(y+1)*w*3] for y in range(h))
def ch(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
open(p[:-4] + '.png', 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b''))
print('png', p[:-4] + '.png')
PY
