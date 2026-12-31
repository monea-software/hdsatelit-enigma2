SUMMARY = "Pachetele suplimentare pentru Zgemma H11.S si H11.2H"
LICENSE = "MIT"
inherit packagegroup

# MDL2412A (24.12.2026): build target for the feed of the machine h11, as hdsatelit-feed-zgemma-h9se; not installed in the image. The browser
# and the OCR are already in the image; here they come in so that the feed has them for a reinstall. stb-kodi-h11 exists in OE-Alliance
# (meta-airdigital/recipes-kodi/stb-kodi-h11_22.bb).
COMPATIBLE_MACHINE = "^h11$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

RDEPENDS:${PN} = " \
    hds-navigator hds-ocr hds-ocr-modele \
    hdsatelit-drivere-feed \
    enigma2-plugin-extensions-hdsmediacenter \
    stb-kodi-${MACHINE} \
"
