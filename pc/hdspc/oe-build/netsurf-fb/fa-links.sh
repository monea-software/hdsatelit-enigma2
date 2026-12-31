#!/bin/bash
# fa-links.sh: Links 2.30 (links.twibright.com, sha256 c4631c6b...) cu modul grafic pe framebuffer, construit cu
# acelasi compilator si sysroot ca navigatorul mic (fa-netsurf.sh <arh> trebuie rulat intai), NUMAI pentru
# comparatia NSF0512A (05.12.2026): aceleasi pagini, aceleasi coloane (se incarca, merge cu telecomanda, memoria,
# marimea). Nu intra in imagine.
# Folosire (din WSL): bash fa-links.sh <mips32el|armv7>   ->  ~/nsf0512a/links-<arh>/links
set -euo pipefail
AICI="$(cd "$(dirname "$0")" && pwd)"
W="${W:-$HOME/nsf0512a}"; ARH="${1:?arh}"; J="${J:-8}"
IMG=hdsatelit/spk0512a-unelte:1
if [ "${NSF_IN_CONTAINER:-}" != 1 ]; then
  exec docker run --rm --cpus 8 --name "nsf0512a-links-$ARH-$$" -e NSF_IN_CONTAINER=1 -e J="$J" \
    -v "$W":/w -v "$AICI":/s:ro -v "$HOME/oe":/oe:ro --entrypoint "" "$IMG" nice -n 19 bash /s/fa-links.sh "$ARH"
fi
case "$ARH" in
  mips32el) T=mipsel-oe-linux; SR=/w/sysroot-$ARH; NAT=/w/nativ-$ARH ;;
  armv7)    T=arm-oe-linux-gnueabi; SR=/w/sysroot-$ARH; NAT=/w/nativ-$ARH ;;
  *) echo "arh necunoscuta"; exit 2 ;;
esac
CCW=/w/build-$ARH/cc
export PATH=$NAT/usr/bin/$T:$NAT/usr/bin:$PATH
B=/w/build-links-$ARH; rm -rf "$B"; mkdir -p "$B"; cd "$B"
echo "c4631c6b5a11527cdc3cb7872fc23b7f2b25c2b021d596be410dadb40315f166  /w/surse-links/links-2.30.tar.bz2" | sha256sum -c -
tar xjf /w/surse-links/links-2.30.tar.bz2; cd links-2.30
# Masurat 05.12: modul grafic pe framebuffer al Links cere gpm (soarecele consolei) si consolele virtuale (linux/kd.h,
# linux/vt.h): configure da „No graphics drivers found” fara gpm. Receptoarele nu au gpm si consola virtuala, iar
# enigma2 tine ecranul; deci Links ar cere un driver grafic nou. Pentru comparatia memoriei motorului il facem in modul
# text (links -dump), cu aceleasi biblioteci.
CC="$CCW/$T-gcc" PKG_CONFIG_LIBDIR="/w/build-$ARH/pkgconfig" PKG_CONFIG_SYSROOT_DIR= \
  ./configure --host="$T" --build=x86_64-linux-gnu --prefix=/usr --disable-graphics --without-x \
  --without-directfb --without-sdl --without-gpm --with-ssl --without-zstd --without-brotli --without-lzma \
  --without-bzip2 --without-librsvg --without-tiff --without-libavif --without-libevent > c.log 2>&1 || { tail -30 c.log; exit 1; }
grep -E "^(Graphics|Graphics drivers|SSL|Image formats)" c.log || grep -iE "graphic|fb" c.log | tail -5
make -j"$J" > m.log 2>&1 || { grep -n "error" m.log | head; exit 1; }
mkdir -p /w/links-$ARH; "$CCW/$T-strip" -o /w/links-$ARH/links links
ls -l /w/links-$ARH/links
