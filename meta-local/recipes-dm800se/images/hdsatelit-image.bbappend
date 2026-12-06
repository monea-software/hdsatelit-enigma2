# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Dreambox DM800SE V1 (DSE0512A, 05.12.2026; un tester): fratele DM500HD (acelasi BSP OE-Alliance: NAND 64 MB, partitia root
# de 60 MiB, nucleu linux-dreambox 3.2, bcm7405), in plus afisajul color 96x64 si USB gazda. Doua variante, ca DM500HD:
#   A (HDS_VARIANTA=usb): sistemul intreg pe stick sau disc (hdsatelit-dm800se/radacina.ext4, facut la prima pornire de
#     hds-pornire-stick), pornirea mica a noastra in NAND (hdsatelit-pornire-stick-image, V21B); _stick.zip;
#   B (HDS_VARIANTA=nand-mica): tot sistemul in NAND, squashfs xz + strat scriibil unit prin unionfs (classes/hds-nand-mica.bbclass,
#     mostenita de bbappend-ul DM500HD de alaturi), lista files/hds-nand-mica-dm800se.txt; _nand.zip cu .nfi.
# Varianta nand fara nume (imaginea intreaga ca JFFS2 de 60 MiB) nu incape (masurat pe DM500HD, R/STADIU-DHD0412A.md): sarita.
# Totul sub suprascrierea :dm800se sau sub conditia pe MACHINE, deci pe celelalte masini nu se schimba nimic.
python () {
    varianta = d.getVar('HDS_VARIANTA') or 'nand'
    if d.getVar('MACHINE') == 'dm800se' and varianta != 'usb' and varianta != 'nand-mica':
        raise bb.parse.SkipRecipe('DM800SE: imaginea se construieste cu HDS_VARIANTA=usb (sistemul pe stick sau disc) sau '
                                  'HDS_VARIANTA=nand-mica (tot sistemul in NAND, squashfs + strat scriibil)')
}
# Clasa hds-nand-mica si caile ei comune (unealta, /sbin/init-ul partitiei, verificatorul de marime) le pune bbappend-ul
# recipes-dm500hd/images/hdsatelit-image.bbappend pentru orice masina; aici numai ce e al placii DM800SE.
HDS_NAND_MICA_LISTA:dm800se := "${THISDIR}/../../files/hds-nand-mica-dm800se.txt"
HDS_DM500HD_MODEL:dm800se := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm800se"
HDS_VENDOR_PACHETE_INCHISE[dm800se] = "dreambox-dvb-modules-dm800se tpmd wdog"
# Portile smoke si vendor leaga raportul de arhiva DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP: pe varianta A arhiva sistemului e
# _stick.zip (hds_usb_stick_propriu, direct in DEPLOY_DIR_IMAGE); pe varianta B suprascrierea hdsnandmica din clasa
# (_nand.zip) vine dupa :dm800se in OVERRIDES si castiga.
HDS_MARCAJ_ZIP:dm800se = "${IMAGE_NAME}_stick.zip"
# DSE0512A (05.12.2026): pe varianta A (usb) nucleul si pornirea mica stau in NAND pe mtd2 (boot) si mtd3 (root), ca la
# varianta B; dreambox-tar.inc pune mtd3/sda3 (radacina OE-Alliance pe discul intern), iar garda de model a retetei
# (hds_reguli_model si python () din hdsatelit-image.bb) compara MTD_KERNEL/MTD_ROOTFS cu kernel_part/rootfs_part din profil
# si oprea constructia usb inca de la citire. Numai in reteta imaginii; tar-ul OE-Alliance nu le foloseste.
MTD_KERNEL:dm800se = "mtd2"
MTD_ROOTFS:dm800se = "mtd3"
