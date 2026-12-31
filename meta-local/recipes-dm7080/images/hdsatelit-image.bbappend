# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: OE-Alliance 87fb811889 meta-dream, dm7080.conf si linux-dreambox_3.4.bb.
# Driverele Dreambox isi pastreaza LicenseRef-Proprietary si octetii originali.
# Rescue Loader Dreambox foloseste tarball (tar.xz), nu NFI.
IMAGEDIR:dm7080 = "dm7080"
HDS_MARCAJ_ZIP:dm7080 = "${IMAGE_NAME}_flash.zip"
IMAGE_INSTALL:append:dm7080 = " dreambox-dvb-modules-dm7080-lcd tpmd"
# libvc5dream requires libv3ddriver on BCM7435 (OE-Alliance libvc5dream.inc), as on DM820.
HDS_VENDOR_PACHETE_INCHISE[dm7080] = "dreambox-dvb-modules-dm7080 dreambox-dvb-modules-dm7080-lcd dreambox-dvb-modules-dm7080-stb-core dreambox-secondstage-dm7080 fastboot flash-scripts libvc5dream libv3ddriver tpmd"

# MOD2212A (22.12.2026, coordinator's rule: never on the boot partitions): the BSP puts dreambox-secondstage.postinst in the archive, and the Rescue Mode
# runs it after unpacking: it writes the second loader (flash-ssbl). The Rescue Mode runs each script only if it is there (github oe-mirrors/recovery
# 81ff8d40bb, run_postinsts), so without it the archive is taken and only the kernel is written. Taken out here, right before tar: the script is made by
# IMAGE_CMD:tar:prepend of the machine.
IMAGE_CMD_TAR:prepend:dm7080 = "rm -f ${IMAGE_ROOTFS}/var/lib/opkg/info/dreambox-secondstage.postinst; "

HDS_DM7080_RESCUE := "${THISDIR}/../../files/hds-dm7080-rescue.py"
CONVERSION_CMD:bz2:append:dm7080 = " hds_marcaj_model_zip; hds_dm7080_rescue; "
CONVERSION_DEPENDS:bz2:append:dm7080 = " python3-native"

python () {
    if d.getVar('MACHINE') == 'dm7080':
        d.appendVarFlag('do_image_tar', 'file-checksums', ' %s:True' % d.getVar('HDS_DM7080_RESCUE'))
}

hds_dm7080_rescue() {
    ${PYTHON} -I ${HDS_DM7080_RESCUE} --make ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_flash.zip || bbfatal "DM7080: arhiva Rescue nu s-a creat"
}
