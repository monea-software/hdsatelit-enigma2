# Xbox One: acelasi port Linux, pe fiecare sursa a nucleului 3.14.28.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/../hdsatelit-tunere-usb/files:"
SRC_URI:append = " file://xbox-linux-3x.patch file://xbox-usb-3x.cfg"
HDS_XBOX_CONFIG_FRAGMENT = "xbox-usb-3x.cfg"
MACHINE_KERNEL_PR:append = ".xbd2"
