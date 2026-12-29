#!/bin/bash
# fa-netsurf.sh: construieste navigatorul mic NetSurf pe framebuffer (netsurf-all 3.11 + suprafata noastra "linux"
# din meta-local/recipes-local/netsurf-fb/files/hds-suprafata.c + peticele frontend-ului din acelasi dosar) FARA
# bitbake, ca sa-l masuram si sa-l probam pe receptoarele fara WebKit inainte ca reteta OE sa treaca prin coada.
# NSF0512A, 05.12.2026 (Eduard 05.12 13:23: navigatorul sa mearga din receptoarele lor, fara server).
#
#   mips32el  compilatorul si bibliotecile OE din builds/hds070/vusolose (Vu+ Solo SE; aceleasi pentru Solo2, Duo2,
#             Zero, DM800SE: toate mips32el)
#   armv7     compilatorul si bibliotecile OE din builds/hds070/sf8008 (cortexa15hf-neon-vfpv4, cu NEON: SF8008 si
#             celelalte ARM cu NEON), pentru proba pe un receptor adevarat
#   armv7ahf  acelasi sysroot, fara NEON (-mfpu=vfpv4-d16): ZGEMMA H8 / H8.2H (feedul armv7ahf)
#   sh4       compilatorul musl al lui SPK0512A (copiat in ~/nsf0512a/tc-sh4, nu folosit pe loc), cu curl si expat
#             construite aici in copia aceea
#
# Folosire (din WSL):  bash fa-netsurf.sh <mips32el|armv7|sh4> [curat]
# Pasul de pe gazda (WSL): sysroot-ul si uneltele native se fac cu legaturi tari din sysroots-components (nu se
# scrie nimic in ~/oe); apoi constructia ruleaza intr-un container hdsatelit/spk0512a-unelte:1 (coada CNS0412A cauta
# numai containerele din hdsatelit/oe-build:5.6, deci nu-l vede si nu asteapta dupa el). Lucrul sta in ~/nsf0512a
# (discul WSL, pe E:), nimic pe D:. Rezultatul: ~/nsf0512a/iesire-<arh>/usr/bin/netsurf-fb si usr/share/netsurf.
# Variabile: J (fire, implicit 8), CPUS (limita docker, implicit 8).
set -euo pipefail
AICI="$(cd "$(dirname "$0")" && pwd)"
[ "${NSF_IN_CONTAINER:-}" = 1 ] || RETETA="$(cd "$AICI/../meta-local/recipes-local/netsurf-fb/files" && pwd)"
W="${W:-$HOME/nsf0512a}"
OE="${OE:-$HOME/oe/build-enviroment-60/builds/hds070}"
J="${J:-8}"; CPUS="${CPUS:-8}"
IMG=hdsatelit/spk0512a-unelte:1
ARH="${1:?arhitectura: mips32el, armv7 sau sh4}"
CURAT="${2:-}"

if [ "${NSF_IN_CONTAINER:-}" != 1 ]; then
  # ------------------------------------------------------------ pe gazda: sysroot, unelte native, containerul
  mkdir -p "$W"
  case "$ARH" in
    mips32el) B="$OE/vusolose/tmp"; DIRS="mips32el vusolose"; GCC=gcc-cross-mipsel ;;
    armv7|armv7ahf) B="$OE/sf8008/tmp"; DIRS="cortexa15hf-neon-vfpv4 sf8008"; GCC=gcc-cross-arm ;;
    sh4)      B="" ;;
    *) echo "arhitectura necunoscuta: $ARH"; exit 2 ;;
  esac
  if [ -n "$B" ]; then
    SA="${ARH%ahf}"; [ "$ARH" = armv7ahf ] && SA=armv7      # armv7ahf foloseste sysroot-ul si uneltele lui armv7
    SR="$W/sysroot-$SA"; NAT="$W/nativ-$SA"
    if [ ! -f "$SR/.gata" ]; then
      echo "=== $(date +%H:%M:%S) sysroot $ARH din $B (legaturi tari)"
      rm -rf "$SR"; mkdir -p "$SR"
      for d in $DIRS; do
        for c in "$B/sysroots-components/$d"/*/; do
          [ -d "$c" ] || continue
          for sub in usr lib etc; do [ -d "$c$sub" ] && cp -alf "$c$sub" "$SR/"; done
        done
      done
      touch "$SR/.gata"
    fi
    if [ ! -f "$NAT/.gata" ]; then
      echo "=== $(date +%H:%M:%S) unelte native $ARH (legaturi tari)"
      rm -rf "$NAT"; mkdir -p "$NAT"
      for c in "$B/sysroots-components/x86_64"/*/; do
        for sub in usr bin lib; do [ -d "$c$sub" ] && cp -alf "$c$sub" "$NAT/"; done
      done
      touch "$NAT/.gata"
    fi
  else
    if [ ! -f "$W/tc-sh4/.gata" ]; then
      echo "=== $(date +%H:%M:%S) copia compilatorului sh4-musl (~/spk0512a/tc, copiat, nu legat: aici se instaleaza curl si expat)"
      rm -rf "$W/tc-sh4"; cp -a "$HOME/spk0512a/tc" "$W/tc-sh4"; touch "$W/tc-sh4/.gata"
    fi
  fi
  if ! docker image inspect "$IMG" >/dev/null 2>&1; then
    echo "lipseste imaginea $IMG (o face ruleaza.sh din oe-build/sh4-musl)"; exit 3
  fi
  exec docker run --rm --cpus "$CPUS" --name "nsf0512a-$ARH-$$" \
    -e NSF_IN_CONTAINER=1 -e J="$J" -e W=/w -e HOME=/w -e OEB="${B#$HOME/oe}" \
    -v "$W":/w -v "$AICI":/s:ro -v "$RETETA":/r:ro -v "$HOME/oe":/oe:ro -v "$HOME/oe/build-enviroment/sources":/dl-oe:ro \
    --entrypoint "" "$IMG" nice -n 19 bash /s/fa-netsurf.sh "$ARH" "$CURAT"
fi

# ---------------------------------------------------------------- in container
pas() { echo "=== $(date +%H:%M:%S) $*"; }
NSV=3.11
SRCD=/w/src/netsurf-all-$NSV
case "$ARH" in
  mips32el) T=mipsel-oe-linux;       TUNE="-mel -mabi=32 -mhard-float -march=mips32"; SR=/w/sysroot-$ARH; NAT=/w/nativ-$ARH ;;
  armv7)    T=arm-oe-linux-gnueabi;  TUNE="-march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard -mcpu=cortex-a15"; SR=/w/sysroot-$ARH; NAT=/w/nativ-$ARH ;;
  # feedul armv7ahf (ZGEMMA H8 / H8.2H: Cortex-A7 cu VFPv4-D16 si FARA NEON, /proc/cpuinfo masurat 05.12 pe .110;
  # binarul cu NEON cadea cu „Illegal instruction”)
  armv7ahf) T=arm-oe-linux-gnueabi;  TUNE="-march=armv7ve -mfpu=vfpv4-d16 -mfloat-abi=hard"; SR=/w/sysroot-armv7; NAT=/w/nativ-armv7 ;;
  sh4)      T=sh4-linux-musl;        TUNE="-m4"; SR=/w/tc-sh4/sh4-linux-musl; NAT="" ;;
esac
B=/w/build-$ARH; OUT=/w/iesire-$ARH; GAZDA=/w/gazda
[ "$CURAT" = curat ] && rm -rf "$B" "$OUT"
mkdir -p "$B" "$OUT" "$GAZDA"

# 1. uneltele gazdei pentru uneltele NetSurf (convert_image cere libpng, split-messages cere zlib)
if [ ! -f "$GAZDA/.gata" ]; then
  pas "zlib si libpng pentru gazda (din DL_DIR-ul OE)"
  rm -rf /w/tmp-gazda; mkdir -p /w/tmp-gazda; cd /w/tmp-gazda
  tar xf /dl-oe/zlib-1.3.2.tar.gz; (cd zlib-1.3.2 && ./configure --prefix="$GAZDA" --static >/dev/null && make -j"$J" >/dev/null && make install >/dev/null)
  tar xf /dl-oe/libpng-1.6.59.tar.xz; (cd libpng-1.6.59 && CPPFLAGS="-I$GAZDA/include" LDFLAGS="-L$GAZDA/lib" ./configure --prefix="$GAZDA" --disable-shared >/dev/null && make -j"$J" >/dev/null && make install >/dev/null)
  cd /w; rm -rf /w/tmp-gazda; touch "$GAZDA/.gata"
fi

# 2. compilatorul: un invelis <triplet>-gcc cu sysroot-ul si steagurile placii (buildsystem-ul NetSurf ia AR de langa el)
CCW=$B/cc; mkdir -p "$CCW"
if [ "$ARH" = sh4 ]; then
  TCB=/w/tc-sh4/bin
  REAL_GCC=$TCB/$T-gcc
  for u in ar ranlib strip nm ld objcopy readelf; do ln -sf "$TCB/$T-$u" "$CCW/$T-$u"; done
  # gperf (libhubbub, libsvgtiny) din uneltele native OE ale constructiei mips32el (fa-netsurf.sh mips32el intai)
  mkdir -p "$GAZDA/bin"
  [ -x /w/nativ-mips32el/usr/bin/gperf ] || { echo "lipseste gperf: ruleaza intai fa-netsurf.sh mips32el"; exit 4; }
  ln -sf /w/nativ-mips32el/usr/bin/gperf "$GAZDA/bin/gperf"
  export PATH=$TCB:$GAZDA/bin:$PATH
else
  TCB=$NAT/usr/bin/$T
  REAL_GCC=$TCB/$T-gcc
  for u in ar ranlib strip nm ld objcopy readelf; do
    if [ -x "$TCB/$T-gcc-$u" ]; then ln -sf "$TCB/$T-gcc-$u" "$CCW/$T-$u"; else ln -sf "$TCB/$T-$u" "$CCW/$T-$u"; fi
  done
  export PATH=$TCB:$NAT/usr/bin:$PATH      # gperf-native, si as/ld ale compilatorului
fi
cat > "$CCW/$T-gcc" <<EOF
#!/bin/sh
exec $REAL_GCC $TUNE --sysroot=$SR -O2 -pipe "\$@"
EOF
chmod +x "$CCW/$T-gcc"
"$CCW/$T-gcc" --version | head -1

# 3. sh4: curl si expat lipsesc din sysroot-ul musl (SPK0512A n-a avut nevoie de ele); le facem aici, in copie
if [ "$ARH" = sh4 ]; then
  export PKG_CONFIG_SYSROOT_DIR="$SR" PKG_CONFIG_LIBDIR="$SR/usr/lib/pkgconfig:$SR/usr/share/pkgconfig"
  CONF=(--host=$T --build=x86_64-linux-gnu --prefix=/usr --libdir=/usr/lib --disable-static --enable-shared)
  if [ ! -f "$SR/.expat" ]; then
    pas "expat 2.9.0 pentru sh4"; rm -rf "$B/expat"; mkdir -p "$B/expat"; tar -C "$B/expat" -xf /dl-oe/expat-2.9.0.tar.bz2
    (cd "$B/expat/expat-2.9.0" && CC="$CCW/$T-gcc" ./configure "${CONF[@]}" --without-docbook --without-examples --without-tests >c.log && make -j"$J" >m.log && make install DESTDIR="$SR" >i.log)
    touch "$SR/.expat"
  fi
  if [ ! -f "$SR/.curl" ]; then
    pas "curl 8.16.0 pentru sh4 (openssl, fara http2/brotli/zstd/psl)"; rm -rf "$B/curl"; mkdir -p "$B/curl"; tar -C "$B/curl" -xf /dl-oe/curl-8.16.0.tar.xz
    (cd "$B/curl/curl-8.16.0" && CC="$CCW/$T-gcc" ./configure "${CONF[@]}" --with-openssl --without-libpsl --without-nghttp2 \
       --without-brotli --without-zstd --without-libidn2 --disable-ldap --disable-manual --disable-docs \
       --with-ca-bundle=/etc/ssl/certs/ca-certificates.crt >c.log && make -j"$J" >m.log && make install DESTDIR="$SR" >i.log)
    touch "$SR/.curl"
  fi
  unset PKG_CONFIG_SYSROOT_DIR
fi

# 5. sursele: din tarball (sha256 verificat) + suprafata + peticele, intr-un arbore al acestei arhitecturi
if [ ! -f "$B/.surse" ]; then
  pas "surse netsurf-all-$NSV"
  echo "4dea880ff3c2f698bfd62c982b259340f9abcd7f67e6c8eb2b32c61f71644b7b  /w/surse/netsurf-all-$NSV.tar.gz" | sha256sum -c -
  rm -rf "$B/src"; mkdir -p "$B/src"; tar -C "$B/src" -xzf /w/surse/netsurf-all-$NSV.tar.gz
  S=$B/src/netsurf-all-$NSV
  cp /r/hds-suprafata.c "$S/libnsfb/src/surface/"
  for p in /r/*.patch; do echo "petic $(basename "$p")"; patch -d "$S" -p1 --forward < "$p"; done
  touch "$B/.surse"
fi
S=$B/src/netsurf-all-$NSV

# 6-7. bibliotecile NetSurf (statice) si NetSurf: aceiasi pasi ca reteta OE (files/construieste-netsurf.sh)
export S T CCW SR LUCRU="$B" J BUILD_CC=gcc BUILD_CFLAGS="-O2 -I$GAZDA/include" BUILD_LDFLAGS="-L$GAZDA/lib"
if [ "$ARH" = armv7ahf ]; then
  # libgcc-ul compilatorului SF8008 (cu NEON) are __aeabi_d2lz/__aeabi_d2ulz pe d16-d31: le dam pe ale noastre
  "$CCW/$T-gcc" -c /s/fara-d32.c -o "$B/fara-d32.o"
  export NSF_LDFLAGS_TINTA="$B/fara-d32.o"
fi
bash /r/construieste-netsurf.sh compile
rm -rf "$OUT"; mkdir -p "$OUT"
OUT="$OUT" bash /r/construieste-netsurf.sh install
install -m 0644 /r/Choices /r/SearchEngines "$OUT/usr/share/netsurf/"
mv "$OUT/usr/bin/netsurf-fb" "$OUT/usr/bin/netsurf-fb.nestripat" 2>/dev/null || true
"$CCW/$T-strip" -o "$OUT/usr/bin/netsurf-fb" "$OUT/usr/bin/netsurf-fb.nestripat"
pas "gata: $(ls -l "$OUT/usr/bin/netsurf-fb" | awk '{print $5}') octeti (fara simboluri); resursele: $(du -sk "$OUT/usr/share/netsurf" | cut -f1) KiB"
file "$OUT/usr/bin/netsurf-fb" 2>/dev/null || true
"$CCW/$T-readelf" -d "$OUT/usr/bin/netsurf-fb" 2>/dev/null | grep NEEDED || true
