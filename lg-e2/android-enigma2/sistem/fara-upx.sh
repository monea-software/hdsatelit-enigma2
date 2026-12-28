#!/bin/bash
# E2A2412A: a program packed with UPX opens /proc/self/exe and /lib/ld-linux-armhf.so.3 by itself, which is another file in an Android application: the ones that
# are used there are unpacked again.   wsl -u root -e bash cu-oe.sh bash fara-upx.sh ROOTFS.tar OUT_FOLDER
set -eu
T=/oe/build-enviroment-60/builds/hds070; U=$(ls $T/{novaler4k,hdspc}/tmp/sysroots-components/x86_64/upx-native/usr/bin/upx 2>/dev/null | head -1); X=${U%/upx-native/*}
export LD_LIBRARY_PATH=$(ls -d $X/{zlib,ucl,zstd,bzip2,xz}-native/usr/lib 2>/dev/null | tr '\n' ':')
L="bin/bash.bash usr/bin/wget.wget usr/bin/openssl usr/sbin/ethtool sbin/ip.iproute2"
cd "$(mktemp -d)"; tar -xf "$1" $(for f in $L; do echo ./$f; done)
for f in $L; do "$U" -d -q $f | tail -1; mkdir -p "$2/$(dirname $f)"; cp $f "$2/$f"; done
