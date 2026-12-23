# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark, MACHINEBUILD gis8120).
# Catalogul vendor al binarelor (nucleu, module, firmware ST) il scrie pregateste-binare-spark.py (gata din SPK0512C).
HDS_VENDOR_CATALOG:gis8120 = "${HDS_VENDOR_DIR}/gis8120.json"
# DMC0812A (08.12.2026): lista pachetelor inchise (poarta vendor si proba bitbake -e din fa-imagine-070-model.sh o cer ne-goala).
# hdsatelit-image.bb o ia din HDS_VENDOR_PACHETE_INCHISE[${MACHINEBUILD}] si o pune peste orice valoare din conf/machine/spark.conf
# (de aceea randul HDS_VENDOR_REQUIRED_PACKAGES de acolo nu ajunge la reteta: gis8120 a cazut 08.12 08:26 la proba bitbake -e).
# Ca la DM500HD/DM800SE, steagul sta in bbappend-ul masinii; pachetele sunt exact cele din catalogul gis8120.json.
HDS_VENDOR_PACHETE_INCHISE[gis8120] = "spark-bin-drivere spark-bin-firmware"
# SKY2012A (20.12.2026): fulanspark = the same spark machine and the same binaries as gis8120, one image for every Fulan
# Spark STi7111 board (Skylink, Golden Media, Amiko SDH8900, Sogno, Edision Argus, DI-Way...); R/STUDIU-fulanspark.md
HDS_VENDOR_CATALOG:fulanspark = "${HDS_VENDOR_DIR}/fulanspark.json"
HDS_VENDOR_PACHETE_INCHISE[fulanspark] = "spark-bin-drivere spark-bin-firmware"
# MDE1912B (19.12.2026): the other SH4 boards (conf/machine/spark7162.conf, atevio7500.conf). Their catalogs are written by
# pregateste-binare-spark.py --model <MACHINEBUILD> from the public Open Vision 7.7 r435 images (R/STUDIU-MDE1912B.md).
HDS_VENDOR_CATALOG:amikoalien = "${HDS_VENDOR_DIR}/amikoalien.json"
HDS_VENDOR_PACHETE_INCHISE[amikoalien] = "spark-bin-drivere spark-bin-firmware"
HDS_VENDOR_CATALOG:atevio7500 = "${HDS_VENDOR_DIR}/atevio7500.json"
HDS_VENDOR_PACHETE_INCHISE[atevio7500] = "spark-bin-drivere spark-bin-firmware"
# atevio7500 runs only from a USB stick (HDS_VARIANTA = usb): the archive is the _multiboot.zip of hds_usb_transport
# (classes/hds-usb-image.bbclass), with atevio7500/rootfs.tar.bz2 (kernel in boot/uImage) and atevio7500/uImage
IMAGEDIR:atevio7500 = "atevio7500"
HDS_MARCAJ_ZIP:atevio7500:hdsusb = "${IMAGE_NAME}_multiboot.zip"
# Arhiva pentru stick, ca OE-A 5.1 (fulan-oem.inc): dosarul enigma2/ cu uImage (nucleul binar) si e2jffs2.img (radacina
# JFFS2 pentru mtd6); omul o instaleaza din meniul Spark (USB upgrade). Portile smoke si vendor citesc _usb.zip.
# SPK0512C (05.12.2026): hdsatelit-image.bb pune IMAGEDIR = "e2/update" pe toate modelele (peste spark.conf), deci aici
# spark il ia inapoi pe al lui: incarcatorul Spark cauta pe stick dosarul enigma2/. In zip intra si imageversion (ca la
# celelalte masini: ${IMAGE_VER_STRING}) si, dupa el, marcajul modelului (hds_marcaj_model_zip: enigma2/hdsatelit-model cu
# sumele lui uImage si e2jffs2.img) si paza marimii radacinii (hds_paza_marime_flash_mic), ca la Vu+ Solo SE (ubi).
IMAGEDIR:spark = "enigma2"
# Keep the USB root transport independent of the Spark NAND zip.
HDS_VENDOR_CATALOG:skylink7111 = "${HDS_VENDOR_DIR}/skylink7111.json"
HDS_VENDOR_PACHETE_INCHISE[skylink7111] = "spark-bin-drivere spark-bin-firmware"
IMAGEDIR:skylink7111 = "hdsatelit-skylink7111"
HDS_MARCAJ_ZIP:skylink7111:hdsusb = "${IMAGE_NAME}_stick.zip"
ROOTFS_POSTPROCESS_COMMAND:append:skylink7111 = " skylink_usb_fstab "
skylink_usb_fstab() {
	sed -i '/^rootfs[[:space:]]/s/jffs2/auto/' "${IMAGE_ROOTFS}${sysconfdir}/fstab"
}
HDS_MARCAJ_ZIP:spark = "${IMAGE_NAME}_usb.zip"
# mtd6 are 119 MiB; imaginea Spark trebuie sa lase loc de setari, canale si EPG (sub imaginea de pe receptorul testerului: 87,7 MiB folositi,
# 31,2 MiB liberi). 104 MiB lasa ~15 MiB. Solo SE pe UBIFS zlib are ~154 MiB, deci prima constructie va spune cat lipseste
# (sistem.tar.bz2 se face oricum inainte, de hds_copie_sistem_flash_mic, pentru masurare) si se hotaraste C.4: imaginea
# subtire sau sistemul pe stick cu pornirea mica in mtd6 (R/SPK0412A/CALEA-S8120.md).
# GIS2012 (20.12.2026, coordinator decision 02:12, variant A for 0.8.1): 104 -> 108 MiB. The 0.8.1 series root came out at
# 107.0 MiB (856 blocks of 128 KiB: Edge TTS and gi packages plus the 0.8.1 code; nothing is taken out of the image, Eduard's rule).
# The guard takes floor(MiB) <= 108, so the image is at most 108.875 MiB and the 119 MiB root partition keeps at least ~10 MiB for
# settings, channels and EPG. Same 119 MiB E2 root on every board with the spark override: gis8120 (rootfs__E2_ 119M) and
# amikoalien/spark7162 (E2_Userfs 119M, hdsatelit-modele); atevio7500 runs only from USB (no JFFS2, the guard does not run).
# For 0.8.2 (STU2112A, 21.12): the exact gate of hds-nand-budget.inc takes 4 MiB more (104), and the image goes under it by moving
# packages to the stick (files/hds-nand-mica-spark.txt, about 77 MiB left), not by a higher limit. The whole system on the stick
# with a small start in mtd6 stays the long-term path (R/SPK0412A/CALEA-S8120.md, TODO).
HDS_FLASH_MIC_MAXIM_MIB:spark = "108"
# RST0812A (08.12.2026): usbutils recomanda udev-hwdb (baza de date hwdb a lui eudev, plus hwdb.bin facut in postinst: ~4,5 MiB);
# pe spark nu e udev (mdev din busybox), deci nu intra.
# Runda 2: glib recomanda shared-mime-info (~1,1 MiB de XML); pe spark nu-l mai cere nimic (libgdk-pixbuf iese odata cu
# pluginul gdkpixbuf), iar GIO ghiceste atunci tipul fisierelor fara baza MIME (GStreamer isi face singur tipul).
BAD_RECOMMENDATIONS:append:spark = " udev-hwdb eudev-hwdb shared-mime-info"
do_image_jffs2[depends] += "virtual/kernel:do_deploy"
IMAGE_CMD:jffs2:append:spark = "; \
    rm -rf ${WORKDIR}/hds-spark-zip; mkdir -p ${WORKDIR}/hds-spark-zip/${IMAGEDIR}; \
    cp ${IMGDEPLOYDIR}/${IMAGE_NAME}.jffs2 ${WORKDIR}/hds-spark-zip/${IMAGEDIR}/${ROOTFS_FILE}; \
    cp ${DEPLOY_DIR_IMAGE}/uImage ${WORKDIR}/hds-spark-zip/${IMAGEDIR}/${KERNEL_FILE}; \
    echo ${IMAGE_VER_STRING} > ${WORKDIR}/hds-spark-zip/${IMAGEDIR}/imageversion; \
    rm -f ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_usb.zip; \
    cd ${WORKDIR}/hds-spark-zip && zip -q -r ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_usb.zip ${IMAGEDIR}; \
    hds_marcaj_model_zip; hds_paza_marime_flash_mic; \
    "
# RST0812A (08.12.2026), CONTINUAREA 5: marcajul modelului (/etc/hdsatelit-model si enigma2/hdsatelit-model din _usb.zip)
# cu numele partitiilor Enigma2 ale placii (kernel_name=kernel__E2_, rootfs_name=rootfs__E2_ din hdsatelit-modele/gis8120).
# hds_reguli_model generica nu scrie aceste doua chei, deci verifica-model-spark.py (care cere ca marcajul sa aiba toate
# cheile regulilor) a oprit constructia din coada de la 21:33 cu "marcajul din zip difera de reguli", iar garda de pe receptor
# (enigma2.sh, Components/HdsPazaModel.py) ar fi cautat partitiile kernel/rootfs, care pe spark se numesc "kernel (E2)" si
# "rootfs (E2)". Exact corpul lui hds_reguli_model:viper4k (si sf8008, sf8008m ...) din hdsatelit-image.bb, ca acelea.
hds_reguli_model:spark() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
}
