SUMMARY = "Recunoastere vocala locala cu whisper.cpp"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=1539dadbedb60aa18519febfeab70632"
# OE 6.0 refuses GitHub archive tarballs (src-uri-bad): the same release, fetched by git and pinned to the v1.8.2 commit.
SRC_URI = "git://github.com/ggml-org/whisper.cpp.git;protocol=https;nobranch=1;tag=v${PV};destsuffix=${BP}"
SRCREV = "4979e04f5dcaccb36057e059bbaed8a2f5288315"
S = "${UNPACKDIR}/${BP}"
inherit cmake
EXTRA_OECMAKE = "-DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF \
    -DGGML_CCACHE=OFF -DGGML_CPU_ARM_ARCH= -DGGML_AVX=OFF -DGGML_AVX2=OFF \
    -DGGML_FMA=OFF -DGGML_F16C=OFF -DWHISPER_BUILD_TESTS=OFF \
    -DWHISPER_BUILD_SERVER=OFF -DWHISPER_BUILD_EXAMPLES=ON"
OECMAKE_TARGET_COMPILE = "whisper-cli"
do_install() {
    install -Dm0755 ${B}/bin/whisper-cli ${D}${bindir}/whisper-cli
}
