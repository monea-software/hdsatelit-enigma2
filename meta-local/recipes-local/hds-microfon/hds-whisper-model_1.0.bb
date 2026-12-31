SUMMARY = "Modelele multilingve Whisper tiny si base cuantificate"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
inherit allarch
HDS_MODELS = "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1"
SRC_URI = "${HDS_MODELS}/ggml-tiny-q5_1.bin;name=tiny ${HDS_MODELS}/ggml-base-q5_1.bin;name=base"
SRC_URI[tiny.sha256sum] = "818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7"
SRC_URI[base.sha256sum] = "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898"
S = "${UNPACKDIR}"
do_install() {
    for size in tiny base; do
        install -Dm0644 ${S}/ggml-$size-q5_1.bin ${D}${datadir}/hds-vorbire/ggml-$size-q5_1.bin
    done
}
PACKAGES = "${PN}-tiny ${PN}-base"
FILES:${PN}-tiny = "${datadir}/hds-vorbire/ggml-tiny-q5_1.bin"
FILES:${PN}-base = "${datadir}/hds-vorbire/ggml-base-q5_1.bin"
