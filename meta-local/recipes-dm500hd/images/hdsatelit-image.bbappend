# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM500HD (DHD0412A, 04.12.2026): sistemul intreg NUMAI pe discul eSATA (HDS_VARIANTA=usb, conf/distro/hdsatelit.conf:
# HDS_MASINI_USB si HDS_MASINI_STICK_PROPRIU). Masurat pe sistemul Solo SE 0.8.0: in radacina NAND de 52 MiB nu incape
# nici cu squashfs xz si unionfs (R/STADIU-DHD0412A.md), deci un .nfi cu imaginea intreaga nu se face. In memoria
# interna sta pornirea mica a noastra (hdsatelit-pornire-stick-image, recipes-dm500hd/images/*.bbappend de alaturi).
# Tar-ul ramane cel din dreambox-tar.inc (OE-Alliance), ambalat de classes/hds-usb-image.bbclass in _stick.zip.
python () {
    if d.getVar('MACHINE') == 'dm500hd' and (d.getVar('HDS_VARIANTA') or 'nand') != 'usb':
        raise bb.parse.SkipRecipe('DM500HD: imaginea se construieste numai cu HDS_VARIANTA=usb (sistemul pe discul eSATA); '
                                  'in NAND intra numai pornirea mica (hdsatelit-pornire-stick-image)')
}
HDS_VENDOR_PACHETE_INCHISE[dm500hd] = "dreambox-dvb-modules-dm500hd tpmd wdog"
# Portile smoke si vendor (classes/hds-smoke.bbclass, hds-vendor.bbclass) leaga raportul de arhiva DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP:
# pe DM500HD arhiva sistemului e _stick.zip, scrisa de hds_usb_transport direct in DEPLOY_DIR_IMAGE (portile ruleaza inaintea
# copierii sstate din IMGDEPLOYDIR, vezi hds_usb_stick_propriu in classes/hds-usb-image.bbclass).
HDS_MARCAJ_ZIP:dm500hd = "${IMAGE_NAME}_stick.zip"
