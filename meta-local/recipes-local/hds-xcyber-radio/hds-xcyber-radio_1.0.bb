# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "X-CYBER SDIO selection, UART H5 and infrared fallback"
COMPATIBLE_MACHINE = "^xcyber$"
LICENSE = "GPL-2.0-only & GPL-2.0-or-later & LicenseRef-LICENCE.rtlwifi_firmware.txt"
LIC_FILES_CHKSUM = "file://wifi/os_dep/linux/sdio_intf.c;md5=43bcb26fa09d649fb8389c5a918a5dd7 \
                    file://bt/uart/rtk_hciattach/hciattach.c;md5=f25167d6f3a370cfd0c1e17fa2d9e4b8 \
                    file://linux-firmware-20261019/LICENSES/LICENCE.rtlwifi_firmware.txt;md5=00d06cfd3eddd5a2698948ead2ad54a5"
PR = "r0.xcy7"
inherit module-base
FILESEXTRAPATHS:prepend := "${THISDIR}/../../dynamic-layers/amlogic-layer/gtmedia/files/xcyber:"
SRC_URI = "git://github.com/jethome-ru/rtl88x2cs.git;protocol=https;branch=tune_for_jethub;name=wifi;destsuffix=wifi \
           git://github.com/radxa/rtkbt.git;protocol=https;branch=main;name=bt;destsuffix=bt \
           https://cdn.kernel.org/pub/linux/kernel/firmware/linux-firmware-20261019.tar.xz;name=fw \
           file://cfg80211.py file://xc-wireless file://xc-rtl8822cs-bt file://SOURCES \
           file://61-xc-bt-remote.hwdb file://81-xc-bt-remote.rules"
SRCREV_wifi = "5dc6204b3b0aca9341a1a13c0050857283ca84c1"
SRCREV_bt = "72ef9b75374fdde945e0a19f6aba68e13d4d426d"
SRCREV_FORMAT = "wifi_bt"
SRC_URI[fw.sha256sum] = "a10d1ab5baf2c74ba92e8c7cf313e691696c26bddfa6df00db795e48d70cd4ca"
S = "${UNPACKDIR}"
DEPENDS += "virtual/kernel"
RDEPENDS:${PN} = "bluez5 eudev eudev-hwdb ir-keytable kernel-module-cfg80211 kernel-module-hci-uart kmod"
IR_MODULES = "meson-ir ir-nec-decoder ir-rc5-decoder ir-rc6-decoder"
do_configure() {
    test "${KERNEL_VERSION}" = 5.15.196
    python3 ${S}/cfg80211.py ${S}/wifi ${STAGING_KERNEL_DIR}
    mkdir -p ${B}/ir
    : > ${B}/ir/Kbuild
    cp ${STAGING_KERNEL_DIR}/drivers/media/rc/*.h ${B}/ir/
    for m in ${IR_MODULES}; do
        cp ${STAGING_KERNEL_DIR}/drivers/media/rc/$m.c ${B}/ir/
        echo "obj-m += $m.o" >> ${B}/ir/Kbuild
    done
}
do_compile() {
    ${CC} ${CFLAGS} -std=gnu11 ${S}/bt/uart/rtk_hciattach/*.c ${LDFLAGS} -o ${B}/rtk_hciattach
    unset CFLAGS CPPFLAGS CXXFLAGS LDFLAGS
    for m in ${S}/wifi ${B}/ir; do
        oe_runmake -C ${STAGING_KERNEL_DIR} O=${STAGING_KERNEL_BUILDDIR} M=$m \
            CC="${KERNEL_CC}" LD="${KERNEL_LD}" AR="${KERNEL_AR}" \
            CONFIG_RTL8822CS=m CONFIG_MP_INCLUDED=n CONFIG_RTW_DEBUG=n CONFIG_PROC_DEBUG=n CONFIG_CONCURRENT_MODE=n modules
    done
}
do_install() {
    priv=${D}${libdir}/hds-xcyber
    etc=${D}${sysconfdir}
    fw=${S}/linux-firmware-20261019
    install -Dm0755 ${B}/rtk_hciattach ${D}${bindir}/rtk_hciattach
    install -Dm0644 ${S}/wifi/88x2cs.ko $priv/88x2cs.ko
    for m in ${IR_MODULES}; do install -m0644 ${B}/ir/$m.ko $priv/; done
    for f in rtl8822cs_fw rtl8822cs_config; do
        install -Dm0644 $fw/rtl_bt/$f.bin ${D}${nonarch_base_libdir}/firmware/rtlbt/$f
    done
    install -Dm0644 $fw/LICENSES/LICENCE.rtlwifi_firmware.txt ${D}${datadir}/doc/hds-xcyber/LICENCE.rtlwifi_firmware.txt
    install -m0644 ${S}/SOURCES ${D}${datadir}/doc/hds-xcyber/
    install -Dm0644 ${S}/61-xc-bt-remote.hwdb $etc/udev/hwdb.d/61-xc-bt-remote.hwdb
    install -Dm0644 ${S}/81-xc-bt-remote.rules $etc/udev/rules.d/81-xc-bt-remote.rules
    install -Dm0755 ${S}/xc-wireless $etc/init.d/xc-wireless
    install -m0755 ${S}/xc-rtl8822cs-bt $etc/init.d/
    install -d $etc/rcS.d
    ln -s ../init.d/xc-wireless $etc/rcS.d/S40xc-wireless
    for n in 0 1 2 3 4 5 6; do
        case "$n" in 0|1|6) prefix=K81 ;; *) prefix=S19 ;; esac
        install -d $etc/rc$n.d
        ln -s ../init.d/xc-rtl8822cs-bt $etc/rc$n.d/$prefix"xc-rtl8822cs-bt"
    done
}
FILES:${PN} += "${libdir}/hds-xcyber ${nonarch_base_libdir}/firmware/rtlbt ${datadir}/doc/hds-xcyber"
FILES:${PN}-doc = ""
pkg_postinst:${PN}() {
    if [ -z "$D" ]; then udevadm hwdb --update; fi
}
