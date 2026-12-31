SUMMARY = "Optional media packages for Dream One and Two"
LICENSE = "MIT"
inherit packagegroup
COMPATIBLE_MACHINE = "^(dreamone|dreamtwo)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
RDEPENDS:${PN} = "stb-kodi-meson64 enigma2-plugin-systemplugins-serviceapp hdsatelit-drivere-feed"
