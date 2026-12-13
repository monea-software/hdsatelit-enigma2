SUMMARY = "Moonshine tiny engleza int8, instalat numai la cerere"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=313fec82cede6de76ecb8917db47ef29"
SRC_URI = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-moonshine-tiny-en-int8.tar.bz2"
SRC_URI[sha256sum] = "d5fe6ec4334fef36255b2a4010412cad4c007e33103fec62fb5d17cad88086f2"
S = "${UNPACKDIR}/sherpa-onnx-moonshine-tiny-en-int8"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${datadir}/hds-vorbire/moonshine-tiny-en
    for f in preprocess.onnx encode.int8.onnx uncached_decode.int8.onnx cached_decode.int8.onnx tokens.txt LICENSE README.md; do
        install -m 0644 ${S}/$f ${D}${datadir}/hds-vorbire/moonshine-tiny-en/
    done
}
FILES:${PN} = "${datadir}/hds-vorbire/moonshine-tiny-en"
