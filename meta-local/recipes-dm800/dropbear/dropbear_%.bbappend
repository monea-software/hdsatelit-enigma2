# SST0812A (08.12.2026): dropbear 2026.94 are sursele in src/. Petecul OE-Alliance add-missing-GRND-NONBLOCK-def.patch
# (pus de meta-oe-alliance/dropbear_2026.%.bbappend numai cu MACHINE_FEATURES legacykernel, adica nucleele vechi fara
# GRND_NONBLOCK in antete: dm800 2.6.18, gis8120 2.6.32) vizeaza dbrandom.c din radacina si cade la do_patch
# („can't find file to patch”). Il scoatem si punem acelasi continut cu calea src/dbrandom.c, sub alt nume
# (hds-grnd-nonblock-src.patch), ca sa nu depinda de ordinea cailor de fisiere dintre straturi.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:remove = "file://add-missing-GRND-NONBLOCK-def.patch"
SRC_URI:append = " ${@bb.utils.contains('MACHINE_FEATURES', 'legacykernel', 'file://hds-grnd-nonblock-src.patch', '', d)}"
