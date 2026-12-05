# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Qviart DUAL 4K UHD (masina dagsmv200, MACHINEBUILD dual; V11, 13.11.2026): scriptul flash-updater scos din imagine, ca
# flash-apploader la SF8008, SF8008 MINI, Ustym 4K PRO si V20 (octagon-partitions-sf8008m.bbappend, acolo e intreaga
# explicatie).
#
# De ce: pachetul dags-partitions-dual (meta-dags, adus de masina prin MACHINE_ESSENTIAL_EXTRA_RDEPENDS din dags-hisi.inc,
# arhiva dags-partitions-dual_20230911) pune /etc/init.d/flash-updater, pornit la fiecare pornire (rcS S90). Scriptul
# compara inceputul partitiilor "loader" (4 MiB), "fastboot" si "bootargs" (by-name) cu /usr/share/apploader.bin,
# fastboot.bin si bootargs.bin si, daca difera, RESCRIE partitia cu dd. loader si fastboot sunt plasa de siguranta a
# receptorului, iar bootargs tine tabela partitiilor si pornirea Android; imaginea noastra nu le scrie niciodata
# (REGULI-FLASH-RECEPTOR.md).
#
# Ce face acest fisier (acelasi corp ca octagon-partitions-sf8008m.bbappend, alt nume de script):
#  - INHIBIT_UPDATERCD_BBCLASS: fara postinst/prerm/postrm de update-rc.d, deci fara legatura
#    /etc/rcS.d/S90flash-updater in imagine;
#  - scriptul se sterge din ${D} dupa instalarea facuta de reteta producatorului;
#  - raman fisierele de date ale pachetului, numai cele trei stiute: /usr/share/bootargs.bin, fastboot.bin si
#    apploader.bin (nu scriu nimic singure; pachetul ramane, ca dependinta ceruta de masina sa fie satisfacuta).
#    do_deploy al retetei (dual-apploader.bin, pus de masina in ${IMAGE_NAME}_restore_mmc.zip) nu se atinge;
#  - constructia se opreste cu eroare, nu trece tacut, daca scriptul nu mai e unde il stim (alta reteta: de citit din
#    nou) sau daca in pachet ramane altceva decat cele trei fisiere de date;
#  - PR cu ".hds1", ca pachetul schimbat sa se vada in manifest si in "opkg list-installed" pe receptor.

PR:append = ".hds1"

INHIBIT_UPDATERCD_BBCLASS = "1"

do_install:append() {
    [ -f ${D}${sysconfdir}/init.d/flash-updater ] || \
        bbfatal "HDSatelit: reteta ${PN} nu mai instaleaza /etc/init.d/flash-updater; de revazut bbappend-ul"
    rm -f ${D}${sysconfdir}/init.d/flash-updater
    rmdir ${D}${sysconfdir}/init.d ${D}${sysconfdir} 2>/dev/null || true
    # Paza: in pachet raman numai cele trei fisiere de date din /usr/share.
    rest=$(find ${D} ! -type d ! -path ${D}/usr/share/bootargs.bin ! -path ${D}/usr/share/fastboot.bin \
        ! -path ${D}/usr/share/apploader.bin)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: in pachetul ${PN} a ramas altceva decat bootargs.bin, fastboot.bin si apploader.bin: $rest"
    fi
    for f in bootargs.bin fastboot.bin apploader.bin; do
        [ -s ${D}/usr/share/$f ] || bbfatal "HDSatelit: lipseste /usr/share/$f din pachetul ${PN}"
    done
}
