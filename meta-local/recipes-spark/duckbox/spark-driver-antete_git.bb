# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark): numai ANTETELE driverelor ST din
# github.com/Duckbox-Developers/driver (GPL), pentru programele placii (ustslave, fp_control, stfbcontrol) si pentru enigma2.
# Modulele insele nu se compileaza (cer nucleul 2.6.32 si gcc 4.9.4): vin binare din imaginea testerului (linux-spark-bin).
# Caile sunt cele cerute de proba cu sh4-musl (oe-build/sh4-musl/fa-duckbox-apps-sh4.sh): linux/stmfb.h,
# linux/dvb/stm_ioctls.h, frontcontroller/aotom_spark, include, multicom/include, bpamem.
SUMMARY = "Antetele driverelor ST (Duckbox) pentru placa spark"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "git://github.com/Duckbox-Developers/driver.git;protocol=https;branch=master"
SRCREV = "275789899034e6bef5b81a0c4b44407908137ac2"
PV = "1.0+git"
PR = "r0"
# RST0812A (08.12.2026): fara S = "${UNPACKDIR}/git". openembedded-core de acum (insane.bbclass do_qa_unpack) opreste do_unpack
# pentru S = ${WORKDIR}/git sau ${UNPACKDIR}/git (gis8120, coada 08.12 11:27); git despacheteaza in ${UNPACKDIR}/${BP}
# (BB_GIT_DEFAULT_DESTSUFFIX din bitbake.conf), exact unde arata S implicit.
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
	A=${D}${includedir}/spark-driver
	install -d $A/linux/dvb
	install -m 0644 ${S}/stgfb/stmfb/linux/kernel/drivers/video/stmfb.h $A/linux/stmfb.h
	install -m 0644 ${S}/player2/linux/include/linux/dvb/stm_ioctls.h $A/linux/dvb/stm_ioctls.h
	for d in include multicom/include frontcontroller/aotom_spark bpamem player2/linux/include/linux/dvb; do
		install -d $A/$d
		find ${S}/$d -maxdepth 1 -name '*.h' -exec install -m 0644 {} $A/$d/ \;
	done
}
ALLOW_EMPTY:${PN} = "1"
FILES:${PN}-dev = "${includedir}/spark-driver"
# cai pentru retetele care le folosesc (duckbox-apps.inc, enigma2 pe spark)
SPARK_DRIVER_CFLAGS = "-I${STAGING_INCDIR}/spark-driver -I${STAGING_INCDIR}/spark-driver/include -I${STAGING_INCDIR}/spark-driver/multicom/include -I${STAGING_INCDIR}/spark-driver/frontcontroller/aotom_spark -I${STAGING_INCDIR}/spark-driver/bpamem -I${STAGING_INCDIR}/spark-driver/player2/linux/include/linux/dvb"
