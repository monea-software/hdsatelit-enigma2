# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Dreambox DM8000HD (DMO2012A, 20.12.2026; asked for by Eduard 14.11.2026 10:10; rule 19.12 19:10: every version on every
# requested model). OE-Alliance meta-dream 87fb811889: bcm7400, mips32el, NAND 256 MB (UBI, parts 1M/7M/248M), FLASHSIZE 96,
# smallflash, linux-dreambox 3.2 (with the OE-Alliance initramfs built in), drivers dreambox-dvb-modules-dm8000 3.2-20140604a.
# Only variant A (HDS_VARIANTA=usb), like DM800SE A: the whole system on a stick or on the internal SATA disk
# (hdsatelit-dm8000/radacina.ext4, made at the first start by hds-pornire-stick), our small boot in NAND
# (hdsatelit-pornire-stick-image, V21B, written by the user from the Dreambox rescue mode); _stick.zip + .nfi = _dreambox.zip.
# Everything is under :dm8000 or a MACHINE condition, so nothing changes on the other machines.
python () {
    if d.getVar('MACHINE') == 'dm8000' and (d.getVar('HDS_VARIANTA') or 'nand') != 'usb':
        raise bb.parse.SkipRecipe('DM8000: the image is built only with HDS_VARIANTA=usb (system on a stick or disk, '
                                  'small boot in NAND)')
}
# Closed packages of the board (catalog files/hds-vendor/dm8000.json, DMO2012A/fa_catalog_dm8000.py)
HDS_VENDOR_PACHETE_INCHISE[dm8000] = "dreambox-dvb-modules-dm8000 tpmd wdog"
# The smoke and vendor gates bind their report to DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP: on variant A the system archive is
# _stick.zip (hds_usb_stick_propriu, written straight into DEPLOY_DIR_IMAGE).
HDS_MARCAJ_ZIP:dm8000 = "${IMAGE_NAME}_stick.zip"
# The kernel and the small boot live in NAND on mtd2 (boot) and mtd3 (root) under the V21B small boot, as in the model profile
# (recipes-local/images/hdsatelit-modele/dm8000: kernel_part=mtd2, rootfs_part=mtd3). OE-Alliance dreambox-ubi.inc says
# mtd3/mtd3, and the model guard of the image recipe compares MTD_KERNEL/MTD_ROOTFS with the profile at parse time
# (DM800SE A needed the same two lines). Only in the image recipe.
MTD_KERNEL:dm8000 = "mtd2"
MTD_ROOTFS:dm8000 = "mtd3"
