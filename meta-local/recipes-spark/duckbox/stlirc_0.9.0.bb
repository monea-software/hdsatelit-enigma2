# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark): telecomanda, lircd 0.9.0 cu peticele ST, portat
# din OE-A 5.1 (meta-fulan/recipes-bsp/stlirc_0.9.0.bb, 4a05b18f5e). lircd citeste /dev/lirc0 (modulul de nucleu vine binar
# cu linux-spark-bin; de vazut in lsmod-ul testerului) si da tastele prin uinput catre enigma2.
# Schimbari fata de 5.1: fara module-base si --with-kerneldir (nucleul e binar, nu se compileaza nimic in nucleu); pentru
# musl + GCC 16, aceleasi -Wno-error si <sys/sysmacros.h> ca la duckbox-apps.inc: proba cu sh4-musl in afara OE a dat numai
# "major" nedeclarat (hw_default.c, sysmacros pe musl), un tip de pointer la pthread_create (hw_atwf83.c) si usb.h lipsa la
# driverele libusb (aici din libusb-compat). NEPROBAT in OE.
SUMMARY = "lircd pentru telecomanda placilor ST (spark)"
SECTION = "base"
HOMEPAGE = "http://www.lirc.org"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=0636e73ff0215e8d672dc4c32c317bb3"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
DEPENDS = "libusb-compat"
RCONFLICTS:${PN} = "lirc"
RREPLACES:${PN} = "lirc"
# .sky1 (STU2112A): the Amiko SDH8900 table lircd.conf.09_00_0A joined the package (SKY2012A)
PR = "r1.lrm1012a.sky1"
SRC_URI = "https://downloads.sourceforge.net/project/lirc/LIRC/0.9.0/lirc-${PV}.tar.bz2 \
    file://lirc-0.9.0-neutrino-uinput-hack.diff \
    file://lirc-0.9.0-try_first_last_remote.diff \
    file://lirc-0.9.0-uinput-repeat-fix.diff \
    file://fix-libusb-config.patch \
    file://fix_irrecord_deps.patch \
    file://lirc-0.9.0-repeat_and_delay_hack.patch \
    file://lirc-0.9.0-rename_input_device.patch \
    file://lircd.init \
    file://lircd_spark.conf \
    file://lircd.conf.09_00_0B \
    file://lircd.conf.09_00_0A \
"
SRC_URI[sha256sum] = "6323afae6ad498d4369675f77ec3dbb680fe661bea586aa296e67f2e2daba4ff"
S = "${UNPACKDIR}/lirc-${PV}"
PARALLEL_MAKE = ""
CFLAGS:append = " -DUINPUT_NEUTRINO_HACK -Wno-error=incompatible-pointer-types -Wno-error=implicit-function-declaration \
    -Wno-error=int-conversion -include sys/sysmacros.h -fcommon -fgnu89-inline"
EXTRA_OECONF += "--without-x --with-driver=userspace"
inherit autotools update-rc.d
INITSCRIPT_NAME = "lircd"
INITSCRIPT_PARAMS = "defaults 20"
EXTRA_OEMAKE = 'SUBDIRS="daemons tools"'

# Programele C nu cer X. Clientii primesc liblirc_client prin shlibdeps;
# irpty foloseste forkpty din libc musl (sau libutil pe alte libc).
PACKAGES =+ "${PN}-tools ${PN}-mouse ${PN}-client"
FILES:${PN}-tools = "${bindir}/irw ${bindir}/irpty ${bindir}/irexec ${bindir}/ircat \
    ${bindir}/mode2 ${bindir}/irsend ${bindir}/lircrcd ${bindir}/irrecord"
FILES:${PN}-mouse = "${sbindir}/lircmd"
FILES:${PN}-client = "${libdir}/liblirc_client.so.*"
RDEPENDS:${PN}-tools = "${PN} (= ${EXTENDPKGV})"
RDEPENDS:${PN}-mouse = "${PN} (= ${EXTENDPKGV})"
RRECOMMENDS:${PN} += "${PN}-tools ${PN}-mouse"
# Furnizorii generici nu pot detine simultan aceleasi executabile/biblioteci.
RCONFLICTS:${PN}-tools = "lirc"
RCONFLICTS:${PN}-mouse = "lirc"
RCONFLICTS:${PN}-client = "lirc"

do_install:append() {
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/lircd.init ${D}${sysconfdir}/init.d/lircd
	install -m 0644 ${UNPACKDIR}/lircd_spark.conf ${D}${sysconfdir}/lircd.conf
	install -m 0644 ${UNPACKDIR}/lircd.conf.09_00_0B ${D}${sysconfdir}/lircd.conf.09_00_0B
	# SKY2012A (20.12.2026): Amiko Alien SDH8900 (vendor id 09_00_0A), rc09 key layout of evremote2 (see the file header)
	install -m 0644 ${UNPACKDIR}/lircd.conf.09_00_0A ${D}${sysconfdir}/lircd.conf.09_00_0A
	# Runtime volatil: init-ul lircd existent creeaza /var/run/lirc inaintea
	# socketului; lircmd este doar client (-n -u CONFIG), fara init suplimentar.
	rm -rf ${D}/var
	# Convertorul upstream este Python 2, incompatibil cu profilul Python 3.
	rm -f ${D}${bindir}/pronto2lirc
}
