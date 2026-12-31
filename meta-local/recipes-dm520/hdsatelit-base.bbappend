# DM520: rt8188fu cere Linux 4.x; driverele native de mai jos exista in 3.4.
RDEPENDS:${PN}:remove:dm520 = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
RDEPENDS:${PN}:append:dm520 = " kernel-module-rt2800usb linux-firmware-ralink kernel-module-rtl8192cu firmware-rtl8192cu kernel-module-asix kernel-module-cdc-ether kernel-module-cdc-ncm kernel-module-smsc95xx"
PR:append:dm520 = ".dm520a1"
