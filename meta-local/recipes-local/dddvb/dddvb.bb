# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112A (etapa 3): driverele Digital Devices (Octopus, Octopus CI, DuoFlex, Cine, MaxS8) din afara nucleului. Proba pe PC (11.12.2026,
# R/PCX1112A/drivere/dddvb.log): obiectele se compileaza pe nucleul 6.18; modpost a cazut numai fiindca nucleul de proba n-avea Module.symvers
# (numai modules_prepare). In OE nucleul are simbolurile: de dovedit la prima constructie. Nucleul principal are deja ddbridge (dvb-toate.cfg);
# aceasta reteta aduce versiunea noua a lor, cand nucleul are una veche.
SUMMARY = "Drivere Digital Devices (dddvb) pentru HD Satelit OS"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=b234ee4d69f5fce4486a80fdaf4a4263"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "git://github.com/DigitalDevices/dddvb.git;protocol=https;branch=master"
SRCREV = "${AUTOREV}"
PV = "0.9+git${SRCPV}"
S = "${WORKDIR}/git"
inherit module
EXTRA_OEMAKE += "KDIR=${STAGING_KERNEL_DIR}"
MODULES_MODULE_SYMVERS_LOCATION = "dddvb"
RPROVIDES:${PN} += "kernel-module-ddbridge"
PACKAGE_ARCH = "${MACHINE_ARCH}"
