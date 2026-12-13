# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): nucleul Dreambox DM800 2.6.18-7.4-dm800 si modulele lui, binare, din imaginea oficiala Dream.
# De ce binar: driverele DVB inchise ale placii (dreambox-dvb-modules-dm800 20131228a, vermagic 2.6.18-7.4-dm800) merg
# numai pe acest nucleu, iar sursa lui (linux-2.6.18 + peticul Dream, reteta OE-Alliance 4.1) nu se compileaza cu GCC 16.
# Sursa GPL ramane cea publicata: kernel.org linux-2.6.18.tar.bz2 (sha256 c95280ff6c5d2a17788f7cc582d23ae8a9a7ba3f202ec6e4238eaadfce7c163d)
# si sources.dreamboxupdate.com/download/kernel-patches/linux-dreambox-2.6.18-ac6cc9511a5f70eaa584c63fc5c3de33cae1d0e7.patch.bz2
# (sha256 faca8966d65932619bf69d034ed892ac9bb5f5c9b57ba50ba8dbe471894105ac), puse in arhiva surselor versiunii.
# NECONSTRUIT inca (04.12): forma retetei e pregatita si unealta probata pe PC pe NFI-ul real (teste/test_dhd0412a_dm800_080.py).
SUMMARY = "Nucleul Linux 2.6.18-7.4 al Dreambox DM800 (binar Dream) si modulele lui"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(dm800)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PROVIDES = "virtual/kernel"

KERNEL_VERSION = "2.6.18-7.4-dm800"
PR = "r0"

FILESEXTRAPATHS:prepend := "${THISDIR}/../../files:"
SRC_URI = " \
    https://dreamboxupdate.com/opendreambox/2.0.0/images/dm800/dreambox-image-dm800-20170216.nfi;unpack=0;name=nfi \
    file://hds-nfi-dm800.py \
    "
SRC_URI[nfi.sha256sum] = "2ae0e488d7095c38d4e0196699fdb836d0fbcdf10c4c355fae014ba13b58505a"
S = "${UNPACKDIR}"

inherit python3native kernel-module-split deploy

do_configure[noexec] = "1"

do_compile() {
	rm -rf ${B}/nfi
	${PYTHON} ${UNPACKDIR}/hds-nfi-dm800.py ${UNPACKDIR}/dreambox-image-dm800-20170216.nfi ${B}/nfi \
		--cale /lib/modules/${KERNEL_VERSION} > ${B}/nfi-raport.json || bbfatal "DM800: nucleul sau modulele nu se potrivesc cu NFI-ul oficial"
}

do_install() {
	install -d ${D}/boot
	install -m 0644 ${B}/nfi/boot/vmlinux-${KERNEL_VERSION}.gz ${D}/boot/vmlinux-${KERNEL_VERSION}.gz
	install -m 0644 ${B}/nfi/boot/bootlogo-dm800.elf.gz ${D}/boot/bootlogo-dm800.elf.gz
	# pornirea mica a noastra: radacina jffs2 numai citire, fara consola (ca imaginea oficiala, console=null)
	printf '%s\n%s\n' "/boot/bootlogo-dm800.elf.gz filename=/boot/bootlogo-dm800.jpg" \
		"/boot/vmlinux-${KERNEL_VERSION}.gz root=/dev/mtdblock3 rootfstype=jffs2 ro console=null" > ${D}/boot/autoexec.bat
	cp ${D}/boot/autoexec.bat ${D}/boot/autoexec_dm800.bat
	install -d ${D}/lib/modules
	cp -R --no-preserve=ownership ${B}/nfi/radacina/lib/modules/${KERNEL_VERSION} ${D}/lib/modules/
	# driverele Dream (extra/) vin din reteta lor (dreambox-dvb-modules-dm800), nu de aici
	rm -rf ${D}/lib/modules/${KERNEL_VERSION}/extra
	rm -f ${D}/lib/modules/${KERNEL_VERSION}/modules.*
}

# DMC0812A (08.12.2026): image.bbclass (KERNEL_DEPLOY_DEPEND: do_build[depends] += "virtual/kernel:do_deploy") si
# classes/hds-usb-image.bbclass (do_image_complete[depends] la HDS_VARIANTA=usb) cer sarcina do_deploy a nucleului; fara ea
# bitbake hdsatelit-image s-a oprit pe 08.12 10:48 la „depends upon non-existent task do_deploy”. Ca la nucleele OE si la
# nucleul binar spark: nucleul ajunge si in DEPLOY_DIR_IMAGE (in imagine el sta in /boot, pachetul kernel-image-*).
do_deploy() {
	install -m 0644 ${B}/nfi/boot/vmlinux-${KERNEL_VERSION}.gz ${DEPLOYDIR}/vmlinux-${KERNEL_VERSION}.gz
	ln -sf vmlinux-${KERNEL_VERSION}.gz ${DEPLOYDIR}/vmlinux-${MACHINE}.gz
}
addtask deploy after do_install before do_build

PACKAGES =+ "kernel-image kernel-image-${KERNEL_VERSION} kernel-base kernel-modules"
FILES:kernel-image = ""
ALLOW_EMPTY:kernel-image = "1"
RDEPENDS:kernel-image = "kernel-image-${KERNEL_VERSION}"
FILES:kernel-image-${KERNEL_VERSION} = "/boot/vmlinux-${KERNEL_VERSION}.gz /boot/autoexec*.bat /boot/bootlogo-dm800.elf.gz"
ALLOW_EMPTY:kernel-base = "1"
ALLOW_EMPTY:kernel-modules = "1"
# nucleul din NAND nu se scrie dintr-un sistem pornit (REGULI-FLASH-RECEPTOR): pachetul e numai evidenta
pkg_postinst:kernel-image-${KERNEL_VERSION}() {
:
}
INSANE_SKIP:${PN} += "already-stripped arch"
INSANE_SKIP:kernel-image-${KERNEL_VERSION} += "already-stripped arch"
KERNEL_MODULE_PACKAGE_PREFIX = ""
KERNEL_MODULE_PACKAGE_SUFFIX = ""
# DMC0812A (08.12.2026), ca SPK0712A la nucleul binar spark:
# - dreambox-dvb-modules-dm800 si fiecare kernel-module-* facut aici (kernel-module-split, extra_depends) cer
#   kernel-${KERNEL_VERSION}; la nucleele OE il da kernel-base (kernel.bbclass: RPROVIDES), aici la fel;
# - BitBake cere furnizor pentru orice kernel-module-* din RDEPENDS si RRECOMMENDS (masina cere kernel-module-stv0299,
#   dreambox.inc recomanda cifs, fuse, nfsd ...); nucleele OE il dau prin PACKAGES_DYNAMIC, nucleul binar nu mosteneste
#   kernel.bbclass. Un modul recomandat care nu exista nu se instaleaza (opkg sare peste Recommends lipsa);
# - post_strip_kernel_modules_signing (kernel-module-split) ruleaza ${STAGING_KERNEL_DIR}/scripts/config, care nu exista fara
#   sursa nucleului: sub set -e ar opri do_package. Nucleul 2.6.18 nu are semnarea modulelor.
RPROVIDES:kernel-base = "kernel-${KERNEL_VERSION}"
PACKAGES_DYNAMIC += "^kernel-module-.*"
PACKAGESPLITFUNCS:remove = "post_strip_kernel_modules_signing"

python populate_packages:prepend() {
    d.setVar('KERNEL_VERSION', '2.6.18-7.4-dm800')
}

# RST0812A (08.12.2026): modules.dep la rootfs. Imaginea din 08.12 19:00 avea /lib/modules/2.6.18-7.4-dm800 cu extra/*.ko si
# kernel/..., dar fara modules.dep: do_install sterge modules.* din NFI, iar rootfs.py (_generate_kernel_module_deps) ruleaza
# depmodwrapper numai pentru nucleele care au in PKGDATA_DIR <pachet>-depmod/<pachet>-abiversion; acela il scrie
# emit_depmod_pkgdata din kernel.bbclass, pe care nucleul binar nu-l mosteneste (dm800se/dm500hd au nucleu din sursa, cu
# kernel.bbclass). Ca acolo, fara System.map: depmodwrapper ruleaza atunci "depmod -a -b <rootfs> <versiune>" simplu.
# Probat pe PC pe modulele din _stick.zip (kmod 34.2): modules.dep corect (bcm7401 -> stb-core, dvb-core, stv0299, lnb_ctrl ...).
emit_depmod_pkgdata() {
	install -d ${PKGDESTWORK}/kernel-depmod
	echo "${KERNEL_VERSION}" > ${PKGDESTWORK}/kernel-depmod/kernel-abiversion
}
PACKAGEFUNCS += "emit_depmod_pkgdata"
