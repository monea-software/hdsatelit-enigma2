#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# lib.sh FOLDER: compiles webos.so, ecran.so aplay (voice.c) and libgsthdsoldfilm.so (oldfilm.c) with the compiler and the C library of the image (only read):  wsl -u root -e bash ../android-enigma2/sistem/cu-oe.sh bash lib.sh FOLDER
set -eu
D=$(cd "$(dirname "$0")" && pwd); T=${HDS_TMP:-/oe/build-enviroment-60/builds/hds070/u57/tmp}/sysroots-components
A=$T/cortexa15hf-neon-vfpv4; X=$T/x86_64; G=arm-oe-linux-gnueabi
export PATH=$X/gcc-cross-arm/usr/bin/$G:$X/binutils-cross-arm/usr/bin/$G:$PATH
export LD_LIBRARY_PATH=$(ls -d $X/{gmp,mpfr,libmpc,zlib,zstd}-native/usr/lib 2>/dev/null | tr '\n' ':')
L=$(dirname "$(find $A/libgcc -name libgcc.a | head -1)")
$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib \
    -isystem $A/linux-libc-headers/usr/include -O2 -Wall -Wno-nonnull-compare -nodefaultlibs -fPIC -shared -o "$1/webos.so" "$D/seek.c" -lc -lgcc
$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib \
    -isystem $A/linux-libc-headers/usr/include -O2 -Wall -Wno-nonnull-compare -nodefaultlibs -fPIC -shared -o "$1/ecran.so" "$D/../android-enigma2/sistem/ecran.c" -lc -lgcc
$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib \
    -isystem $A/linux-libc-headers/usr/include -O2 -Wall -Wextra -nodefaultlibs -o "$1/aplay" "$D/voice.c" -lc -lgcc
$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib \
    -isystem $A/linux-libc-headers/usr/include -isystem $A/gstreamer1.0/usr/include/gstreamer-1.0 -isystem $A/glib-2.0/usr/include/glib-2.0 -isystem $A/glib-2.0/usr/lib/glib-2.0/include \
    -O2 -Wall -nodefaultlibs -fPIC -shared -o "$1/libgsthdsoldfilm.so" "$D/oldfilm.c" -L$A/gstreamer1.0/usr/lib -L$A/glib-2.0/usr/lib -Wl,--allow-shlib-undefined -lgstreamer-1.0 -lgobject-2.0 -lglib-2.0 -lc -lgcc
$G-strip "$1/webos.so" "$1/ecran.so" "$1/aplay" "$1/libgsthdsoldfilm.so"; ls -la "$1"/*.so "$1/aplay"
