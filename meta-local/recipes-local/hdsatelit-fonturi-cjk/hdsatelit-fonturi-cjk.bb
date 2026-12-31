SUMMARY = "Font CJK pentru caractere chineze, japoneze si coreene"
HOMEPAGE = "https://github.com/notofonts/noto-cjk"
LICENSE = "OFL-1.1"
LIC_FILES_CHKSUM = "file://OFL.txt;md5=55719faa0112708e946b820b24b14097"
PV = "2.004"
PR = "r1"
SRC_URI = "https://raw.githubusercontent.com/notofonts/noto-cjk/523d033d6cb47f4a80c58a35753646f5c3608a78/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Regular.otf;name=font;downloadfilename=NotoSansCJKsc-Regular-2.004.otf \
           https://raw.githubusercontent.com/notofonts/noto-cjk/523d033d6cb47f4a80c58a35753646f5c3608a78/LICENSE;name=licenta;downloadfilename=NotoCJK-OFL-2.004.txt"
SRC_URI[font.sha256sum] = "2c76254f6fc379fddfce0a7e84fb5385bb135d3e399294f6eeb6680d0365b74b"
SRC_URI[licenta.sha256sum] = "6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2"
S = "${UNPACKDIR}"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"
python do_unpack:append() {
    import os
    import shutil
    shutil.copyfile(os.path.join(d.getVar('UNPACKDIR'), 'NotoCJK-OFL-2.004.txt'),
                    os.path.join(d.getVar('S'), 'OFL.txt'))
}
do_install() {
    install -d ${D}${datadir}/fonts
    install -m 0644 ${UNPACKDIR}/NotoSansCJKsc-Regular-2.004.otf ${D}${datadir}/fonts/NotoSansCJKsc-Regular.otf
    install -m 0644 ${S}/OFL.txt ${D}${datadir}/fonts/NotoSansCJK-OFL.txt
}
FILES:${PN} = "${datadir}/fonts/NotoSansCJKsc-Regular.otf ${datadir}/fonts/NotoSansCJK-OFL.txt"
