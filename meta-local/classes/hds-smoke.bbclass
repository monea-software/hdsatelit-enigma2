# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
inherit qemu

# Public builds need no private PC emulator. Internal launchers opt in explicitly.
HDS_PORTI_INTERNE ?= "0"
HDS_PC_SMOKE_ENIGMA ?= ""
HDS_SMOKE_SOURCE_REPO ?= "/hds/hdsatelit-image"
HDS_SMOKE_PYC_PYTHON ?= "${STAGING_BINDIR_NATIVE}/python3-native/python3"
# ubi_reader 0.8.16 instalat permanent in ~/oe/hds-tools (montat ca /oe/hds-tools in containerul oe-build)
HDS_SMOKE_UBI_READER ?= "/oe/hds-tools/bin/ubireader_extract_files"
# jefferson 0.4.8 (+lzallright, dissect.cstruct, click) e instalat permanent in ~/oe/hds-tools (montat ca /oe/hds-tools in containerul oe-build)
HDS_SMOKE_JFFS2_READER ?= "/oe/hds-tools/bin/jefferson"
# SMK1212B (12.12.2026): imaginile hdsnfi (DM800SE/DM500HD nand-mica) au radacina intr-un hds/sistem.sqsh in JFFS2-ul din .nfi;
# poarta il deschide cu unsquashfs (squashfs-tools-native, deja dependenta lui do_image_hdsnfi).
HDS_SMOKE_UNSQUASHFS ?= "${STAGING_BINDIR_NATIVE}/unsquashfs"
do_image_complete[depends] += "${@'qemu-native:do_populate_sysroot python3-native:do_populate_sysroot' if d.getVar('HDS_PORTI_INTERNE') == '1' else ''}"
do_image_complete[file-checksums] += "${@(d.getVar('HDS_SMOKE_TOOL') + ':True') if d.getVar('HDS_PORTI_INTERNE') == '1' else ''}"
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
        # MOD2212A (24.12.2026): do_rm_work_all is also what makes the packages of EXTRA_IMAGEDEPENDS (voices, translation) written for the feed; without the image in rm_work they
        # were only unpacked for the build and 12 packages were missing on zgemmah7 (PUB2112A). So the image asks for the packages of everything under it.
        d.appendVarFlag('do_build', 'recrdeptask', ' do_package_write_ipk')
        # o singura data: do_rootfs se reface acolo unde rm_work_rootfs a golit deja radacina (zgemmah7 04:48)
        d.setVar('HDS_RADACINA_PASTRATA', '1')
        d.appendVarFlag('do_rootfs', 'vardeps', ' HDS_RADACINA_PASTRATA')
}

python __anonymous() {
    if d.getVar('HDS_PORTI_INTERNE') == '1':
        d.setVarFlag('do_image_complete', 'nostamp', '1')
}

python hds_smoke_final() {
    import importlib.util
    import pathlib
    import shutil
    root = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    archive = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE')) / d.getVar('HDS_MARCAJ_ZIP')
    report = pathlib.Path(str(archive) + '.hds-smoke.json')
    report.unlink(missing_ok=True)
    if d.getVar('HDS_PORTI_INTERNE') != '1':
        bb.note('smoke PC/QEMU: poarta interna sarita (HDS_PORTI_INTERNE nu este 1)')
        return
    source = root / 'usr/share/hdsatelit/enigma-source'
    pc = d.getVar('HDS_PC_SMOKE_ENIGMA') or ''
    qemu = shutil.which(qemu_target_binary(d))
    # VSU1312A (13.12.2026): mesajul spune care din cele patru lipseste si unde a cautat
    lipsa = []
    if not source.is_file():
        lipsa.append('sursa %s' % source)
    if not archive.is_file():
        lipsa.append('arhiva exacta %s' % archive)
    if not pc:
        lipsa.append('emulatorul PC HDS_PC_SMOKE_ENIGMA')
    if not qemu:
        lipsa.append('qemu-native %s' % qemu_target_binary(d))
    if lipsa:
        # A missing prerequisite cannot leave an earlier successful report usable.
        if report.exists():
            report.unlink()
        bb.fatal('smoke PC/QEMU: lipseste sursa, arhiva exacta, emulatorul PC HDS_PC_SMOKE_ENIGMA sau qemu-native: %s'
                 % '; '.join(lipsa))
    spec = importlib.util.spec_from_file_location('hds_smoke_gate', d.getVar('HDS_SMOKE_TOOL'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.run(root, archive, pc, qemu, source.read_text().strip(), d.getVar('MACHINEBUILD'), report,
                   source_repo=d.getVar('HDS_SMOKE_SOURCE_REPO'), pyc_python=d.getVar('HDS_SMOKE_PYC_PYTHON'),
                   ubi_reader=d.getVar('HDS_SMOKE_UBI_READER') or 'ubireader_extract_files',
                   jffs2_reader=d.getVar('HDS_SMOKE_JFFS2_READER') or 'jefferson',
                   unsquashfs=d.getVar('HDS_SMOKE_UNSQUASHFS') or 'unsquashfs',
                   plugin_root=d.getVar('HDS_SMOKE_PLUGIN_ROOT'))
    except Exception as error:
        bb.fatal('smoke PC/QEMU: %s' % error)
}
