# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
inherit qemu

HDS_PC_SMOKE_ENIGMA ?= ""
do_image_complete[nostamp] = "1"
do_image_complete[depends] += "qemu-native:do_populate_sysroot"
do_image_complete[file-checksums] += "${HDS_SMOKE_TOOL}:True"
do_image_complete[postfuncs] += "hds_smoke_final"

# ZHS0512A (05.12.2026): rm_work.bbclass (INHERIT din site.conf) pune rm_work_rootfs, cu cleandirs ${WORKDIR}/rootfs, in
# postfuncs-urile lui do_image_complete INAINTEA lui hds_smoke_final. hdsatelit.conf tine radacina in ${TMPDIR}/rootfs/${MACHINE},
# dar clasele multiboot ale producatorilor (airdigital-emmc_image_multiboot, airdigital-fastboot8gb_image, hdemmc_image_multiboot,
# ceryonemmc_image_multiboot) pun IMAGE_ROOTFS = ${WORKDIR}/rootfs/linuxrootfs1: rm_work_rootfs golea radacina si poarta cadea cu
# "lipseste sursa ..." (zgemmah92hse 04:37, zgemmah7 04:42, cu emulatorul PC facut). Acolo rm_work_rootfs nu mai goleste nimic;
# imaginea iese si din do_rm_work (mai jos). Clasele imaginii (IMAGE_CLASSES) sunt mostenite inaintea functiilor anonime.
python () {
    import os
    rad = os.path.normpath(d.getVar('IMAGE_ROOTFS') or '/')
    lucru = os.path.normpath(os.path.join(d.getVar('WORKDIR') or '/', 'rootfs'))
    if rad == lucru or rad.startswith(lucru + os.sep):
        # nici rm_work_rootfs (inainte de poarta), nici do_rm_work (dupa constructie): do_image_complete e nostamp si
        # ruleaza din nou la orice reluare, cand do_rootfs si do_image raman din stampile vechi; fara radacina cade
        d.delVarFlag('rm_work_rootfs', 'cleandirs')
        d.appendVar('RM_WORK_EXCLUDE', ' ' + d.getVar('PN'))
        # o singura data: do_rootfs se reface acolo unde rm_work_rootfs a golit deja radacina (zgemmah7 04:48)
        d.setVar('HDS_RADACINA_PASTRATA', '1')
        d.appendVarFlag('do_rootfs', 'vardeps', ' HDS_RADACINA_PASTRATA')
}

python hds_smoke_final() {
    import importlib.util
    import pathlib
    import shutil
    root = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    archive = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE')) / d.getVar('HDS_MARCAJ_ZIP')
    report = pathlib.Path(str(archive) + '.hds-smoke.json')
    source = root / 'usr/share/hdsatelit/enigma-source'
    pc = d.getVar('HDS_PC_SMOKE_ENIGMA') or ''
    qemu = shutil.which(qemu_target_binary(d))
    if not source.is_file() or not archive.is_file() or not pc or not qemu:
        # A missing prerequisite cannot leave an earlier successful report usable.
        if report.exists():
            report.unlink()
        bb.fatal('smoke PC/QEMU: lipseste sursa, arhiva exacta, emulatorul PC HDS_PC_SMOKE_ENIGMA sau qemu-native')
    spec = importlib.util.spec_from_file_location('hds_smoke_gate', d.getVar('HDS_SMOKE_TOOL'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.run(root, archive, pc, qemu, source.read_text().strip(), d.getVar('MACHINEBUILD'), report)
    except Exception as error:
        bb.fatal('smoke PC/QEMU: %s' % error)
}
