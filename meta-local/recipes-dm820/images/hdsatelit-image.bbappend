# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: OE-Alliance 87fb811889, meta-dream/conf/machine/dm820.conf,
# recipes-linux/linux-dreambox_3.4.bb. Modulele producatorului raman nemodificate.
IMAGE_INSTALL:append:dm820 = " dreambox-dvb-modules-dm820-lcd tpmd libvc5dream libv3ddriver"
HDS_VENDOR_PACHETE_INCHISE[dm820] = "dreambox-dvb-modules-dm820 dreambox-dvb-modules-dm820-lcd dreambox-dvb-modules-dm820-stb-core dreambox-secondstage-dm820 flash-scripts libvc5dream libv3ddriver tpmd"

# Reteta principala adauga deja marcajul HDS dupa arhivarea BSP.
HDS_DM820_RESCUE := "${THISDIR}/../../files/hds-dm820-rescue.py"
CONVERSION_CMD:bz2:append:dm820 = " hds_dm820_rescue; "
CONVERSION_DEPENDS:bz2:append:dm820 = " python3-native"

python () {
    if d.getVar('MACHINE') == 'dm820':
        d.appendVarFlag('do_image_tar', 'file-checksums', ' %s:True' % d.getVar('HDS_DM820_RESCUE'))
}

hds_dm820_rescue() {
    ${PYTHON} -I ${HDS_DM820_RESCUE} --make ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_flash.zip || bbfatal "DM820: arhiva Rescue nu s-a creat"
}
