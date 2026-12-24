# Galaxy Innovations ET11000 (masina et1x000 din meta-xtrend, MACHINEBUILD gi11000, Broadcom BCM7251S, linux-etxx00 4.1.37) in
# 0.8.0 A5 (ETX0412A, 04.12.2026; beta tester M16). Citit de hdsatelit-image.bb prin
# "include recipes-local/images/hds-xtrend-${MACHINE}.inc": pe celelalte masini fisierul nu exista si include nu face nimic.
# Ce tine numai de aceasta masina sta aici, ca ramurile celorlalte modele (care adauga langa HDS_VENDOR_PACHETE_INCHISE,
# IMAGEDIR si marcaj) sa se uneasca fara conflict. Faptele placii sunt pe :et1x000 (aceleasi si la Amiko VIPER4K51, aceeasi
# masina), cele ale modelului pe [gi11000]. Profilul garzii: hdsatelit-modele/gi11000.

# Poarta vendor (PRT0212B): pachetele inchise ale modelului, toate cu inventar in files/hds-vendor/gi11000.json (facut de
# oe-build/pregateste-vendor-surse.py cu hds-vendor-spec/xtrend.py NUMAI din arhivele fixate in retete: driverele
# et1x000 20190927, v3d 20170927, platform-util 16.2-20170927.r0). FARA firmware-mn8847x: hdsatelit-tunere-usb (singura
# reteta noastra care il aduce) e sarita pe et1x000 (masina nu e in HDS_XBOX_MASINI, conf/distro/include/hds-tunere-usb.inc).
# Prima constructie trece si fa-catalog-vendor.py --acoperire.
HDS_VENDOR_PACHETE_INCHISE[gi11000] = "et-dvb-modules-et1x000 et-v3ddriver-et1x000 platform-util-et1x000"

# WireGuard: defconfig-ul et1x000 (linux-etxx00 4.1.37) nu are CONFIG_WIREGUARD (olddefconfig, ETX0412A), deci modulul din
# afara nucleului intra, ca pe Vu+ 4K cu 4.1 si pe SF4008; CONFIG_TUN=m, deci kernel-module-tun ramane. IPV6=m (nu y ca pe
# SF4008): hds-vpn-nucleu cere singur kernel-module-ipv6 langa wireguard (hds_vpn_wireguard).
BAD_RECOMMENDATIONS:remove:et1x000 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"

# Arhiva de stick: incarcatorul cauta dosarul et1x000 (IMAGEDIR din etxx00-oem.inc, randul gi11000; reteta imaginii pune
# altfel e2/update). et1x000.conf face in IMAGE_CMD:tar:prepend ${IMAGE_NAME}_usb.zip din ${IMAGEDIR}/* (update.bin =
# vmlinuz-initrd-et1x000 din et-initrd-et1x000, kernel.bin = zImage cu initramfs-chkroot, rootfs.tar.bz2, imageversion,
# noforce, partition.update) si sterge apoi dosarul, ca la SF4008 si la GigaBlue: zip-ul e inchis inainte de comanda tar a
# lui image_types.bbclass, deci marcajul vine in IMAGE_CMD:tar:append, cu „;” in fata (masina nu are IMAGE_CMD:tar:append).
IMAGEDIR:et1x000 = "et1x000"
HDS_MARCAJ_ZIP:et1x000 = "${IMAGE_NAME}_usb.zip"
IMAGE_CMD:tar:append:et1x000 = "; hds_marcaj_model_zip; "

# Ce mai aduce masina si ramane, ca in imaginile OE-Alliance (hotarat, nu uitat; STADIU-ETX0412A.md):
#  - platform-util-et1x000 (nxserver, /etc/init.d/platform-util, prin v3d): porneste nxserver NUMAI cand exista
#    /etc/et1x000-kodi (pus de et-dvb-modules-kodi-et1x000, adica de Kodi); altfel scriptul iese fara sa faca nimic;
#  - mkswapdev-et1x000 (prin kodi22, GPLv2): la pornire face mkswap si swapon pe partitia eMMC cu eticheta GPT „swap”,
#    numai daca exista si nu e in fstab. Nu creeaza si nu muta partitii (spre deosebire de airdigital-swapcreate, scos pe H7),
#    nu atinge nucleul, sistemul sau locurile altor imagini.
