# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Reference files are reviewed inputs, never generated from the rootfs being checked.
# Public builds need no approved internal catalog. The opt-in remains strict.
HDS_PORTI_INTERNE ?= "0"
HDS_VENDOR_CATALOG ?= ""
HDS_VENDOR_REQUIRED_PACKAGES ?= ""
do_image_complete[file-checksums] += "${@(d.getVar('HDS_VENDOR_TOOL') + ':True') if d.getVar('HDS_PORTI_INTERNE') == '1' else ''}"
do_image_complete[file-checksums] += "${@((d.getVar('HDS_VENDOR_CATALOG') or '') + ':True') if d.getVar('HDS_PORTI_INTERNE') == '1' and d.getVar('HDS_VENDOR_CATALOG') else ''}"
do_image_complete[postfuncs] += "hds_vendor_final"

python hds_vendor_final() {
    import importlib.util
    import pathlib
    archive = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE')) / d.getVar('HDS_MARCAJ_ZIP')
    report = pathlib.Path(str(archive) + '.hds-vendor.json')
    report.unlink(missing_ok=True)
    if d.getVar('HDS_PORTI_INTERNE') != '1':
        bb.note('vendor: poarta interna sarita (HDS_PORTI_INTERNE nu este 1)')
        return
    catalog = d.getVar('HDS_VENDOR_CATALOG') or ''
    required = (d.getVar('HDS_VENDOR_REQUIRED_PACKAGES') or '').split()
    if not catalog or not required:
        bb.fatal('vendor: lipseste catalogul aprobat pe model/revizie sau lista completa a pachetelor inchise')
    spec = importlib.util.spec_from_file_location('hds_vendor_gate', d.getVar('HDS_VENDOR_TOOL'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.run(d.getVar('IMAGE_ROOTFS'), d.getVar('IMAGE_MANIFEST'), catalog,
                   d.getVar('MACHINEBUILD'), archive, report, required)
    except Exception as error:
        bb.fatal('vendor: %s' % error)
}
