# Enable the USB AR9271 driver already supported by the DM920 kernel sources.
MACHINE_KERNEL_PR:append:dm920 = ".hdsath1"

do_configure:append:dm920() {
    ${S}/scripts/config --file ${B}/.config --module ATH9K_HTC
    oe_runmake olddefconfig
    grep -qx 'CONFIG_ATH9K_HTC=m' ${B}/.config || bbfatal "AR9271 USB Wi-Fi driver is not enabled"
}

# Xbox One: port Linux pentru DM900/DM920, peste seria sursei Dreambox.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/../hdsatelit-tunere-usb/files:"
SRC_URI:append = " file://xbox-linux-3x.patch file://xbox-usb-3x.cfg"
HDS_XBOX_CONFIG_FRAGMENT = "xbox-usb-3x.cfg"
MACHINE_KERNEL_PR:append = ".xbd2"
