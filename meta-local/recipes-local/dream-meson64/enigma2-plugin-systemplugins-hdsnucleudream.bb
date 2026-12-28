# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DRK0812A (08.12.2026): pe Dreambox Two/One, la pornirea interfetei, compara nucleul care ruleaza cu /boot/Image.gz-4.9.
# Din multiboot (nucleul imaginii din memoria interna) nu scrie niciun nucleu: leaga modulele gazdei din /oldroot/lib/modules
# peste /lib/modules (mount --bind, la pornire in rcS S02 si, daca n-a apucat, din plugin cu o repornire a interfetei), ca in
# asistenta AS698; fara ele, mesaj. Din memoria interna, cu tabela veche si nucleul care ruleaza chiar pe partitia nucleului,
# scrie singur nucleul din /boot (o data pentru fiecare nucleu) si reporneste.
# Logica si probele PC: nucleu_dream.py si proba_nucleu_dream.py (proba nu intra in pachet).
SUMMARY = "HDSatelit: nucleul imaginii pe Dreambox Two si One"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
# r2 (DRK1412A, 14.12.2026): partitiile gasite dupa major:minor (sysfs-ul Dream le numeste dupa eticheta), AS1102
# r3 (DRF1412A, 14.12.2026): din memoria interna cu nucleul imaginii de dinainte (Dreambox real) -> mesaj, fara scriere
# r4: play the selected live TV track when the host has no dreamaudio0.
# r5: track playback events and restore the mixer before software playback.
PR = "r5"

COMPATIBLE_MACHINE = "^(dreamone|dreamtwo)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

SRC_URI = "file://__init__.py file://plugin.py file://audio_tv.py file://nucleu_dream.py file://texte.py file://zz-hds-module-gazda"
S = "${UNPACKDIR}"
inherit update-rc.d
INITSCRIPT_NAME = "zz-hds-module-gazda"
# rcS S02: dupa S02sysfs.sh si S02volatile-media.sh (ordinea numelor), inainte de S03dvb-modules-early
INITSCRIPT_PARAMS = "start 02 S ."

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsNucleuDream
    install -m 0644 ${S}/__init__.py ${S}/plugin.py ${S}/audio_tv.py ${S}/nucleu_dream.py ${S}/texte.py \
        ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsNucleuDream/
    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${S}/zz-hds-module-gazda ${D}${sysconfdir}/init.d/zz-hds-module-gazda
    if grep -q "$(printf '\r')" ${D}${sysconfdir}/init.d/zz-hds-module-gazda; then
        bbfatal "hdsnucleudream: zz-hds-module-gazda are sfarsit de rand CRLF"
    fi
    sh -n ${D}${sysconfdir}/init.d/zz-hds-module-gazda || bbfatal "hdsnucleudream: zz-hds-module-gazda nu e sh valid"
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsNucleuDream ${sysconfdir}/init.d/zz-hds-module-gazda"
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-twisted-core kmod ffmpeg"
