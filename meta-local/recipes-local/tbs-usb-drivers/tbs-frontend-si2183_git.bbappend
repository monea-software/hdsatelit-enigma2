# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# SIM2512A (25.12.2026): Dreambox DM900 and DM920. Their closed driver has its own module named si2183 (extra/nims/si2183/si2183.ko, needed by bcm7439). Two
# modules of one name cannot be together: depmod keeps one of them and the kernel refuses the second. So here the open TBS driver gets another name everywhere the
# name decides something: the file and the module (si2183_tbs), and the I2C name it is bound by, which the bridge (tbs-usb-bridge-5580_git.bbappend) asks for.
# It exports no symbol, so nothing else can clash. The name of the tuner that enigma2 shows ("Silicon Labs Si2183") and the firmware file
# (dvb-demod-si2183-b60-01.fw) stay the same. The other machines: nothing changes, not even the sum of the package.
HDS_SI2183_TBS = "si2183_tbs"

TBS_KBUILD_MODULES:dm900 = "${HDS_SI2183_TBS}.o"
TBS_KBUILD_MODULES:dm920 = "${HDS_SI2183_TBS}.o"
TBS_COMPOSITE_MODULE:dm900 = "${HDS_SI2183_TBS}"
TBS_COMPOSITE_MODULE:dm920 = "${HDS_SI2183_TBS}"
TBS_COMPOSITE_OBJECTS:dm900 = "si2183.o"
TBS_COMPOSITE_OBJECTS:dm920 = "si2183.o"
TBS_INSTALL_MODULES:dm900 = "${HDS_SI2183_TBS}"
TBS_INSTALL_MODULES:dm920 = "${HDS_SI2183_TBS}"

hds_si2183_nume_i2c() {
	sed -i -e 's/^\([[:space:]]*{\)"si2183", 0}/\1"${HDS_SI2183_TBS}", 0}/' \
		-e 's/^\([[:space:]]*\.name[[:space:]]*= \)"si2183",/\1"${HDS_SI2183_TBS}",/' ${B}/si2183.c
	if [ "$(grep -c '"${HDS_SI2183_TBS}"' ${B}/si2183.c)" != 2 ] || grep -q '"si2183"' ${B}/si2183.c; then
		bbfatal "HDSatelit: the I2C names in si2183.c are not where they were (one in the id table, one in the driver)"
	fi
	grep -q 'dvb-demod-si2183-b60-01.fw' ${B}/si2183.c || bbfatal "HDSatelit: si2183.c asks for another firmware file"
}
do_configure:append:dm900() {
	hds_si2183_nume_i2c
}
do_configure:append:dm920() {
	hds_si2183_nume_i2c
}

# The package keeps the name it had in the image of 24.12 (tbs-kernel-module-si2183-<kernel>), with a higher version: on a receiver that has the old one, opkg
# takes its si2183.ko away (also when the person has already deleted it) and puts this one, in the same step.
PACKAGESPLITFUNCS:append:dm900 = " hds_si2183_nume_pachet"
PACKAGESPLITFUNCS:append:dm920 = " hds_si2183_nume_pachet"
python hds_si2183_nume_pachet() {
    capat = "-" + d.getVar("KERNEL_VERSION")
    nou = "tbs-kernel-module-" + d.getVar("HDS_SI2183_TBS").replace("_", "-") + capat
    if nou not in (d.getVar("PACKAGES") or "").split():
        bb.fatal("HDSatelit: %s was not made, the packages are: %s" % (nou, d.getVar("PACKAGES")))
    d.setVar("PKG:" + nou, "tbs-kernel-module-si2183" + capat)
    # Whoever has run the repair of 25.12 (rm of the old si2183.ko): opkg still has it in its list and would write two errors in the update when it cannot
    # delete it. An empty file is put there just before, only if the old list has it; opkg deletes it in the same step.
    f = d.getVar("nonarch_base_libdir") + "/modules/" + d.getVar("KERNEL_VERSION") + "/extra/tbs/si2183.ko"
    d.setVar("pkg_preinst:" + nou, """#!/bin/sh
if [ -z "$D" ] && [ ! -e %s ] && grep -q "^%s" /var/lib/opkg/info/tbs-kernel-module-si2183%s.list 2>/dev/null; then
	: > %s
fi
exit 0
""" % (f, f, capat, f))
}
PR:append:dm900 = ".hdstbs1"
PR:append:dm920 = ".hdstbs1"
