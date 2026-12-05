SUMMARY = "Pachetele suplimentare pentru Novaler Multibox"
LICENSE = "MIT"
inherit packagegroup

COMPATIBLE_MACHINE = "^(multibox|multiboxpro|multiboxse)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# Tinta de constructie pentru feed. Nu se instaleaza in imagine.
RDEPENDS:${PN} = " \
    hds-navigator hds-ocr hds-ocr-modele \
    hdsatelit-drivere-feed \
    enigma2-plugin-extensions-hdsmediacenter \
    stb-kodi-${MACHINE} \
"
