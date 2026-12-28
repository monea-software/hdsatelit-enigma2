#!/bin/bash
# E2A2412A: compiles the small C pieces with the compiler and the libraries the image was built with (model u57, only read):
#   wsl -u root -e bash cu-oe.sh bash compileaza.sh OUT_FOLDER [folder of permise.py's results]
set -eu
D=$(cd "$(dirname "$0")" && pwd); O=$1; T=${HDS_TMP:-/oe/build-enviroment-60/builds/hds070/u57/tmp}/sysroots-components
A=$T/cortexa15hf-neon-vfpv4; X=$T/x86_64; G=arm-oe-linux-gnueabi
export PATH=$X/gcc-cross-arm/usr/bin/$G:$X/binutils-cross-arm/usr/bin/$G:$PATH
export LD_LIBRARY_PATH=$(ls -d $X/{gmp,mpfr,libmpc,zlib,zstd}-native/usr/lib 2>/dev/null | tr '\n' ':')
L=$(dirname "$(find $A/libgcc -name libgcc.a | head -1)")
CC="$G-gcc -march=armv7ve -mfpu=neon-vfpv4 -mfloat-abi=hard --sysroot=$A/glibc -B$X/binutils-cross-arm/usr/bin/$G/$G- -B$L -B$A/glibc/usr/lib -L$L -L$A/glibc/usr/lib -L$A/glibc/lib -isystem $A/linux-libc-headers/usr/include ${2:+-I$2} -O2 -Wall -Wno-nonnull-compare -nodefaultlibs"
mkdir -p "$O"
$CC -fPIC -shared -fno-builtin -o $O/radacina.so $D/radacina.c -lc -lgcc
$CC -o $O/filtru-android -DPERMISE='"permise-android-11.0.0_r48.h"' $D/filtru-android.c -lc -lgcc
$CC -o $O/filtru-android-9 -DPERMISE='"permise-android-9.0.0_r61.h"' $D/filtru-android.c -lc -lgcc
[ ! -f $D/ecran.c ] || $CC -fPIC -shared -o $O/ecran.so $D/ecran.c -lc -lgcc
$CC -fPIC -shared -U_FILE_OFFSET_BITS -U_TIME_BITS -o $O/fbfals.so $D/../../emulator/imagine-arm/fbfals.c -lc -lgcc
$CC -o $O/mici $D/../voie-proba/mici.c -lc -lgcc
$CC -o $O/proba-ecran $D/proba-ecran.c -lc -lgcc
$CC -o $O/asteptari $D/../voie-proba/asteptari.c -lc -lgcc
$CC -marm -static -no-pie -nostdlib -Wl,-Ttext-segment=0x400000 -fno-stack-protector -fno-builtin -fno-tree-loop-distribute-patterns -o $O/incearca-arm $D/../voie-proba/incearca.c $L/libgcc.a
$G-strip $O/mici $O/asteptari $O/proba-ecran $O/incearca-arm $O/*.so $O/filtru-android $O/filtru-android-9; ls -la $O
