SUMMARY = "Native calibration video and audio signals"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=eb723b61539feef013de476e68b5c50a"
SRC_URI = "file://hds-calibration.tar.xz file://generate.py file://model.py file://COPYING file://SOURCES.txt"
S = "${@d.getVar('UNPACKDIR') or d.getVar('WORKDIR')}"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"

# IMG0212A (02.12.2026): cele 435 de semnale ocupau dezarhivate 70,6 MiB in fiecare imagine (ext4-ul de 768 MiB al SF8008 nu
# mai incapea), desi arhiva lor are 1 MB: fiecare fisier se instaleaza comprimat xz (436 de fisiere, ~4,6 MB), iar
# Components/HdsCalibrareMedia.py despacheteaza numai fisierul redat, in /tmp/hds-calibration (unul odata, refolosit).
# r1: imaginea din IMG0212A citeste si .xz; enigma2-hdsatelit cere hds-calibration-assets (>= 1.0-r1).
PR = "r1"
DEPENDS += "xz-native"

do_install() {
    install -d ${D}${datadir}/enigma2/hds-calibration ${D}${datadir}/doc/${PN}
    install -m 0644 ${S}/hds-calibration/* ${D}${datadir}/enigma2/hds-calibration/
    # un singur fir si aceleasi optiuni: acelasi .xz la fiecare constructie; dictionarul de 8 MiB (cel mai mare fisier are
    # 5,2 MB) tine memoria despachetarii pe receptor sub ~9 MiB, fata de 64 MiB cu dictionarul implicit al lui -9
    for f in ${D}${datadir}/enigma2/hds-calibration/*; do
        xz -T1 --check=crc32 --lzma2=preset=9e,dict=8MiB "$f"
    done
    install -m 0644 ${S}/generate.py ${S}/model.py ${S}/SOURCES.txt ${D}${datadir}/doc/${PN}/
}
FILES:${PN} = "${datadir}/enigma2/hds-calibration ${datadir}/doc/${PN}"
