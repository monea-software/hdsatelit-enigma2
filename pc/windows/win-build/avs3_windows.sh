#!/bin/bash
# PCP1312A 15.12 (Eduard, NOTA 12:43: AVS3 si in HD Satelit Windows): uavs3d (0e20d2c, ca reteta OE, cu peticul 0003 fara mesaje pe stdout)
# si ffmpeg 9.1 (aceeasi versiune si aceleasi optiuni ca mingw-w64-ucrt-x86_64-ffmpeg 9.1-2 din MSYS2) cu --enable-libuavs3d, in prefixuri proprii
# (MSYS2-ul comun nu se schimba, afara de pachetul nasm). DLL-urile ies in $B/ffmpeg-inst/bin si $B/avs3-inst/bin; construieste_windows.sh le pune
# peste cele MSYS2 din pachet (HDS_FFMPEG_AVS3). Rulat prin msys: bash avs3_windows.sh
set -euo pipefail
export PATH=/ucrt64/bin:/usr/bin MSYSTEM=UCRT64
B=/d/Programare/tools/win-build/pcp1312a/avs3; mkdir -p $B; cd $B
OE=/d/Programare/hdsatelit-unelte-pcp1312a/receptor/imagine-hdsatelit/oe-build/meta-local/recipes-local/uavs3d/files
pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-nasm mingw-w64-ucrt-x86_64-ffnvcodec-headers mingw-w64-ucrt-x86_64-amf-headers mingw-w64-ucrt-x86_64-vulkan-headers > pacman-nasm.log 2>&1 || { tail -5 pacman-nasm.log; exit 1; }
echo "== uavs3d $(date +%T)"
[ -d uavs3d ] || git clone -q https://github.com/uavs3/uavs3d.git uavs3d
cd uavs3d && git checkout -q 0e20d2c291853f196c68922a264bcd8471d75b68 && git checkout -q -- . && patch -p1 < $OE/0003-fara-mesaj-pe-stdout.patch > /dev/null
sh ./version.sh > /dev/null 2>&1 || true
rm -rf build && mkdir build && cd build
cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -DCOMPILE_10BIT=1 -DBUILD_SHARED_LIBS=ON -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_INSTALL_PREFIX=$B/avs3-inst .. > $B/uavs3d-cmake.log 2>&1 || { tail -20 $B/uavs3d-cmake.log; exit 1; }
ninja install > $B/uavs3d-ninja.log 2>&1 || { tail -30 $B/uavs3d-ninja.log; exit 1; }
# instalarea cmake a uavs3d pune numai biblioteca de import: DLL-ul din build/source in bin
mkdir -p $B/avs3-inst/bin && cp source/libuavs3d.dll $B/avs3-inst/bin/
ls -la $B/avs3-inst/bin
cd $B
echo "== ffmpeg $(date +%T)"
[ -f ffmpeg-9.1.tar.xz ] || curl -sSLo ffmpeg-9.1.tar.xz https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz
rm -rf ffmpeg-9.1 && tar xf ffmpeg-9.1.tar.xz && cd ffmpeg-9.1
export PKG_CONFIG_PATH=$B/avs3-inst/lib/pkgconfig:/ucrt64/lib/pkgconfig
./configure --prefix=$B/ffmpeg-inst --target-os=mingw32 --arch=x86_64 --cc=gcc --cxx=g++ --disable-debug --disable-stripping --disable-doc \
 --enable-d3d11va --enable-d3d12va --enable-dxva2 --enable-frei0r --enable-gmp --enable-gnutls --enable-gpl --enable-iconv --enable-libaom --enable-libass \
 --enable-libbluray --enable-libcaca --enable-libdav1d --enable-libfontconfig --enable-libfreetype --enable-libfribidi --enable-libgme --enable-libgsm \
 --enable-libharfbuzz --enable-libjxl --enable-liblc3 --enable-libmodplug --enable-libmp3lame --enable-libopencore_amrnb --enable-libopencore_amrwb \
 --enable-libopenjpeg --enable-libopus --enable-libplacebo --enable-librav1e --enable-librsvg --enable-librtmp --enable-libsoxr --enable-libspeex \
 --enable-libsrt --enable-libssh --enable-libsvtav1 --enable-libtheora --enable-libvidstab --enable-libvorbis --enable-libvpl --enable-libvpx \
 --enable-libwebp --enable-libx264 --enable-libx265 --enable-libxml2 --enable-libxvid --enable-libzimg --enable-libzvbi --enable-openal --enable-pic \
 --enable-runtime-cpudetect --enable-swresample --enable-version3 --enable-vulkan --enable-zlib --enable-whisper --enable-amf --enable-nvenc \
 --enable-shared --enable-libuavs3d --extra-cflags=-I$B/avs3-inst/include --extra-ldflags=-L$B/avs3-inst/lib > $B/ffmpeg-configure.log 2>&1 \
 || { tail -20 $B/ffmpeg-configure.log; tail -40 ffbuild/config.log; exit 1; }
grep -q "CONFIG_LIBUAVS3D_DECODER 1" config_components.h || { echo "LIPSESTE decodorul libuavs3d"; exit 1; }
make -j20 > $B/ffmpeg-make.log 2>&1 || { tail -30 $B/ffmpeg-make.log; exit 1; }
make install > $B/ffmpeg-install.log 2>&1
ls -la $B/ffmpeg-inst/bin/*.dll $B/avs3-inst/bin/*.dll 2>/dev/null
echo "== gata $(date +%T)"
