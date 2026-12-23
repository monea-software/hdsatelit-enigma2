# DM520: NAND 512 MiB, UBIFS, fara reducerea preventiva a completarilor.
IMAGEDIR:dm520 = "dm520"
HDS_MARCAJ_ZIP:dm520 = "${IMAGE_NAME}_flash.zip"
HDS_FLASH_MIC_MAXIM_MIB:dm520 = "400"
MKUBIFS_ARGS:append:dm520 = " -x zlib"
IMAGE_PREPROCESS_COMMAND:append:dm520 = " hds_copie_sistem_flash_mic"
IMAGE_PREPROCESS_COMMAND:prepend:dm520 = "hds_dm520_postinst; "
hds_dm520_postinst() {
    install -d ${IMAGE_ROOTFS}/var/lib/opkg/info
    printf '%s\n' '#!/bin/sh' '[ -n "$D" ] || flash-kernel /boot/vmlinux.gz-3.4-4.0-dm520' > ${IMAGE_ROOTFS}/var/lib/opkg/info/kernel-image.postinst
    printf '%s\n' '#!/bin/sh' '[ -n "$D" ] || flash-ssbl /usr/share/dreambox-secondstage/ssbl.bin' > ${IMAGE_ROOTFS}/var/lib/opkg/info/dreambox-secondstage.postinst
    chmod 0755 ${IMAGE_ROOTFS}/var/lib/opkg/info/kernel-image.postinst ${IMAGE_ROOTFS}/var/lib/opkg/info/dreambox-secondstage.postinst
}

# Functia comuna pune marcajul in _flash.zip dupa IMAGE_CMD:ubi al BSP.
# Limitele sunt in octeti, fara rotunjire in jos. Kernelul se scrie comprimat.
hds_paza_marime_flash_mic:dm520() {
    zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
    for pereche in kernel.bin:5242880 rootfs.bin:419430400; do
        fisier=${pereche%:*}
        maxim=${pereche#*:}
        octeti=$(unzip -l "$zip_imagine" "dm520/$fisier" | awk -v f="dm520/$fisier" '$4 == f { print $1 }')
        [ -n "$octeti" ] && [ "$octeti" -gt 0 ] && [ "$octeti" -le "$maxim" ] || \
            bbfatal "DM520: $fisier are $octeti octeti, limita $maxim"
        if [ "$fisier" = rootfs.bin ]; then
            python3 ${HDS_NAND_BUDGET} "$octeti" "${HDS_NAND_CAPACITY}" "${HDS_FLASH_MIC_MAXIM_MIB}" "${HDS_NAND_FORMA}" || bbfatal "NAND capacity exceeded"
            if grep -q ^ATENTIE ${HDS_NAND_FORMA} 2>/dev/null; then bbwarn "NAND ${MACHINE}: $(tail -n 1 ${HDS_NAND_FORMA})"; fi
        fi
        bbnote "DM520: $fisier $octeti octeti, limita $maxim"
    done
}

