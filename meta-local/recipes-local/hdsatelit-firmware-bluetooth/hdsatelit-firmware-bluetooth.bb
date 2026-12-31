# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hdsatelit-firmware-bluetooth (BTF1512A, 15.12.2026; Eduard 18:18: „bagi drivere pentru mai multe tipuri de stick-uri
# Bluetooth”): firmware-ul stickurilor Bluetooth Realtek (RTL8761BU = aproape toate stickurile BT 5.x: TP-Link UB500, UGREEN,
# ASUS BT500, Edimax BT-8500; RTL8761CU, RTL8723B/D, RTL8821A/C, RTL8822B si stickurile combinate Wi-Fi + BT) si
# incarcatorul lui din spatiul utilizator (hds-rtlbt-firmware, Python, prin usbfs).
#
# De ce nu linux-firmware-rtl8761 & co.: btrtl din nucleele noastre (3.x, 4.1, 4.4, 4.10) alege fisierul numai dupa
# lmp_subver, deci un RTL8761BU ar primi rtl_bt/rtl8761a_fw.bin (al cipului A), un RTL8821C rtl8821a_fw.bin; pe 3.x nucleul
# nu stie deloc Realtek. Fisierele stau aici in /lib/firmware/hds-bt/rtl_bt/, unde nucleul nu le cauta: btrtl vechi se
# opreste curat, iar incarcatorul (pornit de udev la bagarea stickului si la pornire) face incarcarea buna, ca btrtl din
# nucleul 6.18, apoi da stickul inapoi lui btusb. Pe nucleele >= 5.8 (hdspc) incarcatorul nu face nimic.
# Numai formatul epatch v1 („Realtech”) si RTL8723A; v2 („RTBTCore”: RTL8822CU, RTL8852AU/BU, RTL8851BU) cere btrtl nou.
# Fisierele sunt copiate octet cu octet din linux-firmware 20261019 (aceeasi arhiva si aceeasi suma ca reteta linux-firmware).
SUMMARY = "Firmware Bluetooth Realtek pentru stickurile USB, incarcat la bagarea stickului"
LICENSE = "GPL-2.0-only & LicenseRef-Firmware-rtlwifi-firmware"
NO_GENERIC_LICENSE[Firmware-rtlwifi-firmware] = "LICENSES/LICENCE.rtlwifi_firmware.txt"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6 \
                    file://LICENSES/LICENCE.rtlwifi_firmware.txt;md5=00d06cfd3eddd5a2698948ead2ad54a5"
PV = "20261019"
PR = "r1"

HDS_LF = "linux-firmware-20261019"
SRC_URI = "${KERNELORG_MIRROR}/linux/kernel/firmware/${HDS_LF}.tar.xz;unpack=0;name=lf \
           file://hds-rtlbt-firmware.py \
           file://99-hds-rtlbt-firmware.rules"
SRC_URI[lf.sha256sum] = "a10d1ab5baf2c74ba92e8c7cf313e691696c26bddfa6df00db795e48d70cd4ca"

inherit allarch
S = "${UNPACKDIR}/hds-rtlbt"

# formatul v1 si RTL8723A (vezi CIPURI in hds-rtlbt-firmware.py); configurarea unde exista in linux-firmware
HDS_RTLBT = "rtl8723a_fw rtl8723b_fw rtl8723d_fw rtl8761a_fw rtl8761bu_fw rtl8761bu_config rtl8761cu_fw rtl8761cu_config \
             rtl8821a_fw rtl8821c_fw rtl8821c_config rtl8822b_fw rtl8822b_config"

do_unpack[postfuncs] += "hds_rtlbt_extrage"
hds_rtlbt_extrage() {
    rm -rf ${S}
    mkdir -p ${S}
    membri="${HDS_LF}/LICENSES/LICENCE.rtlwifi_firmware.txt"
    for f in ${HDS_RTLBT}; do
        membri="$membri ${HDS_LF}/rtl_bt/$f.bin"
    done
    tar -xJf ${DL_DIR}/${HDS_LF}.tar.xz -C ${S} --strip-components=1 $membri
}

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${nonarch_base_libdir}/firmware/hds-bt/rtl_bt
    for f in ${HDS_RTLBT}; do
        install -m 0644 ${S}/rtl_bt/$f.bin ${D}${nonarch_base_libdir}/firmware/hds-bt/rtl_bt/
    done
    install -m 0644 ${S}/LICENSES/LICENCE.rtlwifi_firmware.txt ${D}${nonarch_base_libdir}/firmware/hds-bt/
    install -d ${D}${libdir}/hdsatelit ${D}${sysconfdir}/udev/rules.d
    install -m 0755 ${UNPACKDIR}/hds-rtlbt-firmware.py ${D}${libdir}/hdsatelit/hds-rtlbt-firmware
    install -m 0644 ${UNPACKDIR}/99-hds-rtlbt-firmware.rules ${D}${sysconfdir}/udev/rules.d/
}

FILES:${PN} = "${nonarch_base_libdir}/firmware/hds-bt ${libdir}/hdsatelit/hds-rtlbt-firmware \
               ${sysconfdir}/udev/rules.d/99-hds-rtlbt-firmware.rules"
RDEPENDS:${PN} = "python3-core python3-fcntl"
# un stick bagat cand pachetul vine din feed (actualizare): udev reia stickurile Bluetooth deja bagate
pkg_postinst_ontarget:${PN}() {
    /usr/bin/python3 /usr/lib/hdsatelit/hds-rtlbt-firmware >/dev/null 2>&1 || :
}
