# Zgemma H7 (si H7S, H7C; masina h7, MACHINEBUILD zgemmah7, Broadcom BCM7251S, linux-airdigital 4.10.12) in 0.8.0 A5
# (ZGA0412A, 04.12.2026, din pregatirea ZGH0112A din 01.12 adusa pe stratul A5). Citit de hdsatelit-image.bb prin
# "include recipes-local/images/hds-zgemma-${MACHINE}.inc": pe celelalte masini fisierul nu exista si include nu face nimic.
# Restul H7 e deja in A5: profilul hdsatelit-modele/zgemmah7, IMAGEDIR zgemma/h7, HDS_MARCAJ_ZIP _multi.zip,
# IMAGE_ROOTFS_SIZE si WireGuard (TD1B, f11e397c8).

# Poarta vendor (PRT0212B): pachetele inchise ale modelului, toate cu inventar in files/hds-vendor/zgemmah7.json (facut de
# oe-build/pregateste-vendor-zgemma.py NUMAI din arhivele fixate in retete: driverele h7 20250706 si v3d 20250217, aceeasi
# arhiva v3d ca AX HD51; firmware-mn8847x din A5). Prima constructie trece si fa-catalog-vendor.py --acoperire.
HDS_VENDOR_PACHETE_INCHISE[zgemmah7] = "airdigital-dvb-modules-h7 airdigital-v3ddriver-h7 firmware-mn8847x"

# Pornirea nu atinge celelalte locuri (ZGH0112A 5420b656a, recitit pe A5): recomandarile BSP din airdigital-oem.inc
# (MACHINE_FEATURES mmc si swap) aduc resizerootfs, care la prima pornire poate rula mkfs.ext4 pe userdata (acolo stau
# locurile 2-4, linuxrootfs2-4) si parted resizepart pe tabela GPT, si airdigital-swapcreate, care rescrie tabela cu fdisk
# si formateaza swap-ul. Imaginea nu are nevoie de ele (scrierea in alt loc formateaza singura partitia goala), deci nu intra.
BAD_RECOMMENDATIONS:append:h7 = " resizerootfs airdigital-swapcreate"
PACKAGE_EXCLUDE:append:h7 = " resizerootfs airdigital-swapcreate"
ROOTFS_POSTPROCESS_COMMAND:append:h7 = " hds_zga_fara_scripturi_bsp;"
hds_zga_fara_scripturi_bsp() {
	for nume in resizerootfs createswap.sh; do
		[ ! -e ${IMAGE_ROOTFS}/etc/init.d/$nume ] || bbfatal "Zgemma: scriptul BSP $nume nu trebuie sa intre in imagine (poate formata locurile de pornire)"
	done
}
