SUMMARY = "Tailscale original pentru ARM, cu pornire HDS la alegerea utilizatorului"
HOMEPAGE = "https://tailscale.com/"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://${UNPACKDIR}/tailscale-LICENSE;md5=cadeae10a8856ddfdb129866b75b33e3"
PR = "r0"
COMPATIBLE_HOST = "(arm|aarch64)-.*-linux"
HDS_TS_ARCH = "${@'arm64' if d.getVar('TARGET_ARCH') == 'aarch64' else 'arm'}"
SRC_URI = "https://pkgs.tailscale.com/stable/tailscale_${PV}_${HDS_TS_ARCH}.tgz;name=${HDS_TS_ARCH} \
    https://raw.githubusercontent.com/tailscale/tailscale/v${PV}/LICENSE;name=license;downloadfilename=tailscale-LICENSE \
    file://hds-tailscale.init"
SRC_URI[arm.sha256sum] = "2514d7551d3d0af18f300933447f216b648a4467b33863311785bccf458353d2"
SRC_URI[arm64.sha256sum] = "1b73d75f98f3cbc86783b6a8354e1c1935946b025703311cf3dee2ba473b0c14"
SRC_URI[license.sha256sum] = "a7ca6186a7963a0a60740f6047760eecd7a0234e8c38bd7e1e0bbcb324bda45b"
S = "${UNPACKDIR}/tailscale_${PV}_${HDS_TS_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
inherit update-rc.d
INITSCRIPT_NAME = "hds-tailscale"
INITSCRIPT_PARAMS = "start 80 2 3 4 5 . stop 20 0 1 6 ."
RDEPENDS:${PN} = "iptables"
RRECOMMENDS:${PN} = "kernel-module-tun"
do_install() {
    install -d ${D}${bindir} ${D}${sbindir} ${D}${sysconfdir}/init.d
    install -m 0755 ${S}/tailscale ${D}${bindir}/tailscale
    install -m 0755 ${S}/tailscaled ${D}${sbindir}/tailscaled
    install -m 0755 ${UNPACKDIR}/hds-tailscale.init ${D}${sysconfdir}/init.d/hds-tailscale
}
FILES:${PN} += "${sysconfdir}/init.d/hds-tailscale"
