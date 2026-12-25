# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# GigaBlue UHD TRIO 4K PRO (MACHINEBUILD gbtrio4kpro): scriptul flash-apploader scos din imagine, ca la Trio
# (gigablue-partitions-gbtrio4k.bbappend, acelasi corp), V20, V10, SF8008 si Ustym.
#
# De ce: pachetul gigablue-partitions-gbtrio4kpro (meta-gigablue, cerut de masina prin MACHINE_ESSENTIAL_EXTRA_RDEPENDS din
# gigablue-mv200.inc; reteta are acelasi corp ca cea Trio, arhiva gbtrio4kpro-partitions-20230110, dosarul ei se cheama
# partitions/) pune /etc/init.d/flash-apploader, pornit la fiecare pornire (S90), care rescrie partitia loader daca difera
# de /usr/share/apploader.bin. Partitia loader e plasa de siguranta a receptorului; imaginea noastra nu o scrie niciodata
# (REGULI-FLASH-RECEPTOR.md). apploader.bin al Pro difera de cel Trio (md5 f312ba76 fata de 4ef5e48d), deci fara acest
# fisier o imagine pusa pe receptorul gresit i-ar rescrie incarcatorul.
# Ce face: scriptul sters, fara update-rc.d, raman numai bootargs.bin, fastboot.bin si apploader.bin, constructia se opreste
# daca reteta s-a schimbat, PR cu ".hds1" (GBT0112A, 01.12.2026).
PR:append = ".hds1"

INHIBIT_UPDATERCD_BBCLASS = "1"

do_install:append() {
    [ -f ${D}${sysconfdir}/init.d/flash-apploader ] || \
        bbfatal "HDSatelit: reteta ${PN} nu mai instaleaza /etc/init.d/flash-apploader; de revazut bbappend-ul"
    rm -f ${D}${sysconfdir}/init.d/flash-apploader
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
