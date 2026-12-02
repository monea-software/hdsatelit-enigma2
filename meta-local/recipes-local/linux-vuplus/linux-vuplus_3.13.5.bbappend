# Xbox One: surse Linux adaptate la API-ul 3.13, fara schimbarea ABI-ului DVB.
inherit hds-xbox-kernel
FILESEXTRAPATHS:prepend := "${THISDIR}/../hdsatelit-tunere-usb/files:"
HDS_XBOX_VU313_PATCHES = "file://xbox-linux-3x.patch file://xbox-usb-3x.cfg"
SRC_URI:append:vuduo2 = " ${HDS_XBOX_VU313_PATCHES}"
SRC_URI:append:vusolose = " ${HDS_XBOX_VU313_PATCHES}"
HDS_XBOX_CONFIG_FRAGMENT:vuduo2 = "xbox-usb-3x.cfg"
HDS_XBOX_CONFIG_FRAGMENT:vusolose = "xbox-usb-3x.cfg"
MACHINE_KERNEL_PR:append:vuduo2 = ".xbd2"
MACHINE_KERNEL_PR:append:vusolose = ".xbd2"
