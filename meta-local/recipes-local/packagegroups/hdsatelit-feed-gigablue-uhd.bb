SUMMARY = "Pachetele suplimentare pentru GigaBlue UHD"
LICENSE = "MIT"
inherit packagegroup
COMPATIBLE_MACHINE = "^(gb72604|gb7252)$"
RDEPENDS:${PN} = "hdsatelit-drivere-feed hds-navigator enigma2-plugin-extensions-hdsmediacenter enigma2-plugin-systemplugins-serviceapp"
