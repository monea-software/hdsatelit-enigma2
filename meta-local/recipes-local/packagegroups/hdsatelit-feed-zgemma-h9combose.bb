SUMMARY = "Pachetele suplimentare pentru Zgemma H9 TWIN SE si H9 COMBO SE"
LICENSE = "MIT"
inherit packagegroup

# ZGA0412A (04.12.2026): tinta de constructie pentru feedul masinii h9combose, ca hdsatelit-feed-novaler; nu se instaleaza in
# imagine. Navigatorul si OCR-ul sunt deja in imagine; aici intra ca feedul sa le aiba si la reinstalare.
COMPATIBLE_MACHINE = "^h9combose$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

RDEPENDS:${PN} = " \
    hds-navigator hds-ocr hds-ocr-modele \
    hdsatelit-drivere-feed \
    enigma2-plugin-extensions-hdsmediacenter \
    stb-kodi-${MACHINE} \
"
