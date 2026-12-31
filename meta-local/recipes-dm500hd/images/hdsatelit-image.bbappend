# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM500HD (DHD0412A, 04.12.2026): sistemul intreg NUMAI pe discul eSATA (HDS_VARIANTA=usb, conf/distro/hdsatelit.conf:
# HDS_MASINI_USB si HDS_MASINI_STICK_PROPRIU). Masurat pe sistemul Solo SE 0.8.0: in radacina NAND de 52 MiB nu incape
# nici cu squashfs xz si unionfs (R/STADIU-DHD0412A.md), deci un .nfi cu imaginea intreaga nu se face. In memoria
# interna sta pornirea mica a noastra (hdsatelit-pornire-stick-image, recipes-dm500hd/images/*.bbappend de alaturi).
# Tar-ul ramane cel din dreambox-tar.inc (OE-Alliance), ambalat de classes/hds-usb-image.bbclass in _stick.zip.
# DHB0412A (04.12.2026; Eduard 20:25: doua variante): si varianta B, HDS_VARIANTA=nand-mica, cu tot sistemul in NAND
# (classes/hds-nand-mica.bbclass, mai jos): radacina JFFS2 de 60 MiB pastreaza sistemul ca squashfs xz plus stratul
# scriibil, deci nu mai e imaginea intreaga ca JFFS2 (cea care nu incapea), ci pornirea si televizorul, restul din feed.
# Masurat pe sistemul Solo SE cu codul retetei: radacina JFFS2 50,9 MiB din 52 (R/STADIU-DHB0412A.md). Varianta nand
# fara nume ramane sarita.
python () {
    varianta = d.getVar('HDS_VARIANTA') or 'nand'
    if d.getVar('MACHINE') == 'dm500hd' and varianta != 'usb' and varianta != 'nand-mica':
        raise bb.parse.SkipRecipe('DM500HD: imaginea se construieste cu HDS_VARIANTA=usb (sistemul pe discul eSATA) sau '
                                  'HDS_VARIANTA=nand-mica (tot sistemul in NAND, squashfs + strat scriibil)')
}
# varianta B: clasa schimba ceva numai sub suprascrierea hdsnandmica (HDS_VARIANTA=nand-mica pe HDS_MASINI_NAND_MICA)
inherit hds-nand-mica
HDS_NAND_MICA_UNEALTA := "${THISDIR}/../../files/hds-nand-mica.py"
HDS_NAND_MICA_LISTA := "${THISDIR}/../../files/hds-nand-mica-dm500hd.txt"
HDS_NAND_MICA_INIT := "${THISDIR}/../../files/hds-pornire-nand"
HDS_DM500HD_SIZE := "${THISDIR}/../../files/hds-dm500hd-size.py"
HDS_DM500HD_MODEL := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm500hd"
HDS_VENDOR_PACHETE_INCHISE[dm500hd] = "dreambox-dvb-modules-dm500hd tpmd wdog"
# Portile smoke si vendor (classes/hds-smoke.bbclass, hds-vendor.bbclass) leaga raportul de arhiva DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP:
# pe DM500HD arhiva sistemului e _stick.zip, scrisa de hds_usb_transport direct in DEPLOY_DIR_IMAGE (portile ruleaza inaintea
# copierii sstate din IMGDEPLOYDIR, vezi hds_usb_stick_propriu in classes/hds-usb-image.bbclass).
HDS_MARCAJ_ZIP:dm500hd = "${IMAGE_NAME}_stick.zip"
# DSE0512A (05.12.2026): pe varianta A (usb) nucleul si pornirea mica stau in NAND pe mtd2 (boot) si mtd3 (root), ca la
# varianta B; dreambox-tar.inc pune mtd3/sda3 (radacina OE-Alliance pe discul intern), iar garda de model a retetei
# (hds_reguli_model si python () din hdsatelit-image.bb) compara MTD_KERNEL/MTD_ROOTFS cu kernel_part/rootfs_part din profil
# si oprea constructia usb inca de la citire. Numai in reteta imaginii; tar-ul OE-Alliance nu le foloseste.
MTD_KERNEL:dm500hd = "mtd2"
MTD_ROOTFS:dm500hd = "mtd3"
