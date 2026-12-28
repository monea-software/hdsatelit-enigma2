#!/bin/bash
# TNR2512A: tuner.so, the DVB tuner and demultiplexer without a kernel driver, for the Android application: ../../tuner-retea/pc/dvbfals with robinet.c in the place of its decodor.c.
#   wsl -u root -e bash cu-oe.sh bash compileaza-tuner.sh OUT_FOLDER
# Loaded before ecran.so (HDS_PRE), with HDS_DEMUX=1. The compiler is the one of compileaza.sh.
set -eu
D=$(cd "$(dirname "$0")" && pwd); O=$1; S=$D/../../tuner-retea/pc/dvbfals; T=${HDS_TMP:-/oe/build-enviroment-60/builds/hds070/u57/tmp}/sysroots-components
A=$T/cortexa15hf-neon-vfpv4; X=$T/x86_64; G=arm-oe-linux-gnueabi
export PATH=$X/gcc-cross-arm/usr/bin/$G:$X/binutils-cross-arm/usr/bin/$G:$PATH
export LD_LIBRARY_PATH=$(ls -d $X/{gmp,mpfr,libmpc,zlib,zstd}-native/usr/lib 2>/dev/null | tr '\n' ':')
L=$(dirname "$(find $A/libgcc -name libgcc.a | head -1)")
CC="$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib -isystem $A/linux-libc-headers/usr/include -O2 -Wall -Wno-nonnull-compare -nodefaultlibs"
mkdir -p "$O"
$CC -std=gnu11 -fPIC -shared -I$S -o $O/tuner.so $S/dvbfals.c $S/stat_cale.c $D/robinet.c $S/legatura.c $S/sha256.c $S/json.c -lc -lgcc
$G-objdump -T $O/tuner.so | grep -c "UND" ; $G-strip $O/tuner.so; ls -la $O/tuner.so
