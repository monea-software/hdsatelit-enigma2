SUMMARY = "DmxCsa pentru descifrare CSA-ALT in nucleu"
HOMEPAGE = "https://github.com/oe-alliance-kernels/dmxcsa-modules"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "2.0+preview4"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# Binarul OE-Alliance este specific placii si ABI-ului, inclusiv sufixul producatorului.
inherit module-base kernel-module-split update-rc.d
require dmxcsa-module.inc
KERNEL_MODULES_META_PACKAGE = "${PN}"
INITSCRIPT_NAME = "dmxcsa"
INITSCRIPT_PARAMS = "start 66 2 3 4 5 ."
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
S = "${UNPACKDIR}"
SRC_URI = "file://dmxcsa.init"
DMXCSA_MODEL = "${@d.getVar('MACHINEBUILD') or d.getVar('MACHINE')}"
DMXCSA_VARIANTE = "${@d.getVarFlag('DMXCSA_MODULE', d.getVar('DMXCSA_MODEL')) or ''}"

python () {
    model = d.getVar("DMXCSA_MODEL")
    for i, varianta in enumerate(d.getVar("DMXCSA_VARIANTE").split()):
        kv, sha = varianta.split(":")
        nume = "mod%d" % i
        url = "%s/releases/download/2.0-preview4/dmxcsa-%s-%s.ko" % (d.getVar("HOMEPAGE"), model, kv)
        d.appendVar("SRC_URI", " %s;name=%s" % (url, nume))
        d.setVarFlag("SRC_URI", nume + ".sha256sum", sha)
}

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install[depends] += "virtual/kernel:do_shared_workdir"
do_install() {
    baza="${UNPACKDIR}/dmxcsa-${DMXCSA_MODEL}-${KERNEL_VERSION}"
    modul="$baza.ko"
    if [ -f "$baza-noneon.ko" ] && [ "${@bb.utils.contains('TUNE_FEATURES', 'neon', '1', '0', d)}" = 0 ]; then
        modul="$baza-noneon.ko"
    fi
    if [ ! -f "$modul" ]; then
        bbwarn "DmxCsa lipseste pentru ${DMXCSA_MODEL} / ${KERNEL_VERSION}"
        return 0
    fi
    install -Dm0644 "$modul" "${D}${nonarch_base_libdir}/modules/${KERNEL_VERSION}/extra/dmxcsa.ko"
    install -Dm0755 "${UNPACKDIR}/dmxcsa.init" "${D}${sysconfdir}/init.d/dmxcsa"
}
