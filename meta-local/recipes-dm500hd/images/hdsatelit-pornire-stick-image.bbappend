# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM500HD (DHD0412A, 04.12.2026): limitele NAND ale placii v1 pe .nfi-ul pornirii mici, cu verificatorul DMA0312A
# (files/hds-dm500hd-size.py): boot sub 3840 KiB minus un bloc, secondstage sub 256 KiB, radacina JFFS2 sub 52 MiB,
# structura NFI (antet v1, trei partitii, 512+16, SHA256 boot/root decodat) legata de arhiva _web.zip.
HDS_DM500HD_SIZE := "${THISDIR}/../../files/hds-dm500hd-size.py"
HDS_DM500HD_MODEL := "${THISDIR}/../../recipes-local/images/hdsatelit-modele/dm500hd"
do_image_jffs2nfi[file-checksums] += "${HDS_DM500HD_SIZE}:True ${HDS_DM500HD_MODEL}:True"
do_image_jffs2nfi[prefuncs] += "${@'hds_dm500hd_boot_size' if d.getVar('MACHINE') == 'dm500hd' else ''}"
do_image_jffs2nfi[postfuncs] += "${@'hds_dm500hd_final' if d.getVar('MACHINE') == 'dm500hd' else ''}"

hds_dm500hd_boot_size() {
    mkfs.jffs2 --root=${IMAGE_ROOTFS}/boot --disable-compressor=lzo --compression-mode=size \
        -e 0x4000 -n -l --output=${WORKDIR}/dm500hd-boot.jffs2
    ${PYTHON} ${HDS_DM500HD_SIZE} check boot ${WORKDIR}/dm500hd-boot.jffs2 \
        > ${WORKDIR}/dm500hd-boot-size.json || bbfatal "DM500HD: nucleul nu incape in partitia boot"
    rm -f ${WORKDIR}/dm500hd-boot.jffs2
    ${PYTHON} ${HDS_DM500HD_SIZE} check secondstage ${DEPLOY_DIR_IMAGE}/secondstage-dm500hd.bin \
        > ${WORKDIR}/dm500hd-secondstage-size.json || bbfatal "DM500HD: secondstage lipseste sau este prea mare"
}

hds_dm500hd_final() {
    grep -v '^#' ${HDS_DM500HD_MODEL} > ${WORKDIR}/dm500hd-model
    ${PYTHON} ${HDS_DM500HD_SIZE} seal \
        ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_web.zip \
        ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.rootfs.jffs2 \
        ${WORKDIR}/dm500hd-boot-size.json ${WORKDIR}/dm500hd-model ${DISTRO_VERSION} \
        || bbfatal "DM500HD: arhiva NFI a pornirii mici sau marimea ei nu trece verificarea"
}
