# DM800SE V2: metadatele kernelului indica partitia JFFS2 de boot, nu UBI mtd3.
MTD_KERNEL:dm800sev2 = "mtd2"
IMAGE_INSTALL:append:dm800sev2 = " tpmd hds-dm800sev2-completari"
IMAGEDIR:dm800sev2 = "dm800sev2"
HDS_MARCAJ_ZIP:dm800sev2 = "${IMAGE_NAME}_web.zip"
HDS_DM800SEV2_SIZE := "${THISDIR}/../../files/hds-dm800sev2-size.py"
HDS_DM800SEV2_NFI := "${THISDIR}/../../files/hds-dm800sev2-nfi.py"
HDS_DM800SEV2_PROFILE := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm800sev2"
# Bugetul transportului web este mai mic decat volumul NAND. Suplimentele
# se instaleaza automat din feed; romana, engleza si BSP raman in NFI.
HDS_COMPLETARI_IN_IMAGINE:dm800sev2 = "0"
BAD_RECOMMENDATIONS:append:dm800sev2 = " hds-navigator"
# VAL2412A (26.12.2026): the NFI of 0.8.2 was 1.7 MiB over the web budget. The device database of eudev takes 4.5 MiB there, almost all of it the names of
# makers (20-*.hwdb: PCI, OUI, USB). Those go out before the intercept that makes hwdb.bin, so it holds only the rows that do something (the extra keys of
# USB keyboards, mice, remotes, sensors): 0.15 MiB. The package is not on the stick list: its postinst would write 11 MB in the internal memory.
ROOTFS_POSTINSTALL_COMMAND:append:dm800sev2 = " hds_dm800sev2_hwdb"
hds_dm800sev2_hwdb() {
    [ -f ${IMAGE_ROOTFS}${sysconfdir}/udev/hwdb.d/60-keyboard.hwdb ] || bbfatal "DM800SE V2: hwdb.d is not where it was"
    rm -f ${IMAGE_ROOTFS}${sysconfdir}/udev/hwdb.d/20-*.hwdb
}
MKUBIFS_ARGS:dm800sev2 = "-m 2048 -e 124KiB -c 3320 -x zlib -F"

HDS_DM800SEV2_PYTHON := "${THISDIR}/../../files/hds-dm800sev2-python.py"
HDS_DM800SEV2_IMPORTURI := "${THISDIR}/../../files/hds-nand-mica.py"
do_rootfs[depends] += "${@'python3-native:do_populate_sysroot' if d.getVar('MACHINE') == 'dm800sev2' else ''}"
do_rootfs[file-checksums] += "${@'%s:True %s:True' % (d.getVar('HDS_DM800SEV2_PYTHON'), d.getVar('HDS_DM800SEV2_IMPORTURI')) if d.getVar('MACHINE') == 'dm800sev2' else ''}"
do_image[file-checksums] += "${@'%s:True %s:True' % (d.getVar('HDS_DM800SEV2_PYTHON'), d.getVar('HDS_DM800SEV2_IMPORTURI')) if d.getVar('MACHINE') == 'dm800sev2' else ''}"
# Intai toate portile rootfs (inclusiv limbile), apoi verificarea importurilor
# si compactarea reproductibila. Nu schimbam starea opkg sau dependintele aici.
IMAGE_PREPROCESS_COMMAND:append:dm800sev2 = " hds_dm800sev2_python_mic"
IMAGE_PREPROCESS_COMMAND:remove:dm800sev2 = "hds_copie_sistem_flash_mic"
hds_dm800sev2_python_mic() {
    P=${STAGING_BINDIR_NATIVE}/python3-native/python3
    $P ${HDS_DM800SEV2_IMPORTURI} importuri ${IMAGE_ROOTFS} \
        --raport ${T}/dm800sev2-importuri.json || bbfatal "DM800SE V2: lipsesc importuri la pornire"
    $P -X no_debug_ranges ${HDS_DM800SEV2_PYTHON} ${IMAGE_ROOTFS} \
        > ${T}/dm800sev2-python-mic.json || bbfatal "DM800SE V2: compactarea Python a cazut"
    hds_copie_sistem_flash_mic
}

python () {
    if d.getVar('MACHINE') == 'dm800sev2':
        d.appendVarFlag('do_image_ubinfi', 'file-checksums',
                       ' %s:True %s:True %s:True' % (d.getVar('HDS_DM800SEV2_SIZE'),
                                            d.getVar('HDS_DM800SEV2_NFI'),
                                            d.getVar('HDS_DM800SEV2_PROFILE')))
}

# Nu schimbam clasa NFI: verificam iesirile ei inainte ca buildimage sa le citeasca.
DREAMBOX_BUILDIMAGE:dm800sev2 = "hds_dm800sev2_buildimage"
hds_dm800sev2_buildimage() {
    ${PYTHON} -I ${HDS_DM800SEV2_SIZE} \
        --boot ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.boot.jffs2 \
        --rootfs ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.rootfs.ubifs \
        --report ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.dm800sev2-size.json || bbfatal "DM800SE V2: marime respinsa"
    ${PYTHON} -I ${HDS_DM800SEV2_NFI} intrari \
        --loader ${DEPLOY_DIR_IMAGE}/secondstage-${MACHINE}.bin \
        --boot ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.boot.jffs2 \
        --root-ubi ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.rootfs.ubi \
        > ${T}/dm800sev2-nfi-web-estimat.json || bbfatal "DM800SE V2: NFI depaseste bugetul web"
    buildimage --arch ${MACHINE} ${EXTRA_BUILDCMD} \
        --erase-block-size ${DREAMBOX_ERASE_BLOCK_SIZE} --sector-size ${DREAMBOX_SECTOR_SIZE} "$@" \
        || bbfatal "DM800SE V2: buildimage a esuat"
}

# Clasa NFI pastreaza .nfi in deploy. Adaugam marcajul si proba numai arhivei web.
IMAGE_CMD:ubinfi:append:dm800sev2 = " hds_dm800sev2_verifica_web; hds_dm800sev2_marcaj;"
hds_dm800sev2_verifica_web() {
    ${PYTHON} -I ${HDS_DM800SEV2_NFI} zip ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_web.zip \
        > ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.nfi-web.json || bbfatal "DM800SE V2: NFI web respins"
}
hds_dm800sev2_marcaj() {
    cd ${DEPLOY_DIR_IMAGE}
    cp ${HDS_DM800SEV2_PROFILE} hdsatelit-model
    printf 'imageversion=%s\nnfi_name=%s\nsha256_nfi=%s\n' \
        '${DISTRO_VERSION}' '${IMAGE_NAME}.nfi' "$(sha256sum ${IMAGE_NAME}.nfi | cut -d' ' -f1)" >> hdsatelit-model
    zip -j ${IMAGE_NAME}_web.zip hdsatelit-model ${IMAGE_NAME}.dm800sev2-size.json ${IMAGE_NAME}.nfi-web.json || bbfatal "DM800SE V2: marcaj NFI lipsa"
    rm -f hdsatelit-model
}
