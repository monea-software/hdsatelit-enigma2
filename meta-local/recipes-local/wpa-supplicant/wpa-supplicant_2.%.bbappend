# The action hook is installed by the common OE-Alliance append on every model.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append = ".wif2b"

# Use our hook explicitly even when another layer prepends its file search path.
SRC_URI += " file://hds-dhcp-renew.sh"
hds_instaleaza_dhcp() {
    install -d ${D}${sysconfdir}/wpa_supplicant
    install -m 0755 ${UNPACKDIR}/hds-dhcp-renew.sh ${D}${sysconfdir}/wpa_supplicant/dhcp-renew.sh
}
do_install[postfuncs] += " hds_instaleaza_dhcp"
