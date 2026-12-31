require recipes-connectivity/realtek/rt8821cu.bb

SUMMARY = "Proba reversibila a transportului Wi-Fi USB pe GigaBlue UHD TRIO 4K"
FILESEXTRAPATHS:prepend := "${THISDIR}/../rt8821cu/files:${THISDIR}/files:"
SRCREV = "7f3b3d614ccf2a169173a60d8640b74006ad6c86"
PV = "5.12.0.4+git"
PKGV = "5.12.0.4+git${GITPKGV}"
PR = "r1.wif2b"
SRC_URI += "file://0001-hds-mercusys-usb-ids.patch file://0002-hds-usb-rxagg-mode.patch file://zz-hds-wif2-8821cu.conf"
EXTRA_OEMAKE:append = " CONFIG_RTW_DEBUG=n"
COMPATIBLE_MACHINE = "gbmv200"
PACKAGE_ARCH = "${MACHINE_ARCH}"
# A separate path and package keep the installed module and its ownership intact.
KERNEL_SPLIT_MODULES = "0"
# Versioned kernel package names are generated during packaging, as in module splitting.
RDEPENDS:${PN} = ""
python populate_packages:prepend() {
    d.appendVar("RDEPENDS:" + d.getVar("PN"), " kernel-" + d.getVar("KERNEL_VERSION"))
}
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
        [ "$(uname -r)" = "4.4.35" ] || exit 1
        grep -qx 'machinebuild=gbtrio4k' /etc/hdsatelit-model || exit 1
    fi
}
