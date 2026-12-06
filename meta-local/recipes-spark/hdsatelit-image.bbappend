# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark, MACHINEBUILD gis8120).
# Catalogul vendor al binarelor (nucleu, module, firmware ST) il scrie pregateste-binare-spark.py (gata din SPK0512C).
HDS_VENDOR_CATALOG:gis8120 = "${HDS_VENDOR_DIR}/gis8120.json"
# Arhiva pentru stick, ca OE-A 5.1 (fulan-oem.inc): dosarul enigma2/ cu uImage (nucleul binar) si e2jffs2.img (radacina
# JFFS2 pentru mtd6); omul o instaleaza din meniul Spark (USB upgrade). Portile smoke si vendor citesc _usb.zip.
# SPK0512C (05.12.2026): hdsatelit-image.bb pune IMAGEDIR = "e2/update" pe toate modelele (peste spark.conf), deci aici
# spark il ia inapoi pe al lui: incarcatorul Spark cauta pe stick dosarul enigma2/. In zip intra si imageversion (ca la
# celelalte masini: ${IMAGE_VER_STRING}) si, dupa el, marcajul modelului (hds_marcaj_model_zip: enigma2/hdsatelit-model cu
# sumele lui uImage si e2jffs2.img) si paza marimii radacinii (hds_paza_marime_flash_mic), ca la Vu+ Solo SE (ubi).
IMAGEDIR:spark = "enigma2"
HDS_MARCAJ_ZIP:spark = "${IMAGE_NAME}_usb.zip"
# mtd6 are 119 MiB; imaginea Spark trebuie sa lase loc de setari, canale si EPG (sub imaginea de pe receptorul testerului: 87,7 MiB folositi,
# 31,2 MiB liberi). 104 MiB lasa ~15 MiB. Solo SE pe UBIFS zlib are ~154 MiB, deci prima constructie va spune cat lipseste
# (sistem.tar.bz2 se face oricum inainte, de hds_copie_sistem_flash_mic, pentru masurare) si se hotaraste C.4: imaginea
# subtire sau sistemul pe stick cu pornirea mica in mtd6 (R/SPK0412A/CALEA-S8120.md).
HDS_FLASH_MIC_MAXIM_MIB:spark = "104"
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
