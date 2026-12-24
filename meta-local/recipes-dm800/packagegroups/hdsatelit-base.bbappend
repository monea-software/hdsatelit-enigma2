# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): Dreambox DM800 cu musl, nucleul 2.6.18 si sistemul pe stick/disc USB.
# - glibc-gconv-*: pe musl conversiile (cp1250, iso8859-2/15/16, utf-16) sunt in libc;
# - rt8188fu si driverele USB pentru nuclee 4.x nu se construiesc pe 2.6.18; recunoasterea textului nu are MIPS;
# - hdsatelit-radacina-usb nu: radacina e radacina.ext3 prin loop, pornita de pornirea mica (hds-pornire-stick);
# - gcompat: stratul de compatibilitate glibc al lui musl, pentru programe precompilate legate de glibc pe care omul le pune
#   singur (DHD0412A il pusese pentru tpmd si wdog, care nu mai intra; ramane in imagine, e mic si nu cere nimic).
# DMC0812A (08.12.2026):
# - tpmd NU: OE-Alliance 6.0 n-are tpmd pentru dm800 (tpmd_1.0 COMPATIBLE_MACHINE fara dm800), deci „Nothing RPROVIDES tpmd”;
#   scos si din MACHINE_EXTRA_RRECOMMENDS (conf/machine/dm800.conf);
# - wdog NU: in OE-Alliance si in stratul nostru wdog e pornit numai de /etc/init.d/tpmd (start-stop-daemon -x /usr/bin/wdog
#   -- -d tpmd: pazeste tpmd); fara tpmd n-are cine sa-l porneasca, iar arhiva lui mips32el-nf (binar glibc) nici nu e pe PC;
# - kernel-module-tun (RDEPENDS tare in hdsatelit-base.bb, OpenVPN) si hdsatelit-bluetooth-usb (kernel-module-btusb, -hidp,
#   -uhid, -hid-generic): CONFIG_TUN=m si CONFIG_BT=m in defconfig-ul Dream, dar printre cele 31 de module ale NFI-ului oficial
#   (dreambox-image-dm800-20170216.nfi) nu e nici tun.ko, nici vreun modul Bluetooth, iar uhid/hid-generic nici nu exista in
#   2.6.18: fara ele pachetele nu se pot instala si do_rootfs ar cadea (ca la spark, SPK0712A). Se pun la loc cu un nucleu care le are.
RDEPENDS:${PN}:remove:dm800 = "glibc-gconv-cp1250 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 glibc-gconv-iso8859-2 glibc-gconv-utf-16 rt8188fu firmware-rt8188fu hdsatelit-radacina-usb kernel-module-tun hdsatelit-bluetooth-usb ${@' '.join(p for p in (d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE') or '').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
RDEPENDS:${PN}:append:dm800 = " gcompat"
PR:append:dm800 = ".dm8003"
