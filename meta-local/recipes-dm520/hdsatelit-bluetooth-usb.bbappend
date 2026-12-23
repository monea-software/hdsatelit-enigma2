# Linux 3.4 DM520 are BTUSB si HIDP incorporate; UHID nu exista in aceasta serie.
# BlueZ ramane obligatoriu. Driverele optionale nu opresc rezolvarea imaginii.
RDEPENDS:${PN}:dm520 = "bluez5"
RRECOMMENDS:${PN}:dm520 = "kernel-module-btusb kernel-module-hidp kernel-module-hid-generic kernel-module-btath3k hdsatelit-firmware-bluetooth"
PR:append:dm520 = ".dm520a1"
