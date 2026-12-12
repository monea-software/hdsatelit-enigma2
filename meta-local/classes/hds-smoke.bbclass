# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
inherit qemu

HDS_PC_SMOKE_ENIGMA ?= ""
do_image_complete[nostamp] = "1"
do_image_complete[depends] += "qemu-native:do_populate_sysroot"
do_image_complete[file-checksums] += "${HDS_SMOKE_TOOL}:True"
do_image_complete[postfuncs] += "hds_smoke_final"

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
