# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM800SE V1 (DSE0512A, 05.12.2026): limitele NAND ale placii v1 pe .nfi-ul pornirii mici, ca la DM500HD (aceleasi partitii:
# boot 3840 KiB, secondstage 256 KiB, root 60 MiB), cu acelasi verificator files/hds-dm500hd-size.py (modelul din marcaj):
# boot sub 3840 KiB minus un bloc, secondstage sub 256 KiB, radacina JFFS2 sub 52 MiB, antetul NFI2 dm800se, trei partitii,
# 512+16, SHA256 boot/root decodat, legat de arhiva _web.zip. Functiile sunt ale masinii dm800se (cele DM500HD au numele
# placii scris in cale), deci bbappend-ul DM500HD de alaturi ramane neatins.
HDS_DM800SE_SIZE := "${THISDIR}/../../files/hds-dm500hd-size.py"
HDS_DM800SE_MODEL := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm800se"
do_image_jffs2nfi[file-checksums] += "${HDS_DM800SE_SIZE}:True ${HDS_DM800SE_MODEL}:True"
do_image_jffs2nfi[prefuncs] += "${@'hds_dm800se_boot_size' if d.getVar('MACHINE') == 'dm800se' else ''}"
do_image_jffs2nfi[postfuncs] += "${@'hds_dm800se_final' if d.getVar('MACHINE') == 'dm800se' else ''}"

hds_dm800se_boot_size() {
    mkfs.jffs2 --root=${IMAGE_ROOTFS}/boot --disable-compressor=lzo --compression-mode=size \
        -e 0x4000 -n -l --output=${WORKDIR}/dm800se-boot.jffs2
    ${PYTHON} ${HDS_DM800SE_SIZE} check boot ${WORKDIR}/dm800se-boot.jffs2 \
        > ${WORKDIR}/dm800se-boot-size.json || bbfatal "DM800SE: nucleul nu incape in partitia boot"
    rm -f ${WORKDIR}/dm800se-boot.jffs2
    ${PYTHON} ${HDS_DM800SE_SIZE} check secondstage ${DEPLOY_DIR_IMAGE}/secondstage-dm800se.bin \
        > ${WORKDIR}/dm800se-secondstage-size.json || bbfatal "DM800SE: secondstage lipseste sau este prea mare"
}

hds_dm800se_final() {
    grep -v '^#' ${HDS_DM800SE_MODEL} > ${WORKDIR}/dm800se-model
    ${PYTHON} ${HDS_DM800SE_SIZE} seal \
        ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_web.zip \
        ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.rootfs.jffs2 \
        ${WORKDIR}/dm800se-boot-size.json ${WORKDIR}/dm800se-model ${DISTRO_VERSION} \
        || bbfatal "DM800SE: arhiva NFI a pornirii mici sau marimea ei nu trece verificarea"
}
