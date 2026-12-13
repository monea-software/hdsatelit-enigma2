# ARM64 uses the native 64-bit JSC backend, without the ARMv7 patches.
PR:append:meson64 = ".hdsdream1"
DEPENDS:append:meson64 = " gstreamer1.0 gstreamer1.0-plugins-base"
# CZT0712A (07.12.2026): peticele hdsdvb 0008-0012 stau acum in recipes-local/wpewebkit/wpewebkit_2.54.0.bb
# (SRC_URI:append:meson64, inaintea lui 0037): din bbappend veneau dupa 0037 si do_patch cadea pe dreamtwo.
EXTRA_OECMAKE:remove:meson64 = "-DUSE_GSTREAMER=OFF -DENABLE_VIDEO=OFF -DENABLE_JIT=OFF -DENABLE_DFG_JIT=OFF"
EXTRA_OECMAKE:append:meson64 = " -DUSE_GSTREAMER=ON -DENABLE_VIDEO=ON -DENABLE_MEDIA_SOURCE=ON -DUSE_GSTREAMER_GL=OFF -DUSE_GSTREAMER_MPEGTS=OFF -DUSE_GSTREAMER_WEBRTC=OFF -DENABLE_JIT=ON -DENABLE_DFG_JIT=ON"
# WPD0712A (07.12.2026): aici JIT si DFG sunt pornite, dar FTL ramane oprit (din reteta de baza); CMake lasa WebAssembly pornit si
# opreste BBQ/OMG (depind de FTL), deci B3 nu se compileaza. Doua unitati JavaScriptCore cadeau la do_compile (dreamtwo 07.12 07:02):
#   - 0027 (acelasi petic ca pe arm si mips): ScriptExecutable.cpp vedea numai declaratia lui CompilationResult;
#   - 0040: WasmAddressType.cpp definea conversiile B3 sub ENABLE(JIT) singur; acum sub garda lui B3Type.h.
# WebAssembly ramane, prin interpretorul IPInt (probat cu jsc in qemu-aarch64: modul wasm, bucla, instantiate). Pe arm/mips SRC_URI nu se schimba.
SRC_URI:append:meson64 = " file://0027-JSC-include-compilation-result-in-baseline-only-builds.patch \
                           file://0040-JSC-build-the-WebAssembly-address-type-without-B3.patch"
RDEPENDS:${PN}:append:meson64 = " gstreamer1.0-plugin-dvbmediasink gstreamer1.0-plugins-base-app gstreamer1.0-plugins-base-playback gstreamer1.0-plugins-base-typefindfunctions gstreamer1.0-plugins-base-audioconvert gstreamer1.0-plugins-base-audioresample gstreamer1.0-plugins-base-volume gstreamer1.0-plugins-good-isomp4 gstreamer1.0-plugins-good-matroska gstreamer1.0-plugins-good-audioparsers gstreamer1.0-plugins-good-id3demux gstreamer1.0-plugins-bad-videoparsersbad"
# WPD0712A (07.12.2026, dreamtwo cazut 09:06 la do_install): pe aarch64 WebKit foloseste libpas (USE_MIMALLOC=OFF), deci cmake nu instaleaza
# mimalloc si nu face ${libdir}/cmake. do_install:append din .bb sterge dosarul cu rmdir (fara verificare) si cadea cu "No such file or directory".
# Aici dosarul se face gol inainte de instalare, iar randul din .bb il gaseste si il sterge: imaginea iese ca pe arm/mips (fara ${libdir}/cmake),
# iar do_install din .bb ramane neschimbat, deci semnaturile sarcinilor arm/mips nu se schimba (altfel WebKit s-ar recompila pe toate receptoarele).
do_install:prepend:meson64() {
    install -d ${D}${libdir}/cmake
}
