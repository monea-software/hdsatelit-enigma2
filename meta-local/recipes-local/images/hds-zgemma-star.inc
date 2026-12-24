# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: https://github.com/oe-alliance/oe-alliance-core/tree/87fb81188909919291203c000561328eff2468ef/meta-brands/meta-airdigital
# Metadate proprii; nucleul GPL-2.0-only si driverele OEM cu licenta declarata de reteta raman neschimbate.
IMAGEDIR:hdszss = "zgemma/${MACHINE}"
HDS_MARCAJ_ZIP:hdszss = "${IMAGE_NAME}_usb.zip"
HDS_FLASH_MIC_MAXIM_MIB:hdszss = "150"
IMAGE_CMD:ubi:prepend:lc = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:ubi:prepend:h3 = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
MKUBIFS_ARGS:append:lc = " -x zlib"
MKUBIFS_ARGS:append:h3 = " -x zlib"
BAD_RECOMMENDATIONS:append = " resizerootfs airdigital-swapcreate boxmodel"
PACKAGE_EXCLUDE:append = " resizerootfs airdigital-swapcreate boxmodel"
