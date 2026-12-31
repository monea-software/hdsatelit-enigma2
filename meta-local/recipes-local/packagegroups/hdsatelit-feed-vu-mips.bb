SUMMARY = "HD Satelit: extensiile pentru receptoarele Vu+ MIPS"
LICENSE = "MIT"
inherit packagegroup
PACKAGE_ARCH = "${MACHINE_ARCH}"
COMPATIBLE_MACHINE = "^(vusolo2|vusolo|vuzero)$"
# Selector pentru constructia feedului, nu se instaleaza in imagine.
RDEPENDS:${PN} = "hds-navigator hdsatelit-partea-doua-continut hdsatelit-drivere-feed enigma2-plugin-systemplugins-serviceapp"
# Numai Solo2 are furnizorul Kodi MIPS si bibliotecile GLES ale placii.
RDEPENDS:${PN}:append:vusolo2 = " enigma2-plugin-extensions-hdsmediacenter stb-kodi-vusolo2 vuplus-transtreamproxy"
