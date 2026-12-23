require recipes-connectivity/realtek/rt8821cu.bb

SUMMARY = "Transport Wi-Fi USB RTL8811CU si RTL8821CU verificat"
FILESEXTRAPATHS:prepend := "${THISDIR}/../rt8821cu/files:${THISDIR}/../hdsatelit-wifi-proba/files:"
# GT Media (GTX1312A): rt8821cu.bb din OE-A pune pe gtmedia-combo peticul 0001-gtx-cfg80211-backport.patch din dosarul
# lui files/; reteta noastra il cere prin require, deci dosarul acela intra si in FILESPATH-ul ei
FILESEXTRAPATHS:prepend:gtmedia-combo := "${@os.path.dirname(bb.utils.which(d.getVar('BBPATH'), 'recipes-connectivity/realtek/rt8821cu.bb'))}/files:"
SRCREV = "7f3b3d614ccf2a169173a60d8640b74006ad6c86"
PV = "5.12.0.4+git"
PKGV = "5.12.0.4+git${GITPKGV}"
PR = "r0.wif2b"
SRC_URI += "file://0001-hds-mercusys-usb-ids.patch file://0002-hds-usb-rxagg-mode.patch file://zz-hds-wif2-8821cu.conf"
EXTRA_OEMAKE:append = " CONFIG_RTW_DEBUG=n"
KCFLAGS:append:u57 = " -mlong-calls"
KCFLAGS:append:u571 = " -mlong-calls"
KCFLAGS:append:u53 = " -mlong-calls"
KCFLAGS:append:u55 = " -mlong-calls"
PACKAGE_ARCH = "${MACHINE_ARCH}"
KERNEL_SPLIT_MODULES = "0"
RDEPENDS:${PN} = "hdsatelit-wifi-usb linux-firmware-8821cu"
python populate_packages:prepend() {
    d.appendVar("RDEPENDS:" + d.getVar("PN"), " kernel-" + d.getVar("KERNEL_VERSION"))
}
# Replace only the earlier trial; the kernel-module package and original stay.
RREPLACES:${PN} = "hdsatelit-wifi-proba-gbtrio4k"
RCONFLICTS:${PN} = "hdsatelit-wifi-proba-gbtrio4k"
do_install() {
    install -d ${D}${nonarch_base_libdir}/modules/${KERNEL_VERSION}/updates
    install -m 0644 ${S}/8821cu.ko ${D}${nonarch_base_libdir}/modules/${KERNEL_VERSION}/updates/
    install -d ${D}${sysconfdir}/modprobe.d
    install -m 0644 ${UNPACKDIR}/zz-hds-wif2-8821cu.conf ${D}${sysconfdir}/modprobe.d/
}
FILES:${PN} += "${sysconfdir}/modprobe.d/zz-hds-wif2-8821cu.conf"
CONFFILES:${PN} = "${sysconfdir}/modprobe.d/zz-hds-wif2-8821cu.conf"
pkg_preinst:${PN}() {
    if [ -z "$D" ]; then
        [ "$(uname -r)" = "${KERNEL_VERSION}" ] || exit 1
    fi
}
# MOD2212A (23.12.2026): on the mainline kernel of the HK1 RBOX R1 the driver is in the kernel: hdsatelit-wifi-8821cu-nucleu_1.0.bb gives the package there.
COMPATIBLE_MACHINE:hk1rboxr1 = "^$"
