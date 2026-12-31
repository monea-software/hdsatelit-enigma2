# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark): programele placii din
# github.com/Duckbox-Developers/apps (GPL-2.0), dupa ddt-apps.inc din OE-A 5.1 (meta-fulan/recipes-bsp, 4a05b18f5e), cu
# revizia fixata si pentru musl + GCC 16. Ce cer s-a vazut in proba cu sh4-musl in afara OE
# (oe-build/sh4-musl/fa-duckbox-apps-sh4.sh, R/STADIU-SPK0512A.md, 05.12 04:20): ustslave, fp_control, stfbcontrol se
# compileaza cu antetele driverelor (spark-driver-antete), cu cele trei -Wno-error de mai jos (cod vechi, erori in GCC 14+)
# si cu <sys/sysmacros.h> (makedev pe musl).
HOMEPAGE = "https://github.com/Duckbox-Developers/apps"
SECTION = "base"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
DEPENDS = "spark-driver-antete"
inherit autotools
SRC_URI = "git://github.com/Duckbox-Developers/apps.git;protocol=https;branch=master"
SRCREV = "34ed243a4dd3105feec667fa981e46285a7a56e2"
PV = "1.0+git"
# RST0812A (08.12.2026): git despacheteaza acum in ${UNPACKDIR}/${BP} (BB_GIT_DEFAULT_DESTSUFFIX din bitbake.conf), nu in
# ${UNPACKDIR}/git; cu vechea cale S n-ar fi existat (do_configure cadea). Ca tcf-agent/cracklib din openembedded-core.
S = "${UNPACKDIR}/${BP}/tools/${DUCKBOX_UNEALTA}"
EXTRA_OECONF = "--enable-silent-rules --prefix="
LDFLAGS += "-lpthread -lrt"
CFLAGS:append = " -I${STAGING_INCDIR}/spark-driver -I${STAGING_INCDIR}/spark-driver/include \
    -I${STAGING_INCDIR}/spark-driver/multicom/include -I${STAGING_INCDIR}/spark-driver/frontcontroller/aotom_spark \
    -I${STAGING_INCDIR}/spark-driver/bpamem -I${STAGING_INCDIR}/spark-driver/player2/linux/include/linux/dvb \
    -Wno-error=incompatible-pointer-types -Wno-error=implicit-function-declaration -Wno-error=int-conversion \
    -include sys/sysmacros.h"
EXTRA_OEMAKE = "DRIVER_TOPDIR=${STAGING_INCDIR}/spark-driver"
do_configure:prepend() {
	for f in NEWS README AUTHORS COPYING ChangeLog; do touch ${S}/$f; done
}
