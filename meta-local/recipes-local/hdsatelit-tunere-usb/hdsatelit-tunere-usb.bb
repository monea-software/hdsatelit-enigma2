SUMMARY = "Drivere si firmware pentru tunerele USB ale imaginii"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
ALLOW_EMPTY:${PN} = "1"
PACKAGE_ARCH = "${MACHINE_ARCH}"
inherit packagegroup
PR = "r5"

# Pachet separat de invelisul allarch dib0700: TDA18250 si dvb-usb sunt in nucleu
# pe unele masini. Un pachet obligatoriu care nu exista ar opri instalarea.
COMPATIBLE_MACHINE = "${@'.*' if d.getVar('HDS_XBOX_DISPONIBIL') == '1' else '^$'}"
RDEPENDS:${PN} = "kernel-module-dvb-usb-dib0700 ${HDS_XBOX_MN_BASE} \
    kernel-module-dvb-usb-dvbsky kernel-module-dib0070 kernel-module-dib0090 \
    kernel-module-dib3000mc kernel-module-dib7000m kernel-module-dib7000p \
    kernel-module-dibx000-common linux-firmware-dib0700 firmware-mn8847x"
RDEPENDS:${PN}:append = "${@' kernel-module-tda18250' if d.getVar('MACHINE') in (d.getVar('HDS_XBOX_TDA_MODUL') or '').split() else ''}"

# Existing images can keep their working USB modules while updating the interface.
# Improved modules use the signed driver path, checked against the running kernel.
# Recommendations name the real package, including uname, rather than an unversioned Provides.
RRECOMMENDS:${PN} = "${@d.getVar('HDS_XBOX_DIB_DEP') if d.getVar('HDS_XBOX_DIB_MIN') else ''} ${@d.getVar('HDS_XBOX_MN_DEP') if d.getVar('HDS_XBOX_MN_MIN') else ''}"
RRECOMMENDS:${PN}:append = "${@' ' + d.getVar('HDS_XBOX_TDA_DEP') if d.getVar('HDS_XBOX_TDA_MIN') and d.getVar('MACHINE') in (d.getVar('HDS_XBOX_TDA_MODUL') or '').split() else ''}"

# H8 needs the three matching USB drivers, independently of its running kernel image.
HDS_XBOX_DIB_MIN = ""
HDS_XBOX_TDA_MIN = ""
HDS_XBOX_DIB_MIN:h8 = "4.4.176-.7.xbd3"
HDS_XBOX_TDA_MIN:h8 = "4.4.176-.7.xbd3"
HDS_XBOX_DIB_DEP = "kernel-module-dvb-usb-dib0700${@'-4.4.176 (>= %s)' % d.getVar('HDS_XBOX_DIB_MIN') if d.getVar('HDS_XBOX_DIB_MIN') else ''}"
HDS_XBOX_TDA_DEP = "kernel-module-tda18250${@'-4.4.176 (>= %s)' % d.getVar('HDS_XBOX_TDA_MIN') if d.getVar('HDS_XBOX_TDA_MIN') else ''}"

# Modulele incarcate dinamic de dib0700 nu apar toate in Depends-ul lui.
# MN88472 de pe Vu+ 4.1 trebuie sa includa statisticile si corectia PLP.
HDS_XBOX_MN_MIN = ""
HDS_XBOX_MN_MIN:h8 = "4.4.176-.7.xbd3.hdsstat1"
HDS_XBOX_MN_MIN:sf8008 = "4.4.35-.rginput141.hds1.hdsstat1"
HDS_XBOX_MN_MIN:vuduo4k = "4.1.45-r11.rginput1.hds1.hds2"
HDS_XBOX_MN_MIN:vuduo4kse = "4.1.45-r11.rginput1.hds1.hds2"
HDS_XBOX_MN_MIN:vuuno4kse = "4.1.20-r12.rginput1.hds2"
HDS_XBOX_MN_MIN:vuzero4k = "4.1.20-r12.rginput1.hds2"
HDS_XBOX_MN_MIN:vuduo4klite = "4.1.20-r19.rginput1.hds2"
HDS_XBOX_MN_KERNEL = ""
HDS_XBOX_MN_KERNEL:h8 = "4.4.176"
HDS_XBOX_MN_KERNEL:sf8008 = "4.4.35"
HDS_XBOX_MN_KERNEL:vuduo4k = "4.1.45-1.17"
HDS_XBOX_MN_KERNEL:vuduo4kse = "4.1.45-1.17"
HDS_XBOX_MN_KERNEL:vuuno4kse = "4.1.20-1.9"
HDS_XBOX_MN_KERNEL:vuzero4k = "4.1.20-1.9"
HDS_XBOX_MN_KERNEL:vuduo4klite = "4.1.20-1.9"
HDS_XBOX_MN_BASE = "kernel-module-mn88472${@'-%s' % d.getVar('HDS_XBOX_MN_KERNEL') if d.getVar('HDS_XBOX_MN_KERNEL') else ''}"
HDS_XBOX_MN_DEP = "kernel-module-mn88472${@'-%s (>= %s)' % (d.getVar('HDS_XBOX_MN_KERNEL'), d.getVar('HDS_XBOX_MN_MIN')) if d.getVar('HDS_XBOX_MN_MIN') else ''}"
# BAZ2612B (26.12.2026): on these four the corrected MN88472 stands outside the lists of the feed (drivere_placii: a signed driver, only over a version already installed), so a receiver
# written with 0.7.4, that never had the module, could not take hdsatelit-base from the menu. It is recommended there, not required: the image still has it (RRECOMMENDS below, the build
# makes a version that is new enough), and nothing about the protected driver changes.
# VAL2612B (27.12.2026): Vu+ Duo 4K Lite too, since the feed 0.8.1 has it (BAZ2612B/completare-081-2.json).
# Vu+ Duo 4K too: it passes from the menu of 0.8.0 since the feed 0.8.1 has it (BAZ2612B/duo4k).
HDS_XBOX_MN_BASE:sf8008 = ""
HDS_XBOX_MN_BASE:vuduo4kse = ""
HDS_XBOX_MN_BASE:vuuno4kse = ""
HDS_XBOX_MN_BASE:vuzero4k = ""
HDS_XBOX_MN_BASE:vuduo4klite = ""
HDS_XBOX_MN_BASE:vuduo4k = ""
PR:append:sf8008 = ".1"
PR:append:vuduo4kse = ".1"
PR:append:vuuno4kse = ".1"
PR:append:vuzero4k = ".1"
PR:append:vuduo4klite = ".1"
PR:append:vuduo4k = ".1"

# FAA1712C (17.12.2026): the Amlogic SM1 boxes get the package in the FEED (the feed gate asks it on every receiver), without
# joining HDS_XBOX_MASINI (that would change their kernel config and image). Their 5.15 kernels build all the modules below.
# One regex for every override: hk1box and mecoolk5 also carry the gtcombo override.
HDS_XBOX_SM1 = "^(gtcombo|xcyber|hk1box|mecoolk5)$"
COMPATIBLE_MACHINE:gtcombo = "${HDS_XBOX_SM1}"
COMPATIBLE_MACHINE:xcyber = "${HDS_XBOX_SM1}"
COMPATIBLE_MACHINE:hk1box = "${HDS_XBOX_SM1}"
COMPATIBLE_MACHINE:mecoolk5 = "${HDS_XBOX_SM1}"
# CTV1912A: the X96 mini (generic GXL SD image, mainline 7.3.4 with the same modules as =m) gets it in the feed as well
COMPATIBLE_MACHINE:x96mini = "^x96mini$"

# Only firmware is portable to the private Dinobot DVB stack.
COMPATIBLE_MACHINE:u57 = "^u57$"
COMPATIBLE_MACHINE:u571 = "^u571$"
RDEPENDS:${PN}:u57 = "linux-firmware-dib0700 firmware-mn8847x"
RDEPENDS:${PN}:u571 = "linux-firmware-dib0700 firmware-mn8847x"
PR:append:u57 = ".1"
PR:append:u571 = ".1"

# DTU1812A: og2s4k is in HDS_XBOX_MASINI now and the package also asks kernel-module-tda18250 there; a new PR, so a
# receiver that got the feed-only r5 of OGS1712A upgrades to it.
PR:append:og2s4k = ".1"
# Hitube 4K: the same private stack, and a kernel without DVB_USB. The firmware is for the feed only: the image and hds-tunere-usb.inc stay
# as they are. No claim that a USB tuner works there.
COMPATIBLE_MACHINE:u55 = "^u55$"
RDEPENDS:${PN}:u55 = "linux-firmware-dib0700 firmware-mn8847x"
PR:append:u55 = ".1"
