# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Discul optional nu tine montarea sistemului si pornirea interfetei.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
HDS_MONTARI_FUNDAL = "0"
HDS_MONTARI_FUNDAL:vuduo4k = "1"
HDS_MONTARI_FUNDAL:vuduo4kse = "1"
HDS_MONTARI_FUNDAL:vuuno4kse = "1"
HDS_MONTARI_FUNDAL:vuzero4k = "1"
HDS_MONTARI_FUNDAL:vusolo4k = "1"
HDS_MONTARI_FUNDAL:vuuno4k = "1"
HDS_MONTARI_FUNDAL:vuultimo4k = "1"
HDS_MONTARI_FUNDAL:gbtrio4k = "1"
HDS_MONTARI_FUNDAL:gbtrio4kpro = "1"
SRC_URI:append = " ${@'file://hds-mountall' if d.getVar('HDS_MONTARI_FUNDAL') == '1' else ''}"
PR:append = "${@'.hds35' if d.getVar('HDS_MONTARI_FUNDAL') == '1' else ''}"
PACKAGE_ARCH:vuduo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuduo4kse = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuuno4kse = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuzero4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vusolo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuuno4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuultimo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:gbtrio4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:gbtrio4kpro = "${MACHINE_ARCH}"

do_install:append() {
    if [ "${HDS_MONTARI_FUNDAL}" = 1 ]; then
        install -d ${D}${base_sbindir}
        install -m 0755 ${UNPACKDIR}/hds-mountall ${D}${base_sbindir}/hds-mountall
        sh -n ${D}${base_sbindir}/hds-mountall || bbfatal "montari: sintaxa sh gresita"
    fi
}

python hds_mountall_fara_asteptare() {
    if d.getVar('HDS_MONTARI_FUNDAL') != '1':
        return
    import pathlib
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/mountall.sh')
    text = cale.read_text()
    linii = text.splitlines(keepends=True)
    gasite = [i for i, linie in enumerate(linii)
              if linie.startswith('mount -a ') and '-O no_netdev' in linie]
    if len(gasite) != 1:
        bb.fatal('montari: mountall s-a schimbat; trebuie verificat din nou')
    linii[gasite[0]] = d.getVar('base_sbindir') + '/hds-mountall\n'
    text = ''.join(linii)
    swap = '[ -x /sbin/swapon ] && swapon -a'
    if text.count(swap) != 1:
        bb.fatal('montari: apelul swapon din mountall s-a schimbat')
    text = text.replace(swap, '# Swap este pornit in fundal de hds-mountall.')
    cale.write_text(text)
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/checkroot.sh')
    text = cale.read_text()
    if text.count(swap) != 1:
        bb.fatal('montari: apelul swapon din checkroot s-a schimbat')
    text = text.replace(swap, '# Swap este pornit in fundal de hds-mountall.')
    cale.write_text(text)
}
do_install[postfuncs] += " hds_mountall_fara_asteptare"
FILES:${PN}:append = " ${@d.getVar('base_sbindir') + '/hds-mountall' if d.getVar('HDS_MONTARI_FUNDAL') == '1' else ''}"

# HDSatelit 0.7.4 (M2, 12.11.2026): umountfs (oprirea, rc0 si rc6, din OE-Alliance) citea locul montarii din /proc/mounts
# cu `read` fara -r si il dadea nedecodat lui umount. mount.sh pune eticheta stickului in loc (/run/media/<ETICHETA>-sdb1);
# o eticheta cu spatiu ("USB DISK") apare in /proc/mounts ca \040, umount nu gaseste locul si stickul ramane montat pentru
# scriere pana la oprire: la pornire FAT spune "Volume was not properly unmounted" (wlad-sat, stickul FAT32). Masurat pe
# receptorul de proba (FAT prin loop in /tmp, paralel-1111b/M2/proba_umountfs_spatiu.sh): inainte cod 1 si stickul ramas "rw"; cu
# read -r si printf %b: demontat, FAT curat. Pentru toate modelele.
PR:append = ".hdsu1"

python hds_umountfs_locuri_cu_spatiu() {
    import pathlib
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/umountfs')
    text = cale.read_text()
    vechi = '\tif read dev mp type opts\n\tthen\n'
    if text.count(vechi) != 1 or text.count('umount -f -r "$mp"') != 1:
        bb.fatal('umountfs s-a schimbat; trebuie verificat din nou (locurile cu spatiu)')
    nou = ('\tif read -r dev mp type opts\n\tthen\n'
           '\t\t# HDSatelit: /proc/mounts scrie spatiul ca \\040 (eticheta stickului e in locul montarii)\n'
           '\t\tmp=$(printf \'%b\' "$mp")\n')
    cale.write_text(text.replace(vechi, nou))
}
do_install[postfuncs] += " hds_umountfs_locuri_cu_spatiu"

# HDSatelit 0.7.8 (SSO, Vu+ Solo SE, e-mailurile 6529 si 6531): la oprirea completa (rc0) umountfs din OE-Alliance dormea
# 5 s FARA CONDITIE dupa sdparm --command=stop ("problematic HDD park"), deci si pe receptoarele fara disc, cu un stick
# sau cu discul de pornire sarit: 5 s de ecran negru la fiecare oprire, inainte ca receptorul sa se stinga. Acum cele 5 s
# raman numai dupa ce un disc care se roteste si nu e detasabil a primit oprirea cu succes: /sys/block/sdX/queue/rotational
# diferit de 0 si /sys/block/sdX/removable diferit de 1 (un stick USB spune rotational=1, dar removable=1; un disc USB
# spune de obicei removable=0; necitit = disc, deci pauza). E cazul pentru care a fost pusa pauza (discul de pe USB,
# inclusiv cel de pornire cand /proc/mounts nu-l arata cu numele lui, de pilda /dev/root). Repornirea (rc6) nu avea pauza
# si ramane asa. Pentru toate modelele.
PR:append = ".hdsso1"

python hds_umountfs_parcare_numai_cu_disc() {
    import pathlib
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/umountfs')
    text = cale.read_text()
    vechi = ('      echo "Stopping $dev..."\n'
             '      sdparm --command=stop "$dev"\n'
             '    else\n'
             '      echo "Skipping root device $dev"\n'
             '    fi\n'
             '  done\n'
             '\n'
             '  sleep 5\n'
             'fi\n')
    if text.count(vechi) != 1 or text.count('for dev in /dev/sd?; do\n') != 1:
        bb.fatal('umountfs s-a schimbat; trebuie verificat din nou (pauza de parcare)')
    nou = ('      echo "Stopping $dev..."\n'
           '      # HDSatelit: pauza de parcare numai dupa un disc care se roteste si nu e detasabil, oprit cu succes\n'
           '      sdparm --command=stop "$dev" && [ "$(cat /sys/block/$(basename "$dev")/queue/rotational 2>/dev/null)" != 0 ] &&\n'
           '        [ "$(cat /sys/block/$(basename "$dev")/removable 2>/dev/null)" != 1 ] && parcare=1\n'
           '    else\n'
           '      echo "Skipping root device $dev"\n'
           '    fi\n'
           '  done\n'
           '\n'
           '  [ -z "$parcare" ] || sleep 5\n'
           'fi\n')
    text = text.replace(vechi, nou)
    text = text.replace('for dev in /dev/sd?; do\n', 'parcare=""\n  for dev in /dev/sd?; do\n', 1)
    cale.write_text(text)
}
do_install[postfuncs] += " hds_umountfs_parcare_numai_cu_disc"

# HDSatelit 0.8.x (RBT0412A, 04.12.2026; asistenta AS436, Octagon SF8008 in Italia, eMMC 05S000): Meniu > Reporneste
# receptorul lasa unele SF8008 stinse de tot (POWER nu le aprinde, numai curentul scos), iar Standby adanc + POWER merge.
# Cauza drumului: pe placile cu eMMC 05S000 driverul hi_pmoc (Octagon) pune nucleului repornirea prin adormire (peticul
# OE-Alliance brcm/emmc_ks81aa80_05s000_reboot.patch, sf8008): kernel_restart() face pm_suspend() DUPA device_shutdown(),
# in loc de machine_restart(); cand adormirea nu reuseste (un proces care nu se lasa oprit, un dispozitiv care refuza),
# apelul se intoarce si placa ramane cu toate dispozitivele oprite. Pe celelalte SF8008 (de pilda receptorul de probe .100,
# eMMC „eMMC”) repornirea e cea obisnuita si merge. Oprirea completa (rc0, S89suspend = /usr/bin/hihalt) merge pe aceleasi
# placi: hihalt cere microcontrolerului sa stinga placa si sa o porneasca la tasta. Aici, pe acele placi, repornirea face
# acelasi drum cu trezirea pe ceasul microcontrolerului dupa 5 s (wakeup_time si argumentul lui hihalt, care il ia pe
# primul daca e in viitor); hihalt se intoarce numai cand microcontrolerul nu a preluat placa, si atunci ramane repornirea
# obisnuita. Cel mai rau caz: ceasul nu trezeste, iar receptorul sta in standby adanc, din care POWER il porneste. Pe
# celelalte placi scriptul face exact ce facea. Pentru toate modelele (scriptul e acelasi), cu sh -n la constructie.
PR:append = ".hdsrb1"

python hds_reboot_prin_microcontroler() {
    import pathlib
    import subprocess
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/reboot')
    text = cale.read_text()
    linii = text.splitlines(keepends=True)
    gasite = [i for i, linie in enumerate(linii) if linie.startswith('reboot ')]
    if len(gasite) != 1 or linii[gasite[0]].strip() != 'reboot -d -f' or gasite[0] != len(linii) - 1:
        bb.fatal('reboot s-a schimbat; trebuie verificat din nou (repornirea prin microcontroler)')
    bloc = (
        '# HDSatelit (RBT0412A): placile pe care nucleul reporneste prin adormire (eMMC 05S000 si hi_pmoc) repornesc ca\n'
        '# oprirea completa, prin hihalt, cu trezirea pe ceasul microcontrolerului; daca hihalt se intoarce, ca pana acum.\n'
        'hds_mcu_s=5\n'
        'case "$(cat /sys/block/mmcblk0/device/name 2>/dev/null)" in\n'
        '05S000*)\n'
        '\tif [ -x /usr/bin/hihalt ] && grep -q "^hi_pmoc " /proc/modules 2>/dev/null &&\n'
        '\t\tgrep -q -F /proc/stb/fp/wakeup_time /usr/bin/hihalt 2>/dev/null; then\n'
        '\t\techo "through the front processor, back in $hds_mcu_s s..."\n'
        '\t\techo $(($(date +%s) + hds_mcu_s)) > /proc/stb/fp/wakeup_time 2>/dev/null\n'
        '\t\t/usr/bin/hihalt "$hds_mcu_s"\n'
        '\tfi\n'
        '\t;;\n'
        'esac\n'
    )
    linii[gasite[0]:gasite[0]] = [bloc]
    cale.write_text(''.join(linii))
    r = subprocess.run(['sh', '-n', str(cale)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        bb.fatal('reboot: sintaxa sh gresita dupa repornirea prin microcontroler: %s' % r.stdout.decode(errors='replace'))
}
do_install[postfuncs] += " hds_reboot_prin_microcontroler"
