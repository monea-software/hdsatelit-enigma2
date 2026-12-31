SUMMARY = "Pachetele suplimentare pentru Zgemma H17 COMBO"
LICENSE = "MIT"
inherit packagegroup

# ZGA0412A (04.12.2026): tinta de constructie pentru feedul masinii h17 (H17 COMBO), ca hdsatelit-feed-novaler; nu se
# instaleaza in imagine. Navigatorul si OCR-ul sunt deja in imagine; aici intra ca feedul sa le aiba si la reinstalare.
COMPATIBLE_MACHINE = "^h17$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

RDEPENDS:${PN} = " \
    hds-navigator hds-ocr hds-ocr-modele \
    hdsatelit-drivere-feed \
    enigma2-plugin-extensions-hdsmediacenter \
    stb-kodi-${MACHINE} \
"
