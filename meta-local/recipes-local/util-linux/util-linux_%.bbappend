# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCP1312A 15.12: pe HD Satelit OS (hdspc) hds-slot cere util-linux-lsblk, iar busybox are si el appletul lsblk; lsblk din
# util-linux nu trece prin update-alternatives, deci do_rootfs cadea („not linking /usr/bin/lsblk ... exists and is not a link”,
# busybox.postinst returned 1). Pe hdspc lsblk devine alternativa, ca blkid/fdisk/findfs (prioritatea util-linux 80 > busybox 50).
python () {
    if d.getVar('MACHINE') == 'hdspc':
        d.setVarFlag('ALTERNATIVE_LINK_NAME', 'lsblk', d.expand('${bindir}/lsblk'))
}
