SUMMARY = "Cardurile serviciilor de streaming probate pe acest model"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PR = "r0"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://dovezi.json file://pregateste_vizibile.py"
S = "${UNPACKDIR}"
INHIBIT_DEFAULT_DEPS = "1"

# Lista implicita este goala. Nu exista nicio proba de film aprobata pentru acest lot.
# Dupa proba completa se completeaza dovezi.json pentru MACHINEBUILD si se ridica PR.
python do_install() {
    import json, os, runpy
    helper = runpy.run_path(os.path.join(d.getVar('S'), 'pregateste_vizibile.py'))
    with open(os.path.join(d.getVar('S'), 'dovezi.json'), encoding='utf-8') as stream:
        rezultat = helper['pregateste'](json.load(stream), d.getVar('MACHINEBUILD'))
    dosar = d.getVar('D') + d.getVar('datadir') + '/enigma2/hds-aplicatii'
    os.makedirs(dosar, exist_ok=True)
    with open(os.path.join(dosar, 'vizibile.json'), 'w', encoding='utf-8') as stream:
        json.dump(rezultat, stream, sort_keys=True)
}
FILES:${PN} = "${datadir}/enigma2/hds-aplicatii/vizibile.json"
