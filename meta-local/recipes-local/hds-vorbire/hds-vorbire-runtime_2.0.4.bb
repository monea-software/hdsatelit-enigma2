SUMMARY = "Motor autonom de recunoastere a vorbirii, biblioteci private"
DESCRIPTION = "Runtime oficial sherpa-onnx si ONNX Runtime. Proces separat de Enigma2, instalat numai la cerere."
LICENSE = "Apache-2.0 & MIT"
LIC_FILES_CHKSUM = "file://LICENSE-sherpa;md5=3b83ef96387f14655fc854ddc3c6bd57 \
                    file://LICENSE-onnx;md5=0f7e3b1308cb5c00b372a6e78835732d"
RUNTIME_ARCHIVE:arm = "sherpa-onnx-v2.0.4-linux-arm-gnueabihf-shared"
RUNTIME_ARCHIVE:aarch64 = "sherpa-onnx-v2.0.4-linux-aarch64-shared-cpu-lib"
RUNTIME_SHA:arm = "ee9d6eb4ed7c07992b03870181d41c7f488c6eef956810578c8746c8a464a8e8"
RUNTIME_SHA:aarch64 = "1d2aa0aa974438cca101bb7cbf54995bf305ac0f6992d058f2b3fe29b5c2008c"
SRC_URI = "https://github.com/k2-fsa/sherpa-onnx/releases/download/v${PV}/${RUNTIME_ARCHIVE}.tar.bz2;name=runtime \
           https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v${PV}/LICENSE;name=sherpalic;downloadfilename=LICENSE-sherpa \
           https://raw.githubusercontent.com/microsoft/onnxruntime/v1.28.2/LICENSE;name=onnxlic;downloadfilename=LICENSE-onnx \
           https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v${PV}/sherpa-onnx/c-api/c-api.h;name=header;downloadfilename=c-api.h"
SRC_URI[runtime.sha256sum] = "${RUNTIME_SHA}"
SRC_URI[sherpalic.sha256sum] = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
SRC_URI[onnxlic.sha256sum] = "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c"
SRC_URI[header.sha256sum] = "584fab7e0a2e5efc2655fcf181f5949bf2fb506fbec0994c042cdf57b3ed277b"
S = "${UNPACKDIR}"
COMPATIBLE_HOST = "(arm|aarch64).*-linux"

python __anonymous () {
    if d.getVar('TARGET_ARCH') == 'arm' and 'neon' not in (d.getVar('TUNE_FEATURES') or '').split():
        raise bb.parse.SkipRecipe('Motorul ARM cere NEON; restul folosesc recunoasterea in casa sau pe internet')
}

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${libdir}/hds-vorbire ${D}${includedir}/hds-vorbire ${D}${datadir}/licenses/hds-vorbire-runtime
    install -m 0755 ${S}/${RUNTIME_ARCHIVE}/lib/libsherpa-onnx-c-api.so ${D}${libdir}/hds-vorbire/
    install -m 0755 ${S}/${RUNTIME_ARCHIVE}/lib/libonnxruntime.so ${D}${libdir}/hds-vorbire/
    install -m 0644 ${S}/c-api.h ${D}${includedir}/hds-vorbire/
    install -m 0644 ${S}/LICENSE-sherpa ${S}/LICENSE-onnx ${D}${datadir}/licenses/hds-vorbire-runtime/
}
FILES:${PN} = "${libdir}/hds-vorbire ${datadir}/licenses/hds-vorbire-runtime"
FILES:${PN}-dev = "${includedir}/hds-vorbire"
PRIVATE_LIBS = "libsherpa-onnx-c-api.so libonnxruntime.so"
# 12.12 MBX1212A: libsherpa-onnx cere libonnxruntime.so(VERS_1.28.2), care e in ACELASI pachet dar ascuns de PRIVATE_LIBS:
# do_package_qa file-rdeps cadea pe multibox/pro/se; dependinta e satisfacuta in pachet.
INSANE_SKIP:${PN} = "already-stripped file-rdeps"
