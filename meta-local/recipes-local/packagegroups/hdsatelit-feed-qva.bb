SUMMARY = "Pachetele optionale pentru modelele QVA"
LICENSE = "MIT"
inherit packagegroup
PACKAGE_ARCH = "${MACHINE_ARCH}"
COMPATIBLE_MACHINE = "^(dagsmv200|pulse4k|pulse4kmini)$"
RDEPENDS:${PN} = "hdsatelit-drivere-feed hds-navigator enigma2-plugin-extensions-hdsmediacenter"
