#!/bin/bash
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# ZTT2112A: the ZeroTier half of pregateste.sh, inside the build container. The compilers and the target libraries are copied
# from finished builds (zgemmah8se-082, vusolo2, hk1box) into /w, nothing is written in /oe.
set -e
B60=/oe/build-enviroment-60/builds/hds070; SM=/oe/build-enviroment-sm1-60/builds/hds070
bld() { # nume tmp triplet gccarh "flags" extra
  N=$1; X=$2/sysroots-components/x86_64; T=$3
  if [ ! -d /w/sys-$N/usr ]; then mkdir -p /w/sys-$N; for q in glibc gcc-runtime libgcc linux-libc-headers; do cp -a $2/sysroots-components/$8/$q/. /w/sys-$N/; done; fi
  rm -rf /w/zt-$N; cp -a /w/zt /w/zt-$N; cd /w/zt-$N
  NT=/w/nat-$N
  if [ ! -d $NT/usr ]; then mkdir -p $NT; cp -a $X/gcc-cross-$4/. $NT/; cp -a $X/binutils-cross-$4/. $NT/; for q in gmp-native mpfr-native libmpc-native zlib-native zstd-native isl-native; do [ -d $X/$q ] && cp -a $X/$q/. $NT/; done; fi
  export PATH=$NT/usr/bin/$T:/usr/bin:/bin
  F="--sysroot=/w/sys-$N $5"
  make -j4 -f make-linux.mk one CC="$T-gcc" CXX="$T-g++" ZT_EMBEDDED=1 ZT_SSO_SUPPORTED=0 STRIP=$T-strip \
    CFLAGS="$F -Os -ffunction-sections -fdata-sections" CXXFLAGS="$F -Os -ffunction-sections -fdata-sections" LDFLAGS="-Wl,--gc-sections -Wl,-O1 -Wl,-z,relro $6" LDLIBS="$7" > /w/zt-$N.log 2>&1 || { tail -30 /w/zt-$N.log; return 1; }
  $T-strip -o /w/out/zt-$N zerotier-one; ls -l /w/out/zt-$N; $T-readelf -d zerotier-one | grep NEEDED
}
mkdir -p /w/out
for a in "$@"; do case $a in
arm) bld arm $B60/zgemmah8se-082/tmp arm-oe-linux-gnueabi arm "-march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard -mthumb" "" "" cortexa15hf-neon-vfpv4 ;;
armd16) bld armd16 $B60/zgemmah8se-082/tmp arm-oe-linux-gnueabi arm "-march=armv7ve -mfpu=vfpv4-d16 -mfloat-abi=hard -mthumb" "" "" cortexa15hf-neon-vfpv4 ;; # H8.2H Plus: no NEON
mipsel) bld mipsel $B60/vusolo2/tmp mipsel-oe-linux mipsel "-mel -mabi=32 -mhard-float -march=mips32" "" "-latomic" mips32el ;;
aarch64) bld aarch64 $SM/hk1box/tmp aarch64-oe-linux aarch64 "" "" "" aarch64 ;;
esac; done
