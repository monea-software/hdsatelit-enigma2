# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Tunerul Mecool K5: demodulatorul Availink AVL6862 si tunerul Rafael R848 (modulul dvb_meson, cadrul aml_dvb_extern)"
DESCRIPTION = "Driverele GPL ale demodulatoarelor si tunerelor din cutiile TV Amlogic (AVL6862, R848, R912, MxL603/608, \
CXD2878, M88RS6060, AVL6261, AV201x), legate de demux-ul Amlogic prin aml_dvb_extern din nucleu. Construit din sursa \
CoreELEC/media_tree_aml (MCK1312A, 13.12.2026), la aceeasi comitere ca driverul care a mers pe Mecool K5-ul primului tester."
HOMEPAGE = "https://github.com/CoreELEC/media_tree_aml/tree/AVL6862"
# Antetele fisierelor: GPL-2.0 sau mai nou (Luis Alves, Sasa Savic, Marek Czerski, Availink, TBS, NetUP); MODULE_LICENSE("GPL").
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://aml_dvb_extern_wrappers.c;beginline=1;endline=18;md5=b2e4d2e73c369838850f2319bfccb22f"
COMPATIBLE_MACHINE = "^(mecoolk5)$"

# 2f1fce8c80 („fix makefile”, 31.05.2026) = sursa dvb_meson.ko din addonul CoreELEC 22 care a pornit tunerul pe K5-ul
# testerului (jurnalul lui: „found AVL6862 family_id=0x68624955”, „Rafael R848 successfully attached”). Comiterile de dupa
# (m88tc6800, xtal din DT, nucleul 6.12) nu sunt probate pe K5.
SRC_URI = "git://github.com/CoreELEC/media_tree_aml.git;protocol=https;branch=AVL6862 file://dvb-meson-asteapta"
SRCREV = "2f1fce8c80e817517fe9b921244926f5660355f6"
PV = "1.0+git2f1fce8"
PR = "r0"
S = "${UNPACKDIR}/${BB_GIT_DEFAULT_DESTSUFFIX}"

inherit module update-rc.d

MAKE_TARGETS = "modules"
# Makefile-ul sursei pune -Idrivers/media/... relative; cu O= (builddir separat) compilatorul ruleaza din builddir, deci
# caile din sursa nucleului se dau intregi. cxd2878_attach exista si in modulul cxd2878 al nucleului: alt nume aici, ca
# cele doua sa se poata incarca deodata (ca in gtx-dvb-frontends).
DVB_MESON_INC = "-I${STAGING_KERNEL_DIR}/drivers/media/dvb-core -I${STAGING_KERNEL_DIR}/drivers/media/dvb-frontends \
    -I${STAGING_KERNEL_DIR}/drivers/media/tuners -I${STAGING_KERNEL_DIR}/drivers/media/usb/dvb-usb"
EXTRA_OEMAKE += "-C ${STAGING_KERNEL_DIR} M=${S} CONFIG_MESON_DVB=m \
    KCFLAGS='-Wno-implicit-fallthrough -Dcxd2878_attach=dvb_meson_cxd2878_attach ${DVB_MESON_INC}'"

# Peticul AVL6862 e compilat in modul (avl6862_priv.h); firmware/avl6261.patch e numai al demodulatorului AVL6261, pe care
# K5 nu-l are, deci nu se instaleaza.
# Ordinea la pornire: aml_hardware_dmx (din gtx-media-modules) inainte, apoi dvb_meson; enigma2 porneste dupa modulele S.
KERNEL_MODULE_AUTOLOAD += "dvb_meson"
KERNEL_MODULE_PROBECONF += "dvb_meson"
module_conf_dvb_meson = "softdep dvb_meson pre: aml_hardware_dmx"
FILES:${PN} += "${nonarch_base_libdir}/modules/${KERNEL_VERSION}/extra/modules.order.*"
# asteptarea tunerului inaintea lui enigma2 (nivelul S, dupa modutils S04 si udev)
INITSCRIPT_NAME = "dvb-meson-asteapta"
INITSCRIPT_PARAMS = "start 39 S ."
FILES:${PN} += "${sysconfdir}/init.d/dvb-meson-asteapta"

do_compile:append() {
    test -s "${S}/dvb_meson.ko" || bbfatal "Kbuild nu a facut dvb_meson.ko"
}
do_install:append() {
    install -Dm0755 ${UNPACKDIR}/dvb-meson-asteapta ${D}${sysconfdir}/init.d/dvb-meson-asteapta
}
