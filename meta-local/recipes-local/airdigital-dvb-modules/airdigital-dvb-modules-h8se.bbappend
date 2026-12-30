# OE-Alliance 6.0, BSP MV200 din 29.11.2026.
KV = "4.4.176"
SRCDATE = "20261125"
SRC_URI[md5sum] = "7280e3cac9a8ccd833055fe0bbb86ff4"
SRC_URI[sha256sum] = "a21444b88019d35ee82e5e199d48187a15fa9d0922e69a9c9b637cb15aeb1c6a"

# Numai H8 SE: script propriu de oprire, pastrand modulele si programul OEM.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8se = " file://hds-h8-suspend"
PR:append:h8se = ".hds1"

do_install:append:h8se() {
    install -m 0755 ${UNPACKDIR}/hds-h8-suspend ${D}${sysconfdir}/init.d/suspend
}
