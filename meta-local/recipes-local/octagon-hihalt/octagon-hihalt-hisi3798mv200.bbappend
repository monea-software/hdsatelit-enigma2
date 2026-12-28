# Diagnostic propriu al contractului de oprire; executabilul furnizorului ramane intact.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append = " file://hds-sf8008-suspend"
PR:append = ".hdsdiag1"

do_install:append() {
    install -m 0755 ${UNPACKDIR}/hds-sf8008-suspend ${D}${sysconfdir}/init.d/suspend
}
