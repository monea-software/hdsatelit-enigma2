
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:hd51 = " file://xbox-usb.cfg"
MACHINE_KERNEL_PR:append:hd51 = ".hds2"

kernel_do_configure:append:hd51() {
    # Defconfig-ul si pachetele vechi difera la TDA18250. Il cerem explicit modul.
    cat ${UNPACKDIR}/xbox-usb.cfg >> ${B}/.config
    oe_runmake -C ${S} O=${B} olddefconfig
}
