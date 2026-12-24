SUMMARY = "Pachetele suplimentare pentru Galaxy Innovations ET11000"
LICENSE = "MIT"
inherit packagegroup

# ETX0412A (04.12.2026): tinta de constructie pentru feedul masinii et1x000 (Galaxy Innovations ET11000), ca
# hdsatelit-feed-zgemma-h7 si hdsatelit-feed-novaler; nu se instaleaza in imagine. Navigatorul si OCR-ul sunt deja in
# imagine; aici intra ca feedul sa le aiba si la reinstalare.
# FARA stb-kodi-${MACHINE} la prima imagine (hotararea coordonatorului): stb-kodi-et1x000 cere et-dvb-modules-kodi-et1x000, al
# carui postinst INLOCUIESTE pe receptor driverele placii (tpm.ko, modloader.ko, modloader2.ko, dvb.ko) cu varianta Kodi si
# pune /etc/et1x000-kodi, care porneste nxserver (platform-util). Inlocuirea driverelor se probeaza intai pe un ET11000.
COMPATIBLE_MACHINE = "^et1x000$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

RDEPENDS:${PN} = " \
    hds-navigator hds-ocr hds-ocr-modele \
    hdsatelit-drivere-feed \
    enigma2-plugin-extensions-hdsmediacenter \
"
