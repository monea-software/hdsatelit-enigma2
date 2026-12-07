# DM800SE V2: metadatele kernelului indica partitia JFFS2 de boot, nu UBI mtd3.
MTD_KERNEL:dm800sev2 = "mtd2"
IMAGE_INSTALL:append:dm800sev2 = " tpmd"
IMAGEDIR:dm800sev2 = "dm800sev2"
HDS_MARCAJ_ZIP:dm800sev2 = "${IMAGE_NAME}_web.zip"
HDS_DM800SEV2_SIZE := "${THISDIR}/../../files/hds-dm800sev2-size.py"
HDS_DM800SEV2_PROFILE := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm800sev2"
IMAGE_PREPROCESS_COMMAND:append:dm800sev2 = " hds_copie_sistem_flash_mic"

python () {
    if d.getVar('MACHINE') == 'dm800sev2':
        d.appendVarFlag('do_image_ubinfi', 'file-checksums',
                       ' %s:True %s:True' % (d.getVar('HDS_DM800SEV2_SIZE'),
                                            d.getVar('HDS_DM800SEV2_PROFILE')))
}

# Nu schimbam clasa NFI: verificam iesirile ei inainte ca buildimage sa le citeasca.
DREAMBOX_BUILDIMAGE:dm800sev2 = "hds_dm800sev2_buildimage"
hds_dm800sev2_buildimage() {
    ${PYTHON} -I ${HDS_DM800SEV2_SIZE} \
        --boot ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.boot.jffs2 \
        --rootfs ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.rootfs.ubifs \
        --report ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.dm800sev2-size.json || bbfatal "DM800SE V2: marime respinsa"
    buildimage --arch ${MACHINE} ${EXTRA_BUILDCMD} \
        --erase-block-size ${DREAMBOX_ERASE_BLOCK_SIZE} --sector-size ${DREAMBOX_SECTOR_SIZE} "$@"
}

# Clasa NFI pastreaza .nfi in deploy. Adaugam marcajul si proba numai arhivei web.
IMAGE_CMD:ubinfi:append:dm800sev2 = " hds_dm800sev2_marcaj;"
hds_dm800sev2_marcaj() {
    cd ${DEPLOY_DIR_IMAGE}
    cp ${HDS_DM800SEV2_PROFILE} hdsatelit-model
    printf 'imageversion=%s\nnfi_name=%s\nsha256_nfi=%s\n' \
        '${DISTRO_VERSION}' '${IMAGE_NAME}.nfi' "$(sha256sum ${IMAGE_NAME}.nfi | cut -d' ' -f1)" >> hdsatelit-model
    zip -j ${IMAGE_NAME}_web.zip hdsatelit-model ${IMAGE_NAME}.dm800sev2-size.json || bbfatal "DM800SE V2: marcaj NFI lipsa"
    rm -f hdsatelit-model
}
