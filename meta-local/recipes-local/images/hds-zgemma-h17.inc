# Zgemma H17 COMBO (masina h17, MACHINEBUILD zgemmah17combo, Broadcom BCM7251S, linux-airdigital 4.10.12) in 0.8.0 A5
# (ZGA0412A, 04.12.2026, din pregatirea ZGH0112A din 01.12 adusa pe stratul A5). Citit de hdsatelit-image.bb prin
# "include recipes-local/images/hds-zgemma-${MACHINE}.inc": pe celelalte masini fisierul nu exista si include nu face nimic.
# Restul H17 e deja in A5 (MH7, MI4): profilul hdsatelit-modele/zgemmah17combo, IMAGEDIR zgemma/h17, HDS_MARCAJ_ZIP _multi.zip,
# IMAGE_ROOTFS_SIZE, WireGuard, Wi-Fi/retea USB si AAC. H17 TWIN (other MACHINEBUILD, h17twin drivers) has its own image from
# MDC1912B (19.12.2026): profile hdsatelit-modele/zgemmah17twin, the :zgemmah17twin rows next to the :zgemmah17combo ones.

# Poarta vendor (PRT0212B): pachetele inchise ale modelului, toate cu inventar in files/hds-vendor/zgemmah17combo.json (facut
# de oe-build/pregateste-vendor-zgemma.py NUMAI din arhivele fixate in retete: driverele h17 20250429 si v3d 20250217, aceeasi
# arhiva v3d ca AX HD51 si H7; firmware-mn8847x din A5). airdigital-recovery-h17 (arm-recovery) e gol in imagine: exclus cu
# motiv in catalog. Prima constructie trece si fa-catalog-vendor.py --acoperire.
HDS_VENDOR_PACHETE_INCHISE[zgemmah17combo] = "airdigital-dvb-modules-h17 airdigital-v3ddriver-h17 firmware-mn8847x"
# Zgemma H17 TWIN (MDC1912B, 19.12.2026; MACHINEBUILD zgemmah17twin on the same machine h17): MACHINE_DRIVER h17twin, so the
# board drivers come from airdigital-dvb-modules-h17twin (h17twin-drivers-4.10.12-20250930.zip, sha256 of the recipe checked);
# the v3d library stays airdigital-v3ddriver-h17 (COMPATIBLE_MACHINE h17, the same archive as the COMBO). Catalog:
# files/hds-vendor/zgemmah17twin.json (pregateste-vendor-zgemma.py with hds-vendor-spec/zgemma.py of mdc1912b-unelte);
# airdigital-recovery-h17twin is empty in the image, excluded with a reason in the catalog.
HDS_VENDOR_PACHETE_INCHISE[zgemmah17twin] = "airdigital-dvb-modules-h17twin airdigital-v3ddriver-h17 firmware-mn8847x"

# Pornirea nu atinge celelalte locuri (ZGH0112A 5420b656a, recitit pe A5): recomandarile BSP din airdigital-oem.inc
# (MACHINE_FEATURES mmc si swap) aduc resizerootfs, care la prima pornire poate rula mkfs.ext4 pe userdata (p12: acolo stau
# toate cele 8 locuri, linuxrootfs1-8) si parted resizepart pe tabela GPT, si airdigital-swapcreate, care rescrie tabela cu fdisk
# si formateaza swap-ul. Imaginea nu are nevoie de ele (scrierea in alt loc formateaza singura partitia goala), deci nu intra.
BAD_RECOMMENDATIONS:append:h17 = " resizerootfs airdigital-swapcreate"
PACKAGE_EXCLUDE:append:h17 = " resizerootfs airdigital-swapcreate"
ROOTFS_POSTPROCESS_COMMAND:append:h17 = " hds_zga_fara_scripturi_bsp;"
hds_zga_fara_scripturi_bsp() {
	for nume in resizerootfs createswap.sh; do
		[ ! -e ${IMAGE_ROOTFS}/etc/init.d/$nume ] || bbfatal "Zgemma: scriptul BSP $nume nu trebuie sa intre in imagine (poate formata locurile de pornire)"
	done
}
